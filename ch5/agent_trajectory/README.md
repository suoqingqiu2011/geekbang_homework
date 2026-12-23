# Agent Trajectory Visualizer（Agent 对话轨迹图可视化）

> AI Agent 全栈工程师训练营 · 作业五：实现 Agent 对话轨迹图可视化
> 通过图形化三栏工作台展示一次完整对话的执行过程，帮助观察和分析对话的**总运行时长**、**轮次**，以及**每次调用的开始时间、持续时长、内容摘要与时间先后关系**。

---

## 1. 项目简介

- **项目名称**：Agent Trajectory Visualizer（系统代号 `agent-trajectory`）
- **需求来源**：`requirements/q5.md`（原文件 `../docs/q5.md`）与参考图 `requirements/image.png`（原文件 `../docs/image.png`）
- **核心目标**：将一次完整 Agent 对话的调用轨迹以「左栏工作区/会话 · 中栏统计与时间轴调用列表 · 右栏调用详情」三栏界面呈现，清晰展示：
  - 对话级：总运行时长、轮次、调用次数、状态细分（成功/失败/已取消/进行中）、Token 合计
  - 调用级：开始时间（绝对时间 + 相对偏移）、持续时长、内容摘要/预览/原始内容、调用类型、调用状态、模型/工具名称、错误信息、Token 与请求计时、父子调用关系
  - 时间关系：顶部类型时间概览条 + 行内甘特条共享同一时间比例尺，直观反映调用的先后与并行重叠关系
- **演示入口**：内置脱敏示例数据集（2 个工作区、3 个会话），默认打开即加载主示例会话 `sess-main`（3 轮、22 次调用、总时长 1 分 52 秒）及其首条调用；支持导入本地 `.json` 轨迹数据并持久化、删除导入会话
- **实现形态**：单体架构（FastAPI 后端同时提供 REST API 与前端构建产物静态托管），无数据库、无外部中间件、无外部 CDN，离线可运行

---

## 2. 功能特性

| 能力 | 说明 |
|------|------|
| 三栏轨迹可视化 | 左栏工作区 / 会话列表；中栏顶部统计栏 + 类型时间概览条 + 按轮次分组的调用列表与甘特条；右栏调用详情面板 |
| 对话级统计 | 总运行时长、轮次、调用次数、状态细分（成功 / 失败 / 已取消 / 进行中）、Token 合计 |
| 调用级信息 | 每次调用的开始时间、持续时长、内容摘要、调用类型、调用状态、模型 / 工具名称、Token、请求计时（首 Token 延迟 / 生成耗时 / 吞吐量）、错误信息、父子关系 |
| 时间先后关系 | 顶部时间概览条与列表甘特条共用同一时间比例尺（`offsetRatio` / `widthRatio`），色块位置 = 开始偏移、宽度 = 持续时长，并行调用各自成行、不合并 |
| 父子层级 | 父调用可折叠 / 展开其全部后代，子调用按 `depth` 缩进并带连接线，详情面板支持父子跳转 |
| 搜索与筛选 | 关键词搜索（`id` / `name` / `summary` / `type`）、调用类型多选、调用状态多选，实时匹配计数与一键清除 |
| 详情面板 | 概述 / 预览 / 原始内容三个标签页，原始内容格式化 JSON 展示并支持一键复制 |
| 本地导入 / 删除 | 导入符合 schema v1.0 的 `.json` 数据集（仅 `.json`、≤5MB），归入「本地导入」分组；导入会话可二次确认删除，内置示例只读 |
| 一键转换会话日志 | 导入弹窗选择 DeepSeek Harness 导出的 `.zip` / `.jsonl` / `.jsonl.zstd`、Pi v3、Qoder 或 Codex 的 `.jsonl`（≤50MB），后端自动解压（`.jsonl` 跳过解压）、定位并识别日志格式，转换为 schema v1.0 数据集导入（转换器按格式拆分于 `app/services/converters/`），结果面板可下载生成的 JSON；会话最终状态按末次调用状态推导，中途失败后重试/换工具恢复仍记为 `success` |
| 内置示例数据 | 2 个工作区、3 个会话，默认打开即加载主示例会话 `sess-main` 及其首条调用 |
| 交付与质量 | 后端 99 用例、前端 310 用例、真实服务集成 16 用例、真实浏览器验收 2 组全部通过；设计符合性 41/41、覆盖率与需求覆盖门禁全部通过（详见 §6） |

---

## 3. 技术栈与架构

### 3.1 技术栈

| 层次 | 技术选型 | 说明 |
|------|----------|------|
| 架构形态 | 单体架构（monolith） | 单 FastAPI 服务同时提供 `/api/v1` 接口与 `frontend/dist` 静态托管/SPA 回退 |
| 后端 | Python 3.11+（实测 3.14.7）+ FastAPI + Uvicorn + Pydantic v2 + pydantic-settings | 分层：`api/v1/routes` → `services` → `data`，公共配置/异常处理位于 `core/` |
| 前端 | JavaScript（ES2022+，非 TypeScript）+ Vue 3 + Vite 6 + Vue Router 4 + Pinia 2 | 无第三方 UI 库、无 axios、无外部 CDN；原生 CSS 设计令牌 + fetch + 内联 SVG |
| 数据存储 | 本地 JSON 文件（schema v1.0） | 内置示例 `data/samples/dataset.json` 只读；导入数据 `data/imported/<uuid>.json` 可写；无数据库、无 SQL（`deliverables/sql/README.md` 说明） |
| 测试 | 后端 pytest + pytest-cov + FastAPI TestClient；前端 Vitest 3 + @vue/test-utils + jsdom + v8 coverage | 另有真实 uvicorn 集成测试与真实 Chromium 浏览器验收 |
| 运维 | Docker 多阶段构建 + docker-compose + GitHub Actions CI 模板 + 部署/健康探针脚本 | 详见 §5.4 与 `deliverables/ops/` |

### 3.2 架构分层

```text
浏览器
  └─ 前端 Vue 3 SPA（开发态 Vite :5173，/api 代理 → :8000；生产态由后端 :8000 静态托管）
       ├─ views / layouts / components   视图层（24 个组件，仅消费 store getters）
       ├─ stores/trajectory.js           Pinia 全局状态（state / getters / actions）
       ├─ domain/*.js                    领域纯函数层（validation / metrics / callViewModel / tree / filters / format）
       └─ api/{http,trajectoryApi}.js    fetch 封装（超时、错误归一化）
  └─ 后端 FastAPI（127.0.0.1:8000）
       ├─ app/main.py                   CORS、请求体大小限制（导入 5MB / 日志转换 50MB）、请求日志、统一异常处理器、静态托管/SPA 回退
       ├─ app/api/v1/routes/            health / trajectory 路由（仅读请求与构造响应）
       ├─ app/services/                 dataset_service（合并/编排/删除）、validation_service（导入边界校验）、storage_service（JSON 读写/锁/原子替换）、converters/（会话日志转换：common + pipeline + dsh/pi/qoder/codex，dsh_converter.py 为兼容入口）
       ├─ app/schemas/                  Pydantic 模型（camelCase alias，schema v1.0）
       ├─ app/core/                     config（7 项环境变量）、errors（7 类领域异常/统一错误体）
       └─ data/                         samples/dataset.json（只读）+ imported/<uuid>.json（可写）
```

### 3.3 关键设计约定

- **职责边界**：后端只做读取/合并/导入边界校验/删除/会话日志转换（`converters/`）/静态托管，不计算 `SessionSummary` / `CallVM` / 甘特比例；所有摘要、排序、比例、父子树、过滤与格式化均由前端 `src/domain/**` 纯函数完成。
- **数据派生字段**：`GET /api/v1/dataset` 为每个会话附加 `source`（`sample` / `imported`，不落盘）；导入时忽略未知字段、不写入派生字段。
- **并发与原子性**：进程内单把 `threading.Lock` 串行化读取合并/导入/删除；导入先写同目录临时文件并 `fsync`，再 `os.replace` 原子替换；失败清理临时文件并返回 500 `STORAGE_ERROR`。
- **安全**：示例数据脱敏（`sk-****`、`Bearer <REDACTED>`）；日志仅记录方法/路径/状态码/耗时，不输出请求体/轨迹原文/Token；前端全部文本插值，无 `v-html`/`innerHTML`/`eval`（ESLint `vue/no-v-html: error`）；导入文件名由服务端 `uuid4()` 生成；本地默认绑定 `127.0.0.1`，CORS 白名单来自配置。

