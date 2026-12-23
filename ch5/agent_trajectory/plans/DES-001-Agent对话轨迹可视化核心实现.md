# DES-001 Agent 对话轨迹可视化核心实现

## 1. 概要

实现 Agent 轨迹可视化 MVP：FastAPI 后端提供健康检查与轨迹数据集读取（JSON 文件存储），Vue 3（JavaScript）前端拉取数据集后完成 WP-002 业务校验与统计计算，以三栏布局（侧边栏 / 顶部统计 + 时间概览 + 轮次分组甘特时间轴 / 调用详情面板）展示总运行时长、轮次及每次调用的开始时间、持续时长与摘要。

## 2. 技术栈

| 层 | 技术选型 | 说明 |
|----|---------|------|
| 架构类型 | 单体架构（monolith） | `design/_technical-decisions.md` TD-01 |
| 后端 | Python 3.11+（当前 3.14.7）+ FastAPI + Uvicorn + Pydantic v2 | `design/01-tech-stack.md §3` |
| 前端 | JavaScript（ES2022+，非 TypeScript）+ Vue 3 + Vite + Vue Router 4 + Pinia + 原生 CSS + fetch | `design/01-tech-stack.md §4` |
| 数据存储 | JSON 文件（schema v1.0）：`backend/data/samples/dataset.json` 只读 + `data/imported/` 可写 | `design/03-database-design.md §1/§2` |
| 测试与规范 | 后端 pytest/httpx/ruff；前端 Vitest/@vue/test-utils/jsdom/ESLint | `design/01-tech-stack.md §6` |

## 3. 接口设计（api）

| 接口 | 方法 | 路径 | 说明 | 详见 |
|------|------|------|------|------|
| 健康检查 | GET | /api/v1/health | 服务健康状态，返回 `{status, service, version}` | `design/04-api-design.md §3` |
| 获取轨迹数据集 | GET | /api/v1/dataset | 合并示例与导入数据，返回 Dataset（session 含派生 `source`） | `design/04-api-design.md §4` |
| 未知路由 | * | 其他 `/api/v1` 路径 | 统一 404 `NOT_FOUND` 错误体 | `design/04-api-design.md §7` |

- 通用约定：错误体 `{ "error": { "code", "message", "details"? } }`；错误码见 `design/04-api-design.md §7`；本任务仅实现读接口，写接口（import/delete）归 DES-002。
- 后端分层：`app/api/v1/routes/{health.py, trajectory.py}` → `app/services/{dataset_service.py, storage_service.py}` → `data/{samples,imported}`；`app/core/{config.py, errors.py}` 提供配置与统一异常处理。
- 本任务后端基础：请求体大小限制中间件（供导入接口使用）、CORS（环境变量白名单）、统一异常处理器（`AppError` → 统一错误体）、静态托管（存在 `FRONTEND_DIST_DIR` 时挂载 `index.html` 与 SPA 回退）。

## 4. 数据库设计（db）

无关系型数据库 / SQL；采用 JSON 文件存储（`design/03-database-design.md`）。

| 文件/实体 | 变更类型 | 说明 | 详见 |
|-----------|---------|------|------|
| `backend/data/samples/dataset.json` | 新增 | 内置示例数据集（schema v1.0）：≥2 工作区、3 会话；主示例 `sess-main` ≥3 轮 ≥20 次调用，覆盖 4 类型、并行、父子、错误重试、token/timing；全部脱敏 | `design/03-database-design.md §2/§8` |
| Dataset / Workspace / Session / Round / Call / ErrorInfo / TokenUsage / Timing | 数据模型定义 | 字段、类型、必填与约束按 schema v1.0 | `design/03-database-design.md §3` |
| `Session.source`（派生） | 新增 | API 读取时附加 `sample` / `imported` | `design/03-database-design.md §5` |
| SessionSummary / CallVM（派生，不落盘） | 新增 | 前端 domain 纯函数计算，展示层消费 | `design/03-database-design.md §5`、`design/05-frontend-design.md §5` |

