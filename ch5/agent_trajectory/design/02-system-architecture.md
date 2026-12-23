# 02 系统架构设计

- 项目：Agent Trajectory Visualizer（系统代号 `agent-trajectory`）
- 文档版本：v1.0
- 生成时间：2026-12-16
- 生成角色：架构师
- 关联文档：`_design-context.md`、`_module-split.md`、`_technical-decisions.md`、`01-tech-stack.md`、`03-database-design.md`、`04-api-design.md`、`05-frontend-design.md`、`07-deployment-design.md`、`08-security-design.md`

---

## 1. 架构概述

### 1.1 架构类型

本系统采用**单体架构（monolith）**，对应决策 **TD-01**。单个 FastAPI 应用（服务名 `agent-trajectory-api`，版本 `1.0.0`）承载全部后端接口、数据读取/写入与静态资源托管；前端为独立构建的 Vue 3 单页应用（应用名 `agent-trajectory-web`），生产态构建产物由同一 FastAPI 进程托管，开发态由 Vite 独立启动并通过 `/api` 代理访问后端。系统不引入注册中心、API 网关、消息队列、缓存中间件，也不引入关系型/非关系型数据库。

### 1.2 系统边界

系统为本地单机工具，边界由三段组成：**浏览器 SPA ↔ FastAPI 单体服务 ↔ 本地 JSON 文件**，不依赖任何外部系统、第三方 API 或网络资源。

```text
┌──────────────────────────────────────────────┐
│  浏览器（本地 127.0.0.1）                      │
│  Vue 3 SPA：三栏轨迹可视化工作台               │
│  - 路由 / 全局 Store / 领域纯函数              │
│  - 组件渲染与用户交互                          │
└───────────────────┬──────────────────────────┘
                    │ HTTP /api/v1（JSON，RESTful）
                    │ 开发态：Vite /api 代理；生产态：同源访问
┌───────────────────▼──────────────────────────┐
│  FastAPI 单体服务 agent-trajectory-api         │
│  - 接口层：health / dataset / sessions import  │
│            / sessions/{session_id} delete      │
│  - 服务层：dataset_service / storage_service   │
│            / validation_service                │
│  - 核心层：config / errors / 异常处理器 / 中间件 │
│  - 静态托管：前端 dist（生产态）+ SPA 回退       │
└───────────────────┬──────────────────────────┘
                    │ 本地文件读写（进程内锁 + 原子替换）
┌───────────────────▼──────────────────────────┐
│  本地 JSON 文件                                │
│  - data/samples/dataset.json（内置示例，只读）  │
│  - data/imported/<uuid>.json（导入数据，可写）  │
└──────────────────────────────────────────────┘
```

**边界外（不做）**：用户登录与多角色权限、多租户、实时流式数据接入、外部数据库、远程对象存储、外部 CDN、移动端原生应用。

### 1.3 关键架构决策引用

| 决策ID | 决策内容 | 在架构中的体现 |
|--------|---------|---------------|
| TD-01 | 单体架构 | 单 FastAPI 进程 = 接口 + 服务 + 存储访问 + 静态托管；不生成应用架构拆分文档 |
| TD-02 | Python 3.11+ + FastAPI + Uvicorn + Pydantic v2 | 后端以 `uvicorn app.main:app` 启动，Pydantic 模型位于 `app/schemas/` |
| TD-03 | JavaScript（ES2022+）+ Vue 3 + Vite + Vue Router + Pinia | 前端 SPA 位于 `frontend/`，开发服务器 5173 端口，`/api` 代理至 8000 |
| TD-04 | JSON 文件存储（无数据库） | 示例只读文件 + 导入可写文件；进程内 `threading.Lock` + 临时文件 + `os.replace` 原子写入 |
| TD-06 | 前后端职责边界 | 后端负责存储、读取、导入边界校验、删除、静态托管；前端 `domain` 纯函数负责业务校验、统计计算、视图模型、过滤、格式化 |
| TD-05 | RESTful JSON，前缀 `/api/v1`，统一错误体 | 4 个端点，错误响应统一 `{ "error": { code, message, details } }` |
| TD-07 | 按业务域聚合 3 模块 | `trajectory-data`、`trajectory-view`、`delivery-quality` |
| TD-08 | 本地安全策略 | 默认绑定 `127.0.0.1`、CORS 白名单、导入 ≤5MB、纯文本渲染 |

### 1.4 架构原则

1. **单一数据口径**：会话摘要、调用视图模型、时间比例、过滤结果只由前端 `domain` 纯函数计算；后端只返回原始字段与派生 `source` 标识，不重复计算。
2. **单向依赖**：`trajectory-view` 依赖 `trajectory-data` 的 store / domain / api，不直接发起 HTTP；`delivery-quality` 横切验证，不承载业务代码；无循环依赖。
3. **失败不改数据**：导入与删除先校验、后原子落盘；失败返回统一错误体，既有示例与导入数据保持不变。
4. **开箱即用**：内置示例数据随仓库提供，默认配置即可本地启动；前端所有资源本地化，运行时不访问外网。
5. **约定优于配置**：环境变量 + 合理默认值，`.env` 与运行数据不入库。

---

## 2. 系统分层与模块

### 2.1 分层结构

系统在逻辑上划分为五层，自顶向下为：

| 层次 | 承载位置 | 主要内容 | 职责 |
|------|---------|---------|------|
| 展现层 | `frontend/src/layouts`、`views`、`components` | `AppShell.vue`、`TrajectoryWorkspaceView.vue`、`components/{sidebar,main,detail,common}` | 渲染三栏界面、展示统计/时间概览/轮次列表/详情，承接用户交互，仅消费 store 与 domain 的输出 |
| 前端应用层 | `frontend/src/{router,stores,api,domain,styles}` | `router/index.js`、`stores/trajectory.js`、`api/{http.js,trajectoryApi.js}`、`domain/*` | 路由、全局状态与联动、HTTP 封装与错误归一、业务校验/统计/视图模型/过滤/格式化纯函数、设计令牌 |
| 接口层（后端） | `backend/app/main.py`、`app/api/v1/**`、`app/core/**` | 4 个路由端点、CORS 与体积限制中间件、统一异常处理器、静态托管与 SPA 回退 | 协议转换（HTTP ↔ 服务层）、请求边界校验（JSON 解析、大小、结构、重复 ID）、响应与错误体统一 |
| 后端服务层 | `backend/app/services/**`、`app/schemas/**` | `dataset_service.py`、`storage_service.py`、`validation_service.py`、Pydantic 模型 | 数据集合并读取、导入校验与落盘、删除会话与清理、文件锁与原子替换 |
| 存储层 | `backend/data/**` | `data/samples/dataset.json`、`data/imported/*.json` | 内置示例（只读）与导入数据（可写）持久化；无数据库、无缓存 |

### 2.2 模块与依赖关系图

