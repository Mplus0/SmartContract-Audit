# 协同审计与 AI 辅助修复

Extension 在三方法基线上增加 Slither + LLM 协同审计和 AI 辅助修复，相关检测器、任务服务、实验入口及 Web 界面均已实现。本页区分当前能力、历史实测结果和后续工作。

## 协同审计

1. 使用 Slither 对固定版本的合约执行静态分析。
2. 将目标类别告警转换为带 ID、位置和描述的结构化记录。
3. 将源码、编译器版本和告警提供给模型，要求逐条确认或排除，并补充遗漏发现。
4. 校验复核完整性与发现格式，合并类别和主证据行区间相同的发现，保留来源 ID。
5. 保存统一报告、静态分析结果、复核依据、模型原始响应、耗时和 API 用量。

实现位于 `backend/detectors/collaborative.py`。Slither 阶段失败或模型输出截断、格式无效时保留失败状态，不将不完整复核展示为成功。

## 四方法实验

正式实验 `extension-test-v1` 使用 Baseline v2 的同一批 16 份测试输入，逐条复用三方法的 48 条原始记录，新增 16 条真实协同记录。协同每份均重新运行 Slither，模型公共配置与基线一致。

| 方法 | 执行成功 | 共同成功口径 F1 | 各方法可用口径 F1 |
| --- | ---: | ---: | ---: |
| Rules | 16/16 | 81.82% | 81.48% |
| Slither | 16/16 | 70.00% | 72.00% |
| 独立 LLM | 14/16 | 88.00% | 88.00% |
| Slither + LLM | 15/16 | 88.00% | 88.89% |

共同成功口径含 14 份合约、42 个已知组合。协同在本轮提高执行覆盖率，与独立 LLM 的总体 F1 持平，具体误报样本不同。SCA-035 在两种模型方法下均因输出截断失败。不能将不同可用样本上的 F1 差异直接解释为准确性提升。

完整资源统计、复核影响和限制见[四方法实验分析](../experiments/results/extension-test-v1/analysis.md)。本轮对比提供有无静态告警输入的观察，但不是控制所有变量的多策略消融实验。

## AI 辅助修复

修复可从内置案例或成功且有目标发现的协同审计发起。普通审计记录须填写需要保留的功能要求。服务按阶段保存输入、协同结果、生成说明、完整候选、代码差异和验证诊断，候选单独保存，不覆盖原始源码。

验证流程为修复前协同检测 → 候选生成 → 编译 → 适用的 Foundry 回归 → 修复后协同检测。已有审计发起时复用修复前结果。当前候选编译支持自包含单文件；含外部依赖的候选明确记为失败。

Foundry 自动回归要求原始源码与编译器精确匹配三个内置教学案例。普通上传合约可以生成候选、编译和协同复查，不会自动获得任意业务的安全与功能测试。前端展示各阶段状态，最终仍需使用者审阅候选与验证范围。

正式实验 `ai-repair-v2` 中，三个实际模型候选均生成并编译通过，3 项安全断言、6 项功能及异常行为断言全部通过，三类目标发现各从 1 条变为 0 条。报告绑定候选哈希，并保留首次 Foundry 筛选未执行断言的历史及同一候选离线复验记录。[AI 修复实验分析](../experiments/results/ai-repair-v2/analysis.md)

## 运行与查询

从仓库根目录执行，先按 [README](../README.md) 准备后端、编译器与模型配置。

```bash
# 核对历史快照并离线重算导出文件，不调用模型
docker compose -f docker/compose.yml exec -T backend python -m experiments.run --output experiments/results/extension-test-v1 --analyze-only
# 从已保存的修复记录重算汇总，不调用模型
docker compose -f docker/compose.yml exec -T backend python -m experiments.ai_repair --summarize-only
```

离线命令会重写派生统计文件。当前 v3 已替换测试样本。需要重新实验时，在后端容器中依次执行以下命令，会产生真实 API 调用。保留原实验目录。

```bash
python -m experiments.run --output experiments/results/baseline-test-v3
python -m experiments.collaborative test --baseline experiments/results/baseline-test-v3 --output experiments/results/extension-test-v3
```

协同入口核对基线快照完整性、输入、标签划分和模型配置。新增修复实验使用 `python -m experiments.ai_repair --output experiments/results/ai-repair-new`，也会产生真实 API 调用。

Web 支持四方法选择、逐样本复核查询、修复候选差异与阶段验证结果。具体入口见 [Web 文档](web.md)和[系统演示指南](presentation.md)。

## 后续工作

- 完成人工标签复核，记录争议样本的依据和修订版本。
- 在固定测试输入与配置下增加多 Prompt 策略对比、重复运行和消融实验。
- 为更多合约建立明确的安全断言与业务回归测试，扩展修复验证覆盖。

上述内容尚未完成，不纳入当前实验结论。现有结果来自小规模公开样本及三个教学案例，有限断言通过不能证明生产合约安全。
