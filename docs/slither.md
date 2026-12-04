# 3.3 Slither 静态分析

适配器通过 Slither CLI 独立执行分析，复用 `AuditInput`、`Finding`、`AuditResult` 和 `BaseDetector`。
当前 Slither 版本为项目固定的 **0.11.6**，类别映射版本为 **0.1.0**。
规则检测器、LLM 和真实标签不参与 Slither 的检测流程。

## 使用

在 `SmartContract-Audit` 项目根目录执行。先按根 README 启动容器，并按数据集说明安装历史编译器和 ARM64 QEMU 环境。

```bash
# 开发集批量检测；按样本记录选择编译器
docker compose -f docker/compose.yml exec -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu backend python -m backend.detectors.slither --dataset-split development --output experiments/results/slither-development.json

# 单份或多份自包含合约
docker compose -f docker/compose.yml exec -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu backend python -m backend.detectors.slither --files datasets/contracts/etherscan_simple_wallet/0x610495793564aed0f9c7fc48dc4c7c9151d34fd6.audit.sol --compiler-version 0.4.24 --output /tmp/slither-single.json

# 单次工具调用超时可通过 --timeout 指定，默认 60 秒
docker compose -f docker/compose.yml exec -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu backend python -m unittest discover -s tests -v
```

当前开发集预期汇总：`{"total":12,"success":12,"error":0,"findings":11}`。
没有 `--output` 时输出完整 JSON；指定输出文件时保存完整报告，终端打印汇总。
CLI 全部成功返回 0，任何样本执行失败返回 1，同时保留其他样本结果。
`--dataset-split test` 留待正式评估；本阶段未运行数据集测试集的检测。

Python 调用：

```python
from backend.detectors.slither import SlitherDetector
from backend.models import AuditInput

result = SlitherDetector(timeout=60).detect(AuditInput(
    sample_id="example",
    source=source_code,
    file_name="Example.sol",
    compiler_version="0.4.24",
))
report = result.to_dict()
```

每份输入复制到独立临时目录的 `input.sol`，不覆盖原始文件；结束或失败后清理临时目录。
支持当前数据集的自包含单文件。带 import 的项目尚未实现依赖打包接口，依赖解析失败会报告错误。
`SOLC_VERSION` 只设置在子进程环境，不切换全局编译器，也不自动下载新版本。

## 固定类别映射

运行 Slither 默认检测器集合，保留全部原始报告；以下 8 个检测项转换为本项目三类目标漏洞。
映射按检测项的含义预先确定，不依据样本 ID、文件名或 ground_truth。

| Slither check | 本项目类别 |
| --- | --- |
| reentrancy-eth | reentrancy |
| reentrancy-no-eth | reentrancy |
| arbitrary-send-eth | access_control |
| suicidal | access_control |
| tx-origin | access_control |
| unprotected-upgrade | access_control |
| unchecked-lowlevel | unchecked_external_call |
| unchecked-send | unchecked_external_call |

`High/Medium/Low` 风险和置信度统一为小写。每条标准结果保留 `SLITHER-<check>` 规则编号、原始说明、原始 ID、参考链接及源码证据。
定位优先选重入外部调用节点，其次普通语句节点，再使用函数/其他上下文；全部可用上下文均保留在 evidence。
位置依据 UTF-8 字节范围转换为行号；缺少字节范围时才使用工具提供的行号。结果中的文件路径映射回调用方传入的文件名。

命名建议、编译器版本提示、ERC20 返回值、良性/事件重入及其他未映射项，保存在 `metadata.raw_report` 和 `metadata.ignored_checks`，不会静默丢弃，也不计入三类目标告警。
本映射不是 Slither 全部安全能力的分类；需要扩大研究范围时，应修订映射版本后重新运行。
同一类别可能有多个原始检测项；报告条数不等于独立漏洞数，后续按“合约 × 类别”评估时再统一匹配。

## 执行状态和兼容性

- `status=success` 表示工具完成分析，`findings=[]` 仅表示当前映射范围内没有发现。
- Slither 默认发现问题可返回 **255**。适配器结合 JSON `success/error` 和退出码判断；255 不直接等同失败。
- 错误在 `error` 中说明，并在 `metadata.error_type` 中区分：编译失败、工具不可用、版本不符、超时、分析失败、缺少报告、输出格式错误等。
- 编译失败依据 CryticCompile 的明确异常标识分类；无法确认的错误保留原始日志，不推断为无漏洞。
- 原始 JSON 在 `metadata.raw_report`；没有生成 JSON 时标记 `report_available=false`，保留 stdout/stderr 和返回码。
- 每个工具调用使用独立进程组，超时后同时终止工具和其编译器子进程。`--timeout` 作用于每次版本查询和分析调用，整体耗时包含这些步骤。

**Solidity 0.4.x 固定使用 `--solc-force-legacy-json`，其他版本使用默认 compact AST。**
实测 SCA-017 在 0.4.24 的默认 AST 路径中触发 Slither 的单返回值元组 IR 断言；官方 legacy AST 选项可以正常完成分析。
该设置按编译器版本统一选择，记录在 `metadata.solc_ast_format`，没有改写源码、pragma、编译器版本或工具源码。
已验证旧版 0.4.24/0.4.25 与现代 0.8.31；默认全局 solc 版本保持原配置。

## 2026-12-04 实际验证

- 26 项 Slither 协议/集成测试通过；连同已有 45 项数据集和规则测试，共 **71 项通过**。
- 测试覆盖真实正负合约、旧版/现代元组调用、权限检查、重入和 CEI、退出码 255、编译错误后继续处理、超时、无效输出、类别映射及中文位置。
- 实际文件 CLI 验证包含中文/空格路径、同名不同目录文件、成功/失败混合输入，以及返回码 1 的行为。
- 12 份开发集全部完成检测，得到 11 条目标范围发现；JSON 报告在 `experiments/results/slither-development.json`。
- 报告记录输入及实现文件 SHA256、实际工具/编译器版本、AST 格式、耗时、原始日志和完整 JSON。

当前标签下的已知差异，保留用于后续误报漏报分析：

| 样本 | 观察 |
| --- | --- |
| SCA-003 | 无权限新增 owner 的访问控制漏洞没有被当前 Slither 检测结果覆盖 |
| SCA-011 | 不可达 selfdestruct 分支被报告为 suicidal，属于误报 |
| SCA-017 | 正确报告重入，同时额外报告 arbitrary-send-eth，与当前访问控制阴性标签不一致 |

这些是开发阶段观察，不是三种方法的正式对照结论。分析成功、无告警和漏洞利用验证是不同状态。

## GitHub 参考

- [Slither 官方 JSON 输出文档](https://github.com/crytic/slither/wiki/JSON-output)：结果字段、元素上下文和源码字节映射。
- [Slither 官方检测器说明](https://github.com/crytic/slither/wiki/Detector-Documentation)：检测项的风险、置信度及适用范围。
- [SmartBugs 的 Slither 0.11.6 解析器](https://github.com/smartbugs/smartbugs/blob/a246003622775c730d5522429d8fed8846406e17/tools/slither-0.11.6/parser.py)：参考原始结果解析与退出码处理的组织方式；本适配器独立实现，不引入 SmartBugs 运行框架。
