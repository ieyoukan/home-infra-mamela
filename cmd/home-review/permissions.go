package main

import (
	"bytes"
	"cmp"
	"encoding/json/v2"
	"errors"
	"fmt"
	"io"
	"maps"
	"slices"
	"strings"
)

type check struct {
	Schema string `json:"schema"`
	Pome   string `json:"pome"`
	Graph  string `json:"graph"`
	Lock   struct {
		State string `json:"state"`
	} `json:"lock"`
	Capabilities []struct {
		Section  string `json:"section"`
		Provider string `json:"provider"`
		Resource string `json:"resource"`
		Op       string `json:"op"`
		Line     string `json:"line"`
	} `json:"capabilities"`
	Requirements []struct {
		Support  string `json:"support"`
		Provider string `json:"provider"`
		Resource string `json:"resource"`
		Op       string `json:"op"`
		Why      string `json:"why"`
	} `json:"requirements"`
}

type row [3]string

func sortedRows[V any](rows map[row]V) []row {
	return slices.SortedFunc(maps.Keys(rows), func(a, b row) int {
		return cmp.Or(cmp.Compare(a[0], b[0]), cmp.Compare(a[1], b[1]), cmp.Compare(a[2], b[2]))
	})
}

// Retain Mamela's own conditions, explicit-only qualifiers, scopes and order.
// The report describes reviewed capabilities, never effective credentials.
func permissions(out io.Writer, raw []byte, filter string) error {
	var d check
	if err := json.Unmarshal(raw, &d); err != nil {
		return err
	}
	if d.Schema != "mamela-check/v1" || d.Pome == "" || d.Graph == "" || len(d.Capabilities) == 0 || d.Requirements == nil {
		return errors.New("expected mamela-check/v1. Check the controller version")
	}
	if d.Lock.State != "exact" {
		return errors.New("capability lock differs. Review mamela caps --check before continuing")
	}
	titles := map[row]string{}
	needs := map[row][]string{}
	var reads, order []string
	for _, e := range d.Capabilities {
		if e.Line == "" {
			return errors.New("missing capability line")
		}
		switch {
		case e.Section == "resource":
		case e.Section == "order":
			order = append(order, e.Line)
		case e.Section == "permission" && e.Resource == "":
			reads = append(reads, strings.TrimPrefix(e.Line, "permission observing: "))
		case e.Section == "operation" || e.Section == "permission" || e.Section == "action":
			key := row{e.Provider, e.Resource, e.Op}
			if e.Provider == "" || e.Resource == "" || e.Op == "" {
				return errors.New("incomplete capability")
			}
			prefix := e.Section + " " + e.Resource + ": "
			if e.Section == "operation" {
				if _, found := titles[key]; found {
					return fmt.Errorf("duplicate operation on %s", e.Resource)
				}
				titles[key] = strings.TrimPrefix(e.Line, prefix)
			} else {
				needs[key] = append(needs[key], strings.TrimPrefix(e.Line, prefix+e.Op+": "))
			}
		default:
			return fmt.Errorf("unknown capability section %q", e.Section)
		}
	}
	if len(titles) == 0 {
		return errors.New("no operations in capability report")
	}
	for k := range needs {
		if _, ok := titles[k]; !ok {
			return errors.New("permission without an operation. Inspect mamela check --json")
		}
	}
	var b bytes.Buffer
	fmt.Fprintln(&b, "Possible operations and requirements. Review plan for actual changes.")
	fmt.Fprintln(&b, "Targets in braces are unresolved. Verify effective access separately.")
	fmt.Fprintf(&b, "%s  %s  lock=exact\nObservation\n", d.Pome, d.Graph)
	for _, read := range reads {
		fmt.Fprintln(&b, "  "+read)
	}
	var previous row
	for _, key := range sortedRows(titles) {
		if filter != "" && key[1] != filter {
			continue
		}
		if key[0] != previous[0] || key[1] != previous[1] {
			fmt.Fprintf(&b, "\n%s  [%s]\n", key[1], key[0])
		}
		previous = key
		fmt.Fprintln(&b, "  "+titles[key])
		for _, need := range needs[key] {
			fmt.Fprintln(&b, "    "+need)
		}
	}
	if filter != "" && previous[1] == "" {
		return errors.New("no operations for this resource. Use the full resource ID from mamela caps")
	}
	rejected := map[row][]string{}
	for _, req := range d.Requirements {
		if req.Support != "supported" && req.Support != "unsupported" {
			return errors.New("unknown provider support. Inspect mamela check --json")
		}
		if req.Support == "unsupported" && (filter == "" || filter == req.Resource) {
			k := row{req.Provider, req.Op, req.Why}
			rejected[k] = append(rejected[k], req.Resource)
		}
	}
	if len(rejected) > 0 {
		fmt.Fprintln(&b, "\nUnsupported by the provider")
		for _, key := range sortedRows(rejected) {
			slices.Sort(rejected[key])
			fmt.Fprintf(&b, "  %s %s (%s)\n    %s\n", key[0], key[1], strings.Join(rejected[key], ", "), key[2])
		}
	}
	if len(order) > 0 {
		fmt.Fprintln(&b, "\nExecution order")
		for _, line := range order {
			fmt.Fprintln(&b, "  "+line)
		}
	}
	_, err := b.WriteTo(out)
	return err
}
