"""离线测试：模拟供应商响应，不消耗 API 额度，不读取真实密钥。"""

import copy
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx2 as httpx
from openai import AuthenticationError, RateLimitError, APITimeoutError

from backend.config import LLMConfig, load_llm_config
from backend.detectors.base import DetectorError
from backend.detectors.llm import LLMDetector, build_messages, estimate_cost, main, parse_findings
from backend.models import AuditInput


SOURCE = 'pragma solidity 0.4.24;\ncontract Arbitrary {\n function f(address recipient) public { recipient.call(); }\n}\n'
CONFIG = LLMConfig(api_key="unit-test-secret-not-real", retry_delay=0)
INPUT = AuditInput("unrelated-sample-id", SOURCE, "vulnerable_filename.sol", "0.4.24")


def document():
    return {"findings": [{"vulnerability_type": "unchecked_external_call", "severity": "medium",
                          "confidence": "medium", "start_line": 3, "end_line": 3,
                          "code_snippet": "recipient.call();", "description": "调用失败仍继续执行。",
                          "recommendation": "检查返回值并回滚或处理失败。", "contract": "Arbitrary", "function": "f"}]}


def response(content=None, usage=True, finish="stop"):
    raw = {"id": "unit-response", "model": "deepseek-flash", "system_fingerprint": "unit-fingerprint",
           "choices": [{"finish_reason": finish, "message": {"role": "assistant", "content":
                       json.dumps(document() if content is None else content) if not isinstance(content, str) else content}}]}
    if usage:
        raw["usage"] = {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100,
                        "prompt_cache_hit_tokens": 200, "prompt_cache_miss_tokens": 800,
                        "completion_tokens_details": {"reasoning_tokens": 30}}
    return SimpleNamespace(model_dump=lambda **kwargs: copy.deepcopy(raw))


class FakeClient:
    def __init__(self, *items):
        self.items = list(items)
        self.requests = []
        self.closed = False
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.requests.append(copy.deepcopy(request))
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed = True


def api_error(cls, status):
    request = httpx.Request("POST", "https://api.deepseek.com/chat/completions")
    return cls("unit provider error", response=httpx.Response(status, request=request), body={})


class LLMValidationTests(unittest.TestCase):
    def test_maps_recommendation_and_verified_source_evidence(self):
        finding = parse_findings(json.dumps(document()), INPUT)[0]
        self.assertEqual(finding.vulnerability_type, "unchecked_external_call")
        self.assertEqual(finding.file, INPUT.file_name)
        self.assertEqual(finding.start_line, 3)
        self.assertIn("检查返回值", finding.recommendation)
        self.assertEqual(finding.evidence[0]["snippet"], SOURCE.splitlines()[2])

    def test_empty_findings_is_explicit_valid_result(self):
        self.assertEqual(parse_findings('{"findings":[]}', INPUT), [])

    def test_bad_json_or_wrong_root_is_not_clean_result(self):
        for content in ("", "not json", "[]", '{}', '{"findings":null}', '{"findings":[],"safe":true}'):
            with self.subTest(content=content), self.assertRaises(DetectorError):
                parse_findings(content, INPUT)

    def test_rejects_out_of_range_boolean_and_reverse_lines(self):
        for start, end in ((0, 3), (3, 999), (True, 3), (4, 3)):
            raw = document(); raw["findings"][0].update(start_line=start, end_line=end)
            with self.subTest(start=start, end=end), self.assertRaises(DetectorError):
                parse_findings(json.dumps(raw), INPUT)

    def test_rejects_nonexistent_or_wrong_location_evidence(self):
        for snippet in ("recipient.delegatecall();", "some completely invented code"):
            raw = document();raw["findings"][0]["code_snippet"] = snippet
            with self.subTest(snippet=snippet), self.assertRaises(DetectorError):
                parse_findings(json.dumps(raw), INPUT)
        raw = document();raw["findings"][0].update(start_line=1, end_line=1)
        with self.assertRaises(DetectorError):
            parse_findings(json.dumps(raw), INPUT)

    def test_one_invalid_finding_rejects_whole_response(self):
        raw = document();raw["findings"].append({"vulnerability_type": "invented"})
        with self.assertRaises(DetectorError):
            parse_findings(json.dumps(raw), INPUT)

    def test_missing_recommendation_is_rejected(self):
        raw = document();del raw["findings"][0]["recommendation"]
        with self.assertRaises(DetectorError):
            parse_findings(json.dumps(raw), INPUT)

    def test_messages_contain_full_source_but_no_sample_name_or_filename(self):
        messages = build_messages(INPUT)
        text = messages[1]["content"]
        self.assertNotIn(INPUT.sample_id, text)
        self.assertNotIn(INPUT.file_name, text)
        for index, line in enumerate(SOURCE.splitlines(), 1):
            self.assertIn(f"{index} | {line}", text)


