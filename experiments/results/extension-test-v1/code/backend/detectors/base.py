"""独立检测器的最小接口与批处理；不依赖真实标签。"""

from __future__ import annotations

from abc import ABC, abstractmethod
import hashlib
from pathlib import Path
import time
from typing import Iterable

from backend.models import AuditInput, AuditResult, Finding


class DetectorError(Exception):
    """可预期的输入、编译或检测工具运行错误。"""

    def __init__(self, message: str, code: str = "detector_error", metadata: dict | None = None):
        super().__init__(message)
        self.code = code
        self.metadata = metadata or {}


class BaseDetector(ABC):
    method: str

    @abstractmethod
    def _analyze(self, contract: AuditInput) -> tuple[list[Finding], dict]:
        raise NotImplementedError

    def detect(self, contract: AuditInput) -> AuditResult:
        started = time.perf_counter()
        metadata = {"input_sha256": hashlib.sha256(contract.source.encode("utf-8")).hexdigest()}
        try:
            if not contract.source.strip():
                raise DetectorError("合约源码为空")
            findings, details = self._analyze(contract)
            if not isinstance(details, dict):
                raise DetectorError("检测器元数据必须为对象", "invalid_detector_output")
            metadata.update(details)
            try:
                result = AuditResult(contract.sample_id, self.method, "success", time.perf_counter() - started,
                                     findings=findings, metadata=metadata)
                result.validate()
            except ValueError as exc:
                raise DetectorError(f"检测器结果格式无效：{exc}", "invalid_detector_output") from exc
            return result
        except DetectorError as exc:
            metadata.update(exc.metadata)
            metadata["error_type"] = exc.code
            return AuditResult(contract.sample_id, self.method, "error", time.perf_counter() - started,
                               error=str(exc), metadata=metadata)

    def detect_batch(self, contracts: Iterable[AuditInput]) -> list[AuditResult]:
        return [self.detect(contract) for contract in contracts]

    def detect_file(self, path: Path, compiler_version: str | None = None) -> AuditResult:
        path = Path(path)
        started = time.perf_counter()
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            return AuditResult(str(path), self.method, "error", time.perf_counter() - started,
                               error=f"读取文件失败：{exc}", metadata={"error_type": "io_error"})
        return self.detect(AuditInput(str(path), source, str(path), compiler_version))
