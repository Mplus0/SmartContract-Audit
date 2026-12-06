# SmartContract-Audit

Solidity 智能合约漏洞检测与 AI 辅助审计期末项目。40 份公开合约按 24 份开发、16 份测试划分。平台支持 Rules、Slither、独立 LLM 和 Slither + LLM 协同复核，提供统一审计报告和四种方法的真实对照实验。
后端、Slither、Solidity 编译器与 Foundry 共用一个 Linux 开发容器；Vue 前端在宿主机运行。
后端提供合约审计、实验结果及案例查询接口。

## 1. 安装前提

- **Ubuntu**：安装官方 [Docker Engine 与 Compose 插件](https://docs.docker.com/engine/install/ubuntu/)，确保当前用户有权限运行 Docker。
- **Windows**：安装 [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/)，启用 WSL2 后端、Linux 容器和所用发行版的 WSL Integration。建议把项目放在 WSL 的 Linux 文件系统中，并在 WSL 终端执行命令。
- **macOS**：安装适配 Intel / Apple Silicon 的 [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/)。
- 确认 `docker version` 和 `docker compose version` 正常，且 Docker 引擎已启动。
- 宿主机前端后续使用 **Node.js 24 LTS**；不需要在宿主机安装 Python、Slither、solc 或 Foundry。
- 首次构建需要访问 Docker Hub、Debian 软件源、PyPI、GitHub 和 `binaries.soliditylang.org`。网络代理通过 Docker Desktop / Docker 配置，不在镜像中硬编码镜像源或代理。

以下命令均在 `SmartContract-Audit` 项目根目录执行。Compose 不指定 `platform`，按宿主机选择 `linux/amd64` 或 `linux/arm64`。

Docker 构建配置统一位于 `docker/Dockerfile`，Compose 定义位于 `docker/compose.yml`，仅构建一个后端服务。

## 2. 固定工具版本

| 工具 | 版本 / 来源 |
| --- | --- |
| Python | 3.11.14，官方 `python:3.11.14-slim-trixie`，固定多架构镜像摘要 |
| FastAPI / Uvicorn | 0.165.0 / 0.55.0 |
| Slither | 0.11.6 |
| solc-select | 官方提交 `bb6e4440339fb2bc2e6e13ef5e1a545862eb635a`，包版本标记为 1.2.0 |
| solc | 预装 0.8.31、0.8.32，默认 0.8.31 |
| Foundry | v1.10.1，从官方多架构镜像复制工具，固定镜像摘要 |
| Pandas / Matplotlib | 3.1.2 / 3.11.2 |
| OpenAI SDK | 3.63.0，用于后续 OpenAI 兼容 LLM API 接入 |

`requirements.txt` 固定直接依赖版本，传递依赖尚未生成完整锁文件。正式实验时应同时保存镜像 ID、`pip freeze`、编译器版本和数据集划分，以记录实际运行环境。

## 3. 配置环境变量

Ubuntu、macOS 或 WSL：

```bash
cp .env.example .env
```

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

编辑项目根目录的 `.env`：

```dotenv
LLM_API_KEY=
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-flash
```

根据实际 API 服务修改 URL、模型并填写密钥。环境检查不调用 LLM，密钥留空也能启动。
Compose 通过 `env_file: ../.env` 读取根目录文件，不依赖当前终端的 `.env` 自动查找规则。
`.env` 已被 Git 和镜像构建上下文忽略，不要提交真实密钥。完整项目绑定挂载时，容器仍能读取该文件。

LLM CLI 每次读取挂载的根目录 `.env`，其配置修改不需要重建容器。其他依赖启动环境变量的进程，修改 `.env` 后重新创建容器使环境变量更新：

```bash
docker compose -f docker/compose.yml up -d --force-recreate
```

## 4. 启动与日常开发

```bash
# 构建并后台启动
docker compose -f docker/compose.yml up -d --build

# 查看状态
docker compose -f docker/compose.yml ps

# 进入后端 / 审计工具容器
docker compose -f docker/compose.yml exec backend bash

# 查看运行日志（Ctrl+C 仅退出日志查看）
docker compose -f docker/compose.yml logs -f backend

# 停止并删除容器，不删除编译器缓存
docker compose -f docker/compose.yml down
```

访问：

- 健康检查：<http://localhost:8000/health>，返回 `{"status":"ok"}`。
- FastAPI 接口文档：<http://localhost:8000/docs>。

端口仅绑定宿主机 `127.0.0.1:8000`。如果端口已被占用，先停止占用该端口的进程，或修改 Compose 中端口映射左侧的 `8000`。

整个项目绑定到 `/app`，包括 `backend/`、`datasets/`、`experiments/` 和 `validation/`。
本地代码、合约和数据修改会立即反映到容器；Uvicorn 监控 `backend/` 下的 Python 文件并自动重启。
已启用文件轮询，兼容 Docker Desktop 和 WSL2 挂载目录。修改 Python 依赖或 Dockerfile 后需重新构建。

`solc-cache` 命名卷保存已安装编译器与所选版本，重建容器后继续保留。
首次创建卷时会复制镜像预装的两个版本。需要恢复初始状态时执行 `docker compose -f docker/compose.yml down -v`，这会删除该编译器缓存卷。
容器以 root 运行以简化工具安装；Ubuntu / WSL 绑定目录中的新生成文件可能归 root 所有，可在宿主机按需调整所有者。

Vue 前端可在宿主机构建或以开发模式启动，命令见第 16 节。
最小 API 入口已允许来自 `http://localhost:5173` 和 `http://127.0.0.1:5173` 的开发跨域请求。

## 5. 环境验证

### Python、依赖和 Web API

```bash
docker compose -f docker/compose.yml exec backend python --version
docker compose -f docker/compose.yml exec backend pip check
docker compose -f docker/compose.yml exec backend python -c "import fastapi, pandas, matplotlib, openai; print('imports OK')"
curl -fsS http://localhost:8000/health
```

PowerShell 可用 `Invoke-RestMethod http://localhost:8000/health`。修改 `backend/main.py` 中的应用标题后检查日志，应能看到 Uvicorn 自动重载；接口文档标题也会更新。

### Slither、solc-select 和 Foundry

```bash
docker compose -f docker/compose.yml exec backend slither --version
docker compose -f docker/compose.yml exec backend solc-select versions
docker compose -f docker/compose.yml exec backend solc-select use 0.8.32
docker compose -f docker/compose.yml exec backend solc --version
docker compose -f docker/compose.yml exec backend solc-select use 0.8.31
docker compose -f docker/compose.yml exec backend forge --version
docker compose -f docker/compose.yml exec backend cast --version
docker compose -f docker/compose.yml exec backend anvil --version
```

### 编译简单合约

先进入容器：

```bash
docker compose -f docker/compose.yml exec backend bash
```

以下命令在容器的 Bash 中执行，测试文件仅写入 `/tmp`：

```bash
mkdir -p /tmp/audit-smoke/src
cat > /tmp/audit-smoke/src/Counter.sol <<'SOL'
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.31;

contract Counter {
    uint256 public count;

    function increment() external {
        count += 1;
    }
}
SOL

solc --bin --abi /tmp/audit-smoke/src/Counter.sol -o /tmp/audit-smoke/solc-output --overwrite
forge build --root /tmp/audit-smoke --use "$(command -v solc)" --offline
slither /tmp/audit-smoke/src/Counter.sol
exit
```

Foundry 显式使用 `solc-select` 的 `solc` 包装器，避免单独下载其他架构的编译器。后续在 `validation/` 使用时同样可执行：

```bash
docker compose -f docker/compose.yml exec -w /app/validation backend forge build --use /usr/local/bin/solc
```

### 目录挂载与环境变量

```bash
docker compose -f docker/compose.yml exec backend python -c "from pathlib import Path; assert all(Path('/app', p).is_dir() for p in ['backend', 'datasets', 'experiments', 'validation']); print('mounts OK')"
docker compose -f docker/compose.yml exec backend python -c "import os; assert all(k in os.environ for k in ['LLM_API_KEY', 'LLM_BASE_URL', 'LLM_MODEL']); print('LLM environment variables present')"
```

后一条命令只检查变量是否存在，不打印密钥，也不验证 LLM API 的连通性。
可以在宿主机 `datasets/contracts/` 临时创建一个文件，再在容器 `/app/datasets/contracts/` 读取，确认双端共享；验证后删除临时文件。

## 6. Solidity 多版本与 ARM64 限制

安装并切换新版本：

```bash
docker compose -f docker/compose.yml exec backend solc-select use 0.8.32 --always-install
```

单次运行可覆盖所选版本，不影响其他任务的全局选择：

```bash
docker compose -f docker/compose.yml exec -e SOLC_VERSION=0.8.31 backend solc --version
```

并行实验应使用单次环境变量覆盖，避免同时修改全局编译器版本。

依据 [solc-select 官方说明](https://github.com/crytic/solc-select#running-on-linux-arm)，Linux ARM64 的官方原生 solc 从 **0.8.31** 开始提供。PyPI 发布的 1.2.0 尚不包含这项支持，因此固定使用官方已合并的 [ARM64 支持提交](https://github.com/crytic/solc-select/commit/bb6e4440339fb2bc2e6e13ef5e1a545862eb635a)。

- `amd64` 可通过 `solc-select` 安装所需旧版本。
- `arm64` 默认使用原生 0.8.31 / 0.8.32，无需强制整容器模拟 amd64。
- ARM64 上遇到精确指定旧编译器的历史合约（例如 `pragma solidity 0.4.24`）时，不要修改 pragma 代替兼容性处理。可使用 amd64 实验机器，或按官方说明额外配置 `qemu-user`、`libc6-amd64-cross` 及 `QEMU_LD_PREFIX=/usr/x86_64-linux-gnu`。当前镜像不预装这套可选模拟环境，旧版 ARM64 编译不属于默认支持范围。

Foundry 使用 [官方镜像](https://getfoundry.sh/introduction/installation/#docker) `ghcr.io/foundry-rs/foundry:v1.10.1`，固定多架构摘要，仅复制 forge、cast、anvil 到 Python 镜像；Docker 自动选择 amd64 / arm64 原生工具。不使用第三方 Docker 镜像，默认不安装 Node.js、数据库、Nginx 或 Redis。

## 7. 本次实际验证记录

2026-12-03，在 macOS Apple Silicon + Docker Desktop 上构建并运行 `linux/arm64` 容器：

| 检查项 | 实际结果 |
| --- | --- |
| 最终构建入口 | `docker/Dockerfile` 构建、Compose 启动成功，未保留 `Dockerfile.backend` |
| Python 与依赖 | Python 3.11.14；`pip check` 通过；FastAPI、Pandas、Matplotlib、OpenAI SDK 导入成功 |
| 统计与绘图 | Pandas 基础计算与 Matplotlib Agg 绘图成功，临时图片写入容器 `/tmp` |
| FastAPI | 宿主机 `/health`、`/docs` 返回 HTTP 200；localhost:5173 跨域预检成功 |
| Slither | 0.11.6，实际分析 Counter 合约，102 个检测器执行完成，0 条检测结果 |
| solc-select | 0.8.31 → 0.8.32 → 0.8.31 切换成功，两版本均为原生 ARM64 ELF |
| Foundry | forge、cast、anvil 均为 1.10.1，均为原生 ARM64 ELF |
| Solidity 编译 | solc 和 `forge build --offline --use /usr/local/bin/solc` 均编译 Counter 成功，生成非空字节码 |
| 项目挂载 | 数据目录宿主机写入、容器读取，以及结果目录容器写入、宿主机读取均成功；临时文件已删除 |
| 环境变量 | 容器中三个 LLM 变量均与根目录 `.env` 一致，验证过程未输出密钥 |
| 热重载 | 应用标题修改及恢复均自动生效；两次保存间隔 2 秒，避开重启窗口 |
| Compose 生命周期 | `down` 后重新启动成功，容器为 healthy，编译器缓存及默认版本保留 |

快速连续修改并立即撤销时，实测曾遇到一次文件变化未触发第二次重载，重新保存后恢复正常。日常保存时应等待当前重载完成。
Ubuntu、Windows / WSL2 以及 `linux/amd64` 尚未实机运行验证；两种基础镜像均已确认包含 amd64 / arm64 清单。
上述 2026-12-03 环境验证使用不含密钥的模板值，未调用实际 LLM API；该记录不是漏洞检测对照实验结果。

## 8. Baseline 数据集（开发清单 3.1）

两批共 40 份公开合约，覆盖三类目标漏洞，包含 11 份目标范围内的负样本。
原始源码、去注释检测输入、固定来源提交、标签证据、编译器版本和哈希保存在 `datasets/`。
按 25 个底层项目/案例家族划分开发集 24 份、测试集 16 份，目前为待团队复核的草案。

```bash
docker compose -f docker/compose.yml exec backend python -m backend.services.dataset
docker compose -f docker/compose.yml exec backend python -m unittest discover -s tests -p test_dataset.py -v
```

历史编译器安装、ARM64 兼容配置、实际编译报告和完整样本表见 [数据集说明](datasets/README.md)。
标签基于公开证据和 AI 静态复核，尚未经过团队人工复核；未知类别不参与对应指标计算。
该数据集整理阶段不包含检测器实现、正式对照实验或 Foundry 漏洞复现。

## 9. 人工规则检测（开发清单 3.2）

独立 Python 规则检测器基于 solc AST，覆盖重入、访问控制、未检查外部调用，支持源码位置、检测依据、风险、耗时、错误状态和批量 JSON 输出。

```bash
docker compose -f docker/compose.yml exec -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu backend python -m backend.detectors.rules --dataset-split development --output experiments/results/rules-development.json
```

旧编译器/QEMU 安装沿用数据集说明。规则列表、单文件用法、45 项测试记录和已知误报见 [人工规则检测说明](docs/rules.md)。
本阶段仅运行开发集，测试集留给后续正式评估；当前 Web 平台与业务 API 见第 16 节。

## 10. Slither 静态分析（开发清单 3.3）

Slither 模块复用统一输入/结果接口，独立执行真实分析，支持类别与风险映射、代码定位、原始报告、耗时、错误分类和批量 JSON 输出。

```bash
docker compose -f docker/compose.yml exec -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu backend python -m backend.detectors.slither --dataset-split development --output experiments/results/slither-development.json
```

首批开发集历史汇总为 12 份成功、0 份执行失败、11 条目标范围发现，当前测试集结果见第 13 节。
Solidity 0.4.x 自动选择官方 legacy AST 兼容选项，其他版本使用默认 AST，沿用原始源码和编译器版本。
完整映射、71 项测试记录及已知误报/漏报见 [Slither 检测说明](docs/slither.md)。

## 11. LLM 智能合约审计（开发清单 3.4）

已接入 DeepSeek 官方 `deepseek-flash`，独立分析完整代码，输出三类漏洞、位置、原因和修复建议，记录原始响应、实际用量与估算费用。

```bash
# 离线验收历史 LLM 结果，不重新请求 API
docker compose -f docker/compose.yml exec backend python -m backend.services.audit --reports experiments/results/llm-development.json --output experiments/results/llm-development-unified.json
```

首批开发集 12/12 成功、10 条发现；单份验证与开发集共 13 次真实请求。98 项自动测试通过，自动测试不消耗 LLM API 额度。
真实 LLM 检测默认读取本地 `.env`，无需为 CLI 重建容器。新的实验会调用 API 并计费，请另存报告；历史数据使用统一服务离线导入。
完整配置、费用估算、异常处理、模型版本局限及一处标签争议见 [LLM 检测说明](docs/llm.md)。当前 Web 平台与业务 API 见第 16 节。

## 12. 统一审计结果（开发清单 3.5）

公共接口和模型统一方法、类别、风险、位置、说明、耗时及执行状态，提供统一 JSON 报告的验证、保存和读取。

```bash
docker compose -f docker/compose.yml exec backend python -m backend.services.audit --reports experiments/results/rules-development.json experiments/results/slither-development.json experiments/results/llm-development.json --output experiments/results/audit-development.json
```

该命令离线整理三份历史报告，无新增检测和 API 费用。当前共 12 个样本、36 条方法记录、31 条方法发现；原始时间、费用和代码哈希均保留。
116 项测试通过，字段约定、旧报告兼容和复现方式见 [统一审计说明](docs/audit.md)。3.6 对照实验及指标分析见下一节。

## 13. 对照实验与结果分析（开发清单 3.6）

测试集 16 份，三种方法共 48 条真实执行记录，46 条成功、2 条失败。每份合约逐类评估，共 14 个阳性、33 个阴性和 1 个未知（SCA-018 的访问控制）。

v2 共同成功口径的 F1 分别为 Rules 81.82%、Slither 70.00%、LLM 88.00%。用量、费用及逐样本结果见 [v2 报告](experiments/results/baseline-test-v2/analysis.md)。

v1 已完成 8 份测试合约 × 三种方法的真实检测，24/24 成功。每种方法评价 23 个已知标签组合，1 个未知标签排除；规则、Slither、LLM 的 F1 分别为 90.91%、80.00%、100.00%。漏报分别为 1、2、0 次，均发生在访问控制类别，已计分误报均为 0。

代码、源码、标签、划分和模型公共配置已保存实验快照。支持断点续跑、离线重算，导出 JSON、CSV 和 PNG/SVG 图表。

```bash
# 离线重算，不请求 API
docker compose -f docker/compose.yml exec -T backend python -m experiments.run --output experiments/results/baseline-test-v1 --analyze-only
```

完整口径、耗时费用、典型漏报和研究限制见 [实验说明](docs/experiments.md)，首轮报告见 [v1 分析](experiments/results/baseline-test-v1/analysis.md)。小规模公开样本上的结果不代表普遍检测能力；标签仍待团队人工复核。

## 14. 漏洞修复验证（开发清单 3.7）

已准备重入、访问控制、未检查外部调用三类原始/修复教学合约，以及 12 个 Foundry 测试，覆盖漏洞复现、攻击回归、正常功能与失败回滚/重试。统一脚本保存源文件快照、真实输出和 JSON/Markdown 对照报告。

```bash
# 重跑验收并保存到新目录，保留已完成的 v1 报告
docker compose -f docker/compose.yml exec -T backend python validation/verify.py --output experiments/results/repair-validation-v2
```

2026-12-04 已完成真实编译和验证：12 项通过、0 失败、0 跳过，3.7 清单已全部勾选。三类原始漏洞均在教学案例中复现，修复版阻断对应攻击，正常功能与失败回滚/重试通过。逐项结果见 [真实验证报告](experiments/results/repair-validation-v1/report.md)，案例范围和报告判定详见 [修复验证说明](docs/validation.md)。这些结论限于教学移植和所测场景，不代表数据集原合约已全面验证。

## 15. Web 页面设计方案

组件库网络调研、推荐选型、配色与尺寸、三页布局、微交互、响应式、接口衔接和 AI 开发 Prompt 见 [网页设计方案](docs/web-design.md)。该文档为后续实现依据，不代表 Web 页面或业务 API 已完成。


## 16. 可视化 Web 平台（开发清单第四部分）

合约审计、实验结果、漏洞案例三页已接入真实接口，支持内置样本/上传、三方法独立检测、代码定位、指标筛选、报告导出、修复 diff 和实际 Foundry 结果。

当前工作区已构建，可直接打开 **http://127.0.0.1:8000/**（启动已有后端：`docker compose -f docker/compose.yml start backend`）。

新克隆或修改前端后，在 `frontend` 运行 `npm ci`、`npm run build`（官方 Node.js 24），然后重启后端；开发时可使用 `npm run dev` 的 5173 端口。

任务逐条持久化，刷新查询原任务；服务中断后不会自动重发 LLM 请求。新增 7 项 Web 接口测试、既有回归、前端构建和真实浏览器流程均已通过。具体命令、API、验收记录及单进程本地部署边界见 [Web 运行说明](docs/web.md)。

## 17. Extension 第一阶段 · Slither + LLM

合约审计页支持内置样本和自包含 `.sol` 文件。勾选 **Slither + LLM** 后，Slither 用所选编译器分析源码，DeepSeek 读取带行号的完整源码及结构化目标告警，逐条确认或排除，并可补充具有源码证据的遗漏。页面展示原始告警、逐条复核依据、最终发现和来源。该选项通过服务端配置的 DeepSeek API 发送源码并计费。

实验结果页选择 `extension-test-v1` 即可切换共同成功或各方法可用指标、查询单个合约的复核记录、下载数据。Baseline v1/v2 可从同一菜单查询。[本机合约审计](http://127.0.0.1:8000/#/audit) · [本机四方法对照](http://127.0.0.1:8000/#/results?run=extension-test-v1)

16 份测试合约中，四种方法共同成功 14 份。总体 F1 依次为 Rules 81.82%、Slither 70.00%、独立 LLM 88.00%、协同方法 88.00%。协同成功 15/16，累计 257.56 秒，正式测试 16 次 API 调用，共 21,402 输入和 38,601 输出 Token。SCA-035 的输出截断已计入失败和费用。[完整指标、误差与费用分析](experiments/results/extension-test-v1/analysis.md)

## 18. Extension 第二阶段 · AI 辅助漏洞修复

在「合约审计」获得有目标发现的协同审计结果，点击「根据协同结果生成修复候选」，填写需要保留的功能。系统复用该次检测，将完整源码、solc 版本、发现和功能要求提供给已配置的 DeepSeek 模型。结果页显示完整 AI 代码、说明、差异、编译诊断和前后协同发现。与教学原始源码及版本匹配的任务还会执行 Foundry 安全和功能回归。有三个历史案例可直接查阅，无需调用 API。[本机 AI 辅助修复](http://127.0.0.1:8000/#/repair)

三份教学合约均生成完整候选并通过 solc 0.8.31 编译。目标发现分别由 1 条降为 0 条，3 项安全和 6 项功能回归全部通过。正式实验 9 次 API 调用，5,435 输入 / 7,508 输出 Token，估算 0.005075442–0.010150884 USD。逐例原文、用量、首次验证失败及同一候选的离线复验均已保存。[实验分析与运行命令](experiments/results/ai-repair-v2/analysis.md) · [逐案例对比](experiments/results/ai-repair-v2/comparison.csv)