```mermaid
flowchart TB
  subgraph Q["delivery-quality 交付与质量保障"]
    Q_TEST["tests/** 单元测试与接口测试"]
    Q_DOC["README.md / docs/** 交付文档"]
    Q_OPS["ops/** 容器化与运维"]
  end

  subgraph V["trajectory-view 轨迹可视化"]
    V_VIEW["views/TrajectoryWorkspaceView.vue"]
    V_LAYOUT["layouts/AppShell.vue"]
    V_COMP["components/sidebar · main · detail · common"]
    V_ROUTER["router/index.js"]
    V_STYLE["styles/* 设计令牌与全局样式"]
  end

  subgraph D["trajectory-data 轨迹数据管理"]
    F_STORE["前端 stores/trajectory.js（Pinia）"]
    F_API["前端 api/http.js + api/trajectoryApi.js"]
    F_DOMAIN["前端 domain/* 纯函数"]
    B_HTTP["接口层 app.main + app.api.v1.router"]
    B_ROUTES["路由 app.api.v1.routes.health · trajectory"]
    B_SERVICE["服务层 dataset_service · storage_service · validation_service"]
    B_SCHEMA["模型 app.schemas.common · trajectory"]
    B_CORE["核心 app.core.config · errors"]
  end

  B_DATA["存储层 data/samples/dataset.json（只读） + data/imported/*.json（可写）"]

  V_ROUTER --> V_VIEW
  V_VIEW --> V_LAYOUT
  V_LAYOUT --> V_COMP
  V_VIEW --> V_COMP
  V_VIEW --> V_STYLE
  V_COMP --> F_STORE
  V_COMP --> F_DOMAIN
  F_STORE --> F_DOMAIN
  F_STORE --> F_API
  F_API -->|"HTTP /api/v1"| B_HTTP
  B_HTTP --> B_ROUTES
  B_ROUTES --> B_SERVICE
  B_ROUTES --> B_SCHEMA
  B_SERVICE --> B_SCHEMA
  B_SERVICE --> B_CORE
  B_SERVICE --> B_DATA
  B_HTTP --> B_CORE

  Q_TEST -.->|"验证"| D
  Q_TEST -.->|"验证"| V
  Q_OPS -.->|"容器化部署"| B_HTTP
```

**依赖规则**：

- `trajectory-view` → `trajectory-data`（前端部分）：组件只调用 store actions / getters 与 domain 纯函数，不直接 `fetch`，不自行实现统计与比例计算。
- `trajectory-data` 前端 → `trajectory-data` 后端：仅通过 `api/trajectoryApi.js` 与 `/api/v1` 契约交互，路径与字段以 `04-api-design.md` 为准。
- 后端接口层 → 服务层 → 模型/核心/存储；路由文件不直接读写文件系统，服务层不感知 HTTP 细节（仅抛出领域异常，由核心层统一转换）。
- `delivery-quality` 为横切模块，通过测试、文档、ops 配置验证和承载业务模块，不被任何业务模块反向依赖。

### 2.3 模块职责边界

#### `trajectory-data` 轨迹数据管理（WP-001、WP-002、WP-007）

| 维度 | 内容 |
|------|------|
| 后端职责 | `GET /api/v1/health` 健康检查；`GET /api/v1/dataset` 合并读取示例与导入数据并附加 `source`（`sample` / `imported`）；`POST /api/v1/sessions/import` 导入边界校验与原子持久化；`DELETE /api/v1/sessions/{session_id}` 删除导入会话（示例返回 403）；文件锁与原子替换；CORS、请求体大小限制、统一异常处理、请求日志、静态托管与 SPA 回退 |
| 前端职责 | `api/http.js` 统一请求与错误归一；`api/trajectoryApi.js` 提供 `fetchDataset`、`importDataset`、`deleteSession`；`stores/trajectory.js` 维护数据集、会话/调用选中、搜索筛选、加载/空/错误状态与异步动作；`domain/*` 纯函数提供 `validateTrajectory`、`loadTrajectory`、`computeSessionSummary`、`buildCallViewModels`、`buildCallTree`、`filterCalls`、`formatDuration`、`formatTimestamp`、`formatOffset`、`formatToken`、`formatThroughput` |
| 数据资产 | `data/samples/dataset.json`（schema v1.0 示例，只读）、`data/imported/*.json`（UUID 文件名的导入数据）、`frontend/docs/trajectory-schema.md` |
| 不包含 | 页面布局、可视化组件与交互渲染（归 `trajectory-view`）；测试与交付文档（归 `delivery-quality`） |

#### `trajectory-view` 轨迹可视化（WP-003、WP-004、WP-005、WP-006）

| 维度 | 内容 |
|------|------|
| 职责 | `AppShell.vue` 三栏布局与响应式；`TrajectoryWorkspaceView.vue` 主页面编排；侧边栏（`SidebarPanel.vue`、`WorkspaceGroup.vue`、`SessionItem.vue`、`ImportDialog.vue`）；主区（`TopStatsBar.vue`、`TimelineOverview.vue`、`RoundGroup.vue`、`CallRow.vue`、`FilterBar.vue`、`EmptyState.vue`）；详情面板（`CallDetailPanel.vue`、`DetailTabs.vue`、`OverviewTab.vue`、`PreviewTab.vue`、`RawTab.vue`）；公共组件（`TypeIcon.vue`、`StatusBadge.vue`、`JsonViewer.vue`、`BaseModal.vue`）；样式与设计令牌 |
| 不包含 | 不直接调用后端 HTTP（统一经 store / api 层）；不在组件内重复实现统计计算、比例计算、过滤算法（消费 `domain` 输出）；纯文本插值渲染，不使用 `v-html` / `innerHTML` |

#### `delivery-quality` 交付与质量保障（WP-008、WP-009 + 运维配置）

| 维度 | 内容 |
|------|------|
| 职责 | 后端 pytest 接口与服务测试、前端 Vitest 纯函数与组件交互测试、覆盖率报告与数据准确性验收清单；`README.md`、`docs/DESIGN.md`、演示截图/录屏、敏感信息检查；`ops/` 下 `Dockerfile`、`docker-compose.yml`、`.dockerignore` |
| 不包含 | 不承载业务功能代码实现；不改写业务模块源码 |

### 2.4 前后端职责边界（TD-06）

| 能力 | 后端（FastAPI） | 前端（Vue 3） | 边界约定 |
|------|----------------|--------------|---------|
| 数据集读取 | 读取并合并 `samples` + `imported`，按 `id` 去重，为会话附加派生 `source` | 调用 `GET /api/v1/dataset`，归一错误 | 后端不计算 `SessionSummary` / `CallVM` / 比例，避免两套口径 |
| 导入 | 请求体大小、JSON 可解析、顶层结构与必填结构、工作区/会话引用完整性、重复 session id 校验；UUID 文件名原子写入 | 文件类型 `.json` 与大小预检、错误明细展示、成功后刷新数据集并选中新会话 | 前端预检为体验优化，最终以服务端校验为准 |
| 删除 | 校验会话存在性与只读属性，删除导入文件并清理空文件 | 二次确认、发起删除、刷新并回退到默认示例会话 | 示例会话由后端强制返回 403 |
| 业务校验 | 仅结构/边界级校验 | `validateTrajectory` 校验 schema 版本、时间与枚举一致性、父子引用、轮次连续性、摘要长度等业务规则 | 前端允许附加属性（如 `source`），不将派生字段视为错误 |
| 统计与视图模型 | 不计算 | `domain/metrics.js`、`callViewModel.js`、`tree.js`、`filters.js`、`format.js` | 所有时长、轮次、Token、比例、偏移统一由 `domain` 产出；组件只渲染 |
| 静态托管 | 存在 `FRONTEND_DIST_DIR` 时托管 `dist`，非 `/api` 路径回退 `index.html` | 构建产物位于 `frontend/dist/` | 生产态同源无需 CORS；开发态由 Vite 代理 `/api` |
| 安全 | 绑定 `127.0.0.1`、CORS 白名单、体积上限、统一异常处理、日志脱敏 | 纯文本渲染防 XSS、不持久化敏感数据 | 详见 `08-security-design.md` |

