"""Pure fixtures; no Lean, Docker, GitHub writes or process execution."""
import unittest
import status_api as s

class TailTests(unittest.TestCase):
    def test_last15(self):
        t = s.TailBuffer()
        t.feed(b"".join(f"line {i}\n".encode() for i in range(1, 21)))
        r = t.snapshot()
        self.assertEqual([x["line_no"] for x in r["last_output_lines"]],
                         list(range(6, 21)))
        self.assertEqual(r["earlier_lines_omitted"], 5)
    def test_partial(self):
        t = s.TailBuffer()
        t.feed(b"x\n" * 20 + b"err")
        t.feed(b"or")
        r = t.snapshot()
        self.assertEqual(len(r["last_output_lines"]), 15)
        self.assertEqual(r["last_output_lines"][-1]["text"], "error")
        self.assertFalse(r["last_output_lines"][-1]["complete"])
    def test_bounded(self):
        t = s.TailBuffer()
        t.feed(b"a" * 5000 + b"\x1b[31mEND\n")
        row = t.snapshot()["last_output_lines"][0]
        self.assertTrue(row["truncated"])
        self.assertNotIn("\x1b", row["text"])
        self.assertTrue(row["text"].endswith("END"))
        self.assertLessEqual(len(row["text"].encode()), s.DISPLAY_BYTES)
    def test_empty(self):
        self.assertFalse(s.TailBuffer().snapshot()["output_available"])

class StatusTests(unittest.TestCase):
    def setUp(self):
        self.b = dict(worker_id="Leaner_01", session_id="SESSION-1",
                      reservation_id="LEASE-1", generation=3, lease_sha256="a"*64,
                      container_epoch="CONTAINER-1", observer_epoch=1,
                      control_commit="b"*40, run_id=100, run_attempt=1,
                      request_id="WORK-1", request_sha256="c"*64)
        t = s.TailBuffer()
        t.feed(b"error: <test> @mention " + bytes([96])*3 + b"\n")
        self.view = s.snapshot(self.b, 8, "2026-11-25T06:00:00Z", "RUNNING",
                               dict.fromkeys(s.STAGES,"UNKNOWN"), t)
        self.check = dict(id=12, app={"id":34}, head_sha="b"*40,
                          external_id=s.external_id(self.b), **s.check_update(self.view))
    def read(self, previous=7, now="2026-11-25T06:00:01Z"):
        return s.read_check(self.check,12,34,self.b,previous,now,300)
    def test_roundtrip(self):
        self.assertEqual(self.read()["status"], self.view)
    def test_freshness(self):
        self.assertEqual(self.read(previous=8)["freshness"],"UNCHANGED")
        self.assertEqual(self.read(now="2026-11-25T06:06:00Z")["freshness"],"STALE")
        with self.assertRaises(ValueError):
            self.read(previous=9)
    def test_wrong_app(self):
        self.check["app"]["id"] = 35
        with self.assertRaises(ValueError):
            self.read()
    def test_wrong_request(self):
        self.b["request_id"] = "WORK-2"
        with self.assertRaises(ValueError):
            self.read()
    def test_invalid_packet(self):
        r = s.validate_packet_projection(b"{}", {}, b"{}", {})
        self.assertEqual(r["validation"]["format_and_hashes"],"FAIL")
        self.assertEqual(r["validation"]["authorization"],"UNKNOWN")
        self.assertFalse(r["compiler_launched"])

if __name__ == "__main__":
    unittest.main()