class LLMCostTests(unittest.TestCase):
    def test_cached_input_and_reasoning_are_not_double_charged(self):
        usage = response().model_dump()["usage"]
        cost = estimate_cost(usage, CONFIG)
        self.assertAlmostEqual(cost["upper_usd"], (200 * .006 + 800 * .3 + 100 * 1.2) / 1_000_000)
        self.assertAlmostEqual(cost["lower_usd"] * 2, cost["upper_usd"])

    def test_missing_usage_or_unknown_provider_cost_is_unknown(self):
        for usage, config in ((None, CONFIG), ({}, CONFIG), (response().model_dump()["usage"], replace(CONFIG, model="unknown"))):
            self.assertIsNone(estimate_cost(usage, config)["upper_usd"])

    def test_inconsistent_cache_split_is_unknown(self):
        usage = response().model_dump()["usage"];usage["prompt_cache_miss_tokens"] = 999
        self.assertIsNone(estimate_cost(usage, CONFIG)["upper_usd"])

    def test_unknown_cache_split_expands_bounds(self):
        cost = estimate_cost({"prompt_tokens": 1000, "completion_tokens": 100}, CONFIG)
        self.assertAlmostEqual(cost["lower_usd"], (1000 * .003 + 100 * .6) / 1_000_000)
        self.assertAlmostEqual(cost["upper_usd"], (1000 * .3 + 100 * 1.2) / 1_000_000)


class LLMDetectorTests(unittest.TestCase):
    def test_success_and_request_parameters(self):
        client = FakeClient(response())
        result = LLMDetector(CONFIG, client).detect(INPUT)
        self.assertEqual(result.status, "success", result.error)
        request = client.requests[0]
        self.assertEqual(request["response_format"], {"type": "json_object"})
        self.assertEqual(request["extra_body"], {"thinking": {"type": "enabled"}})
        self.assertEqual(request["reasoning_effort"], "high")
        self.assertNotIn("temperature", request)
        self.assertNotIn("tools", request)
        self.assertEqual(result.metadata["cost"]["attempt_count"], 1)
        self.assertGreater(result.elapsed_seconds, 0)

    def test_retry_counts_both_paid_responses(self):
        client = FakeClient(response("not JSON"), response())
        result = LLMDetector(CONFIG, client).detect(INPUT)
        self.assertEqual(result.status, "success", result.error)
        self.assertEqual(result.metadata["cost"]["attempt_count"], 2)
        single = estimate_cost(response().model_dump()["usage"], CONFIG)["upper_usd"]
        self.assertAlmostEqual(result.metadata["cost"]["known_upper_usd"], 2 * single)
        self.assertEqual(client.requests[0], client.requests[1])

    def test_blank_output_is_error_after_bounded_retries(self):
        client = FakeClient(response("  "), response("\n"))
        result = LLMDetector(CONFIG, client).detect(INPUT)
        self.assertEqual(result.status, "error")
        self.assertEqual(result.metadata["error_type"], "empty_output")
        self.assertEqual(len(client.requests), 2)

    def test_truncation_not_retried_as_clean_output(self):
        client = FakeClient(response({"findings": []}, finish="length"))
        result = LLMDetector(CONFIG, client).detect(INPUT)
        self.assertEqual(result.metadata["error_type"], "output_truncated")
        self.assertEqual(len(client.requests), 1)
        self.assertGreater(result.metadata["cost"]["known_upper_usd"], 0)

    def test_authentication_not_retried_and_no_secret_in_error(self):
        client = FakeClient(api_error(AuthenticationError, 401))
        result = LLMDetector(CONFIG, client).detect(INPUT)
        self.assertEqual(result.metadata["error_type"], "authentication_error")
        self.assertEqual(len(client.requests), 1)
        self.assertNotIn(CONFIG.api_key, json.dumps(result.to_dict()))

    def test_rate_limit_retry_preserves_unknown_charges(self):
        client = FakeClient(api_error(RateLimitError, 429), response())
        result = LLMDetector(CONFIG, client).detect(INPUT)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.metadata["cost"]["unknown_cost_attempts"], 1)
        self.assertFalse(result.metadata["cost"]["total_cost_known"])

    def test_timeout_is_bounded_and_keeps_unknown_cost(self):
        error = APITimeoutError(request=httpx.Request("POST", "https://api.deepseek.com"))
        client = FakeClient(error, error)
        result = LLMDetector(CONFIG, client).detect(INPUT)
        self.assertEqual(result.metadata["error_type"], "timeout")
        self.assertEqual(len(client.requests), 2)
        self.assertEqual(result.metadata["cost"]["unknown_cost_attempts"], 2)

    def test_missing_usage_does_not_invent_zero_cost(self):
        result = LLMDetector(CONFIG, FakeClient(response(usage=False))).detect(INPUT)
        self.assertEqual(result.status, "success")
        self.assertFalse(result.metadata["cost"]["total_cost_known"])

    def test_secret_redacted_from_response_and_finding(self):
        raw = document();raw["findings"][0]["description"] += CONFIG.api_key
        result = LLMDetector(CONFIG, FakeClient(response(raw))).detect(INPUT)
        self.assertEqual(result.status, "success")
        self.assertNotIn(CONFIG.api_key, json.dumps(result.to_dict()))
        self.assertNotIn("api_key", result.metadata["configuration"])

    def test_oversized_source_is_not_truncated_or_sent(self):
        client = FakeClient()
        result = LLMDetector(replace(CONFIG, max_input_bytes=1), client).detect(INPUT)
        self.assertEqual(result.metadata["error_type"], "input_too_large")
        self.assertEqual(client.requests, [])

    def test_missing_key_is_explicit_configuration_error(self):
        result = LLMDetector(replace(CONFIG, api_key=""), FakeClient()).detect(INPUT)
        self.assertEqual(result.metadata["error_type"], "configuration_error")

    def test_batch_continues_after_invalid_model_output(self):
        client = FakeClient(response("invalid"), response("invalid"), response({"findings": []}))
        results = LLMDetector(CONFIG, client).detect_batch([INPUT, INPUT])
        self.assertEqual([r.status for r in results], ["error", "success"])

    def test_sdk_automatic_retries_are_disabled(self):
        fake = FakeClient(response())
        with patch("backend.detectors.llm.OpenAI", return_value=fake) as factory:
            detector = LLMDetector(CONFIG)
            self.assertEqual(detector.detect(INPUT).status, "success")
            self.assertEqual(factory.call_args.kwargs["max_retries"], 0)
            detector.close()
        self.assertTrue(fake.closed)


