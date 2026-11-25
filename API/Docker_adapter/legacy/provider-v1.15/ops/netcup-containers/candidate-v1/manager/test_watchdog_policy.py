"""Pure policy fixtures; no Lean, Docker, kernel audit or host execution."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "watchdog_policy", Path(__file__).with_name("watchdog_policy.py"))
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.binding = dict(request_sha256="a"*64, lease_sha256="b"*64,
                            generation=3, execution_epoch="epoch-1",
                            container_id="c"*64, execution_id="exec-1")
    def event(self, kind, origin="TRUSTED_HOST_MONITOR", sequence=2):
        return dict(binding=dict(self.binding), sequence=sequence,
                    origin=origin, kind=kind)
    def test_preflight_missing_cache(self):
        ev = {k: True for k in w.PREFLIGHT}
        ev["dependency_closure_verified"] = False
        self.assertFalse(w.preflight(ev)["launch_compiler"])
        self.assertIn("dependency_closure_verified", w.preflight(ev)["obstructions"])
    def test_preflight_unknown_not_true(self):
        ev = {k: True for k in w.PREFLIGHT}
        ev["actual_cache_mounts_read_only"] = 1
        self.assertEqual(w.preflight(ev)["decision"], "BLOCKED_PRECHECK")
    def test_all_requirements_still_require_independent_validation(self):
        self.assertTrue(w.preflight({k: True for k in w.PREFLIGHT})
                        ["requires_independent_evidence_validation"])
    def test_dependency_rebuild(self):
        d = w.decision(self.binding, 1, self.event("UNAUTHORIZED_DEPENDENCY_BUILD"))
        self.assertEqual(d["decision"], "CANCEL_REQUESTED")
        self.assertTrue(d["persist_before_stop"])
        self.assertFalse(d["proof_evidence"])
    def test_untrusted_hint_not_confirmed(self):
        d = w.decision(self.binding, 1, self.event(
            "DEPENDENCY_REBUILD_HINT", "UNTRUSTED_OUTPUT_HINT"))
        self.assertEqual(d["confidence"], "SUSPECTED_ONLY")
        self.assertEqual(d["reason"], "SUSPECTED_DEPENDENCY_REBUILD")
    def test_untrusted_output_cannot_confirm(self):
        self.assertEqual(w.decision(self.binding, 1, self.event(
            "UNAUTHORIZED_DEPENDENCY_BUILD", "UNTRUSTED_OUTPUT_HINT"))
            ["decision"], "REJECT_EVENT")
    def test_stale_event(self):
        ev = self.event("RESOURCE_LIMIT")
        ev["binding"]["generation"] = 2
        self.assertEqual(w.decision(self.binding, 1, ev)["decision"],
                         "IGNORE_STALE_OR_MISMATCHED")
        self.assertEqual(w.decision(self.binding, 2, self.event("RESOURCE_LIMIT"))
                         ["decision"], "IGNORE_STALE_OR_MISMATCHED")
    def test_type_error(self):
        self.assertEqual(w.decision(self.binding, 1, self.event("LEAN_DIAGNOSTIC"))
                         ["decision"], "OBSERVE")
    def test_stop_unknown(self):
        d = w.decision(self.binding, 1, self.event("RESOURCE_LIMIT"))
        r = w.reconciliation(self.binding, d, {"binding": self.binding})
        self.assertEqual(r["decision"], "INTERRUPTED")
        self.assertTrue(r["new_work_blocked_pending_reconciliation"])
        self.assertFalse(r["automatic_unregister"])
    def test_stop_confirmed(self):
        d = w.decision(self.binding, 1, self.event("RESOURCE_LIMIT"))
        ev = dict(binding=self.binding, execution_tree_stopped=True,
                  no_further_writes=True, cache_preserved=True,
                  candidate_retained=True, last_good_preserved=True,
                  partial_outputs_quarantined=True)
        r = w.reconciliation(self.binding, d, ev)
        self.assertEqual(r["gateway_result_classification"], "NETCUP_WORK_FAILED")
        self.assertFalse(r["automatic_unregister"])
        self.assertFalse(r["proof_evidence"])

if __name__ == "__main__":
    unittest.main()
