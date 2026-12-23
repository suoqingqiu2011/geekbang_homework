# 设计上下文协调文件（_design-context）

- 项目：Agent Trajectory Visualizer（Agent 对话轨迹可视化工具）
- 系统代号：`agent-trajectory`
- 版本：v1.0
- 生成时间：2026-12-16
- 生成角色：架构师
- 需求来源：`requirements/q5.md`（原文件 `docs/q5.md`）；参考图：`requirements/image.png`
- 工作包来源：`plans/WP-001~WP-009`、`plans/TASK-001/002`
- 用户技术约束：Python 后端 + JavaScript 前端

## 1. 事实表

> 后续设计文档只能引用事实表或已确认决策，不得即兴造名。

### 1.1 业务功能清单

| 功能ID | 业务功能 | 功能概述 | 新增/优化 | 对应工作包 | 所属模块 |
|--------|---------|---------|-----------|-----------|---------|
| F-01 | 轨迹数据模型与示例数据集 | 定义轨迹数据 schema v1.0；提供内置示例数据集（多工作区、多会话、多轮次、多类型调用、错误与父子关系） | 新增 | WP-001 | trajectory-data |
| F-02 | 数据加载、校验与统计计算 | 校验轨迹数据；计算总运行时长、轮次、会话摘要、调用视图模型（偏移/比例/深度/子调用）、父子树、过滤与格式化 | 新增 | WP-002 | trajectory-data |
| F-03 | 轨迹数据服务接口与存储 | FastAPI 提供健康检查、数据集读取、会话导入、会话删除接口；JSON 文件存储（内置示例只读 + 导入数据可写） | 新增（用户要求 Python 后端） | WP-001/002/007（架构扩展） | trajectory-data |
| F-04 | 页面整体布局与全局统计栏 | 三栏布局（左会话 / 中轨迹 / 右详情）；顶部统计栏展示总运行时长、轮次、调用数、搜索框；全局状态与联动 | 新增 | WP-003 | trajectory-view |
| F-05 | 工作区与会话侧边栏 | 工作区分组、会话项元信息、当前会话高亮、会话切换、导入入口 | 新增 | WP-004 | trajectory-view |
| F-06 | 轨迹时间轴与调用列表主视图 | 顶部时间概览条（按调用类型分行）+ 按轮次分组调用列表 + 共享时间刻度的甘特条 + 搜索/筛选 + 父子折叠 + 选中联动 | 新增 | WP-005 | trajectory-view |
| F-07 | 调用详情面板 | 右侧详情面板，概述 / 预览 / 原始内容标签页；请求计时、Token、父子调用、错误信息、复制原始内容 | 新增 | WP-006 | trajectory-view |
| F-08 | 自定义轨迹导入与会话管理 | 本地 JSON 文件导入（后端持久化、边界校验、失败不改动现有数据）；删除导入会话（内置示例只读） | 新增 | WP-007 | trajectory-data |
| F-09 | 交付文档与演示素材 | README（依赖/运行/使用说明）、DESIGN.md（信息、设计思路、实现方式）、运行截图或录屏、敏感信息检查 | 新增 | WP-008 | delivery-quality |
| F-10 | 单元测试与数据准确性验证 | 前后端单元测试、核心交互测试、数据准确性验收清单、覆盖率报告 | 新增 | WP-009 | delivery-quality |

### 1.2 实体清单

| 实体 | 来源功能 | 关键字段 |
|------|---------|---------|
| Dataset | F-01、F-03 | schemaVersion、generatedAt、workspaces、sessions |
| Workspace | F-01、F-05 | id、name |
| Session | F-01、F-02、F-05 | id、workspaceId、title、agent、model、status、startTime、endTime、totalDurationMs?、rounds?、calls、source（API 派生：sample/imported） |
| Round | F-01、F-06 | round、title?、startTime?、endTime?、callIds? |
| Call | F-01、F-02、F-06、F-07 | id、parentId、round、turn?、seq、type、name、status、startTime、endTime?、durationMs?、summary、preview?、raw?、error?、tokenUsage?、timing? |
| ErrorInfo | F-01、F-07 | code、message、detail? |
| TokenUsage | F-01、F-07 | input?、output?、total |
| Timing | F-01、F-07 | timeToFirstTokenMs?、generationMs?、throughputTokPerSec? |
| SessionSummary（派生） | F-02、F-04、F-05 | totalDurationMs、roundCount、callCount、statusCounts、typeCounts、tokenTotal |
| CallVM（派生） | F-02、F-06、F-07 | id、parentId、childrenIds、round、turn、seq、type、name、status、summary、startAt、endAt、durationMs、startOffsetMs、offsetRatio、widthRatio、depth、tokenTotal、hasError、error 等 |

