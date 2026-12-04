# 3.7 漏洞修复验证

本阶段已完成三类教学案例、修复版本、12 个 Foundry 测试以及统一执行/报告脚本，并于 2026-12-04 在 Docker ARM64 容器中完成真实编译和验证：**12 项通过、0 失败、0 跳过**。报告位于 `experiments/results/repair-validation-v1/`。

实际环境为 Forge 1.10.1、Solidity 0.8.31、Python 3.11.14，验证命令返回码为 0，编译及测试进程耗时约 0.63 秒。三类原始漏洞均成功复现，对应修复版阻断了测试中的攻击，正常功能及异常付款回滚/重试均通过。完整逐项结果见 [真实验证报告](../experiments/results/repair-validation-v1/report.md)。

## 案例范围与修复思路

案例位于 `validation/src/vulnerable/`、`validation/src/fixed/`。均使用 Solidity 0.8.31，EVM 目标 paris，关闭优化，不依赖外部网络或链上状态。

| 类别 | 相关公开样本 | 教学案例 | 修复方式 |
| --- | --- | --- | --- |
| 重入 | SCA-001 SimpleDAO | ReentrancyVault / ReentrancyVaultFixed | 提款前先扣减 credit，采用 Checks-Effects-Interactions |
| 访问控制 | SCA-007 Wallet | InitializableWallet / InitializableWalletFixed | 部署时固定 creator，拒绝后续初始化，保留资金迁移权限检查 |
| 未检查外部调用 | SCA-014 低级 call 示例 | UncheckedPayout / UncheckedPayoutFixed | 检查调用返回值，失败时回滚付款标记，允许重试 |

这些合约是基于公开样本漏洞机制的最小移植，**不是数据集原文件，也不是已经验证过的原合约补丁**。数据集及 3.6 冻结结果不变。重入原始版使用局部 `unchecked` 保留旧 Solidity 的减法语义，否则 0.8 的自动检查可能使嵌套提款回滚、掩盖原机制；该语义迁移不是生产合约建议。访问控制修复面向直接部署的合约，不适用于需要代理初始化的架构。付款案例增加 `paid` 状态，用于观察调用失败后的状态错误。

## 12 项测试设计

测试在 `validation/test/RepairValidation.t.sol`。每个案例分别部署全新合约，包含原始漏洞复现、同类攻击回归、正常功能和异常付款/重试检查。只声明实际使用的官方 cheatcode，不下载 forge-std。

| 套件 | 测试 | 预期断言 |
| --- | --- | --- |
| ReentrancyRepairTest | testOriginalAttack | 攻击者投入 1 ETH，通过嵌套提款获得 4 ETH，资金池被清空，受害者账面债权仍为 3 ETH |
| ReentrancyRepairTest | testFixedBlocksAttack | 嵌套提款失败，首次合法提款仍成功，受害者的 3 ETH 和债权保留 |
| ReentrancyRepairTest | testFixedNormalFlow | 普通用户存入 2 ETH、提出 1 ETH，到账金额和剩余 credit 正确 |
| ReentrancyRepairTest | testFixedFailedPaymentRollback | 拒收付款导致 payment failed，credit 和资金回滚，允许之后成功提款 |
| AccessControlRepairTest | testOriginalAttack | 攻击者覆盖 creator 后转走 3 ETH |
| AccessControlRepairTest | testFixedBlocksAttack | 再初始化因 already initialized 失败，越权迁移因 not creator 失败，角色和资金不变 |
| AccessControlRepairTest | testFixedNormalFlow | 合法 creator 可迁移 2 ETH，接收方到账正确 |
| AccessControlRepairTest | testFixedFailedPaymentRollback | 接收方拒收时回滚，creator 不变，之后可成功迁移 |
| UncheckedCallRepairTest | testOriginalAttack | 接收方拒收，但原始版 paid 为 true，资金仍滞留合约 |
| UncheckedCallRepairTest | testFixedBlocksAttack | 拒收导致 payment failed，paid 保持 false，资金未丢失 |
| UncheckedCallRepairTest | testFixedNormalFlow | 正常支付 1 ETH，paid 为 true，重复支付因 already paid 失败 |
| UncheckedCallRepairTest | testFixedRetryAfterFailure | 第一次付款失败回滚；接收方恢复后重试成功 |

所有测试都应通过：原始版的 `testOriginalAttack` 通过，含义是**漏洞成功复现**，不是原始版安全。修复版测试通过，只能说明这些具体场景满足断言，不能证明所有漏洞均已消除。

## 重跑验收命令

在项目根目录，使用现有 Docker 后端容器运行：

```bash
docker compose -f docker/compose.yml start backend
docker compose -f docker/compose.yml exec -T backend python validation/verify.py --output experiments/results/repair-validation-v2
```

脚本在子进程中设置 `SOLC_VERSION=0.8.31`，通过 `/usr/local/bin/solc` 使用已安装编译器；不会切换容器全局编译器。Forge 使用 `--offline`，无需安装旧编译器、QEMU 或连接 DeepSeek，不产生 LLM API 费用。若需要定位失败原因，可单独运行详细追踪：

```bash
docker compose -f docker/compose.yml exec -T -e SOLC_VERSION=0.8.31 -w /app/validation backend forge test --use /usr/local/bin/solc --offline -vvvv
```

第一次输出目录须不存在；重跑请使用新的目录名，例如 `repair-validation-v2`，不覆盖历史真实结果。只需要生成待执行清单时，可添加 `--plan`，不会调用 forge/solc，也不会把状态标为通过。

## 报告与判定

执行脚本后在指定目录生成：

- `report.json`：命令、编译目标、环境版本、耗时、文件哈希、三类案例及测试状态。
- `report.md`：修复前后测试状态对照，便于验收展示。
- `forge.stdout.json`、`forge.stderr.log`：真实 Forge 输出和错误；仅执行模式产生。
- `inputs/`：本次验证使用的合约、测试、Foundry 配置与脚本快照。

整体 `passed` 要求 Forge 返回码为 0，且预期 12 项测试均为 Success。Failure、Skipped、缺失测试、工具不可用、编译错误或超时都不能算通过。退出码 0 表示验证通过，非 0 表示失败、不完整或执行错误；`--plan` 退出码 0 仅表示计划生成成功。报告中的 reason 和原始日志用于定位错误，不会把编译失败当成攻击被阻断。

本轮已产生真实通过报告，开发清单 3.7 的验证及报告项已勾选；条目文字保持不变。“漏洞消除”的验证范围限定为本节三类教学案例和所测攻击，不表示对所有路径或数据集原合约的全面证明。

## 官方参考

结果解析沿用 [Foundry v1.10.1 的 SuiteResult 与 TestResult 定义](https://github.com/foundry-rs/foundry/blob/v1.10.1/crates/forge/src/result.rs)，读取 `test_results` 和 Success/Failure/Skipped 状态，保留未经改写的原始输出。
