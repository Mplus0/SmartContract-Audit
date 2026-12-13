# SmartContract-Audit

SmartContract-Audit 是一个面向 Solidity 智能合约的安全分析与 AI 辅助审计平台，集成人工规则、Slither 静态分析、独立大语言模型和 Slither + LLM 协同审计，提供从源码检测、告警复核到修复候选生成与验证的工作流程。

项目聚焦重入、访问控制和未检查外部调用三类漏洞，适用于合约安全分析、检测方法评估和修复方案验证。Web 界面支持上传合约、定位漏洞、比较检测结果、查看修复差异和追溯实验记录。

## N3 期末汇报

[放映说明与逐页安排](presentation/README.md) · [课堂版 PDF](presentation/pdf/N3-课堂汇报.pdf) · [含讲稿和分步画面的审查版 PDF](presentation/pdf/N3-审查版-含逐页讲稿.pdf)

在仓库根目录运行以下命令，打开 [16 页交互汇报](http://127.0.0.1:8765/)。按方向键逐步放映，按 **S** 打开演讲者视图。课件使用随仓库提供的 Reveal.js 和实验数据，可离线放映。第 14 页的 SOLBIT 演示需要启动下方的 Web 服务，也可按 **B** 切换到本地截图。

```bash
python -m http.server 8765 --bind 127.0.0.1 --directory presentation
```

## 核心能力

- **多方法审计：** 四种检测方法采用统一报告格式，保留漏洞类别、风险等级、源码位置、说明和执行状态。
- **协同告警复核：** 模型逐条确认或排除 Slither 告警，补充发现并保留去重后的来源关系。
- **AI 辅助修复：** 根据审计结果和功能要求生成完整候选源码，保存原文与差异，执行编译和修复后协同检测；匹配内置案例时运行 Foundry 回归测试。
- **可追溯实验：** 冻结源码、标签、配置和实现快照，导出准确性、覆盖率、耗时、Token 与费用统计。
- **交互式工作台：** 通过本地 Web 平台管理审计与修复任务，浏览历史实验和验证证据。

## 系统组成

| 层次 | 技术与职责 |
| --- | --- |
| Web 界面 | Vue 3、TypeScript、Naive UI、ECharts、Shiki；任务交互、源码定位、指标图表和代码对比 |
| API 与任务服务 | Python、FastAPI；合约上传、任务执行与恢复、结果查询和本地持久化 |
| 检测与修复 | solc AST 规则、Slither、LLM API；独立检测、协同复核和修复候选生成 |
| 验证与评估 | Solidity、Foundry、Pandas、Matplotlib；编译、安全与功能测试、指标计算和报告导出 |
| 运行环境 | Docker Compose；后端工具链与编译器缓存管理 |

审计流程为源码输入 → 按方法执行检测 → 统一报告 → 漏洞定位与结果比较。修复流程从成功且有目标发现的协同审计或内置案例开始，依次执行候选生成、编译、适用的 Foundry 测试和修复后协同检测。原始源码与候选分别保存。

**本地平台入口** · [合约审计](http://127.0.0.1:8000/#/audit) · [检测实验](http://127.0.0.1:8000/#/results?run=extension-test-v1) · [AI 辅助修复](http://127.0.0.1:8000/#/repair) · [人工修复对照](http://127.0.0.1:8000/#/cases)

## 安装与启动

需要 Linux 容器、Docker Compose 和宿主机 Node.js 24。Windows 可使用 Docker Desktop 的 WSL2 后端，也可使用 WSL2 内的 Docker Engine。以下命令从仓库根目录执行。

1. **首次准备配置。** 在缺少 `.env` 时从模板创建。PowerShell 和 Bash 分别使用下列命令。

   ```powershell
   if (!(Test-Path .env)) { Copy-Item .env.example .env }
   ```

   ```bash
   test -f .env || cp .env.example .env
   ```

   浏览历史实验、查看候选差异和运行本地检测可保留空密钥。实时模型检测和修复需要在根目录 `.env` 中设置 `LLM_API_KEY`，请求会将所选源码发送至配置的 DeepSeek API 并产生费用。已保存实验使用 `deepseek-flash`、thinking 开启、推理强度 high、输出上限 8192。[配置模板](.env.example)

2. **构建前端并启动后端。** FastAPI 从 `frontend/dist` 同源提供页面，因此首次启动前先构建前端。

   ```bash
   cd frontend
   npm ci
   npm run build
   cd ..
   docker compose -f docker/compose.yml up -d --build
   docker compose -f docker/compose.yml ps
   ```

3. **准备实时检测与修复所需的编译器。** 数据集使用 solc 0.4.24/0.4.25，教学候选使用 solc 0.8.31。历史编译器安装脚本核对官方二进制的 SHA-256。第二条命令适用于已存在的编译器缓存卷。

   ```bash
   docker compose -f docker/compose.yml exec backend python datasets/install_compilers.py
   docker compose -f docker/compose.yml exec backend solc-select install 0.8.31
   ```

   数据集的旧编译器为 Linux amd64 程序。ARM64 宿主机实时运行这些编译器需要兼容执行环境。镜像及工具版本记录在构建文件中，项目使用 Python 3.11、Slither 0.11.6 和 Forge 1.10.1。[编译器与数据集说明](datasets/README.md) · [Dockerfile](docker/Dockerfile)

打开 [Web 平台](http://127.0.0.1:8000/)。页面无法连接时先查看 [健康检查](http://127.0.0.1:8000/health) 和 `docker compose -f docker/compose.yml logs --tail 50 backend`。前端开发时可在 `frontend/` 运行 `npm run dev`，由 Vite 将请求转至本机后端。[Web 运行说明](docs/web.md) · [接口文档](http://127.0.0.1:8000/docs)

## 平台功能

| 页面 | 可操作内容 | 可核对的证据 |
| --- | --- | --- |
| 合约审计 | 选择内置样本或上传自包含的 UTF-8 `.sol` 文件，指定版本和方法 | 执行状态、耗时、目标类别、源码行号和建议。协同方法额外展示静态告警、模型逐条复核及补充发现 |
| 检测实验 | 选择 Baseline v1、v2 或 Extension，切换漏洞类别和统计口径 | 混淆矩阵、Precision、Recall、F1、误报率、漏报率、成功率、耗时、Token 和费用估算 |
| AI 辅助修复 | 从成功且有目标发现的协同审计填写功能要求并生成候选，或查看三个教学案例 | 原始源码、模型候选、差异、编译诊断与前后协同检测。匹配教学源码和版本时还显示 Foundry 安全与功能回归 |
| 人工修复对照 | 选择三类教学案例，对照人工修复前后代码 | 代码差异、保存的 Foundry 断言结果和输入文件哈希 |

Rules 使用 solc AST 人工规则，Slither 使用静态分析，独立 LLM 读取完整源码和编译器版本。Slither + LLM 将结构化告警与源码一起提供给模型，保存确认、排除、补充和去重后的来源。[Rules](docs/rules.md) · [Slither](docs/slither.md) · [LLM](docs/llm.md) · [统一报告格式](docs/audit.md)

## 数据集与检测实验

现有 **40 份公开合约**，按项目或案例家族划分为 **24 份开发集、16 份测试集**，当前 v3 共 26 个家族。40 份中有 29 份至少含一类目标阳性，11 份在三类目标下均为阴性。每份保留原始源码和去注释审计输入。真实标签依据、位置、版本和哈希可追溯，标签仍待团队人工复核。[数据集清单](datasets/README.md) · [划分](datasets/splits.json) · [编译记录](datasets/validation.json)

v3 更换了 3 份样本，其中测试集更换 1 份。[Extension v2](experiments/results/Extension%20v2/analysis.md)复用 15 份历史测试样本并补测 1 份，四法共同成功 15 份，独立 LLM 与协同 F1 均为 88.89%。[查看增量结果](http://127.0.0.1:8000/index.html?project=smartcontract-audit#/experiments?run=Extension%20v2)。以下表格与课件仍使用历史快照（v2 为 25 个家族）。

下表展示**各方法共同成功且标签已知**的样本－类别组合上的 micro F1。执行失败计入覆盖率和耗时，未知标签从准确性分母排除。每份报告另有各方法自身可用样本的指标。

| 检测实验 | 测试合约 | 成功记录 / 总记录 | 共同成功合约 / 已知组合 | Rules F1 | Slither F1 | LLM F1 | 协同 F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Baseline v1](experiments/results/baseline-test-v1/analysis.md) | 8 | 24/24 | 8 / 23 | 90.91% | 80.00% | 100.00% | — |
| [Baseline v2](experiments/results/baseline-test-v2/analysis.md) | 16 | 46/48 | 14 / 42 | 81.82% | 70.00% | 88.00% | — |
| [Extension](experiments/results/extension-test-v1/analysis.md) | 16 | 61/64 | 14 / 42 | 81.82% | 70.00% | 88.00% | 88.00% |

Extension 复用 Baseline v2 的 48 条记录，新增 16 条真实协同检测。协同在 15/16 份合约上成功，独立 LLM 在 14/16 份上成功。SCA-018 的协同检测成功，SCA-035 的两种模型方法均因输出截断而失败。按各自可用样本计算，协同 F1 为 88.89%，独立 LLM 为 88.00%。每轮目录保存冻结的输入、检测 JSON、评价 CSV、误差案例及 PNG/SVG 图表。[逐项预测](experiments/results/extension-test-v1/predictions.csv) · [资源统计](experiments/results/extension-test-v1/resources.csv) · [对比图](experiments/results/extension-test-v1/comparison.svg)

## AI 修复与 Foundry 验证

正式修复实验将教学原始源码、协同检测结果、编译器版本和功能要求提供给模型，保存完整候选与说明。编译、修复后检测和 Foundry 测试均绑定到实际候选的哈希。三个案例生成及编译通过率均为 **3/3**。每例有 **1 项安全测试与 2 项功能回归**，合计 **9/9 通过**。

| 教学候选 | 实际修改 | 目标发现（前 → 后） |
| --- | --- | ---: |
| ReentrancyVault | 先扣减余额再付款，付款失败回滚 | 1 → 0 |
| InitializableWallet | 部署时建立创建者身份，拒绝重复初始化 | 1 → 0 |
| UncheckedPayout | 检查付款返回值，失败回滚状态并保留重试能力 | 1 → 0 |

三例正式实验累计 9 次 API 调用，5,435 输入 / 7,508 输出 Token，估算 0.005075442–0.010150884 USD。初次因缺少编译器的运行保存在 `ai-repair-v1`。正式运行 `ai-repair-v2` 也保留首次未匹配到 Foundry 测试的记录及同一候选的离线复验。这些结论限于教学合约和所列断言。[AI 修复分析](experiments/results/ai-repair-v2/analysis.md) · [逐例 CSV](experiments/results/ai-repair-v2/comparison.csv) · [首轮记录](experiments/results/ai-repair-v1/summary.json) · [人工参考记录](experiments/results/repair-validation-v1/report.md)

## 本地验收与目录

以下命令可在已启动的 Linux 后端中运行。数据集命令校验并编译当前 40 份输入，测试套件核对检测器、保存的实验、修复候选和 Web 接口。浏览已保存的实验和运行这些检查均无需新增模型调用。

```bash
docker compose -f docker/compose.yml exec -T backend python -m backend.services.dataset --compile
docker compose -f docker/compose.yml exec -T backend python -m unittest discover -s tests
```

| 目录 | 用途 |
| --- | --- |
| `backend/detectors/`、`backend/services/` | 四种检测方法、任务管理、评价、修复生成和验证 |
| `backend/api/`、`frontend/` | FastAPI 路由与 Vue 3 / TypeScript 界面 |
| `datasets/` | 合约、标签、划分和编译器安装脚本 |
| `experiments/`、`experiments/results/` | 实验入口、指标计算、冻结快照、图表和分析文档 |
| `validation/` | 三类教学原始合约、人工参考修复和 Foundry 断言 |
| `tests/`、`docker/`、`docs/` | 回归测试、容器配置和分阶段技术说明 |

本机上传文件、审计与修复任务保存在 Git 忽略的 `.runtime/`。团队共享的真实实验归档在 `experiments/results/`。

## 使用范围与当前限制

当前版本面向本地使用，服务仅绑定回环地址，未提供身份认证和多租户隔离。输入以自包含单文件合约为主，实时检测依赖对应版本的 solc；模型相关功能还依赖 API 配置与服务可用性。

检测范围限定为三类目标漏洞。执行成功、零条发现或有限测试通过均不能证明合约完全安全。Foundry 自动回归仅对源码与编译器匹配的三个内置教学案例启用，普通上传合约没有同等测试覆盖。公开小样本的实验结果用于方法比较，标签仍待人工复核，不能据此推断生产协议中的普遍效果。

## 项目文档

| 文档 | 内容 |
| --- | --- |
| [基础审计与评估](docs/baseline.md) | 三种独立检测方法、数据集和基础验证 |
| [协同审计与 AI 修复](docs/extension.md) | 协同流程、修复验证边界与后续工作 |
| [功能完成清单](docs/Baseline功能需求与开发任务清单.md) | 已实现能力、交付证据和待办事项 |
| [实验与复现](docs/experiments.md) | 计分口径、运行恢复和历史实验分析 |
| [修复验证](docs/validation.md) | 人工参考案例、Foundry 断言与重跑方式 |
| [Web 运行与验收](docs/web.md) | 页面操作、接口、构建和验收记录 |
| [系统演示指南](docs/presentation.md) | 历史结果浏览、实时审计和修复演示流程 |

Baseline 与 Extension 是仓库中保留的实验阶段名称，分别对应三方法基线与协同扩展；当前平台同时包含两阶段能力。开发与贡献约定见 [AGENTS.md](AGENTS.md)。
