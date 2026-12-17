import unittest

from check_guests import validate
from permissions import report


def guest(name, vmid, kind="ProxmoxLXC"):
    spec = {"vmid": vmid, "named": True, "ipv4": f"site:{name}.ipv4"}
    return {"kind": kind, "name": name, "spec": spec}


class GuestTest(unittest.TestCase):
    def test_identity_is_cluster_wide(self):
        a = guest("one", 9001)
        b = guest("two", 9001, "ProxmoxExistingVM")
        with self.assertRaisesRegex(ValueError, "share a VMID"):
            validate({"nginx": {"resources": [a]}, "k3s": {"resources": [b]}})

    def test_same_node_name_is_not_safe_with_distinct_vmids(self):
        a = guest("shared", 9001)
        b = guest("shared", 9002, "ProxmoxExistingVM")
        with self.assertRaisesRegex(ValueError, "share a node name"):
            validate({"nginx": {"resources": [a]}, "k3s": {"resources": [b]}})

    def test_guest_managed_means_no_ipv4(self):
        vm = guest("haos", 9001, "ProxmoxExistingVM")
        stacks = {"guests": {"resources": [vm]}}
        with self.assertRaisesRegex(ValueError, "guest-managed"):
            validate(stacks)
        del vm["spec"]["ipv4"]
        self.assertEqual(validate(stacks), 1)

    def test_site_profile_must_match_resource(self):
        ct = guest("web", 9001)
        ct["spec"]["ipv4"] = "site:other.ipv4"
        with self.assertRaisesRegex(ValueError, "its own"):
            validate({"nginx": {"resources": [ct]}})


class PermissionTest(unittest.TestCase):
    def setUp(self):
        self.data = {
            "schema": "mamela-check/v1", "pome": "sample", "graph": "digest",
            "lock": {"state": "exact"},
            "requirements": [
                {"support": "unsupported", "provider": "api", "resource": "Guest two",
                 "op": "shrink", "why": "disk shrink can destroy data"},
            ],
            "capabilities": [
                {"section": "permission", "line": "permission observing: api Audit on /pool/{pool}"},
                {"section": "order", "line": "order example: wait for health"},
            ],
        }
        for name in ("one", "two"):
            op = {"resource": f"Guest {name}", "provider": "api", "op": "stop"}
            self.data["capabilities"].extend([
                {**op, "section": "operation", "line": f"operation Guest {name}: stop (explicit: only mamela act --confirm)"},
                {**op, "section": "permission", "line": f"permission Guest {name}: stop: api Power on /{name}"},
            ])

    def test_filter_keeps_scope_and_explicit_operation(self):
        text = report(self.data, "Guest two")
        self.assertIn("only mamela act --confirm", text)
        self.assertIn("Audit on /pool/{pool}", text)
        self.assertIn("wait for health", text)
        self.assertIn("Power on /two", text)
        self.assertNotIn("Power on /one", text)
        self.assertIn("disk shrink can destroy data", text)
        self.assertNotIn("shrink", report(self.data, "Guest one"))
        with self.assertRaisesRegex(ValueError, "No operations"):
            report(self.data, "Guest unknown")

    def test_lock_drift_and_unknown_data_stop_the_summary(self):
        self.data["lock"]["state"] = "exceeded"
        with self.assertRaisesRegex(ValueError, "lock differs"):
            report(self.data)
        self.data["lock"]["state"] = "exact"
        self.data["capabilities"].append({"section": "unknown", "line": "new feature"})
        with self.assertRaisesRegex(ValueError, "Unknown"):
            report(self.data)
