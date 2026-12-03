# SmartContract-Audit

Solidity 智能合约漏洞检测与 AI 辅助审计期末项目，当前处于 Baseline 环境搭建阶段。
后端、Slither、Solidity 编译器与 Foundry 共用一个 Linux 开发容器；Vue 前端在宿主机运行。
当前 API 仅提供环境健康检查，没有审计业务接口。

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
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4.1-mini
```

根据实际 API 服务修改 URL、模型并填写密钥。环境检查不调用 LLM，密钥留空也能启动。
Compose 通过 `env_file: ../.env` 读取根目录文件，不依赖当前终端的 `.env` 自动查找规则。
`.env` 已被 Git 和镜像构建上下文忽略，不要提交真实密钥。完整项目绑定挂载时，容器仍能读取该文件。

修改 `.env` 后重新创建容器使环境变量更新：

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

前端当前仍是空骨架，尚不能直接运行 `npm install` / `npm run dev`。后续完善 Vue 工程后在宿主机启动，不增加前端容器。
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
本地 `.env` 使用不含密钥的模板值，未调用实际 LLM API；此记录是环境验证，不是漏洞检测对照实验结果。