---

## 3. 部署拓扑与运行模式

系统支持两种运行模式，二者共享同一套后端代码与 `/api/v1` 契约。

### 3.1 开发态（双进程）

- 后端：`uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`
- 前端：`npm run dev`，Vite Dev Server 监听 `127.0.0.1:5173`
- 代理：`vite.config.js` 中 `server.proxy['/api'] → http://127.0.0.1:8000`，前端代码始终请求相对路径 `/api/v1/...`
- CORS：后端白名单允许 `http://127.0.0.1:5173`、`http://localhost:5173`

```mermaid
flowchart LR
  B["浏览器 127.0.0.1:5173"] -->|"页面与静态资源（HMR）"| V["Vite Dev Server :5173"]
  B -->|"/api/v1/* 同源请求"| V
  V -->|"server.proxy('/api') 转发"| U["Uvicorn / FastAPI :8000"]
  U --> J["data/samples/dataset.json（只读）"]
  U --> I["data/imported/*.json（可写）"]
```

```text
开发态拓扑

  ┌──────────────┐   http://127.0.0.1:5173    ┌────────────────────┐
  │   浏览器      │ ─────────────────────────► │ Vite Dev Server    │
  │              │                             │  :5173             │
  │              │   /api/v1/* (经 Vite 代理)  └─────────┬──────────┘
  └──────────────┘                                       │ proxy → http://127.0.0.1:8000
                                                         ▼
                                              ┌────────────────────┐
                                              │ FastAPI (uvicorn)  │
                                              │ 127.0.0.1:8000     │
                                              └──────┬──────┬──────┘
                                                     │      │
                                       只读读取       │      │  写入/删除
                                                     ▼      ▼
                                             samples/      imported/
                                             dataset.json  *.json
```

### 3.2 生产 / 演示态（单进程单端口）

- 前端先执行 `npm run build` 生成 `frontend/dist/`。
- FastAPI 启动时检测 `FRONTEND_DIST_DIR`（默认 `../frontend/dist`，相对后端运行目录）存在则挂载静态资源：
  - `GET /assets/*` 等静态文件直接返回；
  - 非 `/api`、非静态文件的路径回退返回 `index.html`，由 Vue Router 接管（根路由 `/` 及 `/:pathMatch(.*)*` 重定向至 `/`）；
  - `/api/v1/*` 始终由接口层处理，优先级高于静态回退。
- 单端口 `127.0.0.1:8000`，前后端同源，无需 CORS。
- 容器化场景：`ops/Dockerfile` 多阶段构建（Node 构建前端 → Python slim 运行后端并内置 `dist`），`docker-compose.yml` 暴露 `8000:8000` 并挂载 `backend/data/imported` 卷持久化导入数据；详见 `07-deployment-design.md`。

```mermaid
flowchart LR
  B["浏览器 127.0.0.1:8000"] -->|"GET / 与 /assets/*"| U["FastAPI 单体服务 :8000"]
  B -->|"/api/v1/*"| U
  U -->|"静态托管 + SPA 回退"| DIST["frontend/dist"]
  U --> J["data/samples/dataset.json（只读）"]
  U --> I["data/imported/*.json（可写）"]
```

```text
生产态拓扑

  ┌──────────────┐   http://127.0.0.1:8000    ┌────────────────────────────────┐
  │   浏览器      │ ─────────────────────────► │ FastAPI 单体服务（Uvicorn）     │
  └──────────────┘                            │  · /api/v1/* → 接口层           │
                                              │  · 其余路径 → 静态资源 / index.html│
                                              │  · data/samples 只读、imported 可写│
                                              └────────────────────────────────┘
```

### 3.3 两种模式对比

| 对比项 | 开发态 | 生产 / 演示态 |
|--------|--------|---------------|
| 进程 | Vite Dev Server + Uvicorn 两个进程 | 单个 Uvicorn 进程 |
| 前端端口 | 5173 | 8000 |
| 后端端口 | 8000 | 8000 |
| 跨域 | 经 Vite `/api` 代理，同源访问 | 同源，无需 CORS |
| 静态资源 | Vite 内存服务，支持热更新 | `frontend/dist/` 由 FastAPI 托管 |
| 启动命令 | 后端 `uvicorn app.main:app --reload`；前端 `npm run dev` | 后端 `uvicorn app.main:app --host 127.0.0.1 --port 8000`（或 `docker compose up`） |
| 适用场景 | 本地开发、调试 | 演示、评分、容器部署 |

---

## 4. 核心业务流程

### 4.1 流程一：页面初始化加载

前端进入 `/` 后挂载 `TrajectoryWorkspaceView`，经 store 调用 `GET /api/v1/dataset` 获取合并数据集，再由 `domain` 纯函数完成业务校验与统计计算，默认选中主示例会话及其首条调用，渲染三栏界面。

```mermaid
sequenceDiagram
  autonumber
  participant U as 浏览器
  participant R as Vue Router / TrajectoryWorkspaceView
  participant S as useTrajectoryStore
  participant A as trajectoryApi
  participant B as FastAPI /api/v1
  participant DS as dataset_service
  participant FS as data/*.json

  U->>R: 访问 /
  R->>S: 触发 loadDataset()
  S->>S: status = loading（展示加载态）
  S->>A: fetchDataset()
  A->>B: GET /api/v1/dataset
  B->>DS: get_dataset()
  DS->>FS: 读取 samples/dataset.json + imported/*.json
  alt 读取或解析失败
    FS-->>DS: IO / JSON 异常
    DS-->>B: 抛出 StorageError
    B-->>A: 500 STORAGE_ERROR 统一错误体
    A-->>S: reject(HttpError)
    S->>S: status = error，记录可读消息
    S-->>R: 展示错误态与重试入口（不白屏）
  else 读取成功
    FS-->>DS: 原始 JSON
    DS->>DS: 合并、按 id 去重、会话附加 source（sample/imported）
    DS-->>B: Dataset
    B-->>A: 200 Dataset（camelCase）
    A-->>S: resolve(dataset)
    S->>S: validateTrajectory + loadTrajectory（domain）
    alt 业务校验通过
      S->>S: computeSessionSummary / buildCallViewModels / buildCallTree
      S->>S: 默认选中主示例会话，selectedCallId = 首条调用
      S-->>R: 渲染统计栏、概览条、轮次列表、详情面板
    else 业务校验失败
      S->>S: status = error，保存校验明细（path/message）
      S-->>R: 展示错误态，保留布局骨架，不白屏
    end
  end
```

**关键点**：

- 首屏可见总运行时长与轮次，由 `domain/computeSessionSummary` 计算后经 `TopStatsBar.vue` 渲染。
- 后端返回会话原始字段与派生 `source`；前端 `validateTrajectory` 允许附加属性。
- 网络失败、非 2xx、业务校验失败均进入错误态并提供重试，不导致白屏。

### 4.2 流程二：导入轨迹