---

## 4. 依赖说明

| 组件 | 版本要求 | 说明 |
|------|----------|------|
| Node.js | >= 20（`package.json` 的 `engines.node`） | 前端开发、构建、测试；npm 随 Node.js 提供；容器构建使用 `node:22-alpine` |
| npm | 随 Node.js 提供 | 依赖安装与脚本执行（`package-lock.json` 已提交，容器内使用 `npm ci`） |
| Python | >= 3.11（开发环境实测 3.14.7） | 后端运行与测试 |
| 浏览器 | 支持 ES2022 的现代浏览器 | 推荐 Chrome / Edge 最新版，基准视口 1280×720 |

**前端依赖**（`deliverables/frontend/package.json`）：

- 运行依赖：`vue`（^3.5）、`vue-router`（^4.5）、`pinia`（^2.3）
- 开发依赖：`vite`（^6）、`@vitejs/plugin-vue`、`vitest`、`@vue/test-utils`、`@vitest/coverage-v8`、`jsdom`、`eslint`、`eslint-plugin-vue`、`@eslint/js`、`globals`

**后端依赖**（`deliverables/backend/requirements.txt` 与 `requirements-dev.txt`）：

- 运行依赖：`fastapi`（>=0.115,<1.0）、`uvicorn[standard]`（>=0.30,<1.0）、`pydantic`（>=2.7,<3）、`pydantic-settings`（>=2.3,<3）
- 开发 / 测试依赖：`pytest`、`pytest-cov`、`httpx2`、`ruff`

其他说明：

- 无数据库、无 Redis / 消息队列等中间件，数据以 UTF-8 JSON 文件存储。
- 无外部 CDN、无外链字体 / 图标 / 脚本，离线可运行。
- 运行不需要任何 API Key / Token / 密码。

---

## 5. 运行方式

以下命令以仓库中的 `agent_trajectory/deliverables/` 目录为起点（与项目实际目录结构一致）。

### 5.1 启动后端（开发态）

Bash（macOS / Linux）：

```bash
# 1) 进入后端目录
cd deliverables/backend

# 2) 创建虚拟环境
python3 -m venv .venv

# 3) 激活虚拟环境
source .venv/bin/activate

# 4) 安装运行依赖
pip install -r requirements.txt

# 5) 启动服务（开发态可加 --reload 热重载）
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

PowerShell（Windows）：

```powershell
# 1) 进入后端目录
cd deliverables/backend

# 2) 创建虚拟环境
python -m venv .venv

# 3) 激活虚拟环境（PowerShell；CMD 可用 .venv\Scripts\activate.bat）
#    也可不激活，直接使用 .venv\Scripts\python.exe
.\.venv\Scripts\Activate.ps1

# 4) 安装运行依赖
pip install -r requirements.txt

# 5) 启动服务（开发态可加 --reload 热重载）
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

启动后可检查：

- `GET http://127.0.0.1:8000/api/v1/health`（健康检查）
- `GET http://127.0.0.1:8000/api/v1/dataset`（合并后的数据集）
- `GET http://127.0.0.1:8000/docs`（FastAPI 自动接口文档，仅本地开发使用）

> 请保持工作目录为 `deliverables/backend`，默认的 `DATA_DIR=./data` 与 `FRONTEND_DIST_DIR=../frontend/dist` 均相对该目录解析。

### 5.2 启动前端（开发态）

另开一个终端。

Bash（macOS / Linux）：

```bash
cd deliverables/frontend
npm install
npm run dev
```

PowerShell（Windows）：

```powershell
cd deliverables/frontend
npm install
npm run dev
```

- 访问地址：`http://127.0.0.1:5173`
- Vite 开发服务器固定端口 `5173`（`strictPort: true`），并将 `/api` 代理到 `http://127.0.0.1:8000`；前端统一以相对路径 `/api/v1/...` 发起请求，因此需先启动后端。

### 5.3 生产 / 演示态（单进程静态托管）

Bash（macOS / Linux）：

```bash
# 1) 构建前端，产物输出到 deliverables/frontend/dist/
cd deliverables/frontend
npm install
npm run build

# 2) 启动后端（默认 FRONTEND_DIST_DIR=../frontend/dist，存在 dist 时自动托管前端）
cd ../backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

PowerShell（Windows）：

```powershell
# 1) 构建前端，产物输出到 deliverables/frontend/dist/
cd deliverables/frontend
npm install
npm run build

# 2) 启动后端（默认 FRONTEND_DIST_DIR=../frontend/dist，存在 dist 时自动托管前端）
cd ../backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- 访问地址：`http://127.0.0.1:8000/`
- 前后端同源，无需 CORS、无需代理；非 `/api/*` 的 GET 请求回退到 `index.html`，由前端路由接管（`/:pathMatch(.*)*` 重定向至 `/`）。
- 若 `dist/` 不存在，后端会跳过静态托管并继续提供 `/api/v1/*` 接口。

### 5.4 Docker 容器化运行（可选）

运维产物位于 `deliverables/ops/`：`Dockerfile`（多阶段构建：node:22-alpine 构建 `dist` → python:3.12-slim 运行，非 root `appuser`，`EXPOSE 8000`，内置 `HEALTHCHECK`）、`docker-compose.yml`（单服务、`127.0.0.1:8000:8000` 端口绑定、导入数据卷挂载、`restart: unless-stopped`、healthcheck）、`.dockerignore`（与上下文根 `deliverables/.dockerignore` 一致）。

Bash（macOS / Linux）：

```bash
cd deliverables/ops
docker compose up --build        # 或后台运行：docker compose up --build -d
docker compose ps                # 查看状态与健康情况
docker compose logs -f           # 查看日志
docker compose down              # 停止并移除容器
```

PowerShell（Windows）：

```powershell
cd deliverables/ops
docker compose up --build        # 或后台运行：docker compose up --build -d
docker compose ps                # 查看状态与健康情况
docker compose logs -f           # 查看日志
docker compose down              # 停止并移除容器
```

- 访问地址：`http://127.0.0.1:8000/`（仅绑定宿主机回环地址）。
- 导入数据通过卷挂载持久化到 `deliverables/backend/data/imported/`，示例数据只读打包在镜像内。
- 一键部署脚本：`bash deliverables/ops/deploy/deploy.sh up`（Bash，Git Bash / Linux / macOS；构建并等待健康检查通过，另支持 `down` / `status` / `logs` / `health` / `rollback`）。该脚本无独立 PowerShell 版本，Windows PowerShell 中安装 Git for Windows 后可直接执行同一条 `bash ...` 命令。
- 健康检查探针：`bash deliverables/ops/monitoring/healthcheck.sh`（Bash，默认检查 `http://127.0.0.1:8000/api/v1/health`，可用 `HEALTH_URL` 覆盖；退出码 0 表示健康）；PowerShell 中可直接探测：`Invoke-RestMethod http://127.0.0.1:8000/api/v1/health`。
- CI 模板：`deliverables/ops/.github/workflows/ci.yml`（GitHub Actions：后端 lint/pytest 覆盖率、前端 lint/coverage/build、Docker 镜像构建；复制到仓库根目录 `.github/workflows/` 后生效）。

### 5.5 环境变量（后端）

后端配置由 `deliverables/backend/app/core/config.py` 读取环境变量（支持读取 `deliverables/backend/.env`，`.env` 不入库）。所有变量均有默认值，默认配置即可启动，模板见 `deliverables/backend/.env.example`：

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `APP_HOST` | `127.0.0.1` | 服务监听地址（容器内为 `0.0.0.0`，由 compose 绑定宿主 `127.0.0.1`） |
| `APP_PORT` | `8000` | 服务监听端口（1~65535） |
| `DATA_DIR` | `./data` | 数据根目录，下含只读 `samples/` 与可写 `imported/` |
| `CORS_ORIGINS` | `http://127.0.0.1:5173,http://localhost:5173` | 允许跨域的前端源，逗号分隔；生产同源场景无需配置 |
| `MAX_IMPORT_BYTES` | `5242880` | 导入请求体最大字节数（5MB），与前端预检上限一致 |
| `MAX_CONVERT_BYTES` | `52428800` | 一键转换上传日志文件的最大字节数（50MB），与前端日志预检上限一致 |
| `FRONTEND_DIST_DIR` | `../frontend/dist` | 前端构建产物目录，相对后端工作目录解析 |
| `LOG_LEVEL` | `INFO` | 日志级别（`DEBUG` / `INFO` / `WARNING` / `ERROR` / `CRITICAL`） |

