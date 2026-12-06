# 第四部分 Web 平台：运行与验收

## 访问

在合约审计页选择内置样本，或上传单文件并指定 solc 版本，再勾选 **Slither + LLM**。完成后可在「Slither + LLM 复核记录」展开所有原始告警，查看目标告警的确认或排除依据，并通过行号定位源码。最终发现中的 A 编号对应静态告警，L 编号对应模型补充。页面记录模型返回、用量和端到端耗时。

实验结果页的 `extension-test-v1` 展示四种方法，两个 Baseline 快照各展示三种方法。选择「逐样本协同复核」中的测试合约可直接查询历史记录，无需再次调用 API。对应接口为 `GET /api/results/{run_id}/reviews/{sample_id}`。[本机实验页](http://127.0.0.1:8000/#/results?run=extension-test-v1)

前端使用 Vue 3、TypeScript、Naive UI、ECharts 和 Shiki。合约审计、实验结果、AI 辅助修复和漏洞案例四个页面从本地后端读取数据。首次安装与构建见[项目 README](../README.md)。

已在当前工作区完成生产构建，后端可直接同源提供页面：

```bash
docker compose -f docker/compose.yml start backend
```

打开 **http://127.0.0.1:8000/**。页面采用 hash 路由，刷新不会丢失路径；接口文档位于 http://127.0.0.1:8000/docs 。这是一套本地团队研究平台，没有加入登录或多租户隔离，Docker 端口仅绑定本机。

## 修改前端后构建

宿主机需要官方 Node.js 24 LTS 与 npm；提交的 `package-lock.json` 固定实际安装版本。

```bash
cd frontend
npm ci
npm run build
cd ..
docker compose -f docker/compose.yml restart backend
```

首次构建后重启后端，让其挂载 `frontend/dist`。构建产物由 Git 忽略，其他成员首次克隆也需构建。重启服务前应等待审计任务结束，否则未完成方法会被标记为中断。

开发模式运行 `cd frontend && npm run dev`，访问 http://127.0.0.1:5173/ 。Vite 将 `/api`、`/health` 转发至 8000，无须在浏览器填写 API 地址或 DeepSeek 密钥。当前工具环境使用的 App 内置 Node 有 macOS 原生扩展签名限制，本次改用校验过官方 SHA256 的独立 Node 24.12.0 完成构建；没有修改系统安全配置。

## 页面能力

### 合约审计

- 内置公开样本选择与 `.sol` 上传，保留源码行号；自包含单文件、UTF-8、最多 200000 字节。不截断源码，不解析或执行上传的 HTML。
- 编译器选项来自容器实际安装目录，内置样本固定版本；上传合约需确认编译器。带 import 的上传输入会被拒绝。
- 可选择 Rules、Slither、独立 LLM 和 Slither + LLM，默认选前两项。使用模型的方法从服务端读取配置；界面显示源码发送与计费提示。
- 排队、运行、成功、失败按方法分别展示；已完成方法即时可见。某方法失败不被当成未发现漏洞，也不阻断其他方法。
- 漏洞列表按风险、类别、方法筛选；点击位置高亮证据行，支持查看证据和可选修复建议，提供代码复制与换行切换。
- 方法对比按类别显示检出/未检出/未选择/执行失败；不把不同方法告警自动合并成已确认漏洞。

### 实验结果

- 从实验目录读取 `evaluation.json`。实验选择器提供 `baseline-test-v1`（8 份）、`baseline-test-v2`（16 份）和 `extension-test-v1`（16 份）。链接中的 `run` 参数可直接定位指定报告。
- 展示 Precision、Recall、F1、TP/FP/TN/FN、FPR/FNR、分类 F1、整轮耗时、Token 与 API 估算区间。
- 支持漏洞类别与共同成功/各方法可用口径切换；零与 null 分开，未知标签不计入阴性。
- 误报、漏报与未知标签告警分别筛选，证据抽屉展示标签理由、来源和源码位置。
- 导出真实 CSV/JSON。费用保留“已保存尝试的估算”范围及上次中断可能产生未记录费用的说明。

### 漏洞案例

- 展示三类教学案例的机制、攻击步骤、修复策略、原始代码和修复代码。
- 使用统一 diff 正确呈现增加/删除及行映射，避免并排滚动错位；可单独切换查看完整原始/修复代码。
- 读取 `repair-validation-v1`，每类真实 4/4 断言通过；明确区分“原始漏洞已复现”和“当前攻击被阻断”。
- 检查当前源文件与人工参考报告哈希是否匹配，支持下载原始验证报告。

### AI 辅助修复

在协同审计的成功发现下点击「根据协同结果生成修复候选」，填写要保留的功能。修复页可查看原始源码、候选、差异、编译诊断和修复后复查。匹配教学原始合约及编译器时，后端运行已绑定的安全和功能回归套件。修复页还提供三个教学实验的历史记录和人工参考链接。[正式实验分析](../experiments/results/ai-repair-v2/analysis.md)

## API

| 方法与路径 | 功能 |
| --- | --- |
| GET `/health` | API 可连接状态，不代表每种检测器均可用 |
| GET `/api/settings` | 编译器列表、输入大小限制、LLM 配置状态；不返回密钥 |
| GET `/api/samples` | 样本列表 |
| GET `/api/samples/{id}` | 去注释审计源码、版本、SHA256；不传递真实标签给检测器 |
| POST `/api/uploads` | multipart 文件上传，字段名 `file` |
| POST `/api/audits` | 创建或复用幂等任务 |
| GET `/api/audits/{id}` | 查询输入、逐方法状态及统一结果 |
| GET `/api/results` | 已保存实验列表 |
| GET `/api/results/{run}` | 真实评估、公开配置、研究限制 |
| GET `/api/results/{run}/download/{name}` | 白名单报告文件下载 |
| GET `/api/results/{run}/reviews/{sample_id}` | 某份已保存的协同复核记录 |
| POST `/api/repairs` | 按审计任务或教学案例创建修复任务 |
| GET `/api/repairs/jobs/{job_id}` | 查看修复任务和逐阶段验证结果 |
| GET `/api/repairs/history`、`/api/repairs/history/{key}` | 教学修复实验总览及单例详情 |
| GET `/api/cases` | 案例目录 |
| GET `/api/cases/{id}` | 机制说明、源码、diff、Foundry 结果与哈希匹配情况 |
| GET `/api/cases/report/download` | 保存的 Foundry 原始报告 |

创建任务示例（`request_id` 必须为新的 UUID；同一提交网络重试时复用原 UUID）：

```json
{
  "request_id": "00000000-0000-4000-8000-000000000001",
  "sample_id": "SCA-001",
  "compiler_version": "0.4.24",
  "methods": ["rules", "slither"]
}
```

上传输入改用 `upload_id`，不能同时填写两种来源。已结束任务不会因 GET 或重启自动再次执行；主动再次执行会创建新任务，LLM 可能再次计费。

## 持久化与运行边界

任务与上传源码保存在 Git 忽略的 `.runtime/jobs/`、`.runtime/uploads/`。线程池最多同时处理两个任务，每个任务内按方法顺序执行；这是单后端进程的本地实现，不用于多 worker 横向部署。不要同时启动多个共享该目录的后端进程。

任务创建前使用锁与原子写入保存请求指纹；同一 request ID、相同输入会复用记录，改变输入会返回 409。前端提交前保存任务 ID，刷新仅发 GET，不自动重复 POST。服务重启时，未完成方法标记为中断，保留已完成方法；正在进行的模型请求可能已计费，不能据此声称零费用。

`.runtime` 中包含本机上传源码，请按团队的数据保留需求自行管理；当前没有定时清理、任务删除或账户权限功能。页面不把运行时源码放入 URL 或下发服务端密钥。

旧版 solc 的 ARM64 兼容安装沿用 `datasets/README.md`。当交叉运行时目录已存在时，API 进程设置 QEMU loader 前缀；不修改检测器算法、模型 Prompt 或全局 solc 版本。重建容器后若未安装旧编译器/QEMU，相关方法会明确失败，不能显示干净结果。

## 最终整合验收

2026-12-06，在 Linux 项目容器中运行完整测试套件，151 项通过。数据集结构校验通过，40 份审计输入均使用清单中的 solc 版本编译成功。TypeScript 和 Vite 生产构建通过。

通过 Windows 本机的 Edge 核对了四种审计选项，三轮检测实验分别显示 3、3、4 个方法指标卡和对应图表；三份 AI 候选均可查看代码差异及 Foundry 结果，三个对应的人工参考案例也可查询。另通过 HTTP 比对归档与导出的指标、CSV 和图表，并核对了冻结源码、代码、标签的哈希。这次验收复用了已保存的检测和修复结果，新增模型调用为 0。

## Baseline 阶段验收记录

- 完整回归 130 项通过；之后新增上传 import 词法边界测试，并再次运行 Web 专项 7 项，全部通过。原有 124 项与现有 7 项 Web 测试均已覆盖。
- TypeScript 类型检查与 Vite 生产构建通过，依赖锁文件已生成。
- 浏览器从内置 SimpleDAO 发起真实三方法审计：Rules、Slither、DeepSeek LLM 全部执行成功，各报告重入问题。网页本次新增 1 次成功的真实 LLM 请求，未为页面效果伪造或导入旧检测结果。
- 点击 Rules 位置成功高亮第 17 行；刷新恢复原任务，结果、耗时不变。
- 通过浏览器文件选择器上传 `ReentrancyVaultFixed.sol`，实际运行 Rules/Slither，均成功且未报告目标发现。此结果仅表示这两种方法未发现目标问题。
- 实验总体指标与保存报告一致；访问控制筛选后 Slither Precision 显示“—”，F1 显示 0；证据抽屉及未知标签边界检查通过。
- 案例页显示实际 4/4 Foundry 结果与原始/修复 diff。
- 390px 三页与 1280px 审计页检查未出现页面整体横向溢出；1440px 桌面截图检查通过，浏览器未出现错误或警告。

接口回归命令：

```bash
docker compose -f docker/compose.yml exec -T backend python -m unittest tests.test_web -v
```

前端状态与下载等仍建议团队按自身实际文件补充人工验收；本文只记录本次真实执行的检查，不将所有潜在攻击路径或所有设备都视为已测试。
