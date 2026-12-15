import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from verify_baseline import compare, latest


class BaselineTest(unittest.TestCase):
    def setUp(self):
        self.vm = dict(node="pve", vmid=160, cores=2, memoryMib=2048, diskGib=16,
                       onboot=False, power="running")
        self.graph = dict(resources=[dict(name="web", kind="ProxmoxExistingVM",
                                          provider="proxmox", spec=self.vm)])
        key = "ProxmoxExistingVM web"
        self.obj = dict(id=key, ids=dict(node="pve", vmid="160"), exists=True, owned=True,
                        state=dict(cores=2, memoryMiB=2048, diskGiB=16, running=True))
        self.snap = dict(stack="app", provided={key: dict(provider="proxmox", declared=True,
                                                          observed=self.obj)})

    def test_match_and_drift(self):
        self.assertEqual(compare(self.graph, self.snap, ["web"]), [])
        self.vm.update(onboot=True, cores=4)
        self.assertEqual(len(compare(self.graph, self.snap, ["web"])), 2)

    def test_lxc_without_swap(self):
        key = "ProxmoxLXC web"
        self.graph["resources"][0]["kind"] = "ProxmoxLXC"
        self.vm.pop("diskGib")
        self.vm.update(rootfsGib=8, swapMib=0)
        self.obj["id"] = key
        self.obj["state"]["rootfsGiB"] = 8
        self.snap["provided"][key] = self.snap["provided"].pop("ProxmoxExistingVM web")
        self.assertEqual(compare(self.graph, self.snap, ["web"], "ProxmoxLXC"), [])
        self.obj["state"]["swapMiB"] = 128
        self.assertEqual(len(compare(self.graph, self.snap, ["web"], "ProxmoxLXC")), 1)

    def test_cloud_init_and_bridge(self):
        self.vm["bridge"] = "vmbr0"
        state = self.obj["state"]
        state["net0"] = "virtio=fake,bridge=vmbr0"
        self.assertEqual(compare(self.graph, self.snap, ["web"]), [])
        self.vm["ipv4"] = "site:web.ipv4"
        state["ipconfig0"] = "gw=192.0.2.1,ip=192.0.2.2/24"
        b = dict(kind="ProxmoxExistingVM", name="web", field="ipv4",
                 value="192.0.2.2/24 via 192.0.2.1")
        for bindings in [[], [b, b], [dict(b, name="other")]]:
            with self.assertRaises(ValueError):
                compare(self.graph, self.snap, ["web"], bindings=bindings)
        self.assertEqual(compare(self.graph, self.snap, ["web"], bindings=[b]), [])
        b["value"] = "dhcp"
        self.assertEqual(compare(self.graph, self.snap, ["web"], bindings=[b]),
                         ["web IPv4 differs"])
        state["net0"] += ",bridge=vmbr0"
        with self.assertRaises(ValueError):
            compare(self.graph, self.snap, ["web"], bindings=[b])

    def test_lxc_network(self):
        from verify_baseline import check_network
        spec = dict(bridge="vmbr0", ipv4="site:web.ipv4")
        state = dict(net0="name=eth0,hwaddr=fake,bridge=vmbr1,ip=dhcp")
        b = dict(kind="ProxmoxLXC", name="web", field="ipv4", value="dhcp")
        self.assertEqual(check_network("ProxmoxLXC", "web", spec, state, [b]),
                         ["web bridge differs"])

    def test_wrong_or_foreign_vm(self):
        for change in [dict(ids=dict(node="pve", vmid="161")), dict(owned=False),
                       dict(state=dict(pending=["cores"]))]:
            before = self.obj.copy()
            self.obj.update(change)
            with self.assertRaises(ValueError):
                compare(self.graph, self.snap, ["web"])
            self.obj.update(before)

    def test_read_only_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE snapshots (digest, canonical, created_ms)")
            for t, stack in enumerate(["app", "app", "other"]):
                data = json.dumps(dict(stack=stack, asOf=t)).encode()
                digest = "sha256:" + hashlib.sha256(data).hexdigest()
                db.execute("INSERT INTO snapshots VALUES (?,?,?)", (digest, data, t))
            db.commit()
            db.close()
            self.assertEqual(latest(path, "app")["asOf"], 1)
            with self.assertRaises(ValueError):
                latest(path, "missing")


if __name__ == "__main__":
    unittest.main()
