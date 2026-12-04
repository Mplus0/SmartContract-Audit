"""公共模型、独立方法调用及历史报告读写测试；不调用模型 API。"""

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.detectors.base import BaseDetector, DetectorError
from backend.models import AuditInput, AuditResult, Finding
from backend.services.audit import audit_contract, build_report, import_reports, load_report, save_report


def finding():
    return Finding("rule-example", "access_control", "high", "medium", "Example.sol", 3, 3,
                   "公开入口缺少授权检查。", [{"file": "Example.sol", "start_line": 3, "end_line": 3,
                   "snippet": "selfdestruct(msg.sender);", "description": "危险操作"}])


def result(method="rules", sample="sample"):
    return AuditResult(sample, method, "success", 0.25, [finding()],
                       metadata={"input_sha256": "a" * 64, "original_tool_data": {"retained": True}})


class FakeDetector(BaseDetector):
    def __init__(self, method, failure=False, invalid=False):
        self.method = method
        self.failure = failure
        self.invalid = invalid
        self.inputs = []

    def _analyze(self, contract):
        self.inputs.append(contract)
        if self.failure:
            raise DetectorError("模拟工具失败", "analysis_failed", {"raw_error": "retained"})
        return ([{"not": "a Finding"}] if self.invalid else [finding()]), {}


