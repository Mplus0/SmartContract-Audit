"""协同协议的证据、融合与失败语义；均不产生 API 费用。"""
import json
import unittest
from unittest.mock import Mock

from backend.config import LLMConfig
from backend.detectors.base import DetectorError
from backend.detectors.collaborative import CollaborativeDetector, alert_cards, parse_review, review_messages
from backend.models import AuditInput, AuditResult, Finding


INPUT = AuditInput("private-id", "contract Example {\n uint value;\n uint other;\n}\n", "private-name.sol", "0.4.24")


def finding(line=2):
    return Finding("SLITHER-fixture", "access_control", "low", "medium", INPUT.file_name,
                   line, line, "测试证据", [{"file": INPUT.file_name, "snippet": INPUT.source.splitlines()[line-1],
                                         "start_line": line, "end_line": line, "description": "测试位置"}])


def decision(ident, verdict="confirmed"):
    return {"id": ident, "verdict": verdict, "reason": "独立核对这处源码。"}


def parse(reviews, alerts, additions=None):
    return parse_review(json.dumps({"reviews": reviews, "additions": additions or []}),
                        INPUT, alerts, alert_cards(alerts))


class CollaborativeTests(unittest.TestCase):
    def test_prompt_contains_numbered_source_and_compact_alerts(self):
        message = review_messages(INPUT, alert_cards([finding()]))[1]["content"]
        for index, line in enumerate(INPUT.source.splitlines(), 1):
            self.assertIn(f"{index} | {line}", message)
        for required in ("0.4.24", "SLITHER-fixture", "A1"):
            self.assertIn(required, message)
        for excluded in (INPUT.file_name, INPUT.sample_id, "ground_truth"):
            self.assertNotIn(excluded, message)

    def test_rejected_or_missing_reviews_cannot_count_as_clean(self):
        for invalid in ([], [decision("A2")], [decision("A1"), decision("A1")],
                        [decision("A1", "maybe")], [{"id": "A1", "verdict": "confirmed", "reason": ""}]):
            with self.subTest(invalid=invalid), self.assertRaises(DetectorError):
                parse(invalid, [finding()])
        findings, meta = parse([decision("A1", "dismissed")], [finding()])
        self.assertEqual(findings, [])
        self.assertEqual(meta["reviews"][0]["verdict"], "dismissed")

    def test_additions_checked_and_duplicate_sources_preserved(self):
        addition = {"vulnerability_type": "access_control", "severity": "low", "confidence": "low",
                    "start_line": 2, "end_line": 2, "code_snippet": "uint value;",
                    "description": "测试说明", "recommendation": "测试建议"}
        alerts = [finding(), finding(3)]
        findings, meta = parse([decision("A2"), decision("A1")], alerts, [addition])
        self.assertEqual(len(findings), 2)
        self.assertEqual(meta["finding_origins"], [["A1", "L1"], ["A2"]])
        self.assertEqual(meta["duplicates_merged"], 1)
        self.assertEqual(len(alerts[0].evidence), 1)
        self.assertEqual(len(findings[0].evidence), 2)
        addition["code_snippet"] = "not in source"
        with self.assertRaises(DetectorError):
            parse([], [], [addition])

    def test_static_failure_stops_before_model(self):
        static = Mock()
        static.detect.return_value = AuditResult(INPUT.sample_id, "slither", "error", .2, error="无法编译")
        detector = CollaborativeDetector(LLMConfig(), client=Mock(), slither=static)
        result = detector.detect(INPUT)
        self.assertEqual(result.metadata["error_type"], "slither_failure")
        self.assertEqual(result.metadata["attempts"], [])
        self.assertEqual(result.metadata["slither"]["error"], "无法编译")
        detector.llm.client.chat.completions.create.assert_not_called()

    def test_truncation_preserves_raw_stages_usage_and_failure(self):
        static = Mock()
        static.detect.return_value = AuditResult(INPUT.sample_id, "slither", "success", .1, [finding()],
                                                metadata={"raw_report": {"results": {"detectors": []}}})
        client = Mock()
        raw = {"choices": [{"finish_reason": "length", "message": {"content": ""}}],
               "usage": {"prompt_tokens": 32, "completion_tokens": 10}}
        client.chat.completions.create.return_value.model_dump.return_value = raw
        detector = CollaborativeDetector(LLMConfig(api_key="test-only"), client, static)
        result = detector.detect(INPUT)
        self.assertEqual(result.status, "error")
        self.assertEqual(result.findings, [])
        self.assertEqual(result.metadata["attempts"][0]["raw_response"], raw)
        self.assertEqual(result.metadata["cost"]["attempt_count"], 1)
        self.assertEqual(result.metadata["alerts"][0]["id"], "A1")
        self.assertIn("raw_report", result.metadata["slither"]["metadata"])
