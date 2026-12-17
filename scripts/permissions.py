"""Group the controller's actual capabilities for review. Never writes locks or ACLs."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys


def report(data, resource=None):
    if data["schema"] != "mamela-check/v1":
        raise ValueError("Expected mamela-check/v1. Check the controller version")
    if data["lock"]["state"] != "exact":
        raise ValueError("Capability lock differs. Review mamela caps --check before continuing")

    # Keep the controller's text including scope, conditions, standing grants,
    # explicit-only qualifiers and ordering. No policy inference here.
    operations = {}
    needs = defaultdict(list)
    reads, order = [], []
    for entry in data["capabilities"]:
        section = entry["section"]
        line = entry["line"]
        if section == "resource":
            continue
        if section == "order":
            order.append(line)
        elif section == "permission" and "resource" not in entry:
            reads.append(line.removeprefix("permission observing: "))
        elif section in ("operation", "permission", "action"):
            key = (entry["provider"], entry["resource"], entry["op"])
            prefix = f'{section} {entry["resource"]}: '
            if section == "operation":
                operations[key] = line.removeprefix(prefix)
            else:
                needs[key].append(line.removeprefix(prefix + entry["op"] + ": "))
        else:
            raise ValueError(f"Unknown capability section {section}")
    if needs.keys() - operations.keys():
        raise ValueError("A permission has no corresponding operation. Inspect mamela check --json")

    if resource and not any(key[1] == resource for key in operations):
        raise ValueError("No operations for this resource. Use the full resource ID shown by mamela caps")

    rows = [f'{data["pome"]}  {data["graph"]}  lock=exact', "Observation"]
    rows.extend(f"  {read}" for read in reads)
    previous = None
    for key, title in sorted(operations.items()):
        provider, name, _ = key
        if resource and name != resource:
            continue
        if previous != (provider, name):
            rows.append(f"\n{name}  [{provider}]")
            previous = (provider, name)
        rows.append(f"  {title}")
        rows.extend(f"    {need}" for need in needs[key])
    # Some rejected changes (such as shrinking a disk) need no grant.
    # Keep them separate from the authority listed in the capability lock.
    unsupported = defaultdict(list)
    for req in data["requirements"]:
        if req["support"] == "unsupported" and (not resource or req["resource"] == resource):
            unsupported[(req["provider"], req["op"], req["why"])].append(req["resource"])
    if unsupported:
        rows.append("\nUnsupported by the provider")
        for (provider, op, why), subjects in sorted(unsupported.items()):
            rows.append(f"  {provider} {op} ({', '.join(sorted(subjects))})")
            rows.append(f"    {why}")
    if order:
        rows.append("\nExecution order")
        rows.extend(f"  {line}" for line in order)
    return "\n".join(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stack", choices=("nginx", "k3s", "guests"))
    parser.add_argument("--resource", help="only this full resource ID, plus stack observations and order")
    args = parser.parse_args()
    raw = subprocess.check_output(
        ["mamela", "check", "--json", f"prod/{args.stack}"],
        cwd=Path(__file__).resolve().parents[1],
    )
    output = report(json.loads(raw), args.resource)
    print("Possible operations and requirements. Review plan for actual changes.")
    print("Targets in braces are unresolved. Verify effective access separately.")
    print(output)


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as err:
        sys.exit(str(err))