class CommonModelTests(unittest.TestCase):
    def test_round_trip_preserves_optional_fields_and_metadata(self):
        original = result()
        original.findings[0].recommendation = "补充调用者授权。"
        restored = AuditResult.from_dict(original.to_dict())
        self.assertEqual(restored.to_dict(), original.to_dict())

    def test_older_finding_without_recommendation_is_supported(self):
        old = result().to_dict()
        del old["findings"][0]["recommendation"]
        self.assertEqual(AuditResult.from_dict(old).findings[0].recommendation, "")
        self.assertNotIn("recommendation", old["findings"][0])

    def test_invalid_categories_and_levels_are_rejected(self):
        for field, value in (("vulnerability_type", "other"), ("severity", "High"), ("confidence", "certain")):
            raw = result().to_dict();raw["findings"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                AuditResult.from_dict(raw)

    def test_invalid_positions_and_missing_evidence_are_rejected(self):
        for field, value in (("start_line", 0), ("end_line", 2), ("start_line", True), ("evidence", [])):
            raw = result().to_dict();raw["findings"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                AuditResult.from_dict(raw)

    def test_invalid_status_method_and_time_are_rejected(self):
        for field, value in (("method", "unknown"), ("status", "ok"), ("elapsed_seconds", -1),
                             ("elapsed_seconds", float("nan")), ("elapsed_seconds", float("inf")),
                             ("elapsed_seconds", True)):
            raw = result().to_dict();raw[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                AuditResult.from_dict(raw)

    def test_failed_execution_is_not_a_clean_success(self):
        failed = AuditResult("id", "slither", "error", 1, error="编译失败")
        self.assertEqual(AuditResult.from_dict(failed.to_dict()).status, "error")
        failed.findings = [finding()]
        with self.assertRaises(ValueError):
            failed.to_dict()
        with self.assertRaises(ValueError):
            AuditResult("id", "rules", "success", 0, error="not null").to_dict()


class CommonAuditServiceTests(unittest.TestCase):
    def test_methods_receive_the_same_input_independently(self):
        contract = AuditInput("id", "contract Source {}", "Example.sol")
        detectors = [FakeDetector("rules"), FakeDetector("slither"), FakeDetector("llm")]
        report = audit_contract(contract, detectors)
        self.assertEqual(report["summary"]["total"], 3)
        self.assertEqual(report["summary"]["sample_count"], 1)
        for detector in detectors:
            self.assertIs(detector.inputs[0], contract)
        self.assertEqual({r["method"] for r in report["results"]}, {"rules", "slither", "llm"})

    def test_method_failure_does_not_stop_other_methods(self):
        report = audit_contract(AuditInput("id", "contract C {}"),
                                [FakeDetector("rules", failure=True), FakeDetector("slither")])
        self.assertEqual([r["status"] for r in report["results"]], ["error", "success"])
        self.assertEqual(report["results"][0]["metadata"]["error_type"], "analysis_failed")
        self.assertEqual(report["results"][0]["metadata"]["raw_error"], "retained")

    def test_invalid_detector_output_is_an_explicit_error(self):
        report = audit_contract(AuditInput("id", "contract C {}"), [FakeDetector("rules", invalid=True)])
        self.assertEqual(report["results"][0]["status"], "error")
        self.assertEqual(report["results"][0]["metadata"]["error_type"], "invalid_detector_output")

    def test_duplicate_methods_rejected_before_running(self):
        detector = FakeDetector("rules")
        with self.assertRaises(ValueError):
            audit_contract(AuditInput("id", "contract C {}"), [detector, detector])
        self.assertEqual(detector.inputs, [])

    def test_duplicate_results_and_different_source_hashes_are_rejected(self):
        with self.assertRaises(ValueError):
            build_report([result(), result()])
        other = result("slither");other.metadata["input_sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            build_report([result(), other])

    def test_report_is_detached_from_original_objects(self):
        original = result()
        report = build_report([original])
        original.findings[0].description = "changed"
        original.metadata["original_tool_data"]["retained"] = False
        self.assertNotEqual(report["results"][0]["findings"][0]["description"], "changed")
        self.assertTrue(report["results"][0]["metadata"]["original_tool_data"]["retained"])


class AuditReportIOTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def source_report(self, name="source.json", method="rules"):
        data = {"schema_version": "1.0", "method": method, "generated_at": "2026-12-04T00:00:00+00:00",
                "implementation_sha256": {"old-code.py": "historical-hash"},
                "results": [result(method).to_dict()], "summary": {"total": 1, "success": 1, "error": 0, "findings": 1}}
        path = self.root / name;path.write_text(json.dumps(data))
        return path

    def test_import_preserves_source_provenance_without_executing_detectors(self):
        path = self.source_report()
        before = path.read_bytes()
        with patch.object(BaseDetector, "detect", side_effect=AssertionError("不应运行检测器")):
            report = import_reports([path])
        origin = report["metadata"]["source_reports"][0]
        self.assertEqual(origin["sha256"], hashlib.sha256(before).hexdigest())
        self.assertEqual(origin["original_header"]["implementation_sha256"], {"old-code.py": "historical-hash"})
        self.assertEqual(report["metadata"]["new_detector_invocations"], 0)
        self.assertEqual(path.read_bytes(), before)

    def test_save_and_load_round_trip(self):
        report = import_reports([self.source_report()])
        path = self.root / "nested" / "audit.json"
        save_report(path, report)
        self.assertEqual(load_report(path), report)
        self.assertFalse(path.with_name(path.name + ".tmp").exists())

    def test_wrong_summary_or_taxonomy_is_rejected(self):
        for key in ("summary", "taxonomy", "severity_levels"):
            report = build_report([result()]);report[key] = {}
            with self.subTest(key=key), self.assertRaises(ValueError):
                save_report(self.root / "invalid.json", report)

    def test_invalid_json_number_does_not_overwrite_existing_file(self):
        path = self.root / "audit.json";path.write_text("previous")
        report = build_report([result()], {"invalid": float("nan")})
        with self.assertRaises(ValueError):
            save_report(path, report)
        self.assertEqual(path.read_text(), "previous")

    def test_rejects_partial_or_inconsistent_source_reports(self):
        for update in ({"complete": False}, {"method": "llm"}, {"summary": {"total": 999}}):
            path = self.source_report()
            data = json.loads(path.read_text());data.update(update);path.write_text(json.dumps(data))
            with self.subTest(update=update), self.assertRaises(ValueError):
                import_reports([path])

    def test_unknown_report_version_is_rejected(self):
        path = self.source_report();data = json.loads(path.read_text());data["schema_version"] = "99"
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            import_reports([path])


if __name__ == "__main__":
    unittest.main()
