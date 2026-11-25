"""Pure fixture tests; no compiler, process launch, Docker or host access."""
import hashlib
import unittest
import code_packet as c
import parallel_plan as p

class PacketTests(unittest.TestCase):
    def fixture(self):
        old = {"Bridge/Part.lean": "1"*64}
        code = "-- candidate text\n"
        new = {"Bridge/Part.lean": hashlib.sha256(code.encode()).hexdigest()}
        lease = {"generation": 3, "worker_id": "Leaner_01"}
        cmd = {"operation": "BUILD", "modules": ["Bridge.Part"]}
        plan = {"schema": "spinal-code-plan-v1", "request_id": "WORK-001",
                "lease_sha256": c.digest(lease),
                "allowed_paths": ["Bridge/Part.lean"], "cmd": cmd}
        packet = {"schema": "spinal-code-packet-v1", "request_id": "WORK-001",
                  "lease_sha256": c.digest(lease), "toolchain": c.TOOLCHAIN,
                  "environment_lock_sha256": "2"*64, "dependency_mode": "CACHE_ONLY",
                  "base_inventory_sha256": c.digest(old),
                  "resulting_inventory_sha256": c.digest(new),
                  "files": [{"path": "Bridge/Part.lean", "action": "replace",
                             "prior_sha256": "1"*64, "new_sha256": new["Bridge/Part.lean"],
                             "code": code}], "cmd": cmd}
        work = {"schema": "spinal-work-request-v1", "request_id": "WORK-001",
                "lease": lease, "toolchain": c.TOOLCHAIN, "overlay_ref": "artifact:1",
                "environment_lock_sha256": "2"*64, "target_modules": cmd["modules"],
                "source_inventory_sha256": c.digest(new),
                "overlay_sha256": c.digest(packet), "plan_sha256": c.digest(plan)}
        return packet, work, plan, old
    def test_valid(self):
        a,b,d,e = self.fixture()
        self.assertEqual(c.validate(c.canonical(a), b, c.canonical(d), e)
                         ["wrapper_operation"], "build")
    def test_stale(self):
        a,b,d,e = self.fixture()
        e["Bridge/Part.lean"] = "3"*64
        with self.assertRaises(ValueError):
            c.validate(c.canonical(a), b, c.canonical(d), e)
    def test_reject_shell(self):
        with self.assertRaises(ValueError):
            c.validate_cmd({"operation": "SHELL", "modules": ["Bridge.Part"]})
    def test_path_traversal(self):
        self.assertFalse(c.lean_path("Bridge/../Other.lean"))
        self.assertFalse(c.lean_path("lakefile.lean"))
        self.assertFalse(c.lean_path("Nested/lakefile.lean"))

class PlannerTests(unittest.TestCase):
    def test_balanced(self):
        t = p.chain_tree(["E"+str(i) for i in range(17)],
                         ["S"+str(i) for i in range(16)])
        self.assertEqual([len(x) for x in t["levels"]], [16,8,4,2,1])
    def test_budget(self):
        rows = [{"id": "S"+str(i), "requires": [], "duration_ms": 30000,
                 "cores": 1, "memory_bytes": 100} for i in range(16)]
        r = p.estimate(rows, 16, 8, 800)
        self.assertEqual(r["effective_cores"], 8)
        self.assertEqual(r["estimated_makespan_ms"], 60000)
    def test_chain(self):
        rows = [{"id": "S"+str(i), "requires": ["S"+str(i-1)] if i else [],
                 "duration_ms": 30000, "cores": 1, "memory_bytes": 100}
                for i in range(4)]
        r = p.estimate(rows,16,16,1600)
        self.assertEqual(r["estimated_makespan_ms"],120000)
    def test_measured_markers(self):
        base = dict(source_path="Bridge/Part.lean", source_sha256="a"*64,
                    declaration="Bridge.part", end_byte=100, segment_id="S01")
        rows = [dict(base, elapsed_end_ms=34200),
                dict(base, declaration="Bridge.next", end_byte=200,
                     elapsed_end_ms=95000, segment_id="S02")]
        marks = p.profile_checkpoints(rows)["markers"]
        self.assertEqual([m["first_threshold_ms"] for m in marks], [30000,60000])
        self.assertEqual(marks[1]["last_threshold_ms"],90000)
        self.assertEqual(marks[1]["threshold_count"],2)
        self.assertTrue(marks[0]["ascii_comment"].isascii())
    def test_cycle(self):
        with self.assertRaises(ValueError):
            p.estimate([{"id":"A","requires":["B"],"duration_ms":1,"cores":1,"memory_bytes":1},
                        {"id":"B","requires":["A"],"duration_ms":1,"cores":1,"memory_bytes":1}],2,2,2)

if __name__ == "__main__":
    unittest.main()
