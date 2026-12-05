"""三种检测器共用的输入、漏洞结果及执行报告。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math


REPORT_SCHEMA_VERSION = "1.0"
BASELINE_METHODS = ("rules", "slither", "llm")
DETECTION_METHODS = (*BASELINE_METHODS, "collaborative")
VULNERABILITY_TYPES = ("reentrancy", "access_control", "unchecked_external_call")
SEVERITY_LEVELS = ("high", "medium", "low", "informational", "optimization")
CONFIDENCE_LEVELS = ("high", "medium", "low")
RESULT_STATUSES = ("success", "error")
VULNERABILITY_TAXONOMY = {
    "reentrancy": {"label": "重入漏洞", "swc_ids": ["SWC-107"]},
    "access_control": {"label": "访问控制漏洞", "swc_ids": ["SWC-105", "SWC-106", "SWC-115"]},
    "unchecked_external_call": {"label": "未检查外部调用", "swc_ids": ["SWC-104"]},
}


def _text(value, name, allow_empty=False):
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise ValueError(f"{name} 必须是{'可为空的' if allow_empty else '非空'}字符串")


def _lines(start, end):
    if type(start) is not int or type(end) is not int or not 1 <= start <= end:
        raise ValueError("代码行号必须是从 1 开始且有序的整数")


@dataclass(frozen=True)
class AuditInput:
    sample_id: str
    source: str
    file_name: str = "input.sol"
    compiler_version: str | None = None


@dataclass
class Finding:
    rule_id: str
    vulnerability_type: str
    severity: str
    confidence: str
    file: str
    start_line: int
    end_line: int
    description: str
    evidence: list[dict]
    contract: str = ""
    function: str = ""
    recommendation: str = ""

    def validate(self):
        for name in ("rule_id", "file", "description"):
            _text(getattr(self, name), name)
        for name in ("contract", "function", "recommendation"):
            _text(getattr(self, name), name, allow_empty=True)
        if self.vulnerability_type not in VULNERABILITY_TYPES:
            raise ValueError("漏洞类别不属于统一分类")
        if self.severity not in SEVERITY_LEVELS or self.confidence not in CONFIDENCE_LEVELS:
            raise ValueError("风险或置信度不属于统一等级")
        _lines(self.start_line, self.end_line)
        if not isinstance(self.evidence, list) or not self.evidence:
            raise ValueError("漏洞结果必须包含源码证据")
        for evidence in self.evidence:
            if not isinstance(evidence, dict):
                raise ValueError("证据必须为对象")
            for name in ("file", "snippet", "description"):
                _text(evidence.get(name), f"evidence.{name}")
            _lines(evidence.get("start_line"), evidence.get("end_line"))


@dataclass
class AuditResult:
    sample_id: str
    method: str
    status: str
    elapsed_seconds: float
    findings: list[Finding] = field(default_factory=list)
    error: str | None = None
    metadata: dict = field(default_factory=dict)

    def validate(self):
        _text(self.sample_id, "sample_id")
        if self.method not in DETECTION_METHODS or self.status not in RESULT_STATUSES:
            raise ValueError("检测方法或执行状态无效")
        if type(self.elapsed_seconds) not in (int, float) or not math.isfinite(self.elapsed_seconds) or self.elapsed_seconds < 0:
            raise ValueError("elapsed_seconds 必须是非负有限数")
        if not isinstance(self.metadata, dict) or not isinstance(self.findings, list):
            raise ValueError("metadata 必须为对象，findings 必须为数组")
        if self.status == "success" and self.error is not None:
            raise ValueError("成功结果的 error 必须为 null")
        if self.status == "error":
            _text(self.error, "error")
            if self.findings:
                raise ValueError("执行失败不能同时声明有效漏洞结果")
        for finding in self.findings:
            if not isinstance(finding, Finding):
                raise ValueError("findings 必须使用统一 Finding 类型")
            finding.validate()

    def to_dict(self) -> dict:
        self.validate()
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict) -> AuditResult:
        """读取既有标准结果；旧报告缺省的 recommendation 等可选字段使用默认值。"""
        if not isinstance(value, dict) or not isinstance(value.get("findings"), list):
            raise ValueError("审计结果必须包含 findings 数组")
        try:
            result = cls(**{**value, "findings": [Finding(**finding) for finding in value["findings"]]})
        except TypeError as exc:
            raise ValueError("审计结果字段与公共模型不一致") from exc
        result.validate()
        return result