枚举值（固定）：
- `Call.type`：`user` | `llm` | `tool` | `system`
- `Call.status`：`success` | `error` | `cancelled` | `running`
- `Session.status`：`success` | `failed` | `cancelled` | `running`

### 1.3 角色权限

| 项 | 说明 |
|----|------|
| 用户角色 | 单机本地工具，无登录、无多角色权限模型 |
| 数据权限 | 内置示例会话只读（不可删除）；导入会话可读取、可删除 |
| 操作入口 | 浏览器访问前端页面（本地 `127.0.0.1`），调用后端 `/api/v1` 接口 |

### 1.4 业务流程

1. **页面初始化**：前端加载 → `GET /api/v1/dataset` → WP-002 校验与计算 → 默认选中主示例会话及其首条调用 → 渲染三栏界面。
2. **会话切换**：侧边栏点击会话 → 更新 `activeSessionId` → 重置 `selectedCallId` 为该会话首条调用、清空搜索与筛选 → 统计栏/主视图/详情同步刷新。
3. **调用选中**：点击列表行或概览条色块 → 更新 `selectedCallId` → 列表高亮、概览条描边、右侧详情同步。
4. **搜索与筛选**：输入关键词 / 选择类型或状态 → WP-002 `filterCalls` → 列表按轮次分组更新并显示匹配计数 → 空匹配显示空态。
5. **导入轨迹**：选择/拖拽 `.json` 文件 → 前端读取与大小检查（≤5MB）→ `POST /api/v1/sessions/import` → 后端结构校验 + 原子写入 `data/imported/` → 前端刷新数据集并选中新会话；失败时展示错误明细且不改动现有数据。
6. **删除导入会话**：侧边栏删除 → 二次确认 → `DELETE /api/v1/sessions/{session_id}` → 后端校验非只读后删除并清理空导入文件 → 前端刷新并回到默认示例会话。

### 1.5 输入输出要素（核心字段与校验规则）

| 字段 | 类型 | 必填 | 约束 | 来源 |
|------|------|------|------|------|
| Dataset.schemaVersion | string | 是 | 固定 `"1.0"` | WP-001 |
| Dataset.generatedAt | string | 是 | ISO 8601 | WP-001 |
| Dataset.workspaces | Workspace[] | 是 | ≥1 | WP-001 |
| Dataset.sessions | Session[] | 是 | ≥1 | WP-001 |
| Workspace.id / name | string | 是 | 非空、唯一 | WP-001 |
| Session.id | string | 是 | 非空、全局唯一 | WP-001 |
| Session.workspaceId | string | 是 | 必须引用存在的 Workspace.id | WP-001 |
| Session.title / agent / model | string | 是 | 非空 | WP-001 |
| Session.status | enum | 是 | success/failed/cancelled/running | WP-001 |
| Session.startTime / endTime | string | 是 | ISO 8601 带时区、毫秒精度；endTime ≥ startTime | WP-001 |
| Session.totalDurationMs | number | 否 | ≥0；缺失由 WP-002 回退计算 | WP-001/002 |
| Session.rounds | Round[] | 否 | 供轮次概览 | WP-001 |
| Call.id | string | 是 | 会话内唯一 | WP-001 |
| Call.parentId | string \| null | 是 | 同会话内更早开始的调用 id 或 null | WP-001/002 |
| Call.round | number | 是 | ≥1、从 1 起连续 | WP-001/002 |
| Call.turn / seq | number | turn 否 / seq 是 | ≥1；seq 会话内唯一递增 | WP-001 |
| Call.type | enum | 是 | user/llm/tool/system | WP-001 |
| Call.name | string | 是 | 模型名或工具名等 | WP-001 |
| Call.status | enum | 是 | success/error/cancelled/running | WP-001 |
| Call.startTime / endTime | string | 是 / 否 | ISO 8601；running 可为空 | WP-001 |
| Call.durationMs | number | 否 | ≥0；优先使用，不一致时按时间戳计算并告警 | WP-001/002 |
| Call.summary | string | 是 | ≤200 字符、单行 | WP-001 |
| Call.preview | string | 否 | 多行文本/JSON 片段 | WP-001 |
| Call.raw | object \| string | 否 | 原始请求/响应 | WP-001 |
| Call.error | ErrorInfo | 否 | status=error 时必填 | WP-001 |
| Call.tokenUsage | TokenUsage | 否 | total 必填（若提供） | WP-001 |
| Call.timing | Timing | 否 | 计时字段均可选 | WP-001 |
| 导入文件 | 文件 | — | 仅 `.json`、≤5MB、合法数据集结构 | WP-007 + 架构决策 |

