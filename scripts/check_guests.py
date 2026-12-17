"""Offline checks across the stacks of this one Proxmox cluster."""

import json
from pathlib import Path
import sys
import tomllib


def validate(stacks):
    owners = {}
    nodes = {}
    for stack, graph in stacks.items():
        for resource in graph["resources"]:
            kind = resource["kind"]
            if kind not in ("ProxmoxExistingVM", "ProxmoxLXC"):
                continue
            spec = resource["spec"]
            vmid = spec["vmid"]
            label = f'{stack}/{resource["name"]}'
            if type(vmid) is not int or vmid <= 0 or spec.get("named") is not True:
                raise ValueError(f"{label} needs an existing, named guest with a positive VMID")
            if vmid in owners:
                raise ValueError(
                    f"{label} and {owners[vmid]} share a VMID. Check ownership across all stacks"
                )
            # Node revisions and agent registrations also use the machine
            # name. Different VMIDs cannot safely share that identity.
            name = resource["name"]
            if name in nodes:
                raise ValueError(
                    f"{label} and {nodes[name]} share a node name. Check agent identity across stacks"
                )
            nodes[name] = label
            owners[vmid] = label
            # HAOS owns its IPv4 even if someone also refreshes the capability lock.
            if (stack, kind, resource["name"]) == ("guests", "ProxmoxExistingVM", "haos"):
                if "ipv4" in spec:
                    raise ValueError(f"{label} must keep guest-managed IPv4. Review the ownership change")
            elif spec.get("ipv4") != f'site:{resource["name"]}.ipv4':
                raise ValueError(f"{label} must use its own site IPv4 binding")
    return len(owners)


def compare(stack, old, new, base):
    def identity(root):
        return tomllib.loads((root / "prod" / stack / "Pome.toml").read_text())["pome"]["name"]

    if identity(base) != identity(Path(".")):
        raise ValueError(f"{stack} changed stack identity. Review ownership before migration")
    if json.dumps(old, sort_keys=True) != json.dumps(new, sort_keys=True):
        raise ValueError(
            f"{stack} changed the resource graph. Review mamela eval and plan even if caps are unchanged"
        )


def main():
    work = Path(sys.argv[1])
    graphs = {name: json.loads((work / f"{name}.json").read_text()) for name in sys.argv[2:]}
    count = validate(graphs)
    print(f"{count} existing guests with distinct VMIDs, node names and expected IPv4 ownership.")
    if (work / "base").is_dir():
        for stack, current in graphs.items():
            old = json.loads((work / f"{stack}.base.json").read_text())
            compare(stack, old, current, work / "base")
        print("Stack identities and complete graphs match the base.")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, OSError) as err:
        sys.exit(str(err))
