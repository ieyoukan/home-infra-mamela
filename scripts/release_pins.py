"""Validate release pins and derive the URLs used by declarations."""

import json
import re

PINS = "lab/k3s/releases.json"
CADDY_KEY_URL = "https://dl.cloudsmith.io/public/caddy/stable/gpg.key"


def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate release field: " + key)
        result[key] = value
    return result


def sha256(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("sha256 must be exactly 64 lowercase hexadecimal digits")
    return value


def load_pins(text):
    pins = json.loads(text, object_pairs_hook=no_duplicates)
    if not isinstance(pins, dict) or set(pins) != {"k3s", "mamelet", "node_exporter", "caddy_key"}:
        raise ValueError("releases.json must name k3s, mamelet, node_exporter and caddy_key")
    for name, pin in pins.items():
        fields = {"sha256"} if name == "caddy_key" else {"version", "sha256"}
        if not isinstance(pin, dict) or set(pin) != fields:
            raise ValueError(name + ": unexpected or missing release fields")
        sha256(pin["sha256"])
        if name != "caddy_key":
            version = pin["version"]
            pattern = r"v[0-9]+\.[0-9]+\.[0-9]+\+k3s[0-9]+" if name == "k3s" else r"[0-9]+\.[0-9]+\.[0-9]+"
            if not isinstance(version, str) or not re.fullmatch(pattern, version):
                raise ValueError(name + ": use an exact release version, not latest or a URL")
    return pins


def constants(pins):
    version = pins["node_exporter"]["version"]
    directory = "node_exporter-" + version + ".linux-amd64"
    return {
        "K3S_VERSION": pins["k3s"]["version"],
        "K3S_SHA256": pins["k3s"]["sha256"],
        "MAMELET_VERSION": pins["mamelet"]["version"],
        "MAMELET_SHA256": pins["mamelet"]["sha256"],
        "NODE_EXPORTER_URL": "https://github.com/prometheus/node_exporter/releases/download/v" + version + "/" + directory + ".tar.gz",
        "NODE_EXPORTER_SHA256": pins["node_exporter"]["sha256"],
        "NODE_EXPORTER_EXTRACT": directory + "/node_exporter",
        "CADDY_KEY_URL": CADDY_KEY_URL,
        "CADDY_KEY_SHA256": pins["caddy_key"]["sha256"],
    }
