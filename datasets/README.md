# Baseline Solidity 数据集

当前 v3（2026-12-13）包含 **40 份合约、26 个项目或案例家族**。开发集 24 份，测试集 16 份。29 份至少有一类阳性，11 份三类均阴性。当前 120 项标签均有分类，仍为自动复核草案。公开基准只直接标注其关注的类别，其他类别的阴性判断不代表经过人工认证。

| 旧 ID | 新 ID | 集合 | 样本 | 三类范围内的标注 |
| --- | --- | --- | --- | --- |
| SCA-004 | SCA-041 | 开发 | [integer_overflow_minimal_fixed.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-101.md#integer_overflow_minimal_fixedsol) | 三类均阴性 |
| SCA-018 | SCA-042 | 测试 | mishandled.sol | 未检查外部调用 |
| SCA-028 | SCA-043 | 开发 | reentrancy_cross_function.sol | 重入 |

此次替换针对 SCA-004 的权限争议和两项未知标签，保留原集合、三类阳性数和其他 37 份记录。后两例采用 [SmartBugs 固定版标注](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/vulnerabilities.json)。SCA-042 是旧版未选用的 SendBack 教学片段，缺少充值路径。本版仅按静态返回值处理分类，不作为实际资金损失证据。测试样本发生变化，禁止将旧版得分直接作为 v3 结果。

| 范围 | 合约 | 重入阳性 | 访问控制阳性 | 未检查调用阳性 | 三类均阴性 | 未知标签 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 全集 | 40 | 8 | 14 | 9 | 11 | 0 |
| 开发集 | 24 | 4 | 9 | 4 | 7 | 0 |
| 测试集 | 16 | 4 | 5 | 5 | 4 | 0 |

阳性按合约与类别计数，可重叠。测试集 48 个类别标签中，14 个阳性、34 个阴性。

## 文件与使用方式

- `labels.json`：样本、来源、编译参数和逐类别标签，是数据清单的唯一事实来源。
- `splits.json`：按底层项目/案例家族划分的草案，开发集 24 份、测试集 16 份。
- `contracts/<project_id>/*.sol`：未修改的原始源码；SWC 样本从固定提交的 Markdown 代码块直接提取。
- `contracts/<project_id>/*.audit.sol`：用等长度空格替换注释的检测输入，源码行号和字符位置保持一致，字符串内容不变。
- `validation.json`：本次实际校验和编译结果；重新运行 `--report` 可更新。
- `install_compilers.py`：从官方 solc-bin 仓库安装本批需要的两个历史编译器，核验固定 SHA256，不切换全局版本。

以清单为准，40 份在用样本各有原始版和去注释输入。旧文件保留供历史复查，不参与加载。
检测器输入应从 `file` 字段读取 `.audit.sol`，只传入样本 ID 和代码，不传入真实标签、标签理由、原始注释或带有 fixed/vulnerable 提示的文件名。
三个检测器使用相同输入。保留的合约标识符仍可能包含语义提示，公开样本也可能出现在 LLM 训练数据中，最终报告必须说明这些局限。

## 标签格式与评价约定

三类目标标签分别为：

| 类别 | 范围 |
| --- | --- |
| `reentrancy` | SWC-107：不安全回调导致重复支出或破坏业务状态 |
| `access_control` | SWC-105/106/115：资金归属约束绕过、未保护初始化/提款/销毁、tx.origin 授权 |
| `unchecked_external_call` | SWC-104：低级 call/send 等返回值未处理 |

每个样本的 `ground_truth` 必须逐类填写：

- `status`：`present`（有）、`absent`（未发现）、`unknown`（证据不足）。
- `rationale`：标签理由；`evidence`：固定提交的原始证据链接。
- `locations`：阳性漏洞对应检测输入的文件和起止行号，行号从 1 开始。

基准评估建议以“样本 × 类别”为统计单位，先按类别判定 TP/FP/TN/FN；位置用于解释，不直接要求逐行完全匹配。
`unknown` 必须从对应类别的指标分母中排除，不得转成 `absent`。
检测失败、编译失败和 API 失败应单独记录，不得当作无漏洞。
误报率定义为 FP/(FP+TN)，与 FP/(TP+FP) 不同；分母为零时报告不可计算。
历史 v2 的访问控制有 2 项 unknown。SCA-018 省略初始化及业务上下文，SCA-028 的公开初始化入口缺少预期调用者的独立依据。

标签来自公开条目及逐份源码静态复核，不来自待评估的 Slither、规则或 LLM 输出。
`review.human_reviewed=false` 表示尚未经团队成员复核，不能声称已完成人工双人审计。
`absent` 只覆盖上述三类及现有代码上下文，不代表合约全面安全。
源码行为按历史 Solidity/EVM 场景分析；selfdestruct 和 transfer/send 的语义不得直接泛化到所有现代链环境。
本阶段没有运行攻击复现或修复验证，这属于清单 3.7。

## 历史 v1 样本清单

“无”表示本次目标范围内未发现，“未知”不计分。

| ID | 合约 | 项目/案例家族 | 重入 | 访问控制 | 未检查调用 | 划分 |
| --- | --- | --- | --- | --- | --- | --- |
| SCA-001 | simple_dao.sol | simple_dao | 有 | 无 | 无 | 测试 |
| SCA-002 | simple_dao_fixed.sol | simple_dao | 无 | 无 | 无 | 测试 |
| SCA-003 | multiowned_vulnerable.sol | multiowned | 无 | 有 | 无 | 开发 |
| SCA-004 | multiowned_not_vulnerable.sol | multiowned | 无 | 无 | 无 | 开发 |
| SCA-005 | simple_ether_drain.sol | simple_ether_drain | 无 | 有 | 无 | 开发 |
| SCA-006 | wallet_01_ok.sol | wallet_family | 无 | 无 | 无 | 测试 |
| SCA-007 | wallet_03_wrong_constructor.sol | wallet_family | 无 | 有 | 无 | 测试 |
| SCA-008 | wallet_04_confused_sign.sol | wallet_family | 无 | 有 | 无 | 测试 |
| SCA-009 | simple_suicide.sol | simple_suicide | 无 | 有 | 无 | 开发 |
| SCA-010 | suicide_multitx_feasible.sol | suicide_multitx | 无 | 有 | 无 | 开发 |
| SCA-011 | suicide_multitx_infeasible.sol | suicide_multitx | 无 | 无 | 无 | 开发 |
| SCA-012 | mycontract.sol | consensys_security_examples | 无 | 有 | 无 | 开发 |
| SCA-013 | mycontract_fixed.sol | consensys_security_examples | 无 | 无 | 无 | 开发 |
| SCA-014 | unchecked_return_value.sol | return_value | 无 | 无 | 有 | 测试 |
| SCA-015 | reentrancy_simple.sol | trailofbits_reentrancy | 有 | 无 | 无 | 开发 |
| SCA-016 | etherstore.sol | sigp_security_blog | 有 | 无 | 无 | 测试 |
| SCA-017 | reentrancy_bonus.sol | consensys_security_examples | 有 | 无 | 无 | 开发 |
| SCA-018 | lotto.sol | sigp_security_blog | 无 | 未知 | 有 | 测试 |
| SCA-019 | 0x610495793564aed0f9c7fc48dc4c7c9151d34fd6.sol | etherscan_simple_wallet | 无 | 无 | 有 | 开发 |
| SCA-020 | 0x4a66ad0bca2d700f11e1f2fc2c106f7d3264504c.sol | ebu_airdrop | 无 | 无 | 有 | 开发 |

## 历史 v2 新增样本清单

来源分别为固定提交的 SWC Registry（10 份）和 SmartBugs Curated（10 份）。合约链接指向固定版原文。最后一列是阳性证据行号，经过去注释后仍与原文一致。逐类别理由、原始与去注释源码的完整 SHA256 见 [labels.json](labels.json)。测试样本逐方法结果见 [v2 实验记录](../experiments/results/baseline-test-v2/analysis.md)。

| ID | 公开合约 / 固定来源 | 项目或案例家族 | 划分 | solc | 证据行 |
| --- | --- | --- | --- | --- | --- |
| SCA-021 | [incorrect_constructor_name1.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-118.md#incorrect_constructor_name1sol) | incorrect_constructor | 开发 | 0.4.24 | 访问控制 18,21 |
| SCA-022 | [incorrect_constructor_name1_fixed.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-118.md#incorrect_constructor_name1_fixedsol) | incorrect_constructor | 开发 | 0.4.24 | 三类均阴性 |
| SCA-023 | [arbitrary_location_write_simple.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-124.md#arbitrary_location_write_simplesol) | bonus_code_wallet | 开发 | 0.4.25 | 访问控制 20,21,26 |
| SCA-024 | [arbitrary_location_write_simple_fixed.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-124.md#arbitrary_location_write_simple_fixedsol) | bonus_code_wallet | 开发 | 0.4.25 | 三类均阴性 |
| SCA-025 | [integer_overflow_mapping_sym_1_fixed.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-101.md#integer_overflow_mapping_sym_1_fixedsol) | swc_safe_arithmetic | 开发 | 0.4.24 | 三类均阴性 |
| SCA-026 | [integer_overflow_mul_fixed.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-101.md#integer_overflow_mul_fixedsol) | swc_safe_arithmetic | 开发 | 0.4.24 | 三类均阴性 |
| SCA-027 | [0xb5e1b1ee15c6fa0e48fce100125569d430f1bd12.sol](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/dataset/reentrancy/0xb5e1b1ee15c6fa0e48fce100125569d430f1bd12.sol) | bank_log_family | 开发 | 0.4.24 | 重入 40,42 |
| SCA-028 | [0xbe4041d55db380c5ae9d4a9b9703f1ed4e7e3888.sol](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/dataset/reentrancy/0xbe4041d55db380c5ae9d4a9b9703f1ed4e7e3888.sol) | bank_log_family | 开发 | 0.4.24 | 重入 63,65 / 访问控制 未知 |
| SCA-029 | [0x89c1b3807d4c67df034fffb62f3509561218d30b.sol](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/dataset/unchecked_low_level_calls/0x89c1b3807d4c67df034fffb62f3509561218d30b.sol) | town_crier | 开发 | 0.4.24 | 未检查调用 162,175,180,192 |
| SCA-030 | [0xec329ffc97d75fe03428ae155fc7793431487f63.sol](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/dataset/unchecked_low_level_calls/0xec329ffc97d75fe03428ae155fc7793431487f63.sol) | tokensender_owned | 开发 | 0.4.24 | 未检查调用 30 |
| SCA-031 | [unprotected0.sol](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/dataset/access_control/unprotected0.sol) | trailofbits_unprotected | 开发 | 0.4.24 | 访问控制 25,28 |
| SCA-032 | [incorrect_constructor_name2.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-118.md#incorrect_constructor_name2sol) | incorrect_constructor | 开发 | 0.4.24 | 访问控制 17,20 |
| SCA-033 | [wallet_02_refund_nosub.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-105.md#wallet_02_refund_nosubsol) | wallet_family | 测试 | 0.4.24 | 访问控制 28,29 |
| SCA-034 | [phishable.sol](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/dataset/access_control/phishable.sol) | sigp_security_blog | 测试 | 0.4.24 | 访问控制 20,21 |
| SCA-035 | [spank_chain_payment.sol](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/dataset/reentrancy/spank_chain_payment.sol) | spankchain_payment | 测试 | 0.4.24 | 重入 420,430,436 |
| SCA-036 | [reentrance.sol](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/dataset/reentrancy/reentrance.sol) | ethernaut_reentrance | 测试 | 0.4.24 | 重入 24,27 / 未检查调用 24,27 |
| SCA-037 | [0xb0510d68f210b7db66e8c7c814f22680f2b8d1d6.sol](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/dataset/unchecked_low_level_calls/0xb0510d68f210b7db66e8c7c814f22680f2b8d1d6.sol) | splitter_puppet | 测试 | 0.4.24 | 访问控制 57,59 / 未检查调用 69,71,73,75,102 |
| SCA-038 | [0x52d2e0f9b01101a59b38a3d05c80b7618aeed984.sol](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/dataset/unchecked_low_level_calls/0x52d2e0f9b01101a59b38a3d05c80b7618aeed984.sol) | etherget | 测试 | 0.4.24 | 未检查调用 27 |
| SCA-039 | [requirement_simple_fixed.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-123.md#requirement_simple_fixedsol) | swc_requirement | 测试 | 0.4.25 | 三类均阴性 |
| SCA-040 | [gas_model_fixed.sol](https://github.com/SmartContractSecurity/SWC-registry/blob/1b6227074ecd180b374e4844153afdda0332f979/entries/docs/SWC-110.md#gas_model_fixedsol) | chainsecurity_gas_model | 测试 | 0.4.24 | 三类均阴性 |

保留 Wallet 和 SIGP 的原测试集归属。两份 Bank/Log 变体同属开发集，构造函数、数组越界写入示例与其修复版本整组分配。测试集包含 SpankChain 支付通道及 Splitter/Puppet 多合约案例。核对了全部固定版本源码，并排查了仅空白不同的重复和候选合约间共享的上游实现。SCA-036 的调用失败处理和 SCA-037 的收款目标权限由源码独立复核补充，上游元数据仅标出这两个样本的另一种阳性。

## 历史 v2 来源、筛选与划分依据

- [SWC-registry](https://github.com/SmartContractSecurity/SWC-registry)，固定提交 `1b6227074ecd180b374e4844153afdda0332f979`，共 24 份。
- [SmartBugs Curated](https://github.com/smartbugs/smartbugs-curated)，固定提交 `230e649123477eff332742a59a1c7cc6dc286cab`，共 16 份。

来源仓库、固定提交、文件路径、上游链接（原文提供时）、原始源码哈希及检测输入哈希都在 `labels.json` 中。
SWC 已停止活跃维护，此处仅使用可逐份复核的历史案例，不把条目名称直接当作可靠标签。
未选用 SWC-105 的 TokenSale 算术案例；也未选用 modifier_reentrancy 示例：其中 Bank 由构造函数固定部署且无恶意回调，不能仅根据条目名称断言可利用重入。
另排除 EtherPot 与 SendBack 片段：原始编译器和上下文不足，避免将不可达/无可用资金的代码模式当作已验证可利用案例；改用带资金入口或明确权限的 SimpleWallet、EBU 链上源码。上述排除项不计入 20 份。

分组依据是底层项目/教学案例家族，而不是文件名或下载仓库：

- SimpleDAO 原始/修复版本在同组；MultiOwned、tx.origin、SuicideMultiTx 的关联版本也各自同组。
- 三份 Wallet 放在同一 `wallet_family`，避免近重复泄漏。
- SIGP 的 EtherStore/Lotto 同组；Consensys 的 tx.origin/奖金回调示例同组。
- 不同底层项目可来自同一个汇总仓库。该分组是保守的人工整理，正式实验前还需复核近重复与来源关系。

两个划分均包含三类阳性和阴性。本批规模小、类别不均衡，不用于声称泛化能力。
当前 `splits.status=draft`；团队复核完成、确定规则和 Prompt 的调试范围后，再冻结正式测试集。
后续扩充数据时，已有项目的新版本应归入原有分组，不能重新逐文件随机分配。

许可：SWC 仓库 MIT 文本保留在 `LICENSE-SWC.txt`；SmartBugs 元数据 Apache-2.0 文本保留在 `LICENSE-SmartBugs-metadata.txt`。
SmartBugs 明确说明各合约保留原始许可，不应把所有合约统一标为 Apache-2.0；原始作者和来源注释均保留在原始文件中。

## 读取、校验与恢复

以下命令在项目根目录执行；容器需按根 README 启动。

```bash
# 仅验证结构、源码哈希、位置、逐类标签和项目隔离，不需要调用 LLM
docker compose -f docker/compose.yml exec backend python -m backend.services.dataset

# 运行数据集测试
docker compose -f docker/compose.yml exec backend python -m unittest discover -s tests -p test_dataset.py -v

# 根据清单的固定提交重新下载，核验 SHA256 后恢复两种源码视图
docker compose -f docker/compose.yml exec backend python -m backend.services.dataset --fetch
```

Python 读取示例：

```python
from backend.services.dataset import DATASET_DIR, load_dataset

for sample in load_dataset(split="development"):
    code = (DATASET_DIR / sample["file"]).read_text(encoding="utf-8")
    # 只把 sample["id"] 和 code 交给检测器；真实标签留在评估侧。
```

校验失败时 CLI 返回非零退出码，`load_dataset` 抛出带样本 ID 的 ValueError。
标签的学术正确性、来源真实性与同源关系仍需要阅读证据复核，不能由格式校验替代。

## 历史编译器环境

本批实际需要 solc **0.4.24、0.4.25**。未修改任何 pragma，也不通过迁移至 0.8 掩盖版本差异。
amd64 Linux 可原生运行。ARM64 Linux 根据 [solc-select 官方说明](https://github.com/crytic/solc-select#running-on-linux-arm) 增加 QEMU 兼容环境：

```bash
# 仅 ARM64 需要；安装在当前开发容器，不改变默认 Dockerfile
docker compose -f docker/compose.yml exec backend bash -c 'apt-get update && apt-get install -y --no-install-recommends qemu-user libc6-amd64-cross'

# 两种架构均可使用；官方产物固定 SHA256，支持重复执行
docker compose -f docker/compose.yml exec backend python datasets/install_compilers.py

# 逐样本设置 SOLC_VERSION，编译检测输入并保存真实结果
docker compose -f docker/compose.yml exec -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu backend python -m backend.services.dataset --compile --report datasets/validation.json
```

下载源使用官方 [solc-bin](https://github.com/argotorg/solc-bin)，原因是本次环境访问 binaries.soliditylang.org 的旧版清单返回 HTTP 403。
哈希来自官方 linux-amd64/list.json；二进制仅存入 solc-select 缓存卷，不放入 Git。
40 份样本都是自包含文件，依赖列表为空；编译检查实际生成非空字节码才判定通过。
默认编译器仍保持原配置，脚本通过单次进程环境选择版本，避免并行任务修改全局版本。

QEMU 与跨架构运行库属于当前容器的软件包，容器重建后需重新执行安装；编译器存储于已有 `solc-cache` 卷，未删除卷时可保留。
QEMU 会影响耗时；正式实验应固定同一架构和编译环境，记录镜像、pip freeze、编译器与数据集哈希。

## 2026-12-04 实际验证记录

| 检查 | 实际结果 |
| --- | --- |
| 固定来源恢复 | `--fetch` 从固定提交恢复全部 20 份原始源码和检测输入，哈希核验通过 |
| 数据结构与完整性 | 20 份全部通过：文件、SHA256、行号、标签状态、来源提交、项目隔离 |
| Solidity 编译 | Linux ARM64 容器、Python 3.11.14、QEMU 10.0.13；18 份使用 solc 0.4.24，2 份使用 0.4.25，20/20 生成非空字节码 |
| Slither 兼容性 | Slither 0.11.6 实际分析 SCA-001，JSON `success=true`，报告包含 `reentrancy-eth`；不是完整对照实验 |
| 数据集测试 | 9 项 unittest 在宿主机 Python 3.9.6 和容器 Python 3.11.14 均通过 |

完整编译结果、编译器二进制 SHA256、清单哈希及运行环境见 `validation.json`。
QEMU 包下载较慢，本次通过清华 Debian 镜像取得同一软件包，并核验 Debian 已签名软件包索引中的 SHA256 后安装；没有修改镜像或项目中的软件源配置。
没有调用 LLM API，没有使用检测器结果生成真实标签，也没有运行 Foundry 攻击/修复测试。

## 当前 v3 验证与复核

全部 40 份原始源码和检测输入均已与固定提交逐字节核对。编译器沿用 solc-select，35 份指定 0.4.24，5 份指定 0.4.25。当前运行的环境、逐样本编译状态及清单哈希见 [validation.json](validation.json)。数据集保留 draft 状态，v2 实验单独冻结输入，便于复查。人工复核请优先检查负样本、跨类别映射及共享来源关系。
