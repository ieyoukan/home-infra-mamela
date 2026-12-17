package main

import (
	"bytes"
	"encoding/json/jsontext"
	"encoding/json/v2"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"

	"github.com/BurntSushi/toml"
)

const (
	vm  = "ProxmoxExistingVM"
	lxc = "ProxmoxLXC"
)

// Read only the two existing-guest kinds. Preserve the full graph separately
// for equality checks, including resources with other schemas and order.
type guest struct {
	Kind, Name string
	Spec       struct {
		Node   string         `json:"node"`
		VMID   int            `json:"vmid"`
		Named  bool           `json:"named"`
		Bridge string         `json:"bridge"`
		IPv4   jsontext.Value `json:"ipv4"`
		Cores  int            `json:"cores"`
		Memory int            `json:"memoryMib"`
		Disk   int            `json:"diskGib"`
		Root   int            `json:"rootfsGib"`
		Swap   *int           `json:"swapMib"`
		Onboot *bool          `json:"onboot"`
		Power  string         `json:"power"`
	}
}

func guests(stack string, raw []byte) ([]guest, error) {
	var doc struct {
		Schema    string `json:"schema"`
		Resources []struct {
			Kind     string         `json:"kind"`
			Provider string         `json:"provider"`
			Name     string         `json:"name"`
			Spec     jsontext.Value `json:"spec"`
		} `json:"resources"`
	}
	if json.Unmarshal(raw, &doc) != nil || doc.Schema != "mamela-graph/v2" {
		return nil, fmt.Errorf("%s: expected mamela-graph/v2", stack)
	}
	var result []guest
	for _, r := range doc.Resources {
		if r.Kind != vm && r.Kind != lxc {
			continue
		}
		g := guest{Kind: r.Kind, Name: r.Name}
		s := &g.Spec
		if r.Provider != "proxmox" || r.Name == "" || json.Unmarshal(r.Spec, s) != nil || !s.Named || s.VMID <= 0 || s.Node == "" {
			return nil, fmt.Errorf("%s/%s needs a named Proxmox guest with a positive VMID and placement", stack, r.Name)
		}
		// HAOS owns its IP configuration even if a lock was refreshed by mistake.
		if stack == "guests" && g.Kind == vm && g.Name == "haos" {
			if s.IPv4 != nil {
				return nil, fmt.Errorf("%s must keep guest-managed IPv4", g.Name)
			}
		} else {
			var ref string
			if json.Unmarshal(s.IPv4, &ref) != nil || ref != "site:"+g.Name+".ipv4" {
				return nil, fmt.Errorf("%s must use its own site IPv4 binding", g.Name)
			}
		}
		result = append(result, g)
	}
	if len(result) == 0 {
		return nil, fmt.Errorf("%s: no existing guests in the graph", stack)
	}
	return result, nil
}

type inventory struct {
	ids   map[int]string
	nodes map[string]string
}

func (inv *inventory) add(stack string, gs []guest) error {
	if inv.ids == nil {
		inv.ids = make(map[int]string)
		inv.nodes = make(map[string]string)
	}
	for _, g := range gs {
		label := stack + "/" + g.Name
		if owner := inv.ids[g.Spec.VMID]; owner != "" {
			return fmt.Errorf("%s and %s share a VMID. Check ownership across stacks", label, owner)
		}
		if owner := inv.nodes[g.Name]; owner != "" {
			return fmt.Errorf("%s and %s share a node name. Check agent identity across stacks", label, owner)
		}
		inv.ids[g.Spec.VMID], inv.nodes[g.Name] = label, label
	}
	return nil
}

func identity(dir string) (string, error) {
	var m struct {
		Pome struct {
			Name string `toml:"name"`
		} `toml:"pome"`
	}
	if _, err := toml.DecodeFile(filepath.Join(dir, "Pome.toml"), &m); err != nil {
		return "", err
	}
	if m.Pome.Name == "" {
		return "", fmt.Errorf("%s: missing stack identity", dir)
	}
	return m.Pome.Name, nil
}

func sameGraph(old, current jsontext.Value) bool {
	// Ignore object member order without rounding integers via float64.
	order := jsontext.ReorderRawObjects(true)
	return old.Format(order) == nil && current.Format(order) == nil && bytes.Equal(old, current)
}

func checkGraphs(work string, out io.Writer) error {
	base := filepath.Join(work, "base")
	_, err := os.Stat(base)
	if err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	compare := err == nil
	var inv inventory
	for _, stack := range stacks {
		raw, err := os.ReadFile(filepath.Join(work, stack+".json"))
		if err != nil {
			return err
		}
		gs, err := guests(stack, raw)
		if err != nil {
			return err
		}
		if err := inv.add(stack, gs); err != nil {
			return err
		}
		if !compare {
			continue
		}
		dir := filepath.Join("prod", stack)
		oldName, err := identity(filepath.Join(base, dir))
		if err != nil {
			return err
		}
		name, err := identity(dir)
		if err != nil {
			return err
		}
		if oldName != name {
			return fmt.Errorf("%s changed stack identity. Review ownership before migration", stack)
		}
		old, err := os.ReadFile(filepath.Join(work, stack+".base.json"))
		if err != nil {
			return err
		}
		if !sameGraph(old, raw) {
			return fmt.Errorf("%s changed the resource graph. Review mamela eval and plan even if caps are unchanged", stack)
		}
	}
	fmt.Fprintf(out, "%d existing guests with distinct VMIDs, node names and expected IPv4 ownership.\n", len(inv.ids))
	if compare {
		fmt.Fprintln(out, "Stack identities and complete graphs match the base.")
	}
	return nil
}
