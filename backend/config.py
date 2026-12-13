"""LLM 配置；CLI 读取挂载的 .env，密钥不进入公共配置或报告。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import dotenv_values


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class LLMConfig:
    api_key: str = field(default="", repr=False)
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    thinking: bool = True
    reasoning_effort: str = "high"
    max_tokens: int | None = None
    timeout: float = 120
    max_attempts: int = 2
    retry_delay: float = 1
    max_input_bytes: int = 200000

    def public(self):
        return {key: value for key, value in asdict(self).items() if key != "api_key"}

    def validate(self):
        if not self.api_key.strip():
            raise ValueError("请在本地 .env 配置 LLM_API_KEY")
        url = urlparse(self.base_url)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError("LLM_BASE_URL 必须是无账号、查询参数和片段的 HTTPS 地址")
        if not self.model.strip():
            raise ValueError("LLM_MODEL 不能为空")
        if self.reasoning_effort not in {"low", "high", "max"}:
            raise ValueError("LLM_REASONING_EFFORT 必须是 low/high/max")
        if self.max_tokens is not None:
            if type(self.max_tokens) is not int or self.max_tokens <= 0:
                raise ValueError("max_tokens 必须是正整数")
            if self.max_tokens > 393216:
                raise ValueError("max_tokens 超过当前 DeepSeek 输出上限")
        for name in ("max_attempts", "max_input_bytes"):
            if type(getattr(self, name)) is not int or getattr(self, name) <= 0:
                raise ValueError(f"{name} 必须是正整数")
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError("timeout 必须是正数")
        if not math.isfinite(self.retry_delay) or self.retry_delay < 0:
            raise ValueError("retry_delay 必须为非负数")


def load_llm_config(env_file: Path | None = PROJECT_ROOT / ".env") -> LLMConfig:
    # 项目 CLI 明确以本地文件为准，避免已有容器仍持有旧的 env_file 值。
    values = dict(os.environ)
    if env_file is not None:
        values.update({key: value for key, value in dotenv_values(env_file).items() if value is not None})
    options = {}
    raw_max_tokens = values.get("LLM_MAX_TOKENS", "").strip()
    if raw_max_tokens and raw_max_tokens.lower() not in {"none", "null"}:
        try:
            options["max_tokens"] = int(raw_max_tokens)
        except ValueError as exc:
            raise ValueError("LLM_MAX_TOKENS 数字配置无效") from exc
    else:
        options["max_tokens"] = None
    for name, converter, default in (("TIMEOUT", float, 120),
                                     ("MAX_ATTEMPTS", int, 2), ("RETRY_DELAY", float, 1),
                                     ("MAX_INPUT_BYTES", int, 200000)):
        try:
            options[name.lower()] = converter(values.get("LLM_" + name, str(default)))
        except ValueError as exc:
            raise ValueError(f"LLM_{name} 数字配置无效") from exc
    thinking = values.get("LLM_THINKING", "enabled")
    if thinking not in {"enabled", "disabled"}:
        raise ValueError("LLM_THINKING 必须为 enabled/disabled")
    return LLMConfig(api_key=values.get("LLM_API_KEY", ""),
                     base_url=values.get("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/"),
                     model=values.get("LLM_MODEL", "deepseek-flash"), thinking=thinking == "enabled",
                     reasoning_effort=values.get("LLM_REASONING_EFFORT", "high"), **options)
