# 3.5 统一审计结果

公共输入和结果在 `backend/models.py`，公共检测器接口在 `backend/detectors/base.py`，统一服务及报告读写在 `backend/services/audit.py`。
规则、Slither 和 LLM 分别执行各自方法，共用数据结构；不融合结果、不计算实验评价指标。

## 公共接口

| 对象/接口 | 约定 |
| --- | --- |
| AuditInput | 样本 ID、完整源码、文件名、编译器版本；不可变对象 |
| BaseDetector.detect | 接收 AuditInput，返回 AuditResult |
| BaseDetector.detect_file | 读取单个文件并检测，读取失败返回明确 error 状态 |
| BaseDetector.detect_batch | 逐份调用 detect，已识别的单份失败不阻断后续输入 |
| audit_contract | 向显式指定的检测器分别传入同一个输入，生成统一报告 |
| build_report | 将多个已有 AuditResult 或标准结果字典组织为统一报告 |
| save_report / load_report | 校验并原子保存、读取统一 JSON 报告 |

共同分类常量、风险/置信度等级、方法和状态定义在公共模型中。各检测器的原生检测项到类别的映射仍由对应适配器负责。

```python
from pathlib import Path
from backend.models import AuditInput
from backend.detectors.rules import RuleDetector
from backend.detectors.slither import SlitherDetector
from backend.services.audit import audit_contract, save_report

contract = AuditInput("example", source_code, "Example.sol", "0.4.24")
report = audit_contract(contract, [RuleDetector(), SlitherDetector()])
save_report(Path("/tmp/audit.json"), report)
```

调用方显式选择方法；需要实时 LLM 分析时，传入已配置的 LLMDetector，并按原接口管理其 close 生命周期。

## 标准字段

每条 `AuditResult` 包含：

- `sample_id`、`method`：方法限定为 rules/slither/llm。
- `status`：success/error；error 必须带非空错误说明，失败记录不能同时声称有有效漏洞结果。
- `elapsed_seconds`：非负有限秒数，保留各方法真实执行耗时；历史导入不重新计时。
- `findings`：标准漏洞数组；成功且数组为空表示该方法未发现目标问题，不能理解成已证明安全。
- `error`：成功时为 null，失败时说明原因。
- `metadata`：输入哈希、方法原始数据、工具/模型版本、错误类型、API 用量与费用等扩展信息。

每条 `Finding` 包含规则 ID、漏洞类型、风险、置信度、文件、起止行号、说明、证据及可选合约/函数名和修复建议。
证据包含文件、从 1 开始的有序行号、源码片段和说明；允许保留检测器原生证据字段。

| 漏洞类型 | 中文 | 当前分类参考 |
| --- | --- | --- |
| reentrancy | 重入漏洞 | SWC-107 |
| access_control | 访问控制漏洞 | SWC-105/106/115 |
| unchecked_external_call | 未检查外部调用 | SWC-104 |

风险统一为 high/medium/low/informational/optimization，置信度为 high/medium/low。
公共校验检查字段、枚举、状态、时间和位置格式；代码片段是否对应源码由检测器自己的位置/证据逻辑负责，公共格式校验不证明漏洞判断正确。
检测器返回不符合公共模型的内容时，公共接口会返回 `invalid_detector_output`，而不是静默当作无漏洞。

## 历史报告导入与验收

在项目根目录运行以下命令。只读取既有结果，不运行检测器、不读取密钥、不调用 LLM API：

```bash
docker compose -f docker/compose.yml exec backend python -m backend.services.audit --reports experiments/results/rules-development.json experiments/results/slither-development.json experiments/results/llm-development.json --output experiments/results/audit-development.json
```

当前统一报告包含 12 个样本、36 条方法执行记录，全部执行成功；方法发现共 31 条：rules 10、Slither 11、LLM 10。
这里的 31 是三种方法发现条数之和，不代表 31 个独立漏洞，也不是 Precision/Recall 等评价指标。

统一顶层格式为 `schema_version=1.0`、`report_type=audit`，包含 generated_at、taxonomy、等级定义、results、summary 和 metadata。
`summary.by_method` 仅展示执行及发现数量，不进行指标匹配或结论排名。

历史导入规则：

- 保留各条结果的耗时、错误、证据、原始响应和费用。旧版缺省的 recommendation 等可选字段补空字符串。
- 原文件路径、文件 SHA256、原始生成时间、实现哈希及所有原始顶层配置保存在 `metadata.source_reports`。
- 新包装的生成时间只表示整理报告的时间，不表示重新运行工具或模型；`new_detector_invocations=0` 明确标记未新执行检测。
- 有输入哈希时交叉核对同一样本的源码，拒绝同一 ID 对应不同源码；不伪造缺失哈希。
- 拒绝重复“样本 ID + 方法”、未完成的源报告、无效版本、方法矛盾及不一致汇总。
- 原文件保持不变，CLI 禁止用输出路径覆盖源报告；JSON 保存采用临时文件替换，拒绝 NaN/Infinity。

公共模型或检测器源码升级后，旧方法 CLI 的 `--resume` 可能因实现哈希不匹配而拒绝复用。历史数据应通过上述离线导入方式查看，不改写原始哈希来冒充新运行。
新的真实实验应使用新输出文件，费用和时间按新运行记录；这不属于本次格式整理的动作。

## 2026-12-04 验证记录

- 18 项公共模型/报告服务测试通过，连同原有 98 项，共 **116 项测试通过**。
- 真实规则与 Slither 公共服务调用成功，统一报告保存/读取往返验证通过。
- 三份真实历史开发集报告全部导入成功，36 条结果逐条通过公共模型校验，原始文件保持不变。
- 验证覆盖错误与无告警的区别、非法分类/行号/耗时、不同源码哈希、重复方法、失败隔离、原子保存及旧报告兼容。
- 本阶段没有新增 LLM 请求，没有运行测试集，也没有启动 3.6 的实验执行、指标计算和绘图。

目前 Web API 仍只有健康检查；本节交付的是公共 Python 服务和 JSON 报告格式。