前端不读取环境变量，API 基址固定为相对路径 `/api/v1`。

### 5.6 数据目录约定

| 路径 | 权限 | 说明 |
|------|------|------|
| `deliverables/backend/data/samples/dataset.json` | 只读 | 内置示例数据集（schema v1.0），随代码提交，不应修改 |
| `deliverables/backend/data/imported/` | 可写 | 导入持久化目录，文件名由服务端 UUID 生成（`<uuid>.json`），运行数据不入库，仅保留 `.gitkeep` |
| `deliverables/backend/.env.example` | 只读模板 | 配置样例，`.env` 不入库（已 `.gitignore`） |

---

## 6. 测试与质量验证

### 6.1 测试命令

前端（工作目录 `deliverables/frontend`）：

Bash（macOS / Linux）：

```bash
npm test            # Vitest 单元测试（tests/**/*.spec.js，31 文件 310 用例）
npm run coverage    # 覆盖率报告（文本 + HTML，输出到 coverage/，阈值 80/70/80/80）
npm run lint        # ESLint 检查（含 vue/no-v-html 为 error）
npm run build       # 生产构建
```

PowerShell（Windows）：

```powershell
npm test            # Vitest 单元测试（tests/**/*.spec.js，31 文件 310 用例）
npm run coverage    # 覆盖率报告（文本 + HTML，输出到 coverage/，阈值 80/70/80/80）
npm run lint        # ESLint 检查（含 vue/no-v-html 为 error）
npm run build       # 生产构建
```

后端（工作目录 `deliverables/backend`，先安装开发依赖 `pip install -r requirements-dev.txt`）：

Bash（macOS / Linux）：

```bash
.venv/bin/python -m pytest --cov=app --cov-branch --cov-report=term   # 99 用例 + 覆盖率
.venv/bin/python -m ruff check app tests                              # 代码规范检查
```

PowerShell（Windows）：

```powershell
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-branch --cov-report=term   # 99 用例 + 覆盖率
.\.venv\Scripts\python.exe -m ruff check app tests                              # 代码规范检查
```

### 6.2 测试结果与覆盖率（2026-12-23 实测）

| 项目 | 结果 |
|------|------|
| 后端单元/API 测试 | **99 / 99 通过**（9 个测试模块：convert 27、import 21、validation 15、dataset 10、delete 10、sample_dataset 6、main 5、scaffold 3、health 2） |
| 后端覆盖率 | 行覆盖率 **89.80%**（2068/2303）、分支覆盖率 **76.24%**（799/1048）；`main.py` 单项 78.2%/47.1%、`converters/` 主要模块 76.2%~96.6%（总体达标） |
| 前端单元/组件/集成测试 | **31 文件 / 310 / 310 通过**（domain 70、api 18、components 183、stores 25、views/App/AppShell 14） |
| 前端覆盖率 | 语句/行 **98.57%**（4624/4691）、分支 **86.69%**（1205/1390）、函数 **98.25%**（168/171）（阈值 80/70/80/80 全部达标） |
| 代码规范 | 后端 `ruff check` 0 违规；前端 `npm run lint` 0 error / 0 warning |
| 真实服务集成测试 | **16 / 16 通过**（真实 uvicorn + 隔离 DATA_DIR + 构建产物静态托管：健康检查、初始合并、静态首页、SPA 回退、404、400、422、413、201 原子落盘、合并 source、409、403、200 删除、404 删除、数据恢复、CORS） |
| 浏览器验收测试 | **2 组 / 7 检查项通过**（真实 Chromium：统计胶囊「时长 1 分 52 秒 / 轮次 3 轮 / 调用 22 次」与 22 条调用行；搜索「生成修复」→「匹配 2 / 共 22 条」；清除恢复；详情三标签与格式化 JSON；切换会话统计更新；控制台 0 error） |
| 需求与规则覆盖 | 需求 REQ-001~REQ-022 **22/22（100%）**；规则 RULE-001~RULE-021 **21/21 已验证**；验收结论「通过」，无阻塞性 Bug |

### 6.3 质量门禁与流水线状态

| 门禁 | 阈值 | 实际 | 状态 |
|------|------|------|------|
| 设计符合性 | 100% | 41/41（D-001~D-020、F-001~F-012、Q-001~Q-003、FR-001~FR-003、O-001~O-003） | ✅ 通过 |
| 代码规范 | 0 Blocker/Critical | 后端/前端/运维均 0 / 0 / 0 / 0 | ✅ 通过 |
| 行覆盖率 | ≥80% | 后端 89.80% / 前端 98.57% | ✅ 通过 |
| 分支覆盖率 | ≥70% | 后端 76.24% / 前端 86.69% | ✅ 通过 |
| 需求→测试覆盖率 | ≥90% | 22/22（100%） | ✅ 通过 |

流水线阶段 0~7 全部完成（环境准备 → 需求拆分 → 开发任务计划 → 编码实现 → 设计符合性审查 → 代码质量审查 → 测试与覆盖率 → 交付汇总），用户已确认交付。完整审查与交付记录见 `check/`：

- `check/04-review.md`（设计符合性审查，41/41 符合）
- `check/05-quality.md`（代码质量审查，0 Blocker/Critical，登记可选优化 S-01~S-05）
- `check/06-coverage.md`（测试覆盖率报告：单元/集成/验收 + 覆盖率明细）
- `check/06-requirement-test-mapping.md`、`check/06-requirements-coverage.md`（需求/规则覆盖度量）
- `check/07-delivery.md`（交付汇总报告，交付状态 ☑）
- `check/00-env/pipeline-status.md`（流水线状态：阶段 0~7 全部 ✅）

---

## 7. 使用说明

### 7.1 界面三栏

| 区域 | 内容 |
|------|------|
| 左栏：工作区 / 会话 | 顶部应用标识与「导入轨迹」按钮；按工作区分组展示会话（工作区可折叠，默认展开），每个会话项显示状态圆点、标题、来源徽标（「示例」/「本地导入」）、`N 轮 · M 次调用 · 时长` 与相对时间；当前会话高亮并带 `aria-current`；导入会话右侧有删除按钮，示例会话只读无删除按钮 |
| 中栏：轨迹主视图 | 顶部吸顶统计栏（会话标题、会话状态、搜索框、统计胶囊）→ 类型时间概览条 → 筛选栏 → 按轮次分组的调用列表（每行含类型图标、名称、摘要、开始时间、持续时长、状态徽标、错误摘要与甘特条） |
| 右栏：调用详情 | 选中调用的详情面板：头部（类型图标、名称、状态、`第 N 轮 · 第 M 步`、关闭按钮）+ 标签栏（概述 / 预览 / 原始内容）；未选中时显示占位提示 |

窄屏（< 1024px）下右栏改为右侧抽屉或隐藏，< 1280px 时右栏收窄并可折叠，中栏支持横向滚动查看完整时间 / 甘特列。

### 7.2 顶部统计栏

- **总运行时长**：优先 `session.endTime - session.startTime`，缺失时回退为最早调用开始到最晚调用结束的跨度，按 `X ms` / `X.XX 秒` / `X 分 XX 秒` 格式化。
- **轮次**：会话内调用 `round` 去重后的数量（不取 `rounds.length`）。
- **调用**：会话内调用总数，后附状态细分「成功 N · 失败 M」（存在已取消 / 进行中时追加显示）。
- 若数据存在容错级告警（如 `summary` 超长、`round` 跳号、`durationMs` 与时间戳不一致等），统计栏显示「N 条数据告警」徽标，悬停可查看告警路径摘要。
- 搜索框：按 `id`、`name`、`summary`、`type` 不区分大小写子串匹配，纯客户端实时过滤。