- 读取流程：StorageService 读取 `samples/dataset.json` 与 `imported/*.json`，合并去重，为每个 session 附加 `source`；文件缺失/损坏时抛出 `STORAGE_ERROR`（500）。
- 数据校验：业务校验规则（RULE-001~008、RULE-014 等）由前端 WP-002 执行（`design/03-database-design.md §6`）。

## 5. 前端设计（frontend）

路由：`/` → `TrajectoryWorkspaceView`；`/:pathMatch(.*)*` → 重定向 `/`（`design/05-frontend-design.md §2`）。

| 页面/组件 | 路径 | 说明 | 详见 |
|----------|------|------|------|
| 应用入口/外壳 | `src/App.vue`、`src/layouts/AppShell.vue` | 三栏布局容器、响应式、窄屏折叠 | `design/05-frontend-design.md §4` |
| 主页面 | `src/views/TrajectoryWorkspaceView.vue` | 组合侧边栏/主视图/详情面板、导入与删除弹窗、toast | `design/05-frontend-design.md §4` |
| 侧边栏 | `src/components/sidebar/{SidebarPanel,WorkspaceGroup,SessionItem}.vue` | 工作区分组、会话列表、切换、选中高亮 | WP-004、`design/05-frontend-design.md §4` |
| 顶部统计与搜索 | `src/components/main/TopStatsBar.vue` | 标题、状态、总运行时长、轮次、调用数、搜索框（吸顶） | WP-003、`design/05-frontend-design.md §4` |
| 时间概览条 | `src/components/main/TimelineOverview.vue` | 按 user/llm/tool/system 分行色块，位置=offsetRatio、宽度=widthRatio，hover/点击联动 | WP-005、`design/05-frontend-design.md §4` |
| 筛选栏 | `src/components/main/FilterBar.vue` | 类型/状态筛选 chips、匹配计数、清除筛选 | WP-005、`design/05-frontend-design.md §4` |
| 轮次分组与调用行 | `src/components/main/RoundGroup.vue`、`CallRow.vue` | 轮次标题、调用行信息列 + 共享刻度甘特条、父子缩进/折叠、错误摘要 | WP-005、`design/05-frontend-design.md §4` |
| 空态 | `src/components/main/EmptyState.vue` | 无数据 / 无匹配空态与恢复操作 | WP-005、`design/05-frontend-design.md §4` |
| 调用详情面板 | `src/components/detail/{CallDetailPanel,DetailTabs,OverviewTab,PreviewTab,RawTab}.vue` | 头部 + 概述/预览/原始内容三标签页、请求计时、父子跳转、错误信息、复制原始内容 | WP-006、`design/05-frontend-design.md §4` |
| 公共组件 | `src/components/common/{TypeIcon,StatusBadge,JsonViewer,BaseModal}.vue` | 类型图标 / 状态徽标 / JSON 文本展示 / 弹窗 | `design/05-frontend-design.md §4` |
| 状态管理 | `src/stores/trajectory.js`（`useTrajectoryStore`） | dataset、summaryBySession、activeSessionId、selectedCallId、searchQuery、typeFilters、statusFilters、collapsedIds 及 actions/getters | `design/05-frontend-design.md §3` |
| API 层 | `src/api/{http.js,trajectoryApi.js}` | fetch 封装与 `fetchDataset`（本任务） | `design/05-frontend-design.md §5.1` |
| 领域计算 | `src/domain/{validation,metrics,callViewModel,tree,filters,format}.js` | WP-002 全部纯函数（validateTrajectory / loadTrajectory / computeSessionSummary / buildCallViewModels / buildCallTree / filterCalls / format*） | WP-002、`design/05-frontend-design.md §5.2` |
| 路由与样式 | `src/router/index.js`、`src/styles/{tokens.css,base.css}` | 路由定义；颜色/间距/字体设计令牌 | `design/05-frontend-design.md §2/§7` |