### 1.6 性能指标

| 指标 | 目标 | 来源 |
|------|------|------|
| 调用规模 | 单会话 ≥100 次调用时滚动、切换、筛选流畅，无明显卡顿 | WP-005 |
| 数据加载 | 本地环境 `GET /api/v1/dataset` 响应通常在 1 秒内（示例数据量级 KB~MB） | 架构约束 |
| 首屏可用 | 默认打开即加载主示例会话；总运行时长与轮次首屏可见 | WP-003 |
| 离线运行 | 运行时不依赖外部 CDN / 网络资源 | WP-003 |
| 并发 | 本地单用户；导入/删除写入使用进程内锁 + 原子替换 | 架构决策 |

### 1.7 外部系统对接

无第三方系统、无数据库中间件、无外部 API 调用。系统边界：浏览器（前端 SPA） ↔ FastAPI 单体服务 ↔ 本地 JSON 文件系统。

## 2. 关键决策与模块摘要

### 2.1 架构与技术决策（详见 `_technical-decisions.md`）

| 决策ID | 类别 | 决策 |
|--------|------|------|
| TD-01 | 架构形态 | 单体架构（monolith）：单个 FastAPI 服务 + 前端 SPA（开发态分离、生产态静态托管） |
| TD-02 | 后端 | Python 3.11+（当前环境 3.14.7）+ FastAPI + Uvicorn + Pydantic v2 |
| TD-03 | 前端 | JavaScript（ES2022+，不使用 TypeScript）+ Vue 3（Composition API / `<script setup>`）+ Vite + Vue Router + Pinia；原生 CSS + CSS 变量；原生 fetch 封装；图标本地内联 SVG |
| TD-04 | 数据存储 | JSON 文件存储（无关系型数据库）：`data/samples/dataset.json`（只读）+ `data/imported/*.json`（导入持久化） |
| TD-05 | API 风格 | RESTful JSON，前缀 `/api/v1`；4 个端点（health / dataset / import / delete）；统一错误体 |
| TD-06 | 职责边界 | 后端负责存储、读取、导入边界校验（结构/大小/重复 ID）、删除、静态托管；前端 WP-002 负责业务校验、统计计算、视图模型、过滤、格式化；前端 WP-003~006 负责渲染与交互 |
| TD-07 | 模块划分 | 按业务域聚合 3 模块：`trajectory-data`、`trajectory-view`、`delivery-quality` |
| TD-08 | 安全 | 本地无认证、默认绑定 `127.0.0.1`；CORS 白名单；导入 ≤5MB；路径参数仅用于匹配内部标识；前端纯文本渲染防 XSS；示例与日志不含密钥 |
| TD-09 | 部署 | 开发：uvicorn(8000) + Vite(5173, `/api` 代理)；生产：前端 `npm run build` 产物由 FastAPI 静态托管；`ops/` 提供 Dockerfile + docker-compose |
| TD-10 | 测试与规范 | 后端 pytest + httpx + ruff；前端 Vitest + @vue/test-utils + jsdom + ESLint；覆盖率目标行 ≥80%、分支 ≥70% |
| TD-11 | 命名规范 | Python snake_case；JSON 字段 camelCase；Vue 组件 PascalCase；API 资源路径复数 kebab-case |
| TD-12 | 配置方式 | 环境变量 + `.env.example`；严禁硬编码凭据；`.env` 与 `data/imported/` 运行数据不入库 |

### 2.2 模块摘要（详见 `_module-split.md`）

| 模块标识 | 模块名称 | 工作包 | 主要产物 |
|---------|---------|--------|---------|
| `trajectory-data` | 轨迹数据管理 | WP-001、WP-002、WP-007 | 后端 `app/**` + `data/**`；前端 `src/api/**`、`src/domain/**`、`src/stores/trajectory.js`、数据模型文档 |
| `trajectory-view` | 轨迹可视化 | WP-003、WP-004、WP-005、WP-006 | 前端 `src/layouts/**`、`src/components/**`、`src/views/**`、`src/styles/**`、`src/router/**` |
| `delivery-quality` | 交付与质量保障 | WP-008、WP-009 + 运维配置 | 前后端 `tests/**`、`README.md`、`docs/**`、`ops/**` |

