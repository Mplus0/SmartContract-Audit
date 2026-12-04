# 3.2 人工规则检测

当前版本：`0.1.0`。Python 使用 solc 的 Standard JSON 接口获取 AST，再执行本项目编写的规则。
只使用编译器的语法、类型和声明引用信息，运行时不调用 Slither、Semgrep、LLM 或数据集标签。
本版本支持当前数据集的自包含单文件合约，已验证 solc 0.4.24、0.4.25 和 0.8.31。
有依赖的项目尚未提供依赖打包接口，编译失败会明确返回 `error`，不会退回关键词扫描后报告无漏洞。

## 规则

| 规则 ID | 漏洞类别 | 判断依据 | 风险 / 置信度 |
| --- | --- | --- | --- |
| RULE-R001 | 重入 | 状态读取后发生可回调外部调用，随后更新相关状态；支持同一 AST 内直接内部调用展开，识别入口修饰器的实际布尔锁结构 | high / medium |
| RULE-A001 | 访问控制 | require/assert 或 if 条件使用 tx.origin | high / medium |
| RULE-A002 | 访问控制 | 公开入口到 selfdestruct/suicide，未发现有效调用者授权 | high / low |
| RULE-A003 | 访问控制 | 公开入口无授权地修改其他授权条件所引用的角色状态，包含地址型权限映射 | high / medium |
| RULE-A004 | 访问控制 | 公开入口无授权地转出合约全部 Ether 余额 | high / low |
| RULE-U001 | 未检查外部调用 | call/callcode/delegatecall/staticcall/send 的成功标志被丢弃，或保存后未回滚/传播失败；识别直接 require、失败分支回滚和返回原始成功标志 | medium / medium |

位置根据 AST 的 UTF-8 字节偏移转换为源码行号，兼容中文注释，不依赖文本关键词出现位置。
低级调用兼容 `.call.value(amount)(data)` 和 `.call{value: amount}(data)`。
transfer 本身失败即回滚，不作为未检查布尔返回值报告；用户自己定义的同名 call/send/transfer 方法按 AST 声明引用区分。
权限检查根据条件和修饰器内容判断，单凭 onlyOwner、nonReentrant 等名称不会排除告警。

## 使用

先按根 README 启动容器。旧编译器及 ARM64 QEMU 配置沿用 [数据集说明](../datasets/README.md)。
以下命令在项目根目录执行。

```bash
# 开发集批量检测，逐样本使用清单记录的编译器
docker compose -f docker/compose.yml exec -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu backend python -m backend.detectors.rules --dataset-split development --output experiments/results/rules-development.json

# 指定一个或多个自包含合约；不传版本时使用当前 solc
docker compose -f docker/compose.yml exec -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu backend python -m backend.detectors.rules --files datasets/contracts/multiowned/multiowned_vulnerable.audit.sol --compiler-version 0.4.24 --output /tmp/rules-single.json

# 规则测试和数据集回归测试
docker compose -f docker/compose.yml exec -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu backend python -m unittest discover -s tests -v
```

CLI 结果全成功时退出码为 0；任一文件读取、编译或工具运行失败时为 1，仍保存其他样本的结果。
报告包含输入哈希、实现文件哈希、规则版本、实际编译器版本、耗时和执行状态。
`--dataset-split test` 留给版本确定后的正式评估，本次开发没有运行测试集检测。
数据集加载器负责来源和标签结构校验，规则分析只接收以下输入对象，不访问 ground_truth。

```python
from backend.detectors.rules import RuleDetector
from backend.models import AuditInput

detector = RuleDetector()
result = detector.detect(AuditInput(
    sample_id="example",
    source=source_code,
    file_name="Example.sol",
    compiler_version="0.4.24",
))
report = result.to_dict()
```

公共数据结构在 `backend/models.py`，公共接口在 `backend/detectors/base.py`，便于后续两种检测器复用。
每条发现包含规则 ID、漏洞类型、风险、置信度、文件、起止行号、合约/函数名及带源码片段的证据列表。
`status=success` 仅表示分析执行成功；`findings=[]` 不代表合约已经证明安全。
每份输入的编译器由进程环境 `SOLC_VERSION` 选择，不切换全局默认编译器。

## 实际验证及边界

2026-12-04，在现有 Linux ARM64 开发容器中完成：

- 36 项规则测试与 9 项数据集测试，共 45 项通过。
- 测试包含正负代码对照、任意合约名、中文行号、内部调用、真实/空修饰器、结果覆盖、条件检查绕过、内置标识符遮蔽、新旧调用语法及编译失败后继续批处理。
- 文件 CLI 的混合成功/失败输入验证通过，同名不同路径的文件能够区分，发生失败时退出码正确。
- 12 份开发集样本全部执行成功，得到 10 条发现，结果保存在 `experiments/results/rules-development.json`。
- 开发集现有目标阳性均有相应类别报告；SCA-011 有 1 条访问控制误报：危险分支实际要求不可达状态，而本基线未做跨交易可达性证明。保留这条误报用于后续分析，不按样本名称添加排除规则。

这是开发阶段验证，尚未运行三种方法的正式对照实验，也不以开发集结果声明泛化能力。

本实现是可解释的规则基线，具有以下边界：

- 采用状态变量粒度的读写关系，不进行完整 CFG、路径可满足性、映射键别名或跨交易状态证明；互斥分支合并和不可达代码可能误报。
- 重入锁只识别入口修饰器中直接的布尔检查、加锁、解锁结构；内联锁、数字锁以及可被其他入口破坏的锁没有完整证明。
- 内部调用展开只支持可解析的直接标识符引用；递归展开截断，super、动态分派、库封装及修饰器中的外部副作用覆盖有限。
- 未检查返回值分析覆盖当前函数内直接赋值和局部失败处理；复杂别名、辅助函数检查和自定义错误封装可能误报或漏报。
- 访问控制是有限模式检查，不覆盖全部业务授权、反向额度检查或任意初始化漏洞；公共业务函数不自动等于缺少权限。
- 不证明固定 gas 调用的安全性，不模拟现代 EVM 的全部行为，不分析汇编逻辑；InlineAssembly 和 TryStatement 会在结果元数据中提示覆盖限制。
- 风险与置信度是规则定义，不等于已经完成漏洞利用验证；耗时包含编译和 AST 解析，ARM64 旧版编译器经 QEMU 执行。

## GitHub 参考

借鉴以下项目的规则元信息、排除条件和正负例测试组织方式，实现代码由本项目独立编写：

- [Decurity / semgrep-smart-contracts](https://github.com/Decurity/semgrep-smart-contracts)，参考提交 `2e878a89ac7bba1f8435e8a68e3ecb7700096cd5`，重点阅读 accessible-selfdestruct、unrestricted-transferownership 和 compound-borrowfresh-reentrancy 规则。
- [Slither 检测器开发文档](https://github.com/crytic/slither/wiki/Adding-a-new-detector)，参考风险、置信度、规则说明和结构化结果的组织。
- [Solidity 官方编译器文档](https://docs.soliditylang.org/en/latest/using-the-compiler.html#compiler-input-and-output-json-description)，使用 Standard JSON 的 AST 输出和编译错误结构。
