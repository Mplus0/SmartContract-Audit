"""逐条核对四方法正式报告与冻结的 Baseline v2，不调用检测器。"""
import csv
from collections import Counter
import json
import unittest

from fastapi.testclient import TestClient

from backend.main import app
from backend.models import BASELINE_METHODS
from experiments.collaborative import BASE, RESULTS
from experiments.run import sha, verify


class ExtensionResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = RESULTS / "extension-test-v1"
        cls.manifest = json.loads((cls.path / "manifest.json").read_bytes())
        cls.rows = json.loads((cls.path / "detections.json").read_bytes())["results"]
        cls.report = json.loads((cls.path / "evaluation.json").read_bytes())

    def test_frozen_inputs_and_reused_records(self):
        verify(self.path, self.manifest)
        original = json.loads((BASE / "manifest.json").read_bytes())
        self.assertEqual(self.manifest["samples"], original["samples"])
        self.assertEqual(self.manifest["snapshot_hashes"], original["snapshot_hashes"])
        self.assertEqual(self.manifest["llm_configuration"], original["llm_configuration"])
        self.assertEqual(self.manifest["baseline_hashes"]["detections.json"], sha(BASE / "detections.json"))
        reused = [r for r in self.rows if r["method"] in BASELINE_METHODS]
        self.assertEqual(reused, json.loads((BASE / "detections.json").read_bytes())["results"])
        keys = [(r["sample_id"], r["method"]) for r in self.rows]
        self.assertEqual(len(keys), 64)
        self.assertEqual(len(set(keys)), 64)

    def test_metrics_recomputed_from_findings_on_both_populations(self):
        truth = {s["id"]: s["ground_truth"] for s in self.manifest["samples"]}
        common = {ident for ident in truth if all(r["status"] == "success" for r in self.rows if r["sample_id"] == ident)}
        for metric in self.report["metrics"]:
            counts = Counter()
            for r in self.rows:
                ident = r["sample_id"]
                if r["method"] != metric["method"] or r["status"] != "success":
                    continue
                if metric["view"] == "common" and ident not in common:
                    continue
                predicted = {f["vulnerability_type"] for f in r["findings"]}
                for category, label in truth[ident].items():
                    if metric["category"] not in ("all", category) or label["status"] == "unknown":
                        continue
                    positive = label["status"] == "present"
                    counts[("TP" if positive else "FP") if category in predicted else ("FN" if positive else "TN")] += 1
            for key in ("TP", "FP", "TN", "FN"):
                self.assertEqual(counts[key], metric[key], (metric["view"], metric["method"], metric["category"]))
            self.assertEqual(sum(counts.values()), metric["evaluated"])

    def test_raw_usage_coverage_and_exports(self):
        for row in self.report["resources"]:
            results = [r for r in self.rows if r["method"] == row["method"]]
            attempts = [a for r in results for a in r["metadata"].get("attempts", [])]
            self.assertEqual(row["api_attempts"], len(attempts))
            self.assertEqual(row["success_rate"], sum(r["status"] == "success" for r in results) / 16)
            self.assertAlmostEqual(row["total_seconds"], sum(r["elapsed_seconds"] for r in results))
            for key in ("prompt_tokens", "completion_tokens"):
                self.assertEqual(row[key], sum((a.get("usage") or {}).get(key, 0) for a in attempts))
        for r in self.rows:
            if r["method"] != "collaborative":
                continue
            meta = r["metadata"]
            self.assertGreaterEqual(r["elapsed_seconds"], meta["slither"]["elapsed_seconds"])
            self.assertEqual(meta["prompt_sha256"], self.manifest["collaborative_prompt_sha256"])
            if r["status"] == "success":
                self.assertEqual({c["id"] for c in meta["alerts"]}, {v["id"] for v in meta["reviews"]})
                self.assertEqual(len(r["findings"]), len(meta["finding_origins"]))
        for filename, count in (("metrics", 32), ("resources", 4), ("predictions", 192)):
            with (self.path / (filename + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), count)
        for prefix in ("", "available-"):
            for name in ("comparison", "category-f1"):
                self.assertTrue((self.path / (prefix + name + ".png")).read_bytes().startswith(b"\x89PNG"))
                self.assertIn("<svg", (self.path / (prefix + name + ".svg")).read_text())

    def test_review_query_returns_the_saved_result(self):
        client = TestClient(app)
        row = next(r for r in self.rows if r["method"] == "collaborative")
        self.assertEqual(client.get(f"/api/results/extension-test-v1/reviews/{row['sample_id']}").json(), row)
        self.assertEqual(client.get("/api/results/extension-test-v1/reviews/missing").status_code, 404)
        self.assertEqual(client.get(f"/api/results/baseline-test-v2/reviews/{row['sample_id']}").status_code, 404)
