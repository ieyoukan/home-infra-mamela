import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from release_pins import PINS, constants, load_pins

SPEC = importlib.util.spec_from_file_location("update_releases", Path(__file__).with_name("update-releases.py"))
UPDATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPDATE)
PIN_TEXT = (Path(__file__).resolve().parent.parent / PINS).read_text(encoding="utf-8")


class ReleasePinsTest(unittest.TestCase):
    def test_version_drives_both_download_and_archive_member(self):
        pins = load_pins(PIN_TEXT)
        pins["node_exporter"]["version"] = "1.12.0"
        generated = constants(pins)
        self.assertTrue(generated["NODE_EXPORTER_URL"].endswith("/v1.12.0/node_exporter-1.12.0.linux-amd64.tar.gz"))
        self.assertEqual(generated["NODE_EXPORTER_EXTRACT"], "node_exporter-1.12.0.linux-amd64/node_exporter")

    def test_invalid_pins_are_rejected(self):
        for field, value in [("version", "latest"), ("version", "../1.0.0"), ("sha256", "wrong")]:
            with self.subTest(field=field, value=value):
                pins = json.loads(PIN_TEXT)
                pins["node_exporter"][field] = value
                with self.assertRaises(ValueError):
                    load_pins(json.dumps(pins))
        with self.assertRaises(ValueError):
            load_pins('{"k3s": {}, "k3s": {}}')

    def test_digest_must_belong_to_the_requested_tag_and_asset(self):
        for metadata in [
            {"tag_name": "v2.0.0", "assets": []},
            {"tag_name": "v1.0.0", "assets": []},
            {"tag_name": "v1.0.0", "assets": [{"name": "binary", "digest": "sha256:bad"}]},
        ]:
            with patch.object(UPDATE, "fetch", return_value=json.dumps(metadata).encode()):
                with self.assertRaises(ValueError):
                    UPDATE.release_digest("owner/repo", "v1.0.0", "binary", "checksums.txt")

    def test_old_release_checksums_select_exactly_one_asset(self):
        metadata = json.dumps({"tag_name": "v1.0.0", "assets": [{"name": "binary", "digest": None}]}).encode()
        checksum = ("a" * 64 + "  another-file\n" + "b" * 64 + "  binary\n").encode()
        with patch.object(UPDATE, "fetch", side_effect=[metadata, checksum]):
            self.assertEqual(UPDATE.release_digest("owner/repo", "v1.0.0", "binary", "checksums.txt"), "b" * 64)
        with patch.object(UPDATE, "fetch", side_effect=[metadata, checksum + checksum]):
            with self.assertRaises(ValueError):
                UPDATE.release_digest("owner/repo", "v1.0.0", "binary", "checksums.txt")

    def test_mamelet_must_be_a_linux_amd64_binary(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "mamelet"
            path.write_bytes(b"not an executable")
            with self.assertRaises(ValueError):
                UPDATE.binary_digest(path)

    def test_lookup_failure_and_check_mode_never_rewrite_pins(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            path = root / PINS
            path.parent.mkdir(parents=True)
            path.write_text(PIN_TEXT, encoding="utf-8")
            for outcome, check in [(ValueError("missing asset"), False), ("0" * 64, True)]:
                argv = ["update-releases.py", "node-exporter", "1.13.0"] + (["--check"] if check else [])
                with patch.object(UPDATE, "ROOT", root), patch("sys.argv", argv), patch.object(UPDATE, "release_digest", side_effect=outcome if isinstance(outcome, Exception) else None, return_value=outcome), patch.object(UPDATE.subprocess, "run") as generate, contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(UPDATE.main(), 1)
                    generate.assert_not_called()
                self.assertEqual(path.read_text(encoding="utf-8"), PIN_TEXT)


if __name__ == "__main__":
    unittest.main()
