"""Compare the candidate guest settings with a saved Mamela snapshot, entirely offline."""

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tomllib


def latest(path, stack):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        for digest, data in db.execute(
            "SELECT digest, canonical FROM snapshots ORDER BY created_ms DESC, rowid DESC"
        ):
            if "sha256:" + hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("snapshot digest mismatch")
            snapshot = json.loads(data)
            if snapshot.get("stack") == stack:
                return snapshot
    raise ValueError("no saved snapshot for this stack")


def options(raw):
    fields = {}
    for pair in raw.split(","):
        key, _, value = pair.partition("=")
        if (not key or not value or key in fields or "=" in value or ";" in pair
                or any(c.isspace() for c in pair)):
            raise ValueError("ambiguous interface options")
        fields[key] = value
    return fields


def check_network(kind, name, spec, state, bindings):
    nic = options(state["net0"])
    differences = []
    if nic["bridge"] != spec["bridge"]:
        differences.append(f"{name} bridge differs")
    if "ipv4" not in spec:
        return differences
    if spec["ipv4"] != f"site:{name}.ipv4":
        raise ValueError(f"{name}: expected a host-bound IPv4 profile")
    profiles = [b["value"] for b in bindings
                if (b["kind"], b["name"], b["field"]) == (kind, name, "ipv4")]
    if len(profiles) != 1:
        raise ValueError(f"{name}: expected exactly one IPv4 binding")
    addr = options(state["ipconfig0"]) if kind == "ProxmoxExistingVM" else nic
    ip = addr["ip"]
    observed = "dhcp" if ip == "dhcp" and "gw" not in addr else ip + " via " + addr["gw"]
    if observed != profiles[0]:
        differences.append(f"{name} IPv4 differs")
    return differences


def compare(graph, snapshot, names, kind="ProxmoxExistingVM", bindings=()):
    guests = {r["name"]: r["spec"] for r in graph["resources"]
           if r["kind"] == kind and r["provider"] == "proxmox"}
    if not names or set(guests) != set(names):
        raise ValueError("the candidate guest list differs from the reviewed list")
    differences = []
    for name, spec in sorted(guests.items()):
        key = kind + " " + name
        record = snapshot["provided"][key]
        obj = record["observed"]
        state = obj["state"]
        if (record["provider"] != "proxmox" or not record["declared"]
                or not obj["exists"] or not obj["owned"] or obj.get("unfinished")
                or obj["id"] != key or obj["ids"]["node"] != spec["node"]
                or obj["ids"]["vmid"] != str(spec["vmid"])
                or state.get("pending") or state.get("missing") or record.get("changes")):
            raise ValueError(f"{name}: unresolved identity, ownership or pending changes")
        if "bridge" in spec or "ipv4" in spec:
            differences.extend(check_network(kind, name, spec, state, bindings))
        # The provider omits false booleans. Disk size is scsi0 only.
        seen = dict(cores=state["cores"], memoryMib=state["memoryMiB"],
                    onboot=state.get("onboot", False),
                    power="running" if state.get("running", False) else "stopped")
        if kind == "ProxmoxExistingVM":
            seen["diskGib"] = state["diskGiB"]
        elif kind == "ProxmoxLXC":
            seen.update(swapMib=state.get("swapMiB", 0), rootfsGib=state["rootfsGiB"])
        else:
            raise ValueError("unexpected guest kind")
        for field, observed in seen.items():
            if spec[field] != observed or type(spec[field]) is not type(observed):
                differences.append(f"{name} {field}: observed {observed}, declared {spec[field]}")
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path, help="Control Plane SQLite database, opened read-only")
    parser.add_argument("stack", choices=["nginx", "k3s", "guests"])
    parser.add_argument("--site", required=True, type=Path, help="host site.toml")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "prod" / args.stack
    stack = tomllib.loads((root / "Pome.toml").read_text())["pome"]["name"]
    rules = tomllib.loads((root / "mamela.require.toml").read_text())["require"]
    declarations = [d for d in tomllib.loads(args.site.read_text())["declaration"]
                    if d["stack"] == stack]
    if len(declarations) != 1:
        raise ValueError("expected exactly one site declaration for this stack")
    bindings = declarations[0].get("bind", [])
    candidate = json.load(sys.stdin)
    snapshot = latest(args.db, stack)
    print("Saved observation:", snapshot["asOf"])
    differences = []
    for rule in rules:
        differences.extend(compare(candidate, snapshot, rule["names"], rule["kind"], bindings))
    if differences:
        print(*differences, sep="\n")
        return 1
    print("Guest fields match that snapshot. Check its age and a fresh plan before promotion.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, sqlite3.Error, TypeError) as exc:
        sys.exit(f"Baseline could not be verified: {exc}")
