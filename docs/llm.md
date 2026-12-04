# 3.4 LLM 智能合约审计

当前通过官方 DeepSeek API 接入 `deepseek-flash`，使用项目已有 OpenAI 兼容 SDK。
Prompt 版本为 `1.0.0`，默认推理模式 enabled、强度 high、输出预算 8192 Token。
模型仅接收完整带行号的代码和编译器版本，不接收样本 ID、文件名、真实标签及规则/Slither 结果。

## 配置与运行

在项目根目录的本地 `.env` 中配置密钥和服务，完整选项见 `.env.example`：

```dotenv
LLM_API_KEY=在本地填写
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-flash
LLM_THINKING=enabled
LLM_REASONING_EFFORT=high
LLM_MAX_TOKENS=8192
LLM_TIMEOUT=120
LLM_MAX_ATTEMPTS=2
```

CLI 默认读取挂载的项目 `.env`，文件值优先于容器启动时的旧环境值，修改这些配置后不需要重建容器。
可用 `--env-file` 指定其他配置文件。密钥不进入公开配置、请求哈希或报告；本地文件由 Git 忽略。
LLM 检测不需要本地 solc/QEMU；整个项目的回归测试仍需要先前准备的编译环境。

```bash
# 离线验收历史结果；兼容公共格式升级后的旧报告，不请求 API
docker compose -f docker/compose.yml exec backend python -m backend.services.audit --reports experiments/results/llm-development.json --output experiments/results/llm-development-unified.json

# 发起一轮新的真实检测，会消耗 API 额度；保存到新的报告文件
docker compose -f docker/compose.yml exec backend python -m backend.detectors.llm --dataset-split development --output experiments/results/llm-development-new.json

# 单份自包含合约，编译器版本作为模型分析上下文
docker compose -f docker/compose.yml exec backend python -m backend.detectors.llm --files datasets/contracts/etherscan_simple_wallet/0x610495793564aed0f9c7fc48dc4c7c9151d34fd6.audit.sol --compiler-version 0.4.24 --output /tmp/llm-single.json

# 自动测试不调用真实 LLM API，不消耗 API 额度
docker compose -f docker/compose.yml exec -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu backend python -m unittest discover -s tests -v
```

全部成功时退出码为 0，有样本失败时为 1。每完成一份输入就原子保存报告，终端显示进度。
同一源码版本下可给 LLM CLI 添加 `--resume`：检查输入清单、公共参数、Prompt 和实现文件哈希，一致才复用；已有失败结果也保留，不能据此声称重新检测成功。公共格式升级后的历史报告使用 3.5 的离线导入服务，不改写原始哈希。
恢复动作是重用原始试验记录，原始调用时间、耗时和费用不会变成一次新实验的记录。
进程在请求中途被中断时，该请求可能已经计费但未取得用量；恢复未记录的样本可能再次请求，这部分应以供应商账单为准。

Python 接口：

```python
from backend.config import load_llm_config
from backend.detectors.llm import LLMDetector
from backend.models import AuditInput

detector = LLMDetector(load_llm_config())
try:
    result = detector.detect(AuditInput("example", source_code, "Example.sol", "0.4.24"))
    report = result.to_dict()
finally:
    detector.close()
```

## 输出与校验

模型必须输出仅包含 `findings` 数组的 JSON。每项包含三类之一的漏洞类别、风险、置信度、起止行号、引用代码、原因和修复建议。
本地验证类别、字段类型、行号和引用片段，缩进/空白行可以不同，引用中的真实代码必须存在于指定行范围。
标准化的 evidence 使用实际源码范围，另保留模型原始引用；`Finding.recommendation` 保存具体修复建议，其他检测器缺省为空字符串。
任何一项格式/证据校验失败都会使本次响应失败，不能丢掉无效发现后返回“无漏洞”。
有效的 `{"findings":[]}` 表示模型在目标范围内未发现问题，不代表合约已经证明安全。
引用校验只证明代码位置一致，不证明漏洞机制成立；修复建议未自动生成完整补丁，也未执行 Foundry 验证。