### 7.3 时间概览条与列表甘特条读法

- 顶部概览条按调用类型分为 4 条泳道：**输入（user）蓝、模型（llm）紫、工具（tool）橙、系统（system）灰**；当前会话中无调用的类型泳道整行隐藏。
- 列表每行右侧的甘特条与概览条**共享同一时间比例尺** `[0, totalDurationMs]`：
  - 色块**左边缘位置** = 该调用相对会话开始的偏移比例（`offsetRatio`，`+mm:ss.SSS` 偏移见开始时间悬停提示）；
  - 色块**宽度** = 该调用持续时长占比（`widthRatio`），最短 2px 保证极短调用可见；
  - 色块**颜色** = 调用类型（输入蓝 / 模型紫 / 工具橙 / 系统灰）；
  - 失败调用的甘特条带错误色边框与警示标记；时长缺失（如 `running` 状态）显示 `—` 与 2px 灰色占位条。
- 时间重叠的并行调用各自独立成行、不合并，可直观看到并发区间。
- 概览条支持悬停查看名称 / 摘要 / 开始时间 / 时长，点击色块选中对应调用并联动列表与详情面板；选中色块与选中行均有明确描边 / 高亮。

### 7.4 状态语义

| 调用状态 | 文案 | 颜色语义 |
|----------|------|----------|
| `success` | 成功 / 已完成 | 绿色（`#2F9E5B`） |
| `error` | 失败 | 红色（`#E5484D`），行内显示错误摘要，详情显示错误码 / 消息 / 详情 |
| `cancelled` | 已取消 | 灰色（`#9CA3AA`） |
| `running` | 进行中 | 蓝色（`#456CE2`），可省略 `endTime` 与 `durationMs` |

会话状态枚举为 `success` / `failed` / `cancelled` / `running`（会话失败为 `failed`，调用失败为 `error`，二者不混用）。状态除颜色外均配文字或图标，不只依赖颜色传达。

> 会话状态语义（日志转换）：一键转换得到的会话以时间顺序**最后一个调用的状态**代表最终结果——末次 `error` → `failed`、末次 `cancelled` → `cancelled`、末次 `running` → `running`、其余 → `success`。agent 中途失败后经重试或切换工具恢复、最终成功交付的会话记为 `success`；中途失败调用仍以 `error` 状态、红色徽标与「失败 N」统计保留在轨迹中，可在筛选栏按状态「失败」快速定位。

### 7.5 会话切换、搜索筛选与父子折叠

- **会话切换**：点击左栏会话项；切换后重置为新会话首条调用，清空搜索词、类型 / 状态筛选与折叠状态，统计栏、概览条、列表、详情同步刷新。
- **搜索与筛选**：搜索框输入关键词；筛选栏的类型 chips（输入 / 模型 / 工具 / 系统）与状态 chips（已完成 / 失败 / 已取消 / 进行中）支持多选；计数区显示 `匹配 N / 共 M 条`；点击「清除筛选」一键清空搜索与筛选。筛选变化不改变当前选中调用。
- **父子折叠**：存在子调用的父调用行首显示展开 / 折叠箭头，点击后隐藏或展开其全部后代（可跨轮次）；折叠不改变选中调用，轮次耗时与匹配计数不受折叠影响。
- **选中联动**：点击调用行、概览条色块或详情面板中的父 / 子调用条目，三处同步高亮 / 切换；列表不可见（被筛选或折叠隐藏）时仅保留详情与概览条高亮，不触发滚动。

### 7.6 详情面板三标签

| 标签 | 内容 |
|------|------|
| 概述 | 来源（`请求 #seq`、`第 N 轮`、`第 M 步`）、状态、Token（合计与输入 / 输出）、类型、模型 / 工具名称；**请求计时**五项：开始时间、总时长、首 Token 延迟、生成耗时、吞吐量（缺失显示 `—`）；父子调用可点击跳转；失败调用展示错误码、消息与详情警示块 |
| 预览 | `preview` 纯文本展示（保留换行与空白）；若为 JSON 字符串则格式化展示；空值显示「暂无预览」 |
| 原始内容 | `raw` 以格式化 JSON 文本展示（等宽字体、可滚动不截断）；右上角「复制」按钮复制格式化文本并给出成功 / 失败反馈；空值显示「暂无原始内容」 |

切换调用时保持当前标签页；点击面板关闭按钮清空选中并显示「未选中调用」占位态。

### 7.7 导入本地轨迹 JSON

1. 点击左栏「导入轨迹」按钮（或空态引导按钮）打开导入弹窗。
2. 拖拽或选择本地 `.json` 文件（单文件）。前端预检依次为：扩展名必须为 `.json`；文件大小 ≤ 5MB（5,242,880 字节）；`JSON.parse` 成功；`validateTrajectory` 结构校验通过。
3. 预检通过后提交 `POST /api/v1/sessions/import`；后端做边界校验并原子写入 `data/imported/<importId>.json`。
4. 导入成功后弹窗关闭，自动选中首个新导入会话及其首条调用，新会话归入左栏「本地导入」分组，来源徽标为「本地导入」。
5. 失败时（前端预检错误或后端错误），弹窗内展示可读错误信息与字段路径明细（最多 10 条），**不修改现有数据集、选中会话、搜索与筛选状态**；后端常见错误码：`400 INVALID_JSON`、`409 DUPLICATE_SESSION_ID`（`session.id` 与示例 / 已导入 / 本次请求内重复）、`413 PAYLOAD_TOO_LARGE`、`422 VALIDATION_ERROR`（含 `details[]`）、`500 STORAGE_ERROR`。

### 7.7.1 一键转换会话日志（DeepSeek Harness / Pi v3 / Qoder / Codex）

1. 在导入弹窗拖拽或选择日志文件（单文件，≤50MB）,下面将会给出位置示例：
   - DeepSeek Harness：`~/.dsh/sessions/--C-Users-happy-Documents-<projet-name>--/session-<session-id>/session.v4.jsonl.zstd`
    或 DSH desktop界面下载`.zip`（`Download session log` / `/export` 导出包）、`.jsonl` ；
   ![dsh下载session日志](../docs/picture/deepseek_harness下载session-log.png)
   - Pi v3：`~/.pi/agent/sessions/--<path>--/<timestamp>_<session-id>.jsonl`（未压缩的 `.jsonl`，直接复制即可）；
   - Qoder：`~/.qoder-cn/projects/<project-slug>/<session-id>.jsonl`（国际版为 `~/.qoder`；注意不要选 `logs/sessions/**/segments/*.jsonl`，那是诊断日志）；
   获取session id的方式：
   ![Qoder获取session id](../docs/picture/qoder的session-id获取.png)
   - Codex：`~/.codex/sessions/YYYY/MM/DD/rollout-<time>-<session-id>.jsonl`（或 `$CODEX_HOME` 下同路径，桌面版与 CLI 共用；注意不要选 `session_index.jsonl` / `history.jsonl` / `logs_*.sqlite`）。
2. 弹窗按钮自动变为「**转换并导入**」，点击后以原始字节提交 `POST /api/v1/sessions/convert?filename=<文件名>`。
3. 后端按顺序完成：`.zip` 解压并定位会话日志（`.jsonl` / `.jsonl.zstd` 跳过解压，zstd 支持多帧解码）→ 解析会话头与事件流 → 自动识别 DSH 事件流、Pi v3 `message` 事件（Pi 按 `id`/`parentId` 取当前活动分支）、Qoder transcript（按 `active-leaf` 与 `parentUuid` 取当前活动分支）或 Codex rollout（首行 `session_meta`，按追加顺序归并 `response_item` 响应）→ 映射为 schema v1.0 数据集 → 校验并原子写入 `data/imported/<importId>.json`；会话 id 冲突时自动追加 `-2`、`-3` 后缀。
4. 成功后弹窗展示结果面板（会话数、调用数），提供「**下载 JSON**」获取生成的数据集副本（下载名按来源区分 `dsh-dataset-*` / `pi-dataset-*` / `qoder-dataset-*` / `codex-dataset-*`）；点击「完成」关闭弹窗，新会话已自动选中并归入左栏「本地导入」分组。
5. 失败时展示可读错误与字段明细；常见错误码：`422 CONVERSION_FAILED`（压缩包/日志无法解析、未找到会话事件）、`413 PAYLOAD_TOO_LARGE`（超过 50MB）、`500 STORAGE_ERROR`。