## 3. 跨文档引用索引

### 3.1 系统与命名

- 系统名：Agent Trajectory Visualizer；系统代号：`agent-trajectory`
- 后端服务名：`agent-trajectory-api`；版本：`1.0.0`
- 前端应用名：`agent-trajectory-web`

### 3.2 API 路径（最终契约）

| 方法 | 路径 | 说明 | 归属 TASK |
|------|------|------|-----------|
| GET | `/api/v1/health` | 健康检查 | TASK-001 |
| GET | `/api/v1/dataset` | 获取合并后的轨迹数据集（示例 + 导入） | TASK-001 |
| POST | `/api/v1/sessions/import` | 导入数据集 JSON（请求体为 Dataset JSON） | TASK-002 |
| DELETE | `/api/v1/sessions/{session_id}` | 删除导入会话（示例会话返回 403） | TASK-002 |

- 统一错误响应：`{ "error": { "code": "ERROR_CODE", "message": "人类可读信息", "details": [{ "path": "sessions[0].calls[1].startTime", "message": "..." }] } }`
- 错误码：`INVALID_JSON`(400)、`SESSION_NOT_FOUND`(404)、`NOT_FOUND`(404)、`READONLY_SESSION`(403)、`DUPLICATE_SESSION_ID`(409)、`PAYLOAD_TOO_LARGE`(413)、`VALIDATION_ERROR`(422)、`STORAGE_ERROR`(500)、`INTERNAL_ERROR`(500)

### 3.3 数据实体

- `Dataset` = `{ schemaVersion, generatedAt, workspaces: Workspace[], sessions: Session[] }`
- `Session.source`：API 派生字段，`"sample"` | `"imported"`（不持久化进原始数据文件）
- 完整字段定义见 `03-database-design.md §3`（`_design-context.md §1.5` 为摘要）

### 3.4 前端路由 / 组件 / Store / 领域函数

| 类别 | 名称 | 路径（约） | 说明 |
|------|------|-----------|------|
| 路由 | `/` | `src/router/index.js` | 主工作台（三栏轨迹可视化） |
| 路由 | `/:pathMatch(.*)*` | `src/router/index.js` | 重定向至 `/` |
| 布局 | `AppShell.vue` | `src/layouts/AppShell.vue` | 三栏布局容器 + 响应式 |
| 视图 | `TrajectoryWorkspaceView.vue` | `src/views/TrajectoryWorkspaceView.vue` | 主页面 |
| 侧边栏 | `SidebarPanel.vue` / `WorkspaceGroup.vue` / `SessionItem.vue` / `ImportDialog.vue` | `src/components/sidebar/` | WP-004 / WP-007 |
| 主区 | `TopStatsBar.vue` / `TimelineOverview.vue` / `RoundGroup.vue` / `CallRow.vue` / `FilterBar.vue` / `EmptyState.vue` | `src/components/main/` | WP-003 / WP-005 |
| 详情 | `CallDetailPanel.vue` / `DetailTabs.vue` / `OverviewTab.vue` / `PreviewTab.vue` / `RawTab.vue` | `src/components/detail/` | WP-006 |
| 公共 | `TypeIcon.vue` / `StatusBadge.vue` / `JsonViewer.vue` / `BaseModal.vue` | `src/components/common/` | 通用 |
| Store | `useTrajectoryStore` | `src/stores/trajectory.js` | Pinia 全局状态 |
| API 层 | `http.js` / `trajectoryApi.js` | `src/api/` | fetch 封装：`fetchDataset`、`importDataset`、`deleteSession` |
| 领域层 | `validateTrajectory`、`loadTrajectory`、`computeSessionSummary`、`buildCallViewModels`、`buildCallTree`、`filterCalls`、`formatDuration`、`formatTimestamp`、`formatOffset`、`formatToken`、`formatThroughput` | `src/domain/`（`validation.js`、`metrics.js`、`callViewModel.js`、`tree.js`、`filters.js`、`format.js`） | WP-002 纯函数 |

### 3.5 工程目录（约定）