输出截断、拒答、空内容、无效 JSON、鉴权失败、余额不足、限流、网络错误及超时均有明确错误状态。
完整请求超过默认 200000 字节预算时会直接报错，源码不会静默截断。
SDK 自动重试关闭；适配器对暂时性错误和无效/空响应最多尝试两次，鉴权失败、余额不足、截断和拒答不自动重试。
全部尝试的响应、耗时、返回模型、fingerprint、结束原因和用量均保存在 `metadata.attempts`，包括失败的已付费响应。
推理模式下不设置无效的 temperature 参数，也不提供网络搜索、工具调用或其他检测器信息。

## 用量与费用

报告保留供应商原始 usage，包括输入、输出、缓存和推理 Token 字段；推理 Token 已包含在输出计费量中，不重复相加。
使用 2026-12-04 官方峰谷价快照，给出美元估算区间，不自动猜测节假日与实际账单时段：

| 模型 | 缓存命中输入 | 未命中输入 | 输出 |
| --- | --- | --- | --- |
| deepseek-flash | $0.003–0.006 / 百万 Token | $0.15–0.30 | $0.60–1.20 |
| deepseek-v4-pro | $0.022–0.044 / 百万 Token | $0.66–1.32 | $1.98–3.96 |

缓存拆分缺失时扩大估算区间。未知模型/服务商、无用量响应或不一致用量不填零费用，而是记录未知。
汇总字段 `known_cost_lower_usd/known_cost_upper_usd` 仅包含可估算的尝试；`unknown_cost_attempts>0` 时不能把已知上限当作整轮总费用上限。
每次重试也计入尝试数及费用；重试前的有效用量不会被最终成功响应覆盖。
价格可能变化，后续正式实验应核对价目并更新快照。当前金额是估算，真实扣费以 DeepSeek 账单为准。

## 2026-12-04 实际验证

- 官方模型列表接口鉴权成功，确认 `deepseek-flash` 可用。
- 27 项 LLM 离线测试通过，连同原有 71 项，共 **98 项测试通过**；测试未使用真实密钥发起 LLM 请求。
- 单份真实验证：1 次 API 请求，成功发现未检查低级调用，并返回修复建议，结果见 `experiments/results/llm-smoke.json`。
- 开发集：12/12 成功、10 条发现、12 次 API 请求、没有重试；未运行数据集测试集。
- 开发集使用量：输入 9173 Token、输出 20968 Token；用量完整，估算费用 **$0.013091214–$0.026182428**。
- 本阶段单份验证与开发集共 13 次真实请求，估算合计 **$0.015132114–$0.030264228**。
- 使用真实报告验证 `--resume`：12 份结果全部复用，禁止构造 API 客户端的检查通过，没有新增请求。

开发集主要结果在 `experiments/results/llm-development.json`，含输入/实现哈希、Prompt 哈希、公共参数与原始响应。
本次有一处与当前标签不一致：SCA-004 被报告为已有 owner 可覆盖 root/其他 owner 的父级关系，随后删除这些角色。
该结论涉及额外权限层级场景，暂保留为待独立复核的标签争议；没有根据模型输出改写标签，也未直接断言为已验证漏洞或误报。
报告条数不等于独立漏洞数，本阶段观察不能代替正式对照实验结论。

服务端返回的模型名为滚动别名 `deepseek-flash`；报告记录返回模型、fingerprint 与调用时间，但不能保证未来服务端版本和模型输出完全不变。

## 官方参考

- [模型、价格与峰谷计费](https://api-docs.deepseek.com/quick_start/pricing/)
- [JSON 输出及空白内容说明](https://api-docs.deepseek.com/guides/json_mode/)
- [推理模式和参数支持](https://api-docs.deepseek.com/guides/thinking_mode/)
- [Chat Completions 返回字段与用量](https://api-docs.deepseek.com/api/create-chat-completion/)