**会话状态推导**：转换得到的会话状态按时间顺序最后一个调用的状态映射（末次 `error` → `failed`、末次 `cancelled` → `cancelled`、末次 `running` → `running`、其余 → `success`）。模型/工具中途失败后经重试或改用其它工具恢复、最终成功收尾的会话记为 `success`（如 Pi/Codex 示例日志中 403、工具超时等失败调用仍保留 `error` 状态并进入统计）；若会话本身以失败调用收尾（如最终工具调用失败后结束）则为 `failed`。

**Pi v3 映射说明**：`message`（role `user`）→ user 调用并开启新轮次；`message`（role `assistant`）→ llm 调用（`message.timestamp` 为请求起点、条目 `timestamp` 为终点，`usage` 汇总 `input + cacheRead + cacheWrite` 为输入、`reasoning` 不重复累加）；`toolCall` 块 → tool 调用（`parentId` 指向当前 llm）；`toolResult` 按 `toolCallId` 回填结果、`isError` → `error`；`stopReason: "error"` → 失败调用（如 `HTTP_403`）、`"aborted"` → 已取消；`model_change` → 模型、`session_info` → 标题；`system` 消息、`thinking` 块、`compaction`、`branch_summary` 等忽略。

**Qoder 映射说明**：`workspace-directories` → 工作区目录、`runtime-config` → 模型；`user`（`origin.kind == "human"`）→ user 调用并开启新轮次；连续的 `assistant` 条目按 `message.id` 归并为一次模型响应 → llm 调用（条目 `timestamp` 为终点、起点取上一条事件结束时间，`usage` 的 `input_tokens + cache_creation + cache_read` 汇总为输入），`content` 里的 `thinking` / `text` / `tool_use` 块分别取推理、文本与工具调用（`tool` 的 `parentId` 指向当前 llm）；`user` 的 `tool_result` 块按 `tool_use_id` 回填工具终点、结果与错误（`toolUseResult.exitCode != 0` 或 `success: false` → `error`）；并行工具调用时多个 `tool_result` 是 `parentUuid` 的兄弟节点，转换时按 `tool_use_id` 补回；`attachment`（skill 清单 / 环境快照 / hook 输出）、`active-leaf`、`file-history-snapshot`、`last-prompt` 以及非人类输入的 `user` 注入内容（如 skill 正文）忽略；条目的图像块记为 `[图片]`，不保留 base64。

**Codex 映射说明**：首行 `session_meta`（`payload.session_id` / `payload.cwd`）→ 会话 id 与工作区；`turn_context` / `thread_settings_applied` → 模型；`response_item` 的 `message`（role `user`，排除 `<environment_context>` 等客户端注入）→ user 调用并开启新轮次，摘要 / 预览去掉桌面版「Files mentioned by the user / ## My request:」附件前缀与 `<image>` 路径标签；同一次响应的 `reasoning` / `message`（role `assistant`）/ `custom_tool_call` / `function_call` 归并为一次 llm 调用（起点取上一条事件的结束时间，终点取组内最后一条的时间，`reasoning` 正文不进入摘要），`custom_tool_call` / `function_call` → tool 调用（`parentId` 指向当前 llm，freeform `input` 代码取首行做摘要）；`custom_tool_call_output` / `function_call_output` 按 `call_id` 回填工具终点、结果与错误（输出首行 `Script failed`、`metadata.exit_code != 0` 或 `payload.status` 为 `failed`/`error` → `error`）；`token_usage_record` 或 `event_msg` 的 `token_count` → tokenUsage（`input_tokens` 已含 `cached_input_tokens`，`reasoning_output_tokens` 属于 output 不重复累加）；`event_msg` 的 `item_completed`（对 `response_item` 的 UI 层重复）、`world_state`、`compacted`、`developer` 注入与 base64 图片数据忽略（raw / preview 以 `[图片]` 占位）。

### 7.8 删除导入会话

- 仅 `source === "imported"` 的会话显示删除按钮；点击后弹出二次确认弹窗，确认后调用 `DELETE /api/v1/sessions/{sessionId}`。
- 删除成功后刷新数据集，回到默认主示例会话与首条调用，并清空搜索 / 筛选 / 折叠；若该导入文件已无剩余会话，后端会删除对应文件。
- 内置示例会话只读：界面不提供删除入口，后端也会强制返回 `403 READONLY_SESSION`。
- 删除失败（如 `404 SESSION_NOT_FOUND`、`500 STORAGE_ERROR`）时顶部显示错误提示条，本地数据保持不变。

### 7.9 错误与空态

| 场景 | 界面表现 |
|------|----------|
| 首次加载中 | 三栏骨架屏 +「正在加载轨迹数据…」 |
| 后端未启动 / 网络失败 / 超时 | 错误面板（含错误码与提示「无法连接后端服务，请确认服务已在 127.0.0.1:8000 启动」）+「重试」按钮 |
| 数据校验失败（阻断级） | 错误面板逐条列出 `path: message`，不渲染三栏业务内容 |
| 仅存在容错级告警 | 正常渲染，顶部统计栏显示告警数量徽标 |
| 暂无会话 / 当前会话无调用 | 空态引导文案 +「导入轨迹」按钮 |
| 搜索 / 筛选无匹配 | 「未找到匹配的调用」+ 匹配计数 +「清除筛选」按钮 |
| 未选中调用 | 详情面板占位提示「未选中调用」 |
| 字段缺失 | 计时 / 数值显示 `—`，内容类显示「暂无预览」/「暂无原始内容」，不出现 `undefined` / `null` |
| 组件渲染异常 | 根组件降级面板「页面渲染出现异常」+「重新加载」按钮，不白屏 |

---

## 8. 示例数据与演示入口

内置示例数据集位于 `deliverables/backend/data/samples/dataset.json`（只读、随代码提交、schema v1.0），全部内容为虚构对话并已脱敏（凭据仅使用 `sk-****`、`Bearer <REDACTED>` 等占位符）。

- **2 个工作区**：`ws-1`（agent-core 研发工作区）、`ws-2`（sandbox 快速验证）
- **3 个会话**：

| 会话 id | 工作区 | 标题 | 轮次 | 调用数 | 会话状态 | 总运行时长 | 覆盖要点 |
|---------|--------|------|------|--------|----------|------------|----------|
| `sess-main` | `ws-1` | 排查并修复支付回调超时 | 3 | 22 | `success` | 112000 ms（1 分 52 秒） | 四种调用类型齐全、并行重叠调用、LLM → 工具父子调用、1 次工具超时失败后重试成功、`tokenUsage` 与 `timing` |
| `sess-error` | `ws-1` | 同步库存数据并处理批量写入 | 2 | 10 | `failed` | 18000 ms | 工具调用失败、会话失败、含 `error.code` / `error.message` |
| `sess-quick` | `ws-2` | 查询北京今日天气 | 1 | 5 | `running` | 4000 ms | 短会话、含 1 条 `running` 调用（省略 `endTime` 与 `durationMs`，用于验证空值降级显示 `—`） |

演示入口：

1. 按 §5.1 / §5.2（或 §5.3 生产模式、§5.4 Docker）启动应用并打开页面；
2. 默认即加载主示例会话 `sess-main` 及其首条调用，无需任何额外操作即可看到总运行时长、3 个轮次与 22 次调用的时间轴；
3. 可在左栏切换到 `sess-error` / `sess-quick` 观察失败会话与进行中会话的展示；导入本地 JSON 可验证「本地导入」分组与删除流程。

运行截图（位于 `deliverables/frontend/docs/screenshots/`，基于最终构建 + 内置示例数据在 1440×900 视口截取）：

