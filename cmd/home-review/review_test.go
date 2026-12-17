package main

import (
	"bytes"
	"encoding/json/jsontext"
	"strings"
	"testing"
)

const sample = `{"schema":"mamela-graph/v2","resources":[
  {"provider":"proxmox","kind":"ProxmoxLXC","name":"example","spec":{
    "node":"host","vmid":9001,"named":true,"bridge":"demo","ipv4":"site:example.ipv4",
    "cores":2,"memoryMib":512,"rootfsGib":8,"swapMib":0,"onboot":false,"power":"running"}}]}`

func example(t *testing.T) guest {
	t.Helper()
	gs, err := guests("nginx", []byte(sample))
	if err != nil {
		t.Fatal(err)
	}
	return gs[0]
}

func TestClusterIdentity(t *testing.T) {
	g := example(t)
	var inv inventory
	if err := inv.add("nginx", []guest{g}); err != nil {
		t.Fatal(err)
	}
	other := g
	other.Kind, other.Name = vm, "another"
	if err := inv.add("k3s", []guest{other}); err == nil {
		t.Fatal("shared VMID across kinds")
	}
	g.Spec.VMID++
	if err := inv.add("guests", []guest{g}); err == nil {
		t.Fatal("shared node name with different VMIDs")
	}
}

func TestGuestContract(t *testing.T) {
	for _, sub := range [][2]string{
		{"site:example.ipv4", "site:other.ipv4"}, {"true", "false"}, {"9001", "0"},
		{"9001", "true"}, {"proxmox", "other"}, {"mamela-graph/v2", "mamela-graph/v3"},
	} {
		if _, err := guests("nginx", []byte(strings.Replace(sample, sub[0], sub[1], 1))); err == nil {
			t.Errorf("accepted replacement of %s with %s", sub[0], sub[1])
		}
	}
	haos := strings.NewReplacer(lxc, vm, "example", "haos").Replace(sample)
	for _, ip := range []string{`"site:haos.ipv4"`, "null", `""`} {
		if _, err := guests("guests", []byte(strings.Replace(haos, `"site:haos.ipv4"`, ip, 1))); err == nil {
			t.Errorf("accepted managed IPv4 %s", ip)
		}
	}
	if _, err := guests("guests", []byte(strings.Replace(haos, `"ipv4":"site:haos.ipv4",`, "", 1))); err != nil {
		t.Fatal(err)
	}
}

func TestWholeGraph(t *testing.T) {
	const old = `{"other":9007199254740992,"order":[1,2]}`
	for _, tc := range []struct {
		raw  string
		same bool
	}{
		{`{ "order": [1,2], "other":9007199254740992 }`, true},
		{`{"other":9007199254740993,"order":[1,2]}`, false},
		{`{"other":9007199254740992,"order":[2,1]}`, false},
		{`{"other":9007199254740992,"order":[1,2],"new":false}`, false},
		{`{"other":9007199254740992,"order":[1,2],"order":[1,2]}`, false},
	} {
		if sameGraph(jsontext.Value(old), jsontext.Value(tc.raw)) != tc.same {
			t.Error(tc.raw)
		}
	}
}

const report = `{"schema":"mamela-check/v1","pome":"sample","graph":"digest","lock":{"state":"exact"},
"requirements":[{"support":"unsupported","provider":"api","resource":"Guest two","op":"shrink","why":"disk shrink can destroy data"}],
"capabilities":[
 {"section":"permission","line":"permission observing: api Audit on /pool/{pool}"},
 {"section":"order","line":"order example: wait for health"},
 {"section":"operation","provider":"api","resource":"Guest one","op":"stop","line":"operation Guest one: stop"},
 {"section":"permission","provider":"api","resource":"Guest one","op":"stop","line":"permission Guest one: stop: Power on /one"},
 {"section":"operation","provider":"api","resource":"Guest two","op":"stop","line":"operation Guest two: stop (explicit: only mamela act --confirm)"},
 {"section":"permission","provider":"api","resource":"Guest two","op":"stop","line":"permission Guest two: stop: Power on /two"},
 {"section":"action","provider":"api","resource":"Guest two","op":"stop","line":"action Guest two: stop: only if approved"}]}`

func TestResourceFilter(t *testing.T) {
	var out bytes.Buffer
	if err := permissions(&out, []byte(report), "Guest two"); err != nil {
		t.Fatal(err)
	}
	for _, want := range []string{"only mamela act --confirm", "Power on /two", "only if approved",
		"Audit on /pool/{pool}", "wait for health", "disk shrink can destroy data"} {
		if !strings.Contains(out.String(), want) {
			t.Errorf("missing %q", want)
		}
	}
	if strings.Contains(out.String(), "Power on /one") {
		t.Fatal("unfiltered operation")
	}
	out.Reset()
	if err := permissions(&out, []byte(report), "Guest one"); err != nil || strings.Contains(out.String(), "shrink") {
		t.Fatal("incorrect unsupported operation filter", err)
	}
}

func TestNoPartialPermissionReport(t *testing.T) {
	var out bytes.Buffer
	if err := permissions(&out, []byte(report), "Guest missing"); err == nil || out.Len() != 0 {
		t.Fatal("accepted unknown resource")
	}
	for _, tc := range [][2]string{{"exact", "exceeded"}, {"order", "unknown"}, {"unsupported", "unknown"}, {"operation", "permission"}} {
		var out bytes.Buffer
		if err := permissions(&out, []byte(strings.Replace(report, tc[0], tc[1], 1)), ""); err == nil || out.Len() != 0 {
			t.Errorf("reported incomplete permissions for %v", tc)
		}
	}
}
