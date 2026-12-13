"""统一审计服务与报告读写。导入既有报告不会运行检测器或调用 API。"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Iterable

from backend.detectors.base import BaseDetector
from backend.models import (AuditInput, AuditResult, CONFIDENCE_LEVELS, DETECTION_METHODS,
                            REPORT_SCHEMA_VERSION, RESULT_STATUSES, SEVERITY_LEVELS,
                            VULNERABILITY_TAXONOMY)


def _summary(results):
    summary = {"total": len(results), "sample_count": len({r.sample_id for r in results}),
               "success": sum(r.status == "success" for r in results),
               "error": sum(r.status == "error" for r in results),
               "findings": sum(len(r.findings) for r in results), "by_method": {}}
    for method in DETECTION_METHODS:
        selected = [r for r in results if r.method == method]
        if selected:
            summary["by_method"][method] = {"total": len(selected),
                "success": sum(r.status == "success" for r in selected),
                "error": sum(r.status == "error" for r in selected),
                "findings": sum(len(r.findings) for r in selected)}
    return summary


def build_report(results: Iterable[AuditResult | dict], metadata: dict | None = None) -> dict:
    normalized = []
    seen = set()
    hashes = {}
    for item in results:
        result = item if isinstance(item, AuditResult) else AuditResult.from_dict(item)
        result.validate()
        key = (result.sample_id, result.method)
        if key in seen:
            raise ValueError(f"同一样本和方法的结果重复：{result.sample_id}/{result.method}")
        seen.add(key)
        source_hash = result.metadata.get("input_sha256")
        if source_hash is not None:
            if not isinstance(source_hash, str) or len(source_hash) != 64 or any(c not in "0123456789abcdef" for c in source_hash):
                raise ValueError(f"输入 SHA256 无效：{result.sample_id}")
            if result.sample_id in hashes and hashes[result.sample_id] != source_hash:
                raise ValueError(f"同一样本在不同方法中使用了不同源码：{result.sample_id}")
            hashes[result.sample_id] = source_hash
        normalized.append(result)
    if not isinstance(metadata, (dict, type(None))):
        raise ValueError("报告 metadata 必须为对象")
    return {"schema_version": REPORT_SCHEMA_VERSION, "report_type": "audit",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "taxonomy": copy.deepcopy(VULNERABILITY_TAXONOMY), "severity_levels": list(SEVERITY_LEVELS),
            "confidence_levels": list(CONFIDENCE_LEVELS), "result_statuses": list(RESULT_STATUSES),
            "results": [r.to_dict() for r in normalized], "summary": _summary(normalized),
            "metadata": copy.deepcopy(metadata or {})}


def audit_contract(contract: AuditInput, detectors: Iterable[BaseDetector]) -> dict:
    """向显式指定的检测器分别传入同一个不可变输入，不共享各自的分析结果。"""
    detectors = list(detectors)
    if not detectors or any(not isinstance(d, BaseDetector) or d.method not in DETECTION_METHODS for d in detectors):
        raise ValueError("必须显式指定至少一个有效检测器")
    if len({d.method for d in detectors}) != len(detectors):
        raise ValueError("同一方法不能重复执行")
    return build_report([detector.detect(contract) for detector in detectors],
                        {"origin": "live_detection", "compiler_version": contract.compiler_version})


def _validate_report(report):
    if not isinstance(report, dict) or report.get("schema_version") != REPORT_SCHEMA_VERSION or report.get("report_type") != "audit":
        raise ValueError("不是受支持的统一审计报告")
    if not isinstance(report.get("results"), list):
        raise ValueError("统一报告必须包含 results 数组")
    checked = build_report(report.get("results", []), report.get("metadata", {}))
    for key in ("summary", "taxonomy", "severity_levels", "confidence_levels", "result_statuses"):
        if report.get(key) != checked[key]:
            raise ValueError(f"统一报告的 {key} 与结果不一致")


def save_report(path: Path, report: dict):
    """验证公共格式后原子写入，不允许非 JSON 数值；不修改旧报告的生成信息。"""
    _validate_report(report)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def load_report(path: Path) -> dict:
    def reject_constant(value):
        raise ValueError("统一报告不允许 NaN/Infinity")
    report = json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=reject_constant)
    _validate_report(report)
    return report


def import_reports(paths: Iterable[Path]) -> dict:
    results = []
    sources = []
    for path in paths:
        path = Path(path)
        raw_bytes = path.read_bytes()
        report = json.loads(raw_bytes)
        if not isinstance(report, dict) or report.get("schema_version") != REPORT_SCHEMA_VERSION:
            raise ValueError(f"报告版本或根对象无效：{path}")
        if report.get("complete") is False:
            raise ValueError(f"报告尚未完成：{path}")
        if not isinstance(report.get("results"), list):
            raise ValueError(f"报告缺少 results 数组：{path}")
        imported = [AuditResult.from_dict(item) for item in report["results"]]
        if report.get("method") is not None and any(r.method != report["method"] for r in imported):
            raise ValueError(f"顶层 method 与样本结果不一致：{path}")
        actual = _summary(imported)
        for key in ("total", "success", "error", "findings"):
            if key in report.get("summary", {}) and report["summary"][key] != actual[key]:
                raise ValueError(f"源报告 {key} 汇总不一致：{path}")
        results.extend(imported)
        # 保留原始试验配置和实现哈希；导入不冒充一次新的模型/工具运行。
        sources.append({"file": str(path), "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                        "original_header": {key: value for key, value in report.items() if key != "results"}})
    return build_report(results, {"origin": "existing_reports", "new_detector_invocations": 0,
                                  "source_reports": sources})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, nargs="+", required=True, help="既有 rules/slither/llm JSON 报告")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if any(path.resolve() == args.output.resolve() for path in args.reports):
        parser.error("输出路径不能覆盖输入报告")
    try:
        report = import_reports(args.reports)
        save_report(args.output, report)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