| 文件 | 内容 |
|------|------|
| `deliverables/frontend/docs/screenshots/01-main-workspace.png` | 主界面全貌：三栏布局、顶部统计（总运行时长 / 轮次 / 调用）、类型时间概览条、按轮次分组的调用列表与甘特条、调用详情面板 |
| `deliverables/frontend/docs/screenshots/02-error-call-detail.png` | 选中失败调用（`run_tests` 超时）时的行内错误摘要、详情面板错误信息警示区块与父子调用 |
| `deliverables/frontend/docs/screenshots/03-raw-content-tab.png` | 详情面板「原始内容」标签页：格式化 JSON 与复制按钮 |
| `deliverables/frontend/docs/screenshots/04-preview-tab.png` | 详情面板「预览」标签页与模型调用详情（Token / 请求计时） |

---

## 9. 数据格式与接口

### 9.1 轨迹数据格式（schema v1.0 摘要）

完整规范见 `deliverables/frontend/docs/trajectory-schema.md`。

- 顶层数据集：`{ schemaVersion: "1.0", generatedAt, workspaces[], sessions[] }`
- 工作区 `Workspace`：`id`、`name`
- 会话 `Session`：`id`、`workspaceId`、`title`、`agent`、`model`、`status`、`startTime`、`endTime`、`totalDurationMs?`、`rounds?`、`calls[]`；`GET /api/v1/dataset` 响应中额外带派生字段 `source`（`sample` / `imported`，不落盘）
- 轮次 `Round`（可选）：`round`、`title?`、`startTime?`、`endTime?`、`callIds?`
- 调用 `Call`：`id`、`parentId`、`round`、`turn?`、`seq`、`type`、`name`、`status`、`startTime`、`endTime?`、`durationMs?`、`summary`、`preview?`、`raw?`、`error?`、`tokenUsage?`、`timing?`
- 时间字段统一为 ISO 8601 带时区偏移、毫秒精度，如 `2026-12-15T09:30:00.000+08:00`
- `Call.type`：`user` / `llm` / `tool` / `system`；`Call.status`：`success` / `error` / `cancelled` / `running`；`Session.status`：`success` / `failed` / `cancelled` / `running`
- `summary` 为单行文本、≤200 字符；`status === "error"` 时必须提供 `error`（含非空 `code`、`message`）
- 校验分两层：前端 `validateTrajectory`（阻断级错误 + 容错级告警：`call.id` 唯一、`seq` 唯一递增、`round` 连续、`parentId` 语义与成环、`summary` 长度/换行、`durationMs` 与时间戳一致性等）；后端边界校验（JSON 可解析、顶层结构、必填/类型/枚举、`workspaceId` 引用覆盖、`session.id` 去重、`status=error` 时 `error` 必填、时间可解析与起止顺序、可选字段基础类型；错误明细最多 50 条）

### 9.2 后端接口（前缀 `/api/v1`）

| 方法 | 路径 | 用途 |
|------|------|------|
| GET | `/health` | 健康检查（返回 `status` / `service` / `version`，不读取数据文件） |
| GET | `/dataset` | 获取合并后的数据集（内置示例 + 导入数据，会话含派生 `source`） |
| POST | `/sessions/import` | 导入数据集 JSON（边界校验 + 原子持久化到 `data/imported/`，成功 201） |
| POST | `/sessions/convert?filename=` | 一键转换 DeepSeek Harness 日志（zip / jsonl / jsonl.zstd）、Pi v3 / Qoder / Codex 日志（jsonl）为 schema v1.0 数据集并导入，成功 201，响应附带生成的 `dataset` |
| DELETE | `/sessions/{session_id}` | 删除导入会话（内置示例只读返回 403，不存在 404，成功 200 并清理空文件） |

统一错误体：`{"error": {"code", "message", "details"?}}`；错误码：`INVALID_JSON`(400)、`READONLY_SESSION`(403)、`SESSION_NOT_FOUND`(404)、`NOT_FOUND`(404)、`DUPLICATE_SESSION_ID`(409)、`PAYLOAD_TOO_LARGE`(413)、`VALIDATION_ERROR`(422)、`CONVERSION_FAILED`(422)、`STORAGE_ERROR`(500)、`INTERNAL_ERROR`(500)。完整接口契约见 `design/04-api-design.md`。

---

## 10. 项目目录结构

