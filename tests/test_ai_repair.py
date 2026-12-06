"""修复 API、失败处理与正式候选来源验证；离线测试不产生模型调用。"""
import csv
import json
from pathlib import Path
import tempfile
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import repairs
from backend.detectors.base import DetectorError
from backend.main import app
from backend.services.repair import execute, messages, parse_candidate, prepare, read_record, source_diff, usage
from backend.services.repair_checks import REQUIREMENTS, TEACHING, VALIDATION, compile_candidate, digest, teaching_input
from experiments.ai_repair import DEFAULT, summarize


class RepairTests(unittest.TestCase):
    def test_input_and_output_protocol(self):
        contract = teaching_input("reentrancy")
        body = json.loads(messages(contract, [], REQUIREMENTS["reentrancy"])[1]["content"])
        self.assertEqual(body["source"], contract.source)
        self.assertEqual(body["compiler_version"], "0.8.31")
        self.assertEqual(body["functional_requirements"], REQUIREMENTS["reentrancy"])
        self.assertEqual(set(body), {"source", "findings", "compiler_version", "functional_requirements"})
        src = "contract Sample {}\n"
        self.assertEqual(parse_candidate(json.dumps({"source": src, "explanation": "修复说明"}))[0]["source"], src)
        for bad in ('{}', '[]', 'null', '{"source":"","explanation":"x"}', '{"source":"a","explanation":""}'):
            with self.subTest(bad=bad), self.assertRaises(DetectorError):
                parse_candidate(bad)

    def test_compilation_rejects_external_input_dependencies(self):
        with patch("backend.services.repair_checks.run_tool") as call:
            result = compile_candidate('import "Other.sol"; contract Dummy {}', "0.8.31")
            self.assertEqual(result["status"], "failed")
            call.assert_not_called()

    def test_diff_preserves_missing_final_newline(self):
        self.assertIn("\\ No newline at end of file", source_diff("contract A {}\n", "contract A {}"))
        self.assertEqual(source_diff("contract A {}", "contract A {}"), "")

    def test_generation_failure_keeps_prior_and_cost(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "job"
            contract = teaching_input("reentrancy")
            r = prepare(path, contract, "保持余额记账", {})
            prior = {"status": "success", "method": "collaborative", "findings": [],
                     "metadata": {"input_sha256": r["source_sha256"]}}
            attempt = {"usage": None, "estimated_cost": {"lower_usd": None, "upper_usd": None}}
            err = DetectorError("服务超时", "timeout", {"attempts": [attempt]})
            with patch("backend.services.repair.LLMDetector.request_analysis", side_effect=err):
                final = execute(path, prior)
            self.assertEqual(final["status"], "error")
            self.assertTrue(final["stages"]["before"]["reused"])
            self.assertEqual(final["usage"]["unknown_cost_calls"], 1)
            self.assertEqual(final["stages"]["compile"]["status"], "not_run")
            self.assertFalse((path/"candidate.sol").exists())

    def test_bad_prior_is_rejected_before_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"case"
            prepare(path, teaching_input("access_control"), "保留管理员", {})
            with patch("backend.services.repair.LLMDetector.request_analysis") as call:
                final = execute(path, {"status": "success", "method": "collaborative", "metadata": {}})
            self.assertEqual(final["status"], "error")
            call.assert_not_called()

    def test_web_request_idempotency_conflict_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(repairs, "TASKS", Path(tmp)), patch.object(repairs.pool, "submit") as submit:
            client = TestClient(app)
            ident = str(uuid.uuid4())
            body = {"request_id": ident, "case_id": "access_control"}
            for _ in range(2):
                self.assertEqual(client.post("/api/repairs", json=body).status_code, 202)
            self.assertEqual(submit.call_count, 1)
            self.assertEqual(client.post("/api/repairs", json={**body,"requirements":"另一请求"}).status_code, 409)
            self.assertEqual(client.post("/api/repairs", json={**body,"audit_id":ident}).status_code, 422)
            repairs.recover()
            public = client.get("/api/repairs/jobs/"+ident).json()
            self.assertEqual(public["status"], "interrupted")
            self.assertEqual(public["candidate"], None)
            self.assertEqual(submit.call_count, 1)

    def test_archive_records_bind_provider_output_to_compiler_and_tests(self):
        summary = json.loads((DEFAULT/"summary.json").read_bytes())
        self.assertEqual(set(summary["case_report_hashes"]), set(TEACHING))
        with (DEFAULT/"comparison.csv").open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(len(list(csv.DictReader(stream))), 3)
        for key in TEACHING:
            folder = DEFAULT/key
            record = read_record(folder)
            self.assertEqual(summary["case_report_hashes"][key], digest((folder/"report.json").read_bytes()))
            self.assertEqual(record["source_sha256"], digest((folder/"original.sol").read_bytes()))
            self.assertTrue(record["reference"]["inputs_match"])
            stages = record["stages"]
            candidate = (folder/"candidate.sol").read_bytes()
            last = stages["generation"]["metadata"]["attempts"][-1]["raw_response"]["choices"][0]
            self.assertEqual(json.loads(last["message"]["content"])["source"].encode(), candidate)
            sha = digest(candidate)
            self.assertEqual((folder/"changes.diff").read_bytes(),
                             source_diff((folder/"original.sol").read_bytes().decode(), candidate.decode()).encode())
            self.assertEqual(sha, stages["generation"]["candidate_sha256"])
            self.assertEqual(sha, stages["compile"]["source_sha256"])
            self.assertEqual(sha, stages["after"]["metadata"]["input_sha256"])
            self.assertEqual(sha, stages["foundry"]["candidate_sha256"])
            self.assertEqual(stages["foundry"]["test_sha256"], digest((VALIDATION/"test/RepairValidation.t.sol").read_bytes()))
            self.assertEqual(stages["foundry"]["status"], "passed")
            self.assertEqual({c["name"] for c in stages["foundry"]["checks"]},
                             {"testFixedBlocksAttack", "testFixedNormalFlow", TEACHING[key]["extra"]})
            self.assertTrue(all(c["status"] == "Success" for c in stages["foundry"]["checks"]))
            self.assertEqual(record["usage"], usage(record))
            self.assertEqual(summarize(record), next(r for r in summary["cases"] if r["category"] == key))
        for k in ("api_calls", "input_tokens", "output_tokens", "lower_usd", "upper_usd"):
            self.assertAlmostEqual(sum(v[k] for v in summary["api_by_stage"].values()),summary["totals"][k])

    def test_archived_failures_and_web_history(self):
        client = TestClient(app)
        self.assertEqual(len(client.get("/api/repairs/history").json()["cases"]), 3)
        self.assertEqual(client.get("/api/repairs/history/unknown").status_code, 404)
        for key in TEACHING:
            failed = read_record(DEFAULT.parent / "ai-repair-v1" / key)
            self.assertEqual(failed["status"], "error")
            self.assertEqual(failed["usage"]["api_calls"], 0)
            detail = client.get("/api/repairs/history/"+key).json()
            self.assertEqual(detail["candidate"], (DEFAULT/key/"candidate.sol").read_bytes().decode())
            self.assertNotIn("metadata", detail["stages"]["generation"])
            self.assertIn("candidate.sol", detail["diff"])