class LLMCLITests(unittest.TestCase):
    def test_resume_reuses_completed_results_without_api_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);source = root / "Example.sol";source.write_text(SOURCE)
            output = root / "result.json"
            arguments = ["llm", "--files", str(source), "--compiler-version", "0.4.24", "--output", str(output)]
            client = FakeClient(response())
            with patch("backend.detectors.llm.load_llm_config", return_value=CONFIG), \
                 patch("backend.detectors.llm.OpenAI", return_value=client), \
                 patch("sys.argv", arguments), patch("sys.stdout", new_callable=io.StringIO), \
                 patch("sys.stderr", new_callable=io.StringIO), self.assertRaises(SystemExit) as caught:
                main()
            self.assertEqual(caught.exception.code, 0)
            with patch("backend.detectors.llm.load_llm_config", return_value=CONFIG), \
                 patch("backend.detectors.llm.OpenAI", side_effect=AssertionError("resume 不应请求 API")), \
                 patch("sys.argv", arguments + ["--resume"]), patch("sys.stdout", new_callable=io.StringIO), \
                 patch("sys.stderr", new_callable=io.StringIO), self.assertRaises(SystemExit) as caught:
                main()
            self.assertEqual(caught.exception.code, 0)
            report = json.loads(output.read_text())
            self.assertTrue(report["complete"])
            self.assertEqual(report["reused_sample_ids"], [str(source)])
            self.assertEqual(len(client.requests), 1)

    def test_env_file_overrides_stale_container_values_without_printing_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("LLM_MODEL=deepseek-flash\nLLM_API_KEY=local-unit-secret\n")
            with patch.dict("os.environ", {"LLM_MODEL": "old-model", "LLM_API_KEY": "old-key"}):
                config = load_llm_config(path)
            self.assertEqual(config.model, "deepseek-flash")
            self.assertEqual(config.api_key, "local-unit-secret")
            self.assertNotIn("local-unit-secret", repr(config))


if __name__ == "__main__":
    unittest.main()