- 视觉：浅色主题；类型色 user `#4A90E2` / llm `#7C6CF0` / tool `#F5A623` / system `#8C8C8C`；状态色 success `#2EA44F` / error `#D73A49` / cancelled `#9AA0A6` / running `#1677FF`；左栏约 260px、右栏约 380px、中间自适应；无外部 CDN（`design/05-frontend-design.md §7`）。
- 交互联动：默认主示例会话 + 首条调用；切换会话重置选中/搜索/筛选/折叠；选中同步列表、概览条、详情（`design/05-frontend-design.md §6`）。

## 6. 移动端设计（mobile，若有）

N/A - 本次开发任务无移动端功能。

## 7. 业务流程

```mermaid
sequenceDiagram
    participant U as 用户
    participant FE as 前端 SPA
    participant BE as FastAPI 后端
    participant FS as JSON 文件存储
    U->>FE: 打开页面
    FE->>BE: GET /api/v1/dataset
    BE->>FS: 读取 samples/dataset.json + imported/*.json
    FS-->>BE: 原始数据
    BE-->>FE: Dataset（sessions 含 source）
    FE->>FE: validateTrajectory → loadTrajectory → SessionSummary / CallVM
    FE->>FE: 默认选中主示例会话 + 首条调用并渲染三栏
    U->>FE: 点击会话 / 调用 / 搜索筛选
    FE->>FE: 更新 store 状态 → getters 重算 → 联动高亮与详情
```

- 失败分支：后端读取失败返回 500 `STORAGE_ERROR` → 前端错误态提示；前端业务校验 `errors` 非空 → 展示可读错误列表（含 `path`），不白屏。

## 8. 关键算法/规则

1. 总运行时长：优先 `session.endTime - session.startTime`；缺失时回退 `max(call.endTime) - min(call.startTime)`；均无效则校验 error（`design/03-database-design.md §6`、`design/05-frontend-design.md §5.2`）。
2. 轮次：会话内 `call.round` 去重数量；round 从 1 起连续。
3. 调用时长：优先 `durationMs`；缺失或与 `endTime - startTime` 不一致时按时间戳计算并产生 warning。
4. 排序：轮次内 `startTime` 升序 → `seq` 升序；并行调用时间重叠不合并。
5. 甘特比例：`offsetRatio = (startTime - session.startTime) / totalDurationMs`，`widthRatio = durationMs / totalDurationMs`，夹紧 `[0,1]`；列表与概览条共用同一比例尺；最小可见宽度 2px。
6. 父子关系：`buildCallTree` 生成 roots/childrenByParent，计算 `depth` 与 `childrenIds`；非法 `parentId` 降级为根并 warning；折叠父调用隐藏后代。
7. 格式化：时长（<1000ms → `XXX ms`；<60s → `X.XX 秒`；≥60s → `X 分 XX 秒`）；时间戳 `YYYY-MM-DD HH:mm:ss.SSS`；偏移 `+mm:ss.SSS`；Token `N tok`；吞吐量 `X.X tok/s`。
8. 空值降级：可选字段缺失为 `null`，界面显示 "—" 或占位文案；`error` 调用显示红色徽标与错误摘要。
9. 过滤：关键词不区分大小写匹配 id/name/summary/type；类型/状态多选；无匹配轮次隐藏；空匹配显示空态。

## 9. 运维/部署设计（ops）

N/A - 本任务不涉及运维配置变更（开发态启动命令见 `design/07-deployment-design.md §3`；容器化配置归 DES-002 / WP-008 运维产物）。

## 10. 约束与边界

- 性能：单会话 ≥100 次调用时滚动、切换、筛选流畅；domain getters 缓存、避免组件内重复计算；甘特条与概览色块采用百分比/绝对定位渲染。
- 兼容与可访问性：≥1280×720 完整三栏；≥1024px 可用；总运行时长与轮次首屏可见；颜色不作为唯一区分；对比度 ≥4.5:1。
- 安全：所有轨迹内容文本插值渲染，禁止 `v-html` / `innerHTML`；示例数据脱敏；无外部 CDN 资源。
- 交付边界：本任务只实现 TASK-001 范围（WP-001~WP-006 + 后端 health/dataset/读取存储基础）；导入/删除接口、单元测试与文档归 TASK-002（DES-002）。
