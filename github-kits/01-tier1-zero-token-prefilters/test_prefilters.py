#!/usr/bin/env python3
"""Test suite for the Tier 1 Zero-Token Pre-Filter Kit. Exit 0 only if every test passes.

Run: python3 test_prefilters.py
Also available as: python3 test_prefilters.py --self-test
No network is used: the site walk gate is exercised against a local HTTP server.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures"
PY = sys.executable


def run(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([PY, str(HERE / script), *args], capture_output=True, text=True, timeout=60)


class DeltaGate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ledger = self.tmp / "ledger.json"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_first_run_reports_all_as_new_and_commits(self):
        p = run("delta_watermark_gate.py", "--input", str(FIX / "crm_base.json"), "--ledger", str(self.ledger), "--profile", "crm-pipeline")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        out = json.loads(p.stdout)
        self.assertEqual(out["new"], 2)
        self.assertEqual(len(json.loads(self.ledger.read_text())["records"]), 2)

    def test_unchanged_run_is_silent(self):
        run("delta_watermark_gate.py", "--input", str(FIX / "crm_base.json"), "--ledger", str(self.ledger), "--profile", "crm-pipeline")
        p = run("delta_watermark_gate.py", "--input", str(FIX / "crm_base.json"), "--ledger", str(self.ledger), "--profile", "crm-pipeline")
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")

    def test_changed_and_new_records_with_aliases(self):
        run("delta_watermark_gate.py", "--input", str(FIX / "crm_base.json"), "--ledger", str(self.ledger), "--profile", "crm-pipeline")
        p = run("delta_watermark_gate.py", "--input", str(FIX / "crm_changed.json"), "--ledger", str(self.ledger), "--profile", "crm-pipeline")
        out = json.loads(p.stdout)
        self.assertEqual((out["new"], out["changed"]), (1, 1))
        ids = sorted(i["id"] for i in out["items"])
        self.assertEqual(ids, ["L2", "L3"])
        l2 = [i for i in out["items"] if i["id"] == "L2"][0]
        self.assertEqual(l2["last_touch"], "2026-12-27")

    def test_no_commit_leaves_ledger_alone(self):
        p = run("delta_watermark_gate.py", "--input", str(FIX / "scoreboard_base.json"), "--ledger", str(self.ledger), "--profile", "scoreboard", "--no-commit")
        self.assertEqual(p.returncode, 0)
        self.assertEqual(json.loads(p.stdout)["items"][0]["team"], "sales")
        self.assertFalse(self.ledger.exists())

    def test_mention_hash_is_filled(self):
        p = run("delta_watermark_gate.py", "--input", str(FIX / "mention_base.json"), "--ledger", str(self.ledger), "--profile", "brand-mentions", "--no-commit")
        item = json.loads(p.stdout)["items"][0]
        self.assertEqual(item["hash"], hashlib.sha256(b"https://example.test/m1").hexdigest())

    def test_unknown_profile_fails(self):
        p = run("delta_watermark_gate.py", "--input", str(FIX / "crm_base.json"), "--ledger", str(self.ledger), "--profile", "nope")
        self.assertEqual(p.returncode, 1)

    def test_bad_input_fails(self):
        bad = self.tmp / "bad.json"
        bad.write_text("{not json")
        p = run("delta_watermark_gate.py", "--input", str(bad), "--ledger", str(self.ledger), "--profile", "crm-pipeline")
        self.assertEqual(p.returncode, 1)


class RssGate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ledger = self.tmp / "seen.json"
        seen = hashlib.sha256(b"https://example.test/seen").hexdigest()
        self.ledger.write_text(json.dumps({"seen": [seen]}))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_only_seen_items_is_silent(self):
        p = run("rss_delta_gate.py", "--feed", str(FIX / "feed_seen.xml"), "--ledger", str(self.ledger))
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")

    def test_empty_feed_is_silent(self):
        p = run("rss_delta_gate.py", "--feed", str(FIX / "feed_empty.xml"), "--ledger", str(self.ledger))
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")

    def test_new_item_trimmed_to_seven_fields(self):
        p = run("rss_delta_gate.py", "--feed", str(FIX / "feed_new.xml"), "--ledger", str(self.ledger))
        out = json.loads(p.stdout)
        self.assertEqual(out["new"], 1)
        item = out["items"][0]
        self.assertEqual(set(item), {"title", "url", "pubDate", "source", "category", "summary_200c", "hash"})
        self.assertEqual(item["summary_200c"], "A fresh story with enough text to trim.")
        again = run("rss_delta_gate.py", "--feed", str(FIX / "feed_new.xml"), "--ledger", str(self.ledger))
        self.assertEqual(again.stdout, "")

    def test_atom_entry(self):
        p = run("rss_delta_gate.py", "--feed", str(FIX / "atom_new.xml"), "--ledger", str(self.ledger))
        out = json.loads(p.stdout)
        self.assertEqual(out["items"][0]["url"], "https://example.test/atom-1")

    def test_missing_feed_fails(self):
        p = run("rss_delta_gate.py", "--feed", str(self.tmp / "missing.xml"), "--ledger", str(self.ledger))
        self.assertEqual(p.returncode, 1)


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/ok":
            body = b"<html><title>Example Co</title><body>Welcome to Example Co</body></html>"
            self.send_response(200)
        elif self.path == "/error-page":
            body = b"<html>Application error</html>"
            self.send_response(200)
        else:
            body = b"missing"
            self.send_response(404)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class WalkGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def config(self, props):
        path = self.tmp / "cfg.json"
        path.write_text(json.dumps({"timeout_s": 5, "max_latency_ms": 8000, "expect_status": [200], "properties": props}))
        return str(path)

    def test_example_config_dry_run(self):
        p = run("site_walk_gate.py", "--dry-run")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout, "")

    def test_green_is_silent(self):
        cfg = self.config([{"name": "ok", "url": self.base + "/ok", "require_keywords": ["Example Co"]}])
        p = run("site_walk_gate.py", "--config", cfg)
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertEqual(p.stdout, "")

    def test_failures_reported(self):
        cfg = self.config([
            {"name": "missing", "url": self.base + "/nope"},
            {"name": "keyword", "url": self.base + "/ok", "require_keywords": ["Pricing"]},
            {"name": "forbidden", "url": self.base + "/error-page", "forbid_keywords": ["Application error"]},
        ])
        p = run("site_walk_gate.py", "--config", cfg)
        self.assertEqual(p.returncode, 1)
        out = json.loads(p.stdout)
        self.assertEqual(out["failed"], 3)
        reasons = {f["property"]: f["reasons"] for f in out["failures"]}
        self.assertIn("status:404", reasons["missing"])
        self.assertIn("missing_keyword:Pricing", reasons["keyword"])
        self.assertIn("forbidden_keyword:Application error", reasons["forbidden"])

    def test_baseline_marks_regression(self):
        cfg = self.config([{"name": "missing", "url": self.base + "/nope"}])
        baseline = self.tmp / "baseline.json"
        baseline.write_text(json.dumps({"failures": []}))
        p = run("site_walk_gate.py", "--config", cfg, "--baseline", str(baseline))
        self.assertTrue(json.loads(p.stdout)["failures"][0]["regression"])

    def test_simulate_fail(self):
        p = run("site_walk_gate.py", "--dry-run", "--simulate-fail")
        self.assertEqual(p.returncode, 1)
        self.assertIn("simulated_fail", p.stdout)

    def test_missing_config_fails(self):
        p = run("site_walk_gate.py", "--config", str(self.tmp / "none.json"))
        self.assertEqual(p.returncode, 1)


if __name__ == "__main__":
    argv = [a for a in sys.argv[1:] if a != "--self-test"]
    unittest.main(argv=[sys.argv[0], *argv], verbosity=2)