```text
agent_trajectory/
├── README.md                              # 本文件：项目总说明
├── requirements/                          # 需求输入
│   ├── q5.md                              # 作业五需求文档（原 docs/q5.md）
│   ├── image.png                          # 参考界面图（原 docs/image.png）
│   └── README.md                          # 需求目录说明
├── design/                                # 系统级设计文档（架构师产出）
│   ├── _design-context.md                 # 事实表、决策摘要、跨文档引用索引、进度看板
│   ├── _module-split.md                   # 功能模块拆分清单
│   ├── _technical-decisions.md            # 技术决策清单（TD-01~TD-12 等）
│   ├── 01-tech-stack.md                   # 技术栈
│   ├── 02-system-architecture.md          # 系统架构与业务流程
│   ├── 03-database-design.md              # 数据模型与 JSON 文件存储设计
│   ├── 04-api-design.md                   # 接口设计（4 个端点 + 错误码 + 校验规则）
│   ├── 05-frontend-design.md              # 前端设计（状态/组件/交互/视觉/可访问性/安全）
│   ├── 07-deployment-design.md            # 部署设计（运行模式/环境变量/容器化/健康检查/日志）
│   ├── 08-security-design.md              # 安全设计（脱敏/渲染安全/路径安全/日志约束）
│   └── README.md                          # 设计目录说明
├── plans/                                 # 工作包、任务计划与任务设计
│   ├── WP-001~WP-009-*.md                 # 9 个工作包（数据模型、领域计算、布局、侧边栏、主视图、详情、导入、文档、测试）
│   ├── TASK-001.md / TASK-002.md          # 2 个开发任务计划
│   ├── DES-001-*.md / DES-002-*.md        # 2 个任务设计文档
│   ├── *-template.md                      # 流水线模板
│   └── README.md                          # 工作包/任务说明
├── check/                                 # 流水线审查与报告产物（阶段 0~7）
│   ├── 00-env/                            # 路径/架构决策/关键指标/范围/流水线状态
│   ├── 01-requirements.md                 # 需求理解摘要（REQ-001~REQ-022）
│   ├── 01-rules-extracted.md              # 控制规则提取（RULE-001~RULE-021）
│   ├── 01-traceability-matrix.md          # 需求追溯矩阵（设计/代码/测试/覆盖状态）
│   ├── 02-design.md                       # 设计审查检查单（结论列已回填 ✅）
│   ├── 03-framework.md                    # 代码框架交付验收
│   ├── 04-review.md                       # 阶段4 设计符合性审查（41/41 符合）
│   ├── 05-quality.md                      # 阶段5 代码质量审查（0 Blocker/Critical）
│   ├── 06-coverage.md                     # 阶段6 测试覆盖率报告（单元/集成/验收）
│   ├── 06-requirement-test-mapping.md     # 需求-测试映射（22/22）
│   ├── 06-requirements-coverage.md        # 需求/规则覆盖度量（100%）
│   ├── 07-delivery.md                     # 阶段7 交付汇总报告（交付状态 ☑）
│   ├── 04-review-task-*.md / 05-quality-task-*.md   # 各研发角色迭代级审查记录
│   └── README.md                          # check 目录产物说明
├── config/                                # 流水线中间件配置脚手架（本项目无数据库/中间件，运行时不使用）
│   ├── middleware.example.yaml
│   ├── .gitignore
│   └── README.md
└── deliverables/                          # 全部交付产物
    ├── .dockerignore                      # Docker 构建上下文根排除项（与 ops/.dockerignore 一致）
    ├── backend/                           # 后端（Python FastAPI）
    │   ├── app/
    │   │   ├── main.py                    # 应用工厂、中间件、统一异常处理、静态托管/SPA 回退
    │   │   ├── api/v1/{router.py,routes/{health,trajectory}.py}
    │   │   ├── core/{config.py,errors.py}
    │   │   ├── schemas/{common.py,trajectory.py}
    │   │   ├── services/
    │   │   │   ├── {dataset_service,storage_service,validation_service}.py
    │   │   │   ├── converters/            # 会话日志转换（common / pipeline / dsh / pi / qoder / codex）
    │   │   │   └── dsh_converter.py       # 兼容入口（转发 convert_bytes / DEFAULT_RAW_LIMIT）
    │   ├── data/
    │   │   ├── samples/dataset.json        # 内置示例数据集（只读，2 工作区 3 会话）
    │   │   └── imported/                   # 导入持久化目录（运行数据不入库，仅 .gitkeep）
    │   ├── tests/                          # pytest 测试（9 模块 99 用例）
    │   ├── requirements.txt               # 运行依赖
    │   ├── requirements-dev.txt           # 开发/测试依赖
    │   ├── pyproject.toml                 # ruff / pytest 配置
    │   ├── .env.example                   # 7 项环境变量模板
    │   └── .gitignore
    ├── frontend/                          # 前端（JavaScript + Vue 3 + Vite 6）
    │   ├── index.html                     # 挂载点 #app，无外部资源引用
    │   ├── package.json / package-lock.json   # 脚本：dev / build / preview / test / coverage / lint
    │   ├── vite.config.js                 # Vue 插件、@ 别名、/api 代理到 127.0.0.1:8000、Vitest 配置与覆盖率阈值
    │   ├── eslint.config.js               # ESLint 扁平配置（vue/no-v-html = error）
    │   ├── src/
    │   │   ├── main.js                    # 创建 App / Pinia / Router，注册全局 errorHandler
    │   │   ├── App.vue                    # 根组件：<RouterView /> + 异常降级面板
    │   │   ├── router/index.js            # 路由：/ 与 /:pathMatch(.*)* 重定向
    │   │   ├── stores/trajectory.js       # useTrajectoryStore（state / getters / actions）
    │   │   ├── api/
    │   │   │   ├── http.js                # fetch 封装、超时、错误归一化
    │   │   │   └── trajectoryApi.js       # fetchDataset / importDataset / convertSessionLog / deleteSession
    │   │   ├── domain/                    # 纯函数领域层（无 Vue / DOM / Pinia 依赖）
    │   │   │   ├── validation.js          # validateTrajectory / loadTrajectory
    │   │   │   ├── metrics.js             # computeSessionSummary
    │   │   │   ├── callViewModel.js       # buildCallViewModels（排序 / 时长 / 比例 / depth）
    │   │   │   ├── tree.js                # buildCallTree（父子树与降级规则）
    │   │   │   ├── filters.js             # filterCalls（搜索 / 类型 / 状态 / 轮次分组）
    │   │   │   └── format.js              # formatDuration / Timestamp / Offset / Token / Throughput / RelativeTime
    │   │   ├── layouts/AppShell.vue       # 三栏布局与响应式四态
    │   │   ├── views/TrajectoryWorkspaceView.vue  # 主工作台页面
    │   │   ├── components/                # 共 24 个组件
    │   │   │   ├── sidebar/               # SidebarPanel / WorkspaceGroup / SessionItem / ImportDialog / ImportDropzone / ImportResultPanel / ImportResultSummary / DeleteSessionModal
    │   │   │   ├── main/                  # TopStatsBar / WorkspaceBanners / TimelineOverview / FilterBar / RoundGroup / CallRow / EmptyState
    │   │   │   ├── detail/                # CallDetailPanel / DetailTabs / OverviewTab / PreviewTab / RawTab
    │   │   │   └── common/                # TypeIcon / StatusBadge / JsonViewer / BaseModal
    │   │   └── styles/
    │   │       ├── tokens.css             # 颜色 / 间距 / 字体 / 布局 / 层级设计令牌
    │   │       └── base.css               # reset、排版基线、focus-visible、动效降级
    │   ├── tests/                         # Vitest 测试（31 文件 310 用例）
    │   ├── coverage/                      # 覆盖率 HTML 报告（npm run coverage 生成）
    │   ├── dist/                          # 生产构建产物（npm run build 生成）
    │   └── docs/
    │       ├── DESIGN.md                  # 设计说明（信息清单、设计思路、实现方式、需求追溯）
    │       ├── trajectory-schema.md       # 轨迹数据格式规范（schema v1.0）
    │       └── screenshots/               # 4 张运行截图
    ├── ops/                               # 运维配置
    │   ├── Dockerfile                     # 多阶段构建、非 root、EXPOSE 8000、HEALTHCHECK
    │   ├── docker-compose.yml             # 单服务编排、127.0.0.1:8000、导入数据卷、healthcheck
    │   ├── .dockerignore                  # 与 deliverables/.dockerignore 一致
    │   ├── deploy/deploy.sh               # 部署脚本（up/down/status/logs/health/rollback）
    │   ├── monitoring/healthcheck.sh      # 健康检查探针（cron / 外部监控）
    │   └── .github/workflows/ci.yml       # CI 模板（复制到仓库根 .github/workflows/ 后生效）
    └── sql/README.md                      # 说明本项目无数据库、无 SQL，不放置任何 DDL/DML
```

---

## 11. 各子目录说明汇总

| 目录 | 用途 | 关键内容 / 说明 | 原 README（保留） |
|------|------|-----------------|-------------------|
| `requirements/` | 需求输入 | `q5.md`（作业五需求文档）与 `image.png`（参考界面图）；流水线阶段 1 据此拆分需求 REQ-001~REQ-022 与规则 RULE-001~RULE-021 | `requirements/README.md` |
| `design/` | 系统级设计文档 | 架构师按 8 步流程生成：协调文件（`_design-context.md`、`_module-split.md`、`_technical-decisions.md`）+ 编号设计文档（01 技术栈、02 系统架构、03 数据库/存储设计、04 API 设计、05 前端设计、07 部署设计、08 安全设计）；本项目无移动端，故无 `06-mobile-design.md` | `design/README.md` |
| `plans/` | 工作包与任务计划 | 9 个工作包 `WP-001~WP-009`、2 个开发任务 `TASK-001`（核心可视化）与 `TASK-002`（导入增强、测试与交付）、对应任务设计 `DES-001`/`DES-002`，以及流水线模板文件 | `plans/README.md` |
| `config/` | 中间件配置目录（流水线脚手架） | 原为 skill 阶段 0 读取的中间件连接配置（`middleware.example.yaml` / `middleware.local.yaml`）。本项目按设计不使用数据库/Redis 等中间件，运行配置统一由后端环境变量与 `.env` 提供（见 §5.5），此目录仅保留流水线脚手架文件 | `config/README.md` |
| `check/` | 审查与交付报告 | 阶段 0 环境准备（`00-env/`）、阶段 1 需求/规则/追溯矩阵、阶段 2/3 设计检查单与框架验收、阶段 4 设计符合性（`04-review.md`）、阶段 5 代码质量（`05-quality.md`）、阶段 6 覆盖率与需求覆盖（`06-*.md`）、阶段 7 交付汇总（`07-delivery.md`）；各研发角色迭代级审查记录 `04/05-review/quality-task-*.md` | `check/README.md` |
| `deliverables/frontend/` | 前端工程与交付文档 | 前端应用、测试、设计说明（`docs/DESIGN.md`）、数据格式规范（`docs/trajectory-schema.md`）、4 张运行截图 | — |
| `deliverables/backend/` | 后端工程 | FastAPI 应用、测试、示例数据、依赖与配置模板（详见 §5、§9、§10） | — |
| `deliverables/ops/` | 运维配置 | Dockerfile、docker-compose、.dockerignore、部署脚本、健康探针、CI 模板（详见 §5.4、§6.3） | — |
| `deliverables/sql/` | SQL 目录说明 | **本项目不使用关系型数据库，无 SQL 脚本**。数据存储采用本地 JSON 文件：内置示例 `deliverables/backend/data/samples/dataset.json`（只读）；导入数据 `deliverables/backend/data/imported/<importId>.json`（运行时写入）；存储设计详见 `design/03-database-design.md` | `deliverables/sql/README.md` |

---

## 12. 常见问题

