#!/usr/bin/env python3
"""Update one explicit release pin; never deploy or select a latest version."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote
from urllib.request import Request, urlopen

from release_pins import CADDY_KEY_URL, PINS, load_pins, sha256

ROOT = Path(__file__).resolve().parent.parent


def fetch(url):
    request = Request(url, headers={"User-Agent": "home-infra-mamela-release-pins"})
    with urlopen(request, timeout=30) as response:
        content = response.read(4 * 1024 * 1024 + 1)
    if len(content) > 4 * 1024 * 1024:
        raise ValueError("release metadata exceeds 4 MiB")
    return content


def release_digest(repository, tag, filename, checksum_file):
    metadata = json.loads(fetch("https://api.github.com/repos/" + repository + "/releases/tags/" + quote(tag, safe="")))
    if metadata.get("tag_name") != tag or metadata.get("draft"):
        raise ValueError("GitHub did not return the requested published release " + tag)
    assets = [asset for asset in metadata.get("assets", []) if asset.get("name") == filename]
    if len(assets) != 1:
        raise ValueError("the release must have exactly one asset named " + filename)
    digest = assets[0].get("digest")
    if digest is not None:
        if not isinstance(digest, str) or not digest.startswith("sha256:"):
            raise ValueError("the release asset has an unsupported digest")
        return sha256(digest[len("sha256:"):])
    # Older releases may have no GitHub asset digest: use their official checksum file.
    url = "https://github.com/" + repository + "/releases/download/" + quote(tag, safe="") + "/" + checksum_file
    matches = []
    for line in fetch(url).decode("utf-8").splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1].lstrip("*") == filename:
            matches.append(sha256(fields[0]))
    if len(matches) != 1:
        raise ValueError("the checksum file must name exactly one " + filename)
    return matches[0]


def binary_digest(path):
    with path.open("rb") as binary:
        header = binary.read(20)
        if len(header) != 20 or header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
            raise ValueError("mamelet must be the linux/amd64 ELF binary served by the Control Plane")
        binary.seek(0)
        digest = hashlib.sha256()
        for chunk in iter(lambda: binary.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=["node-exporter", "k3s", "mamelet", "caddy-key"])
    parser.add_argument("version", nargs="?", help="exact release version; required except for caddy-key")
    parser.add_argument("--binary", type=Path, help="mamelet linux/amd64 binary, required for mamelet")
    parser.add_argument("--check", action="store_true", help="verify the current pin without writing files")
    args = parser.parse_args()
    if (args.component == "caddy-key") != (args.version is None):
        parser.error("supply a version for node-exporter, k3s and mamelet; none for caddy-key")
    if (args.component == "mamelet") != (args.binary is not None):
        parser.error("--binary is required for mamelet and only for mamelet")
    try:
        path = ROOT / PINS
        pins = load_pins(path.read_text(encoding="utf-8"))
        name = args.component.replace("-", "_")
        candidate = json.loads(json.dumps(pins))
        if args.version:
            candidate[name]["version"] = args.version
        load_pins(json.dumps(candidate))  # Reject a bad tag before making a request.
        if name == "node_exporter":
            filename = "node_exporter-" + args.version + ".linux-amd64.tar.gz"
            digest = release_digest("prometheus/node_exporter", "v" + args.version, filename, "sha256sums.txt")
        elif name == "k3s":
            digest = release_digest("k3s-io/k3s", args.version, "k3s", "sha256sum-amd64.txt")
        elif name == "mamelet":
            digest = binary_digest(args.binary)
        else:
            digest = hashlib.sha256(fetch(CADDY_KEY_URL)).hexdigest()
        candidate[name]["sha256"] = digest
        if args.check:
            if candidate != pins:
                raise ValueError("the selected release differs from the pin; rerun without --check to update it")
            print(args.component + ": pin matches the selected release")
            return 0
        path.write_text(json.dumps(candidate, indent=2) + "\n", encoding="utf-8")
        subprocess.run([sys.executable, str(ROOT / "scripts/generate-assets.py")], check=True)
        print("Updated " + args.component + ". Review releases.json and the generated module before committing.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print("Cannot update release pin: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
