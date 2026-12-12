"""Offline tests for rebill-check."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "skills", "rebill-check", "rebill_check.py")
sys.path.insert(0, os.path.dirname(SCRIPT))
import rebill_check as rc  # noqa: E402


def rec(i, t, inp, write, read, ttl="1h"):
    cc = {"ephemeral_1h_input_tokens": write if ttl == "1h" else 0, "ephemeral_5m_input_tokens": write if ttl == "5m" else 0}
    return json.dumps({"type": "assistant", "timestamp": "2026-12-12T10:%02d:%02dZ" % (t // 60, t % 60),
                       "message": {"id": "m%d" % i, "model": "m", "usage": {"input_tokens": inp, "cache_creation_input_tokens": write,
                                                                              "cache_read_input_tokens": read, "cache_creation": cc}}}) + "\n"


class RebillTest(unittest.TestCase):
    def write(self, lines):
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        f.writelines(lines)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_append_only_is_clean(self):
        p = self.write([rec(1, 0, 2, 20000, 0), rec(1, 0, 2, 20000, 0), rec(2, 10, 2, 3000, 20002), rec(3, 20, 2, 1000, 23004)])
        reqs = rc.requests(p)
        self.assertEqual(len(reqs), 3, "duplicates of one message are counted once")
        r = rc.analyse(reqs)
        self.assertEqual(r["rebilled"], {"expired": 0, "rewrite": 0})

    def test_rewrite_without_pause(self):
        p = self.write([rec(1, 0, 2, 20000, 0), rec(2, 10, 2, 15000, 8000)])
        r = rc.analyse(rc.requests(p))
        self.assertEqual(r["rebilled"]["rewrite"], 12002)
        self.assertAlmostEqual(r["extra_cost"]["rewrite"], 12002 * 1.9)

    def test_expired_after_pause_5m(self):
        p = self.write([rec(1, 0, 2, 20000, 0, "5m"), rec(2, 400, 2, 21000, 0, "5m")])
        r = rc.analyse(rc.requests(p))
        self.assertEqual(r["rebilled"]["expired"], 20002)
        self.assertEqual(r["rebilled"]["rewrite"], 0)

    def test_compaction_is_not_rebilling(self):
        p = self.write([rec(1, 0, 2, 100000, 0), rec(2, 10, 2, 9000, 1000)])
        r = rc.analyse(rc.requests(p))
        self.assertEqual(r["rebilled"], {"expired": 0, "rewrite": 0})

    def test_cli(self):
        p = self.write([rec(1, 0, 2, 20000, 0), rec(2, 10, 2, 15000, 8000)])
        out = subprocess.run([sys.executable, SCRIPT, p], capture_output=True, text=True).stdout
        self.assertIn("12,002 tokens rewritten without a pause", out)
        j = json.loads(subprocess.run([sys.executable, SCRIPT, p, "--json"], capture_output=True, text=True).stdout)
        self.assertEqual(j["total"]["rebilled"]["rewrite"], 12002)
        self.assertEqual(subprocess.run([sys.executable, SCRIPT, "/no/such/dir/"], capture_output=True).returncode, 2)


if __name__ == "__main__":
    unittest.main()