```text
deliverables/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/{config.py, errors.py}
│   │   ├── api/v1/{router.py, routes/{health.py, trajectory.py}}
│   │   ├── schemas/{common.py, trajectory.py}
│   │   └── services/{dataset_service.py, storage_service.py, validation_service.py}
│   ├── data/
│   │   ├── samples/dataset.json
│   │   └── imported/.gitkeep
│   ├── tests/{conftest.py, test_health.py, ...}
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── .env.example
│   └── pyproject.toml
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   ├── eslint.config.js
│   └── src/{main.js, App.vue, router/, stores/, api/, domain/, layouts/, views/, components/, styles/}
├── ops/{Dockerfile, docker-compose.yml, .dockerignore}
└── sql/README.md（说明无 SQL/数据库）
```

### 3.6 设计文档章节索引

| 文档 | 核心内容 | 关键章节 |
|------|---------|---------|
| `01-tech-stack.md` | 技术栈选型 | §3 后端技术栈、§4 前端技术栈、§5 数据与存储、§6 测试与质量工具 |
| `02-system-architecture.md` | 系统架构 | §2 系统分层与模块、§3 部署拓扑、§4 核心业务流程、§5 工程目录结构、§6 配置与错误处理约定 |
| `03-database-design.md` | 数据存储设计 | §3 数据实体与字段定义、§5 派生字段与视图模型、§6 数据校验与一致性规则、§7 数据生命周期与并发控制、§9 数据安全与脱敏 |
| `04-api-design.md` | 接口设计 | §1 通用约定、§2 接口清单、§3 健康检查、§4 获取数据集、§5 导入、§6 删除、§7 错误码、§8 前后端字段映射 |
| `05-frontend-design.md` | 前端设计 | §2 路由设计、§3 状态管理设计、§4 页面与组件设计、§5 数据层与领域计算模块、§6 交互流程与状态联动、§7 视觉规范与设计令牌、§8 响应式与可访问性、§9 安全渲染与错误处理 |
| `07-deployment-design.md` | 部署设计 | §1 运行模式、§2 环境变量与配置、§3 本地开发与生产运行、§4 容器化设计、§5 健康检查与日志、§6 运维产物清单 |
| `08-security-design.md` | 安全设计 | §1 安全目标与威胁模型、§2 数据安全与脱敏、§3 输入校验与导入安全、§4 Web 安全、§5 配置与日志安全、§6 依赖与供应链安全、§7 安全检查清单 |
| `06-mobile-design.md` | 移动端设计 | 不适用（无移动端需求，不生成） |

## 4. 文档生成进度看板

| 文档 | 状态 | 依赖 | 说明 |
|------|------|------|------|
| `_design-context.md` | ✅ 已完成 | — | 协调文件（本文件） |
| `_module-split.md` | ✅ 已完成 | — | 3 个业务模块 |
| `_technical-decisions.md` | ✅ 已完成 | — | TD-01 ~ TD-12 |
| `01-tech-stack.md` | ✅ 已完成 | 决策文件 | 第 1 波（288 行） |
| `02-system-architecture.md` | ✅ 已完成 | 01 + 决策 | 第 2 波（798 行） |
| `05-frontend-design.md` | ✅ 已完成 | 决策 + WP-003~007 | 第 3 波（1304 行） |
| `03-database-design.md` | ✅ 已完成 | 决策 + WP-001/002/007 | 第 3 波（546 行） |
| `04-api-design.md` | ✅ 已完成 | 03 + 决策 | 第 4 波（597 行） |
| `07-deployment-design.md` | ✅ 已完成 | 决策 | 第 5 波（470 行） |
| `08-security-design.md` | ✅ 已完成 | 决策 + 04 | 第 5 波（318 行） |
| `06-mobile-design.md` | ⏭️ 不适用 | — | 无移动端需求 |

### 3.7 已确认的最终接口契约（跨文档一致）

- `POST /api/v1/sessions/import` 成功返回 `201 Created`：`{ "importId": "<uuid>", "importedCount": 3, "importedSessionIds": [...], "importedWorkspaceIds": [...] }`
- `DELETE /api/v1/sessions/{session_id}` 成功返回 `200 OK`：`{ "deleted": true, "sessionId": "<session_id>" }`（不使用 204）
- 校验顺序：请求体大小（413，中间件层）→ JSON 解析（400）→ 结构/引用校验（422/409）→ 落盘（500 STORAGE_ERROR）
- `05-frontend-design.md` 已同步为该契约（`lastImportResult`、`importDataset`、`deleteSession`、交互流程图）。

## 5. 待确认项汇总

| 编号 | 事项 | 当前处理 | 备注 |
|------|------|---------|------|
| — | 关键技术决策均已由用户确认（架构类型、后端框架、前端框架、存储方案、模块划分） | 无待确认项 | 设计阶段无需额外确认 |
