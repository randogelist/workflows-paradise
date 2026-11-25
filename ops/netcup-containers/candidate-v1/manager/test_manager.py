"""Static/contract tests; no Docker, no compiler, no service launch."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

P = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("manager", P / "manager.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Contract(unittest.TestCase):
    def test_closed_admission(self):
        self.assertFalse(m.LIVE_BACKEND_IMPLEMENTED)
        for op in ("acquire", "release", "work"):
            with self.assertRaises(m.Blocked):
                m.dispatch({"operation": op, "worker_id": "Leaner_01",
                            "payload": {}})
    def test_probe_never_ready(self):
        with patch.object(m, "config", return_value={}), \
             patch.object(m, "inspect_image", return_value="sha256:"+"1"*64):
            r = m.dispatch({"operation": "probe", "worker_id": "Leaner_01",
                            "payload": {}})
        self.assertEqual(r["status"], "NOT_READY")
        self.assertFalse(r["lease_fencing_supported"])
        self.assertFalse(r["immutable_dependencies_verified"])
    def test_fixed_docker_vector(self):
        rec = dict(name="spinal-smoke-test", binding_sha256="a"*64,
                   purpose="ADMIN_SMOKE", workspace="/var/lib/spinal-container-manager/smoke/test/work",
                   image_id="sha256:"+"b"*64, memory_bytes=536870912,
                   nano_cpus=500000000, pids_limit=64)
        args = m.create_args(rec)
        self.assertIn("--pull=never", args)
        self.assertIn("--read-only", args)
        self.assertIn("--no-healthcheck", args)
        self.assertIn("none", args)
        self.assertNotIn("--privileged", args)
        self.assertEqual(args[-3:], (rec["image_id"], "/opt/spinal/worker.sh", "idle"))
    def test_invalid_rpc(self):
        for obj in ({}, {"operation":"shell","worker_id":"Leaner_01","payload":{}},
                    {"operation":"probe","worker_id":"Leaner_99","payload":{}}):
            with self.assertRaises(m.Blocked):
                m.dispatch(obj)
    def test_fixture_disabled(self):
        cfg = json.loads((P/"manager.example.json").read_text())
        self.assertFalse(cfg["smoke_enabled"])
        self.assertFalse(cfg["live_admission"])
        self.assertIsNone(cfg["image_id"])

if __name__ == "__main__":
    unittest.main()