| 问题 | 原因与处理 |
|------|------------|
| `npm run dev` 报端口占用 | Vite 固定 `5173` 且 `strictPort: true`。结束占用 5173 端口的进程；如修改端口，需同步将 `backend` 的 `CORS_ORIGINS` 改为新的前端源（直连后端调试时） |
| 后端启动报 8000 端口被占用 | 结束占用进程后按 PID 终止（PowerShell：`Get-NetTCPConnection -LocalPort 8000 \| Select-Object -ExpandProperty OwningProcess`；CMD：`netstat -ano \| findstr :8000`；Bash（macOS / Linux）：`lsof -i :8000`），或改用其他端口启动；若改端口，需同步修改 `frontend/vite.config.js` 中 `/api` 代理的 `target` |
| 页面提示「无法连接后端服务，请确认服务已在 127.0.0.1:8000 启动」 | 后端未启动或已退出。先在 `deliverables/backend` 启动 Uvicorn，再刷新页面或点击「重试」 |
| 浏览器控制台出现 CORS 错误 | 前端使用了非默认端口 / 源，但未同步 `CORS_ORIGINS`。在 `deliverables/backend/.env` 中补充实际前端源（逗号分隔，不使用 `*`）后重启后端；开发态通过 Vite 代理访问时通常不会触发跨域 |
| 访问 `http://127.0.0.1:8000/` 返回 404 或只显示 JSON | 未构建前端或 `FRONTEND_DIST_DIR` 路径不对。在 `deliverables/frontend` 执行 `npm run build`，确认从 `deliverables/backend` 启动且 `../frontend/dist/index.html` 存在 |
| 刷新非根路径（如 `/unknown`）404 | 确认处于生产单进程模式（由 FastAPI 托管 `dist` 并提供 SPA 回退），且请求路径不以 `/api` 开头 |
| 导入或转换失败：文件类型不支持 / 文件过大 | 前端预检拦截：导入轨迹仅接受 `.json`（≤ 5MB，5,242,880 字节）；会话日志仅接受 `.zip` / `.jsonl` / `.jsonl.zstd` / `.jsonl.zst`（≤ 50MB，52,428,800 字节）。压缩或拆分数据后重试 |
| 导入失败：`DUPLICATE_SESSION_ID`（409） | 导入的 `session.id` 与内置示例、已导入会话或本次请求内其他会话重复。修改 `sessions[].id` 后重新导入 |
| 导入失败：`VALIDATION_ERROR`（422） | 数据结构 / 必填字段 / 枚举 / 时间格式 / `error` 必填 / `workspaceId` 引用等校验不通过。按弹窗中的 `path: message` 明细修正文件，格式见 `deliverables/frontend/docs/trajectory-schema.md` |
| 转换失败：`CONVERSION_FAILED`（422） | 上传文件不是有效的会话日志：确认是 DeepSeek Harness `Download session log` / `/export` 导出的 `.zip`（含 `session*.jsonl[.zstd]`）、Pi v3 的 `~/.pi/agent/sessions/.../*.jsonl`、Qoder 的 `~/.qoder-cn/projects/<slug>/<session-id>.jsonl` 或 Codex 的 `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`；`details` 会给出原因 |
| 轨迹里有失败调用，但左栏会话圆点为何是绿色（`success`） | 会话状态表示**最终交付结果**而非历史调用：日志转换时按时间顺序最后一个调用的状态推导（末次 `error`→`failed`、`cancelled`→`cancelled`、`running`→`running`、其余→`success`）。中途失败后经重试或切换工具恢复的会话记为 `success`，失败调用仍保留 `error` 徽标、详情与「失败 N」统计，可在筛选栏按「失败」定位；若会话以失败调用收尾则为 `failed`（如内置 `sess-error`）。旧版本导入的会话如需刷新状态，删除后重新导入即可 |
| 导入失败：`STORAGE_ERROR`（500） | `DATA_DIR` 不可读 / 不可写，或示例 / 导入文件损坏。检查 `deliverables/backend/data/` 目录权限与文件内容 |
| 如何清空已导入的数据 | 停止后端后删除 `deliverables/backend/data/imported/*.json`（保留 `.gitkeep`），重启即可；内置示例 `data/samples/dataset.json` 为只读，不应修改 |
| `ruff` 命令找不到 | 在 `deliverables/backend` 激活虚拟环境并执行 `pip install -r requirements-dev.txt`，或直接运行（PowerShell：`.venv\Scripts\ruff.exe check app tests`；Bash：`.venv/bin/ruff check app tests`） |
| 需要重新生成运行截图 | 启动后端（`FRONTEND_DIST_DIR` 指向已构建的 `dist`）后访问 `http://127.0.0.1:8000/`，按 `deliverables/frontend/docs/screenshots/` 中四个场景截取并覆盖同名文件 |
| 容器 `unhealthy` 或导入数据丢失 | 确认容器内 `APP_HOST=0.0.0.0`、`APP_PORT=8000` 且 healthcheck URL 正确（`docker compose logs` 排查）；确认 compose 已挂载 `../backend/data/imported:/app/data/imported` 卷；可运行 `bash deliverables/ops/monitoring/healthcheck.sh`（Bash）或 `Invoke-RestMethod http://127.0.0.1:8000/api/v1/health`（PowerShell）单独探测健康状态 |
| 如何启用 CI 流水线 | 将 `deliverables/ops/.github/workflows/ci.yml` 复制到仓库根目录 `.github/workflows/ci.yml` 后生效（后端 ruff/pytest 覆盖率、前端 lint/coverage/build、Docker 镜像构建） |

---

## 13. 文档索引

| 文档 | 路径 | 说明 |
|------|------|------|
| 作业需求 | `requirements/q5.md` | 作业五原始需求与评分参考 |
| 需求摘要与规则 | `check/01-requirements.md`、`check/01-rules-extracted.md`、`check/01-traceability-matrix.md` | REQ-001~REQ-022、RULE-001~RULE-021 与追溯矩阵 |
| 系统设计 | `design/01-tech-stack.md` ~ `design/08-security-design.md`、`design/_technical-decisions.md` | 技术栈、架构、存储、API、前端、部署、安全设计 |
| 任务计划与设计 | `plans/TASK-001.md`、`plans/TASK-002.md`、`plans/DES-001-*.md`、`plans/DES-002-*.md`、`plans/WP-001~WP-009-*.md` | 工作包与开发任务设计 |
| 审查与质量报告 | `check/04-review.md`、`check/05-quality.md`、`check/06-coverage.md`、`check/06-requirement-test-mapping.md`、`check/06-requirements-coverage.md`、`check/07-delivery.md` | 设计符合性、代码质量、测试覆盖率、需求覆盖与交付汇总 |
| 流水线状态 | `check/00-env/pipeline-status.md` | 阶段 0~7 全部完成，交付确认记录 |
| 设计说明 | `deliverables/frontend/docs/DESIGN.md` | 轨迹图包含的信息、设计思路、实现方式、需求追溯、敏感信息检查 |
| 数据格式规范 | `deliverables/frontend/docs/trajectory-schema.md` | schema v1.0 字段、枚举、约束、完整示例、导入校验 |
| 运行说明与 FAQ | 本文件 §4、§5、§7、§12 | 依赖、运行方式、使用说明、常见问题 |
| 运行截图 | `deliverables/frontend/docs/screenshots/01~04*.png` | 主界面、错误调用详情、原始内容、预览 |
| 部署与运维 | `design/07-deployment-design.md`、`deliverables/ops/` | 运行模式、环境变量、Docker、健康检查、日志、部署/探针脚本、CI 模板 |

---

## 14. 安全与敏感信息说明

- 示例数据与文档全部为虚构内容并已脱敏：凭据仅使用 `sk-****`、`Bearer <REDACTED>` 等占位符，无真实 API Key / Token / 密码；全量检索 `sk-` / `Bearer` / `api_key` 仅命中占位符。
- `.env` 不纳入版本库（仅提交 `.env.example`）；运行不需要任何密钥。
- 后端日志仅记录方法、路径、状态码与耗时，不输出请求体、轨迹 `raw`/`preview` 原文与 Token；错误响应不泄漏堆栈与内部路径。
- 前端轨迹内容一律以文本插值 / 格式化 JSON 展示，无 `v-html` / `innerHTML` / `eval`；ESLint 将 `vue/no-v-html` 设为 error。
- 导入文件名由服务端 `uuid4()` 生成，`session_id` 不用于拼接文件路径；静态托管仅暴露 `frontend/dist` 并校验路径不越界；本地默认绑定 `127.0.0.1`，CORS 使用白名单。