用户在侧边栏触发导入入口，选择或拖拽 `.json` 文件，经 `ImportDialog.vue` 预检后由 store 发起 `POST /api/v1/sessions/import`，请求体为 Dataset JSON。后端完成体积、JSON 解析、结构/引用/重复 ID 校验后原子写入 `data/imported/`；前端成功后刷新数据集并选中新会话，失败时展示错误明细且不改动现有数据。

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant D as ImportDialog.vue
  participant S as useTrajectoryStore
  participant A as trajectoryApi
  participant B as FastAPI POST /api/v1/sessions/import
  participant V as validation_service
  participant ST as storage_service
  participant FS as data/imported/*.json

  U->>D: 选择或拖拽 .json 文件
  D->>D: 前端预检：扩展名 .json、大小 ≤ 5MB、读取文本
  alt 前端预检失败
    D-->>U: 展示类型/大小错误提示，不发起请求
  else 预检通过
    D->>S: importDataset(text)
    S->>S: importing = true
    S->>A: importDataset(text)
    A->>B: POST /api/v1/sessions/import（Content-Type: application/json）
    alt 请求体超过 MAX_IMPORT_BYTES
      B-->>A: 413 PAYLOAD_TOO_LARGE
    else JSON 无法解析
      B-->>A: 400 INVALID_JSON
    else JSON 可解析
      B->>V: 校验顶层结构、工作区/会话必填字段、引用完整性与重复 session id
      alt 结构或字段校验失败
        V-->>B: 校验明细（path/message）
        B-->>A: 422 VALIDATION_ERROR（含 details）
      else session id 与示例或已导入数据冲突
        V-->>B: 重复 ID 明细
        B-->>A: 409 DUPLICATE_SESSION_ID（含 details）
      else 校验通过
        B->>ST: 进程内锁 + 序列化 + 临时文件 + os.replace 写入 <uuid>.json
        alt 写入异常
          ST-->>B: IO 异常
          B-->>A: 500 STORAGE_ERROR（既有数据保持不变）
        else 写入成功
          ST-->>B: 返回新导入会话 id 列表
          B-->>A: 201 Created（导入结果 JSON）
        end
      end
    end
    alt 成功
      A-->>S: resolve(result)
      S->>S: 重新 loadDataset() 刷新合并数据集
      S->>S: activeSessionId = 新导入会话，selectedCallId = 其首条调用
      S-->>D: 关闭对话框并提示导入成功
      D-->>U: 界面切换到新导入会话
    else 失败（400/409/413/422/500）
      A-->>S: reject(HttpError，含 code / message / details)
      S->>S: 保留当前数据集与选中状态不变
      S-->>D: 传递错误信息与明细
      D-->>U: 在对话框内展示错误码、摘要与字段级明细
    end
  end
```

**关键点**：

- 校验顺序固定：体积（413）→ JSON 解析（400）→ 结构/字段与引用（422）→ 重复 ID（409）→ 原子写入（500）。
- 写入使用服务端 UUID 文件名，不使用用户输入拼接路径；写入前完成 JSON 序列化，失败不产生半成品文件；既有示例与导入数据不受影响。
- 导入成功后前端重新拉取 `/api/v1/dataset`，以服务端合并结果为准。

### 4.3 流程三：删除导入会话

用户在侧边栏对导入会话发起删除，经二次确认后由 store 调用 `DELETE /api/v1/sessions/{session_id}`；后端校验会话存在且非只读后删除对应导入文件并清理空导入文件；前端刷新数据集并回到默认示例会话。内置示例会话返回 403。

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant SB as SidebarPanel.vue
  participant S as useTrajectoryStore
  participant A as trajectoryApi
  participant B as FastAPI DELETE /api/v1/sessions/{session_id}
  participant ST as storage_service
  participant FS as data/imported/*.json

  U->>SB: 点击导入会话的删除入口
  SB->>SB: 二次确认（BaseModal），展示会话标题
  alt 用户取消
    SB-->>U: 关闭确认框，不发起请求
  else 用户确认
    SB->>S: deleteSession(sessionId)
    S->>S: deleting = true
    S->>A: deleteSession(sessionId)
    A->>B: DELETE /api/v1/sessions/{session_id}
    B->>ST: 加锁后定位会话归属
    alt 会话属于内置示例
      B-->>A: 403 READONLY_SESSION
    else 会话不存在
      B-->>A: 404 SESSION_NOT_FOUND
    else 会话属于导入数据
      ST->>FS: 删除对应 <uuid>.json；若导入文件已无会话则移除该文件
      alt 删除异常
        ST-->>B: IO 异常
        B-->>A: 500 STORAGE_ERROR
      else 删除成功
        B-->>A: 200 OK（删除结果 JSON）
      end
    end
    alt 成功
      A-->>S: resolve(result)
      S->>S: 重新 loadDataset() 刷新合并数据集
      S->>S: 若删除的是当前会话：回退到默认示例会话并重置 selectedCallId、清空搜索与筛选
      S-->>SB: 关闭确认框并提示删除成功
      SB-->>U: 侧边栏、统计栏、主视图、详情面板同步刷新
    else 失败（403/404/500）
      A-->>S: reject(HttpError)
      S->>S: 保留当前数据集与选中状态
      S-->>SB: 传递错误码与消息
      SB-->>U: 展示错误提示（只读会话提示不可删除）
    end
  end
```

**关键点**：

- 只读判定在后端强制执行，前端可对示例会话隐藏或禁用删除入口，但不能作为唯一防线。
- 删除前后端加锁并清理空导入文件，避免残留空文件影响合并读取。
- 删除当前会话后必须回退到默认示例会话，保证界面始终有可展示内容。

### 4.4 流程四：调用选中与筛选（前端内部流程）

该流程不涉及后端请求，展示组件 → store → domain → 组件的状态联动；调用选中与搜索/筛选均可独立触发，最终由 store 计算派生视图模型并同步到列表、概览条与详情面板。

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant C as CallRow.vue / TimelineOverview.vue / FilterBar.vue / SessionItem.vue
  participant S as useTrajectoryStore
  participant DM as domain（filterCalls / buildCallTree / buildCallViewModels）
  participant V as RoundGroup.vue / CallDetailPanel.vue / TopStatsBar.vue

  U->>C: 点击调用行/概览色块，或输入关键词/选择类型与状态，或切换会话
  C->>S: dispatch action（selectCall / setFilters / setActiveSession）
  alt 切换会话
    S->>S: activeSessionId = 目标会话
    S->>S: selectedCallId = 该会话首条调用
    S->>S: 清空搜索关键词与类型/状态筛选
  else 选中调用
    S->>S: selectedCallId = 目标调用 id
  else 筛选变更
    S->>S: 更新 searchKeyword / typeFilter / statusFilter
  end
  S->>DM: filterCalls（当前会话调用 + 筛选条件）
  DM-->>S: 匹配调用列表与匹配计数
  S->>DM: buildCallViewModels / buildCallTree（按当前会话）
  DM-->>S: CallVM 列表（偏移、比例、深度、子调用）与父子树
  alt 匹配结果非空
    S-->>V: 响应式更新
    V-->>U: 列表按轮次分组渲染并高亮选中项；概览条描边选中块；详情面板展示选中调用；显示匹配计数
  else 匹配结果为空
    S-->>V: 响应式更新
    V-->>U: 主视图展示 EmptyState（空匹配态），详情面板保留或提示无选中调用
  end
```

**关键点**：

- 所有统计与比例由 `domain` 纯函数计算并缓存于 store 的 getter/派生状态，组件不重复计算，避免 ≥100 次调用时重复遍历。
- 筛选只影响列表与匹配计数，不改变会话摘要与总运行时长口径。
- 切换会话时重置选中调用、搜索与筛选，确保三栏联动一致。

---

## 5. 工程目录结构

工程根目录为 `agent_trajectory/deliverables/`，目录约定与 `_design-context.md §3.5` 保持一致。

```text
deliverables/
├── backend/                              # 后端：Python FastAPI 单体服务（trajectory-data 后端 + delivery-quality 测试）
│   ├── app/                              # 后端应用包
│   │   ├── __init__.py
│   │   ├── main.py                       # 应用入口：create_app、CORS、请求体大小限制、异常处理器注册、路由挂载、静态托管与 SPA 回退
│   │   ├── core/                         # 核心基础设施
│   │   │   ├── __init__.py
│   │   │   ├── config.py                 # 环境变量读取与 Settings（APP_HOST/APP_PORT/DATA_DIR/CORS_ORIGINS/MAX_IMPORT_BYTES/FRONTEND_DIST_DIR/LOG_LEVEL）
│   │   │   └── errors.py                 # 领域异常（AppError 及子类）与统一错误体构造
│   │   ├── api/                          # 接口层
│   │   │   ├── __init__.py
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       ├── router.py             # /api/v1 聚合路由，挂载 health 与 trajectory 路由
│   │   │       └── routes/
│   │   │           ├── __init__.py
│   │   │           ├── health.py         # GET /api/v1/health
│   │   │           └── trajectory.py     # GET /dataset、POST /sessions/import、DELETE /sessions/{session_id}
│   │   ├── schemas/                      # Pydantic v2 请求/响应模型（camelCase 字段）
│   │   │   ├── __init__.py
│   │   │   ├── common.py                 # 统一错误体、健康检查、通用响应模型
│   │   │   └── trajectory.py             # Dataset/Workspace/Session/Round/Call 等模型与导入请求模型
│   │   └── services/                     # 后端服务层
│   │       ├── __init__.py
│   │       ├── dataset_service.py        # 合并示例与导入数据、去重、附加 source
│   │       ├── storage_service.py        # JSON 读写、进程内锁、临时文件 + os.replace 原子写入、导入文件管理与空文件清理
│   │       └── validation_service.py     # 导入边界校验：结构/必填/枚举/引用完整性/重复 session id，输出字段级明细
│   ├── data/                             # 数据存储（存储层）
│   │   ├── samples/
│   │   │   └── dataset.json              # 内置示例数据集（schema v1.0，只读，随仓库提交）
│   │   └── imported/
│   │       └── .gitkeep                  # 导入数据目录（运行时生成 <uuid>.json，内容不入库）
│   ├── tests/                            # 后端测试（delivery-quality / WP-009）
│   │   ├── conftest.py                   # pytest fixtures：临时数据目录、TestClient
│   │   ├── test_health.py                # 健康检查测试
│   │   ├── test_dataset.py               # 数据集读取、合并与 source 派生测试
│   │   ├── test_import.py                # 导入成功与 400/409/413/422/500 分支测试
│   │   └── test_delete.py                # 删除成功与 403/404/500 分支测试
│   ├── requirements.txt                  # 运行依赖（fastapi、uvicorn、pydantic 等）
│   ├── requirements-dev.txt              # 开发/测试依赖（pytest、httpx、ruff 等）
│   ├── .env.example                      # 环境变量样例（含默认值，不含任何密钥）
│   └── pyproject.toml                    # 项目元数据与 ruff/pytest 配置
├── frontend/                             # 前端：Vue 3 SPA（trajectory-data 前端 + trajectory-view + delivery-quality 文档与测试）
│   ├── index.html                        # SPA 入口 HTML
│   ├── package.json                      # 依赖与脚本（dev/build/test/coverage/lint）
│   ├── vite.config.js                    # Vite 配置：127.0.0.1:5173、/api 代理至 http://127.0.0.1:8000
│   ├── eslint.config.js                  # ESLint 扁平配置
│   ├── src/
│   │   ├── main.js                       # 应用入口：创建 Vue 实例、挂载 Pinia 与 Router
│   │   ├── App.vue                       # 根组件：承载 RouterView
│   │   ├── router/
│   │   │   └── index.js                  # 路由表：/（主工作台）、/:pathMatch(.*)* 重定向至 /
│   │   ├── stores/
│   │   │   └── trajectory.js             # useTrajectoryStore：数据集、选中态、筛选、加载/错误态、派生 getters、异步 actions
│   │   ├── api/
│   │   │   ├── http.js                   # 原生 fetch 封装：JSON 序列化、超时/网络错误归一、统一错误体解析
│   │   │   └── trajectoryApi.js          # fetchDataset / importDataset / deleteSession，对应 /api/v1 端点
│   │   ├── domain/                       # 前端领域纯函数（WP-002）
│   │   │   ├── validation.js             # validateTrajectory
│   │   │   ├── metrics.js                # loadTrajectory、computeSessionSummary
│   │   │   ├── callViewModel.js          # buildCallViewModels（偏移/比例/深度/子调用）
│   │   │   ├── tree.js                   # buildCallTree（父子关系树）
│   │   │   ├── filters.js                # filterCalls（关键词/类型/状态）
│   │   │   └── format.js                 # formatDuration / formatTimestamp / formatOffset / formatToken / formatThroughput
│   │   ├── layouts/
│   │   │   └── AppShell.vue              # 三栏布局容器与响应式
│   │   ├── views/
│   │   │   └── TrajectoryWorkspaceView.vue  # 主页面：初始化加载与三栏编排
│   │   ├── components/
│   │   │   ├── sidebar/                  # SidebarPanel.vue / WorkspaceGroup.vue / SessionItem.vue / ImportDialog.vue
│   │   │   ├── main/                     # TopStatsBar.vue / TimelineOverview.vue / RoundGroup.vue / CallRow.vue / FilterBar.vue / EmptyState.vue
│   │   │   ├── detail/                   # CallDetailPanel.vue / DetailTabs.vue / OverviewTab.vue / PreviewTab.vue / RawTab.vue
│   │   │   └── common/                   # TypeIcon.vue / StatusBadge.vue / JsonViewer.vue / BaseModal.vue
│   │   └── styles/                       # 全局样式、CSS 变量设计令牌（--color-*、--space-*、--font-*）、响应式规则
│   ├── tests/                            # 前端测试（delivery-quality / WP-009）
│   │   ├── domain/                       # 校验、统计、视图模型、父子树、过滤、格式化单测
│   │   └── components/                   # 核心组件与交互测试
│   ├── docs/                             # 交付文档（delivery-quality / WP-008）
│   │   ├── trajectory-schema.md          # 轨迹数据模型 schema v1.0 说明
│   │   ├── DESIGN.md                     # 轨迹图信息、设计思路与实现方式说明
│   │   └── screenshots/                  # 运行截图或录屏
│   └── README.md                         # 运行方式、依赖说明、使用说明
├── ops/                                  # 运维与容器化配置（delivery-quality）
│   ├── Dockerfile                        # 多阶段构建：Node 构建前端 → Python slim 运行后端并内置 dist
│   ├── docker-compose.yml                # 暴露 8000:8000，挂载 backend/data/imported 卷持久化导入数据
│   └── .dockerignore
└── sql/
    └── README.md                         # 说明本项目无 SQL/数据库，数据以 JSON 文件存储
```

**后端包结构要点**：

| 包/模块 | 职责 | 依赖 |
|---------|------|------|
| `app.main` | 应用工厂、中间件、异常处理器、路由与静态托管挂载 | `core`、`api.v1.router` |
| `app.core.config` | 读取环境变量并生成配置对象，提供默认值 | 无 |
| `app.core.errors` | 领域异常层次与错误体结构，错误码常量 | `schemas.common` |
| `app.api.v1.router` | 聚合 `/api/v1` 路由 | `routes.health`、`routes.trajectory` |
| `app.api.v1.routes.health` | 健康检查端点 | `schemas.common` |
| `app.api.v1.routes.trajectory` | 数据集读取、导入、删除端点，调用服务层 | `services`、`schemas.trajectory`、`core.errors` |
| `app.schemas.common` | 错误体与通用响应模型 | Pydantic |
| `app.schemas.trajectory` | 轨迹领域模型（camelCase）与导入请求模型 | Pydantic |
| `app.services.dataset_service` | 合并示例与导入数据集、去重、派生 `source` | `storage_service`、`schemas.trajectory` |
| `app.services.storage_service` | 文件读写、进程内锁、原子替换、导入文件清理 | `core.config` |
| `app.services.validation_service` | 导入边界校验与字段级明细 | `schemas.trajectory` |

**前端结构要点**：

- `src/api` 与 `src/domain`、`src/stores/trajectory.js` 归 `trajectory-data` 前端部分；`src/layouts`、`src/views`、`src/components`、`src/styles`、`src/router` 归 `trajectory-view`；`tests/`、`docs/`、`README.md` 归 `delivery-quality`。
- 组件只通过 `useTrajectoryStore` 与 `domain` 输出取数，不直接调用 `fetch`。
- 所有图标本地内联 SVG，不引用外部 CDN 或字体资源。

---

## 6. 配置与错误处理约定

### 6.1 环境变量

后端配置由 `app/core/config.py` 读取环境变量（支持读取本地 `.env`，`.env` 不入库），默认值保证本地开箱可运行。`backend/.env.example` 提供同名样例。

| 环境变量 | 说明 | 默认值 | 使用位置 | 约束 |
|---------|------|--------|---------|------|
| `APP_HOST` | 服务监听地址 | `127.0.0.1` | Uvicorn 启动 / `main.py` | 本地工具默认仅监听回环地址 |
| `APP_PORT` | 服务监听端口 | `8000` | Uvicorn 启动 | 1~65535 整数 |
| `DATA_DIR` | 数据根目录（包含 `samples/` 与 `imported/`） | `./data` | `config.py`、`storage_service.py` | 相对后端运行目录解析；目录不可写时启动/写入报 `STORAGE_ERROR` |
| `CORS_ORIGINS` | 允许跨域的前端源，逗号分隔 | `http://127.0.0.1:5173,http://localhost:5173` | `main.py` CORS 中间件 | 仅开发态需要；生产同源无需额外配置 |
| `MAX_IMPORT_BYTES` | 导入请求体最大字节数 | `5242880`（5MB） | 请求体限制中间件、`validation_service.py` | 正整数；超限返回 `PAYLOAD_TOO_LARGE` |
| `FRONTEND_DIST_DIR` | 前端构建产物目录 | `../frontend/dist` | `main.py` 静态托管 | 目录不存在时跳过静态托管（仅提供 API） |
| `LOG_LEVEL` | 日志级别 | `INFO` | 日志配置 | `DEBUG`/`INFO`/`WARNING`/`ERROR`/`CRITICAL` |

**配置约定**：

- 前端无需环境变量；开发代理固定指向 `http://127.0.0.1:8000`（`vite.config.js`），API 基地址使用相对路径 `/api/v1`，生产同源直接可用。
- 严禁在配置与代码中硬编码 API Key、Token、密码；示例数据使用占位符脱敏。
- `.env` 与 `data/imported/` 运行数据不提交版本库（仅保留 `.gitkeep`）。

### 6.2 统一错误响应格式

所有 4xx/5xx 错误响应均返回同一 JSON 结构（`Content-Type: application/json`）：

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "轨迹数据校验失败",
    "details": [
      {
        "path": "sessions[0].calls[1].startTime",
        "message": "startTime 必须为带时区的 ISO 8601 时间"
      }
    ]
  }
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `error.code` | string | 是 | 稳定的大写蛇形错误码，前端据此做分支与提示 |
| `error.message` | string | 是 | 人类可读的简短错误摘要，中文或中英混合均可，不含内部堆栈 |
| `error.details` | object[] | 否 | 字段级明细数组；校验类错误（`VALIDATION_ERROR`、`DUPLICATE_SESSION_ID`、`INVALID_JSON`、`PAYLOAD_TOO_LARGE`）必须提供，其余错误可为空或省略 |
| `error.details[].path` | string | 是 | 出错位置，使用点号与数组下标路径（如 `sessions[0].calls[1].startTime`）；整体性错误可用 `""` 或 `"$"` |
| `error.details[].message` | string | 是 | 该字段的错误说明 |

成功响应直接返回资源 JSON（HTTP 2xx，不额外包壳），字段统一 camelCase。

### 6.3 错误码清单

| 错误码 | HTTP 状态 | 触发场景 | 典型端点 |
|--------|----------|---------|---------|
| `INVALID_JSON` | 400 | 请求体不是合法 JSON，或文件为空/编码不可解析 | `POST /api/v1/sessions/import` |
| `READONLY_SESSION` | 403 | 尝试删除内置示例会话（`source = "sample"`） | `DELETE /api/v1/sessions/{session_id}` |
| `SESSION_NOT_FOUND` | 404 | 删除目标 `session_id` 不存在 | `DELETE /api/v1/sessions/{session_id}` |
| `NOT_FOUND` | 404 | 访问未定义的 API 路径，或未知路由 | 任意 `/api/v1/*` 未匹配路径 |
| `DUPLICATE_SESSION_ID` | 409 | 导入的 `session.id` 与内置示例或已导入会话重复 | `POST /api/v1/sessions/import` |
| `PAYLOAD_TOO_LARGE` | 413 | 导入请求体超过 `MAX_IMPORT_BYTES`（默认 5MB） | `POST /api/v1/sessions/import` |
| `VALIDATION_ERROR` | 422 | 顶层结构缺失、必填字段缺失或类型/枚举错误、时间格式非法、`workspaceId` 引用不存在、`parentId` 引用非法、摘要超长等；也包括 FastAPI 路径/查询参数校验失败 | `POST /api/v1/sessions/import`、参数校验失败的所有端点 |
| `STORAGE_ERROR` | 500 | 数据目录不可读/不可写、JSON 文件损坏、原子写入或删除文件失败 | 所有读写数据的端点 |
| `INTERNAL_ERROR` | 500 | 未预期异常（兜底），响应不暴露堆栈与内部路径 | 所有端点 |

### 6.4 异常处理器统一转换

后端在 `app/core/errors.py` 中定义领域异常基类（携带 `code`、`http_status`、`message`、`details`）及对应子类；`app/main.py` 在应用工厂中注册 FastAPI `exception_handler`，将各类异常统一转换为上述错误体：

| 异常来源 | 处理器 | 转换结果 |
|---------|--------|---------|
| 领域异常（如 `InvalidJsonError`、`ValidationError`、`DuplicateSessionIdError`、`ReadonlySessionError`、`SessionNotFoundError`、`PayloadTooLargeError`、`StorageError`） | 领域异常处理器 | 按异常携带的 `code` / `http_status` / `details` 输出统一错误体 |
| `fastapi.exceptions.RequestValidationError`（Pydantic 请求体/路径/查询参数校验失败） | 请求校验异常处理器 | 映射为 `VALIDATION_ERROR`(422)，将错误定位信息转为 `details[].path` 与 `message` |
| `starlette.exceptions.HTTPException`（框架层 404/405 等） | HTTP 异常处理器 | 404 映射为 `NOT_FOUND`，其余按状态码映射到最接近的错误码，并输出统一错误体 |
| 请求体超限检测 | 请求体大小限制中间件（在路由前检查 `Content-Length` 与流式累计字节数） | 抛出领域异常，返回 `PAYLOAD_TOO_LARGE`(413)，不读取完整请求体入内存 |
| 未捕获异常 `Exception` | 兜底异常处理器 | 记录 `ERROR` 级日志（不含请求体与 token），返回 `INTERNAL_ERROR`(500) 通用文案 |

**约定**：

- 路由处理函数只抛出领域异常或返回模型，不自行拼装错误 JSON；错误体构造集中在 `core/errors.py`。
- 错误响应不暴露 Python 堆栈、绝对文件路径、导入文件内部 UUID 文件名等实现细节；需要排查时写服务端日志。
- 前端 `api/http.js` 统一解析错误体为 `HttpError { status, code, message, details }`，网络异常与超时归一为前端可读错误；store 据此设置错误态。

---

## 7. 非功能性设计

### 7.1 性能

| 目标 | 设计措施 |
|------|---------|
| 单会话 ≥100 次调用时滚动、切换、筛选流畅 | 调用列表使用稳定 `id` 作为 `v-for` key，仅渲染当前会话的调用；父子折叠只做可见性过滤；甘特条宽度/偏移由 `domain` 预计算为数值，组件不做时间换算 |
| 避免重复计算 | `SessionSummary`、`CallVM`、父子树按会话维度在 store 中记忆化（依赖会话对象引用/标识与筛选条件），切换会话或刷新数据集时才重算；筛选仅对当前会话调用执行 `filterCalls` |
| 比例口径统一 | 时间偏移 `startOffsetMs`、`offsetRatio`、`widthRatio`、`depth`、子调用集合全部由 `domain/callViewModel.js` 按会话起止时间统一计算；总运行时长由 `domain/metrics.js` 计算，组件不自行取差值 |
| 接口响应 | `GET /api/v1/dataset` 本地文件读取 + 内存合并，示例与导入数据为 KB~MB 级，目标 1 秒内返回；仅返回原始字段与派生 `source`，不附带冗余统计 |
| 配置与日志 | 静态资源由 FastAPI 直接托管，不经过额外反向代理；日志按 `LOG_LEVEL` 控制详细程度，不记录请求体以降低 IO 开销 |

### 7.2 可用性

| 目标 | 设计措施 |
|------|---------|
| 默认示例开箱即用 | `data/samples/dataset.json` 随仓库提供，`GET /api/v1/dataset` 启动即可返回；前端首屏默认选中主示例会话及其首条调用，无需用户操作即可看到总运行时长、轮次与调用列表 |
| 校验失败不白屏 | 页面初始化对接口错误与业务校验失败均有错误态分支，保留三栏布局骨架并展示错误消息与字段级明细；导入失败保留当前数据集与选中状态 |
| 三态覆盖 | 加载态（骨架或加载提示）、空态（无会话、筛选无匹配）、错误态（网络/接口/校验失败）在 `TrajectoryWorkspaceView` 与主区组件中均有明确呈现，并提供重试入口 |
| 失败反馈可读 | 统一错误体含 `code`、`message`、`details`；`ImportDialog` 直接展示字段级错误路径与说明；`DELETE` 对只读会话提示不可删除 |
| 数据不被破坏 | 导入校验通过后才执行原子写入；写入失败不产生半成品文件；删除只作用于导入数据；删除当前会话后自动回退至默认示例会话 |

### 7.3 安全

遵循 **TD-08**，完整威胁模型、检查清单与处置见 `08-security-design.md`，架构层要点如下：

| 方面 | 措施 |
|------|------|
| 监听范围 | 默认 `APP_HOST=127.0.0.1`，仅本机可访问；无登录认证，定位于本地单机工具 |
| 跨域 | 开发态 CORS 仅允许配置的前端源；生产态同源不启用额外跨域来源 |
| 输入边界 | 导入限制为 JSON、请求体 ≤ `MAX_IMPORT_BYTES`（5MB）；先做大小与 JSON 解析检查，再做结构/引用/重复 ID 校验；不执行任何用户内容 |
| 路径安全 | 导入文件名由服务端 UUID 生成，不使用用户输入拼接路径；删除接口的 `session_id` 仅用于匹配内部会话标识，不直接映射为文件路径 |
| 读取安全 | `DATA_DIR` 下的 `samples/` 只读，示例会话删除由后端强制拒绝（403）；读取时限制在配置的数据目录内 |
| Web 安全 | 前端所有轨迹内容、摘要、错误信息、原始 JSON 使用文本插值或 `textContent` 渲染，禁止 `v-html`/`innerHTML`；`JsonViewer` 以格式化文本展示；链接与外部资源不自动加载 |
| 日志与配置 | 日志不输出原始请求体、完整 token 或导入内容；示例数据使用占位符脱敏；配置不含硬编码凭据；`.env` 与导入数据不入库 |
| 错误信息 | 对外错误体不包含堆栈、绝对路径与内部文件名 |

### 7.4 可维护性

| 方面 | 措施 |
|------|------|
| 纯函数与单一职责 | 前端 `domain/*` 全部为无副作用纯函数，输入输出明确，便于单测与复用；组件只负责渲染与事件转发 |
| 模块化 | 后端按接口层/服务层/模型层/核心层分包，服务之间职责清晰；前端按 `api`、`domain`、`stores`、`layouts`、`views`、`components` 分目录，组件按 sidebar/main/detail/common 归类 |
| 依赖方向 | 依赖单向：view → store/domain → api → 后端接口 → 服务 → 存储；无循环依赖 |
| 命名规范 | 遵循 TD-11：Python `snake_case`、JSON 字段 camelCase、Vue 组件 PascalCase、API 资源路径复数 kebab-case |
| 测试支撑 | 后端 pytest + `TestClient` 覆盖接口正常与错误分支；前端 Vitest 覆盖 `domain` 纯函数与核心交互；覆盖率目标行 ≥80%、分支 ≥70%；ruff、ESLint、`npm run build` 作为质量门禁 |
| 文档与契约 | `04-api-design.md` 固定接口契约，`03-database-design.md` 固定数据模型；`frontend/docs/trajectory-schema.md` 说明 schema v1.0 |

### 7.5 可移植性

| 方面 | 措施 |
|------|------|
| 无外部中间件 | 不依赖数据库、缓存、消息队列、对象存储；数据全部为本地 JSON 文件，复制 `data/` 即可迁移 |
| 无外部网络依赖 | 前端不引用 CDN、外部字体或图标库，图标使用本地内联 SVG；后端不调用外部 API；运行时可完全离线 |
| 跨平台运行 | Python 3.11+ 与 Node.js 为唯一运行时前提；路径处理使用标准库 `pathlib`；文件原子替换使用跨平台的 `os.replace` |
| 本地一键运行 | 默认配置即可启动：后端安装 `requirements.txt` 后 `uvicorn app.main:app`，前端 `npm install && npm run dev`；生产演示 `npm run build` 后由后端单端口托管 |
| 容器化 | `ops/Dockerfile` 与 `docker-compose.yml` 提供一致运行环境，数据目录通过卷挂载，镜像内置前端构建产物 |
| 配置外置 | 所有可调参数通过环境变量与默认值管理，无需修改源码即可切换端口、数据目录、导入上限与前端产物位置 |

---

## 8. 模块与工作包映射

### 8.1 TASK → 工作包 → 模块 → 实现映射

| TASK | 工作包 | 所属模块 | 后端实现（`backend/app/**`、`data/**`） | 前端实现（`frontend/src/**`、`tests/**`、`docs/**`） |
|------|--------|---------|----------------------------------------|------------------------------------------------------|
| TASK-001 | WP-001 轨迹数据模型与示例数据集 | `trajectory-data` | `data/samples/dataset.json`（示例数据集）；`app/schemas/trajectory.py`（数据模型）；`app/schemas/common.py` | `frontend/docs/trajectory-schema.md`；`domain` 使用的数据约定 |
| TASK-001 | WP-002 轨迹数据加载、校验与统计计算 | `trajectory-data` | —（后端不做业务统计） | `src/domain/validation.js`、`metrics.js`、`callViewModel.js`、`tree.js`、`filters.js`、`format.js` |
| TASK-001 | 后端健康检查、数据集读取与存储骨架（架构扩展，F-03） | `trajectory-data` | `app/main.py`、`app/core/{config,errors}.py`、`app/api/v1/router.py`、`app/api/v1/routes/{health.py,trajectory.py}`（`GET /health`、`GET /dataset`）、`app/services/{dataset_service.py,storage_service.py}` | `src/api/{http.js,trajectoryApi.js}`（`fetchDataset`）、`src/stores/trajectory.js`（加载、选中、错误态） |
| TASK-001 | WP-003 页面整体布局与全局统计栏 | `trajectory-view` | — | `src/layouts/AppShell.vue`、`src/views/TrajectoryWorkspaceView.vue`、`src/router/index.js`、`src/styles/*`、`components/main/TopStatsBar.vue`、`components/common/*` |
| TASK-001 | WP-004 工作区与会话侧边栏 | `trajectory-view` | — | `components/sidebar/{SidebarPanel.vue,WorkspaceGroup.vue,SessionItem.vue}` |
| TASK-001 | WP-005 轨迹时间轴与调用列表主视图 | `trajectory-view` | — | `components/main/{TimelineOverview.vue,RoundGroup.vue,CallRow.vue,FilterBar.vue,EmptyState.vue}` |
| TASK-001 | WP-006 调用详情面板 | `trajectory-view` | — | `components/detail/{CallDetailPanel.vue,DetailTabs.vue,OverviewTab.vue,PreviewTab.vue,RawTab.vue}` |
| TASK-002 | WP-007 自定义轨迹导入与会话管理 | `trajectory-data` | `POST /api/v1/sessions/import`、`DELETE /api/v1/sessions/{session_id}`：`app/api/v1/routes/trajectory.py`、`app/services/validation_service.py`、`app/services/storage_service.py`、`app/core/errors.py` 对应错误码；原子写入与空文件清理 | `src/api/trajectoryApi.js`（`importDataset`、`deleteSession`）、`src/stores/trajectory.js`（导入/删除动作与刷新）、`components/sidebar/ImportDialog.vue`、`SessionItem.vue` 删除入口与确认 |
| TASK-002 | WP-009 单元测试与数据准确性验证 | `delivery-quality` | `backend/tests/{conftest.py,test_health.py,test_dataset.py,test_import.py,test_delete.py}` | `frontend/tests/domain/**`、`frontend/tests/components/**`；覆盖率报告与数据准确性验收清单 |
| TASK-002 | WP-008 交付文档与演示素材 | `delivery-quality` | `backend/.env.example`（运行说明引用） | `frontend/README.md`、`frontend/docs/DESIGN.md`、`frontend/docs/screenshots/**`；敏感信息检查 |
| TASK-002 | 运维配置（架构扩展，TD-09） | `delivery-quality` | —（镜像内运行 `app.main`） | `ops/{Dockerfile,docker-compose.yml,.dockerignore}`；`sql/README.md` |

### 8.2 模块 → 实现产物汇总

| 模块标识 | 后端产物 | 前端产物 | 测试与文档产物 | 关键端点/函数 |
|---------|---------|---------|---------------|--------------|
| `trajectory-data` | `backend/app/**`（全部）、`backend/data/**` | `frontend/src/api/**`、`frontend/src/domain/**`、`frontend/src/stores/trajectory.js` | `frontend/docs/trajectory-schema.md` | `GET /api/v1/health`、`GET /api/v1/dataset`、`POST /api/v1/sessions/import`、`DELETE /api/v1/sessions/{session_id}`；`validateTrajectory`、`loadTrajectory`、`computeSessionSummary`、`buildCallViewModels`、`buildCallTree`、`filterCalls`、`format*` |
| `trajectory-view` | — | `frontend/src/layouts/**`、`views/**`、`router/**`、`components/**`、`styles/**` | 组件测试位于 `frontend/tests/components/**`（由 `delivery-quality` 维护） | `AppShell.vue`、`TrajectoryWorkspaceView.vue`、sidebar/main/detail/common 组件 |
| `delivery-quality` | `backend/tests/**`、`backend/.env.example` | `frontend/tests/**`、`frontend/README.md`、`frontend/docs/**` | `ops/**`、`sql/README.md` | pytest、Vitest、ESLint、ruff、`npm run build`、`docker compose` |

### 8.3 跨文档引用

| 引用对象 | 目标文档 | 说明 |
|---------|---------|------|
| 模块标识 `trajectory-data`、`trajectory-view`、`delivery-quality` | `_module-split.md §1`、`_design-context.md §2.2` | 全文与各设计文档保持一致 |
| 4 个 API 端点与错误码 | `04-api-design.md §2`、`§7` | 本文章节 §4、§6 与其一致 |
| 数据实体与字段 | `03-database-design.md §3`、`§5`、`§6` | 派生 `source` 与视图模型口径以其为准 |
| 前端路由、Store、组件、domain 函数 | `05-frontend-design.md §2`、`§3`、`§4`、`§5` | 本文章节 §2、§5 保持一致 |
| 环境变量、运行模式、容器化 | `07-deployment-design.md §1`、`§2`、`§4` | 本文章节 §3、§6 保持一致 |
| 安全策略与检查清单 | `08-security-design.md` | 本文章节 §7.3 为架构层摘要 |
