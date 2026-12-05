"""独立调用 Slither CLI，保留原始报告并统一三类目标漏洞。"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile

from backend.detectors.base import BaseDetector, DetectorError
from backend.models import AuditInput, Finding


MAPPING_VERSION = "0.1.0"
# 固定的研究范围映射；不根据样本名称或标签决定类别。
CHECK_CATEGORIES = {
    "reentrancy-eth": "reentrancy",
    "reentrancy-no-eth": "reentrancy",
    "arbitrary-send-eth": "access_control",
    "suicidal": "access_control",
    "tx-origin": "access_control",
    "unprotected-upgrade": "access_control",
    "unchecked-lowlevel": "unchecked_external_call",
    "unchecked-send": "unchecked_external_call",
}
IMPACTS = {name: name.lower() for name in ("High", "Medium", "Low", "Informational", "Optimization")}
CONFIDENCES = {name: name.lower() for name in ("High", "Medium", "Low")}


def failure_code(message, fallback="analysis_failed"):
    # CryticCompile 的明确异常标识用于区分编译失败；其他错误保留原始日志。
    if "InvalidCompilation" in message or "Invalid solc compilation" in message:
        return "compilation_failed"
    if "Failed to generate IR" in message:
        return "analysis_failed"
    return fallback


def run_process(command, env, timeout, phase, cwd=None):
    """独立进程组保证超时后同时清理 Slither 及其编译器子进程。"""
    try:
        with subprocess.Popen(command, env=env, cwd=cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, start_new_session=True) as process:
            try:
                stdout, stderr = process.communicate(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.communicate()
                raise DetectorError(f"{phase} 超时（{timeout} 秒）", "timeout",
                                    {"phase": phase, "timeout_seconds": timeout}) from exc
            return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    except OSError as exc:
        raise DetectorError(f"{phase} 无法启动：{exc}", "tool_unavailable", {"phase": phase}) from exc


def _location(element, contract, source_path):
    mapping = element.get("source_mapping", {})
    if not isinstance(mapping, dict):
        raise ValueError("source_mapping 必须为对象")
    absolute = mapping.get("filename_absolute")
    if absolute:
        if Path(absolute).resolve() != source_path.resolve():
            return None
    elif not any(mapping.get(key) == "input.sol" for key in ("filename_relative", "filename_short", "filename_used")):
        return None
    source = contract.source.encode("utf-8")
    start, length = mapping.get("start"), mapping.get("length")
    if type(start) is int and type(length) is int:
        if not 0 <= start < start + length <= len(source):
            raise ValueError("源码字节范围无效")
        first = source[:start].count(b"\n") + 1
        last = source[:start + length - 1].count(b"\n") + 1
        snippet = source[start:start + length].decode("utf-8")
    else:
        lines = mapping.get("lines", [])
        source_lines = contract.source.splitlines()
        if not lines or any(type(n) is not int or not 1 <= n <= len(source_lines) for n in lines):
            raise ValueError("缺少有效源码位置")
        first, last = min(lines), max(lines)
        snippet = "\n".join(source_lines[first - 1:last])
    return {"file": contract.file_name, "start_line": first, "end_line": last,
            "snippet": snippet, "description": f"Slither {element.get('type', 'element')}: {element.get('name', '')}"}


def normalize_report(report, contract, source_path):
    """每条原始发现对应一条标准结果；未映射项保留在原始报告和汇总中。"""
    try:
        if not isinstance(report, dict) or type(report.get("success")) is not bool:
            raise ValueError("缺少布尔 success 字段")
        if report["success"] is not True or report.get("error"):
            message = str(report.get("error") or "success=false")
            raise DetectorError(f"Slither 分析失败：{message}", failure_code(message))
        results = report.get("results")
        if not isinstance(results, dict):
            raise ValueError("results 必须为对象")
        raw_findings = results.get("detectors", [])
        if not isinstance(raw_findings, list):
            raise ValueError("detectors 必须为数组")
        findings = []
        ignored = {}
        for raw in raw_findings:
            if not isinstance(raw, dict) or not isinstance(raw.get("check"), str):
                raise ValueError("检测项缺少 check")
            check = raw["check"]
            if check not in CHECK_CATEGORIES:
                ignored[check] = ignored.get(check, 0) + 1
                continue
            if raw.get("impact") not in IMPACTS or raw.get("confidence") not in CONFIDENCES:
                raise ValueError(f"{check} 的风险或置信度无效")
            if not isinstance(raw.get("description"), str) or not raw["description"]:
                raise ValueError(f"{check} 缺少说明")
            elements = raw.get("elements")
            if not isinstance(elements, list) or any(not isinstance(e, dict) for e in elements):
                raise ValueError(f"{check} 的 elements 无效")
            locations = [(element, _location(element, contract, source_path)) for element in elements]
            locations = [(element, location) for element, location in locations if location]
            if not locations:
                raise ValueError(f"{check} 没有可对应输入源码的位置")

            def priority(pair):
                element = pair[0]
                underlying = element.get("additional_fields", {}).get("underlying_type")
                return (0 if underlying in {"external_calls", "external_calls_sending_eth"}
                        else 1 if element.get("type") == "node" else 2)

            locations.sort(key=priority)
            primary = locations[0][1]
            primary["slither_check"] = check
            primary["slither_id"] = raw.get("id")
            if raw.get("reference"):
                primary["reference"] = raw["reference"]
            names = {}
            for element in [locations[0][0], *elements]:
                current = element
                while isinstance(current, dict) and current:
                    if current.get("type") in {"contract", "function"}:
                        names.setdefault(current["type"], current.get("name", ""))
                    current = current.get("type_specific_fields", {}).get("parent")
            findings.append(Finding(
                rule_id=f"SLITHER-{check}", vulnerability_type=CHECK_CATEGORIES[check],
                severity=IMPACTS[raw["impact"]], confidence=CONFIDENCES[raw["confidence"]],
                file=contract.file_name, start_line=primary["start_line"], end_line=primary["end_line"],
                description=raw["description"].replace("input.sol#", f"{contract.file_name}#"),
                evidence=[location for _, location in locations],
                contract=names.get("contract", ""), function=names.get("function", "")))
        return sorted(findings, key=lambda f: (f.start_line, f.rule_id)), {
            "raw_finding_count": len(raw_findings), "ignored_checks": dict(sorted(ignored.items())),
            "ignored_finding_count": sum(ignored.values()), "raw_report": report}
    except (ValueError, TypeError, AttributeError, KeyError) as exc:
        raise DetectorError(f"Slither JSON 格式或源码位置无效：{exc}", "invalid_output") from exc


class SlitherDetector(BaseDetector):
    method = "slither"

    def __init__(self, slither="slither", solc="solc", timeout=60):
        if timeout <= 0:
            raise ValueError("timeout 必须大于零")
        self.slither = slither
        self.solc = solc
        self.timeout = timeout

    def _analyze(self, contract):
        env = dict(os.environ)
        if contract.compiler_version:
            if not re.fullmatch(r"\d+\.\d+\.\d+", contract.compiler_version):
                raise DetectorError("compiler_version 必须是具体版本号", "invalid_input")
            env["SOLC_VERSION"] = contract.compiler_version
        metadata = {"mapping_version": MAPPING_VERSION}
        try:
            for command, key, phase in (([self.solc, "--version"], "compiler_version", "compiler_version"),
                                        ([self.slither, "--version"], "slither_version", "slither_version")):
                probe = run_process(command, env, self.timeout, phase)
                match = re.search(r"\b\d+\.\d+\.\d+\b", probe.stdout)
                if probe.returncode or not match:
                    raise DetectorError(f"{phase} 检查失败：{probe.stderr or probe.stdout}", "tool_unavailable", {"phase": phase})
                metadata[key] = match.group()
                metadata[key + "_output"] = probe.stdout.strip()
            if contract.compiler_version and metadata["compiler_version"] != contract.compiler_version:
                raise DetectorError("实际 solc 版本与请求不一致", "compiler_version_mismatch")
            with tempfile.TemporaryDirectory(prefix="slither-audit-") as directory:
                folder = Path(directory)
                source_path = folder / "input.sol"
                source_path.write_text(contract.source, encoding="utf-8")
                command = [self.slither, "input.sol", "--solc", self.solc, "--json", "report.json"]
                # 官方选项：0.4.x 的单返回值元组在 compact AST 路径会触发 0.11.6 的 IR 断言。
                legacy_ast = metadata["compiler_version"].startswith("0.4.")
                metadata["solc_ast_format"] = "legacy" if legacy_ast else "compact"
                if legacy_ast:
                    command.append("--solc-force-legacy-json")
                run = run_process(command, env, self.timeout, "analysis", cwd=folder)
                metadata.update(return_code=run.returncode, stderr=run.stderr, stdout=run.stdout)
                metadata["phase"] = "analysis"
                report_path = folder / "report.json"
                metadata["report_available"] = report_path.is_file()
                if not report_path.is_file():
                    detail = run.stderr or run.stdout
                    raise DetectorError(f"Slither 未生成 JSON 报告：{detail}", failure_code(detail, "missing_output"))
                try:
                    report = json.loads(report_path.read_text(encoding="utf-8"))
                except (ValueError, UnicodeError) as exc:
                    raise DetectorError(f"Slither JSON 无法解析：{exc}", "invalid_output") from exc
                metadata["raw_report"] = report
                # 0.11.6 默认发现问题时返回 255；JSON success 必须同时为真。
                if run.returncode not in (0, 255):
                    raise DetectorError(f"Slither 非正常退出：{run.returncode}", "tool_failed",
                                        {"raw_report": report})
                findings, details = normalize_report(report, contract, source_path)
                metadata.update(details)
            metadata["warnings"] = ["仅将固定映射中的检测项计入三类目标漏洞；其他项保留在原始报告中。"]
            return findings, metadata
        except DetectorError as exc:
            exc.metadata = {**metadata, **exc.metadata}
            raise
        except OSError as exc:
            raise DetectorError(f"Slither 临时文件操作失败：{exc}", "io_error", metadata) from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--files", type=Path, nargs="+")
    source.add_argument("--dataset-split", choices=("development", "test"))
    parser.add_argument("--compiler-version", help="文件模式使用的已安装 solc 版本")
    parser.add_argument("--timeout", type=float, default=60, help="单次工具调用超时秒数")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout 必须大于零")
    detector = SlitherDetector(timeout=args.timeout)
    report = {"schema_version": "1.0", "generated_at": datetime.now(timezone.utc).isoformat(),
              "method": "slither", "mapping_version": MAPPING_VERSION,
              "check_categories": CHECK_CATEGORIES}
    project = Path(__file__).resolve().parents[2]
    report["implementation_sha256"] = {
        path: hashlib.sha256((project / path).read_bytes()).hexdigest()
        for path in ("backend/models.py", "backend/detectors/base.py", "backend/detectors/slither.py")}
    if args.dataset_split:
        if args.compiler_version:
            parser.error("数据集模式使用各样本记录的编译器，不接受 --compiler-version")
        from backend.services.dataset import DATASET_DIR, load_dataset
        inputs = [AuditInput(s["id"], (DATASET_DIR / s["file"]).read_text(encoding="utf-8"),
                             s["file"], s["compiler"]["version"]) for s in load_dataset(split=args.dataset_split)]
        results = detector.detect_batch(inputs)
        report["split"] = args.dataset_split
    else:
        results = [detector.detect_file(path, args.compiler_version) for path in args.files]
    report["results"] = [result.to_dict() for result in results]
    report["summary"] = {"total": len(results), "success": sum(r.status == "success" for r in results),
                         "error": sum(r.status == "error" for r in results),
                         "findings": sum(len(r.findings) for r in results)}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report["summary"], ensure_ascii=False))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(1 if report["summary"]["error"] else 0)


if __name__ == "__main__":
    main()
