"""Slither 适配器协议、位置映射、失败状态及真实工具集成测试。"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from backend.detectors.base import DetectorError
from backend.detectors.slither import SlitherDetector, normalize_report, run_process
from backend.models import AuditInput


SOURCE = 'pragma solidity 0.4.24;\ncontract Arbitrary {\nfunction close() public { selfdestruct(msg.sender); }\n}\n'


def sample_report(check="suicidal"):
    snippet = "selfdestruct(msg.sender)"
    start = SOURCE.encode().index(snippet.encode())
    return {"success": True, "error": None, "results": {"detectors": [{
        "id": "test-fixture-id", "check": check, "impact": "High", "confidence": "Medium",
        "description": "Arbitrary.close() (input.sol#3) allows destruction\n",
        "elements": [{"type": "node", "name": snippet, "source_mapping": {
            "start": start, "length": len(snippet), "lines": [3], "filename_relative": "input.sol"},
            "type_specific_fields": {"parent": {"type": "function", "name": "close",
                "type_specific_fields": {"parent": {"type": "contract", "name": "Arbitrary"}}}}}]}]}}


class SlitherProtocolTests(unittest.TestCase):
    def setUp(self):
        self.input = AuditInput("arbitrary-id", SOURCE, "renamed.sol", "0.4.24")

    def normalize(self, report):
        return normalize_report(report, self.input, Path("/tmp/slither-fixture/input.sol"))

    def simulate(self, report, returncode=255, stderr="", compiler="0.4.24"):
        def fake(command, env, timeout, phase, cwd=None):
            if phase == "compiler_version":
                return subprocess.CompletedProcess(command, 0, f"Version: {compiler}+commit.test", "")
            if phase == "slither_version":
                return subprocess.CompletedProcess(command, 0, "0.11.6\n", "")
            self.assertEqual(env.get("SOLC_VERSION"), self.input.compiler_version)
            self.assertEqual((Path(cwd) / "input.sol").read_text(), SOURCE)
            if self.input.compiler_version.startswith("0.4."):
                self.assertIn("--solc-force-legacy-json", command)
            else:
                self.assertNotIn("--solc-force-legacy-json", command)
            if report is not None:
                text = report if isinstance(report, str) else json.dumps(report)
                (Path(cwd) / "report.json").write_text(text)
            return subprocess.CompletedProcess(command, returncode, "", stderr)
        with patch("backend.detectors.slither.run_process", side_effect=fake):
            return SlitherDetector().detect(self.input)

    def test_normalizes_category_risk_location_and_parent_names(self):
        findings, metadata = self.normalize(sample_report())
        finding = findings[0]
        self.assertEqual((finding.vulnerability_type, finding.severity, finding.confidence),
                         ("access_control", "high", "medium"))
        self.assertEqual((finding.file, finding.start_line, finding.end_line), ("renamed.sol", 3, 3))
        self.assertEqual((finding.contract, finding.function), ("Arbitrary", "close"))
        self.assertEqual(finding.evidence[0]["snippet"], "selfdestruct(msg.sender)")
        self.assertEqual(finding.evidence[0]["slither_id"], "test-fixture-id")
        self.assertIn("renamed.sol#3", finding.description)
        self.assertEqual(metadata["raw_finding_count"], 1)

    def test_three_category_mappings(self):
        for check, category in (("reentrancy-eth", "reentrancy"),
                                ("unchecked-send", "unchecked_external_call"),
                                ("tx-origin", "access_control")):
            with self.subTest(check=check):
                self.assertEqual(self.normalize(sample_report(check))[0][0].vulnerability_type, category)

    def test_unmapped_checks_are_preserved_and_not_counted_as_target_vulnerabilities(self):
        report = sample_report("reentrancy-benign")
        findings, metadata = self.normalize(report)
        self.assertEqual(findings, [])
        self.assertEqual(metadata["ignored_checks"], {"reentrancy-benign": 1})
        self.assertEqual(metadata["raw_report"], report)

    def test_exit_255_with_successful_json_is_success(self):
        result = self.simulate(sample_report())
        self.assertEqual(result.status, "success", result.error)
        self.assertEqual(result.metadata["return_code"], 255)
        self.assertEqual(len(result.findings), 1)

    def test_empty_successful_report_is_not_tool_failure(self):
        result = self.simulate({"success": True, "error": None, "results": {}}, returncode=0)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.findings, [])

    def test_modern_compiler_uses_compact_ast(self):
        self.input = AuditInput("id", SOURCE, "renamed.sol", "0.8.31")
        result = self.simulate(sample_report(), compiler="0.8.31")
        self.assertEqual(result.status, "success", result.error)
        self.assertEqual(result.metadata["solc_ast_format"], "compact")

    def test_success_false_is_error_even_with_exit_zero(self):
        result = self.simulate({"success": False, "error": "tool failed", "results": {}}, returncode=0)
        self.assertEqual(result.status, "error")
        self.assertEqual(result.metadata["error_type"], "analysis_failed")
        self.assertFalse(result.metadata["raw_report"]["success"])

    def test_compilation_error_is_distinct_from_analysis_error(self):
        result = self.simulate(None, returncode=1, stderr="crytic_compile.InvalidCompilation: SyntaxError")
        self.assertEqual(result.metadata["error_type"], "compilation_failed")
        self.assertFalse(result.metadata["report_available"])

    def test_ir_error_is_not_reported_as_clean_contract(self):
        result = self.simulate(None, returncode=1, stderr="Failed to generate IR for Example.f AssertionError")
        self.assertEqual(result.status, "error")
        self.assertEqual(result.metadata["error_type"], "analysis_failed")
        self.assertIn("AssertionError", result.metadata["stderr"])

    def test_unknown_nonzero_exit_is_rejected_despite_json_success(self):
        result = self.simulate(sample_report(), returncode=-9)
        self.assertEqual(result.metadata["error_type"], "tool_failed")

    def test_missing_or_invalid_json_is_error(self):
        for report, expected in ((None, "missing_output"), ("not JSON", "invalid_output")):
            with self.subTest(report=report):
                self.assertEqual(self.simulate(report).metadata["error_type"], expected)

    def test_malformed_report_never_becomes_empty_success(self):
        for report in ({"success": "false", "results": {}},
                       {"success": True, "results": []},
                       {"success": True, "results": {"detectors": {}}}):
            with self.subTest(report=report):
                self.assertEqual(self.simulate(report).metadata["error_type"], "invalid_output")

    def test_invalid_source_range_is_error(self):
        report = sample_report()
        report["results"]["detectors"][0]["elements"][0]["source_mapping"]["start"] = 99999
        with self.assertRaises(DetectorError) as caught:
            self.normalize(report)
        self.assertEqual(caught.exception.code, "invalid_output")

    def test_foreign_file_is_not_mapped_to_input(self):
        report = sample_report()
        report["results"]["detectors"][0]["elements"][0]["source_mapping"]["filename_absolute"] = "/another/input.sol"
        with self.assertRaises(DetectorError):
            self.normalize(report)

    def test_line_only_mapping_fallback(self):
        report = sample_report()
        mapping = report["results"]["detectors"][0]["elements"][0]["source_mapping"]
        del mapping["start"], mapping["length"]
        findings, _ = self.normalize(report)
        self.assertEqual(findings[0].start_line, 3)
        self.assertIn("selfdestruct", findings[0].evidence[0]["snippet"])

    def test_utf8_offsets_ignore_inaccurate_line_hint(self):
        source = SOURCE.replace("contract Arbitrary", "// 中文前缀\ncontract Arbitrary")
        report = sample_report()
        mapping = report["results"]["detectors"][0]["elements"][0]["source_mapping"]
        mapping.update(start=source.encode().index(b"selfdestruct"), lines=[9999])
        findings, _ = normalize_report(report, AuditInput("id", source, "cn.sol"), Path("/tmp/input.sol"))
        self.assertEqual(findings[0].start_line, 4)
        self.assertEqual(findings[0].evidence[0]["snippet"], "selfdestruct(msg.sender)")

    def test_compiler_version_mismatch_is_error_and_global_environment_unchanged(self):
        original = os.environ.get("SOLC_VERSION")
        result = self.simulate(sample_report(), compiler="0.8.31")
        self.assertEqual(result.metadata["error_type"], "compiler_version_mismatch")
        self.assertEqual(os.environ.get("SOLC_VERSION"), original)

    def test_actual_subprocess_timeout(self):
        started = time.monotonic()
        with self.assertRaises(DetectorError) as caught:
            run_process([sys.executable, "-c", "import time; time.sleep(10)"], dict(os.environ), 0.1, "analysis")
        self.assertEqual(caught.exception.code, "timeout")
        self.assertLess(time.monotonic() - started, 3)

    def test_missing_executable_is_typed_error(self):
        result = SlitherDetector(slither="/missing-slither").detect(AuditInput("id", SOURCE, compiler_version="invalid"))
        self.assertEqual(result.metadata["error_type"], "invalid_input")
        with self.assertRaises(DetectorError) as caught:
            run_process(["/missing-slither"], dict(os.environ), 1, "analysis")
        self.assertEqual(caught.exception.code, "tool_unavailable")


@unittest.skipUnless(shutil.which("slither") and shutil.which("solc"), "需要项目容器内 Slither 与 solc")
class SlitherIntegrationTests(unittest.TestCase):
    def detect(self, body, version="0.4.24"):
        source = f"pragma solidity {version};\ncontract Renamed {{\n{body}\n}}"
        result = SlitherDetector().detect(AuditInput("opaque-id", source, "renamed.sol", version))
        self.assertEqual(result.status, "success", result.error)
        return result

    def test_real_unprotected_destruction(self):
        result = self.detect("function close() public { selfdestruct(msg.sender); }")
        self.assertIn("access_control", {f.vulnerability_type for f in result.findings})
        self.assertEqual(result.metadata["slither_version"], "0.11.6")

    def test_real_checked_and_unchecked_calls(self):
        checked = self.detect("function f(address r) public { require(r.call()); }")
        unchecked = self.detect("function f(address r) public { r.call(); }")
        self.assertNotIn("unchecked_external_call", {f.vulnerability_type for f in checked.findings})
        finding = next(f for f in unchecked.findings if f.vulnerability_type == "unchecked_external_call")
        self.assertEqual(finding.start_line, 3)
        self.assertIn("r.call()", finding.evidence[0]["snippet"])

    def test_real_modern_checked_tuple(self):
        result = self.detect('function f(address r) public { (bool ok,) = r.call(""); require(ok); }', "0.8.31")
        self.assertNotIn("unchecked_external_call", {f.vulnerability_type for f in result.findings})

    def test_real_legacy_tuple_uses_official_compatibility_option(self):
        result = self.detect('function f(address r) public { (bool ok,) = r.call.value(1)(""); require(ok); }')
        self.assertEqual(result.metadata["solc_ast_format"], "legacy")
        self.assertNotIn("unchecked_external_call", {f.vulnerability_type for f in result.findings})

    def test_real_reentrancy_and_cei(self):
        unsafe = self.detect('''mapping(address=>uint) credit;
function put() public payable { credit[msg.sender] += msg.value; }
function take(uint amount) public { require(credit[msg.sender]>=amount); require(msg.sender.call.value(amount)()); credit[msg.sender]-=amount; }''')
        safe = self.detect('''mapping(address=>uint) credit;
function put() public payable { credit[msg.sender] += msg.value; }
function take(uint amount) public { require(credit[msg.sender]>=amount); credit[msg.sender]-=amount; require(msg.sender.call.value(amount)()); }''')
        self.assertIn("reentrancy", {f.vulnerability_type for f in unsafe.findings})
        self.assertNotIn("reentrancy", {f.vulnerability_type for f in safe.findings})

    def test_real_tx_origin_and_sender_authorization(self):
        unsafe = self.detect("address boss; function f(address r,uint n) public {require(tx.origin==boss);r.transfer(n);}")
        safe = self.detect("address boss; function f(address r,uint n) public {require(msg.sender==boss);r.transfer(n);}")
        self.assertIn("SLITHER-tx-origin", {f.rule_id for f in unsafe.findings})
        self.assertNotIn("SLITHER-tx-origin", {f.rule_id for f in safe.findings})

    def test_batch_continues_after_real_compilation_failure(self):
        results = SlitherDetector().detect_batch([
            AuditInput("bad", "pragma solidity 0.4.24; contract Broken { function f( }", compiler_version="0.4.24"),
            AuditInput("good", "pragma solidity 0.4.24; contract Fine {}", compiler_version="0.4.24")])
        self.assertEqual([r.status for r in results], ["error", "success"])
        self.assertEqual(results[0].metadata["error_type"], "compilation_failed")
        self.assertEqual(results[1].findings, [])


if __name__ == "__main__":
    unittest.main()
