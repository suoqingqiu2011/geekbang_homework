# 05 前端设计

- 项目：Agent Trajectory Visualizer（系统代号 `agent-trajectory`）
- 文档版本：v1.0
- 生成时间：2026-12-16
- 生成角色：架构师
- 所属模块：`trajectory-data`（数据层/领域层/Store）、`trajectory-view`（布局/组件/视图/路由/样式）
- 覆盖工作包：WP-001 ~ WP-007（前端部分）
- 上游依据：`_design-context.md`、`_module-split.md`、`_technical-decisions.md`、`requirements/q5.md`、`requirements/image.png`、`plans/WP-002 ~ WP-007`
- 关联设计：`04-api-design.md`（接口契约）、`03-database-design.md`（实体字段）、`07-deployment-design.md`（构建与托管）、`08-security-design.md`（安全细则）

---

## 1. 前端技术栈与工程结构

### 1.1 技术栈选型

| 类别 | 选型 | 说明 | 约束 |
|------|------|------|------|
| 语言 | JavaScript（ES2022+） | 不使用 TypeScript，工程内无 `tsconfig.json`、无 `.ts` 文件 | 强制 |
| 视图框架 | Vue 3 | Composition API + `<script setup>`，单文件组件 `.vue` | 强制 |
| 构建工具 | Vite | `@vitejs/plugin-vue`；开发端口 `5173`，产物 `frontend/dist/` | 强制 |
| 路由 | Vue Router 4 | `createWebHistory`，history 模式 | 强制 |
| 状态管理 | Pinia | 单 store `useTrajectoryStore`（`defineStore('trajectory', ...)`） | 强制 |
| 样式 | 原生 CSS + CSS 变量 | 设计令牌 `src/styles/tokens.css`，基础样式 `src/styles/base.css`，组件内 `<style scoped>` | 强制；不引入 Element Plus 等 UI 库 |
| HTTP | 原生 `fetch` | 统一封装在 `src/api/http.js`，不引入 axios | 强制 |
| 图标 | 本地内联 SVG 组件 | `TypeIcon.vue` 等固定路径数据，不引入图标字体/图标库 | 强制 |
| 字体 | 系统字体栈 + 等宽字体栈 | 不加载外部 CDN 字体 | 强制 |
| 测试 | Vitest + `@vue/test-utils` + jsdom | 测试目录 `frontend/tests/`，`tests/setup.js` 配置全局 | TD-10 |
| 代码规范 | ESLint（扁平配置 `eslint.config.js`） | 含 `eslint-plugin-vue`；启用 `vue/no-v-html` 为 error | TD-10、TD-08 |
| 包管理 | npm | `package.json` 脚本：`dev` / `build` / `preview` / `test` / `coverage` / `lint` | — |

命名约定（TD-11）：组件文件 `PascalCase.vue`；组合式函数 `useXxx`；普通 JS 文件 `camelCase.js`；CSS 变量 `--color-*`、`--space-*`、`--font-*`；JSON 字段 camelCase。

### 1.2 前端目录树

```text
frontend/
├── index.html                         # 挂载点 #app、lang="zh-CN"、viewport；无外部资源引用
├── package.json                       # 依赖与脚本：dev/build/preview/test/coverage/lint
├── vite.config.js                     # Vue 插件、@ 别名、/api 代理、Vitest jsdom 配置
├── eslint.config.js                   # ESLint 扁平配置（vue 插件、vue/no-v-html=error）
├── src/
│   ├── main.js                        # createApp + Pinia + Router + 全局样式；全局 errorHandler
│   ├── App.vue                        # 根组件：<RouterView /> + onErrorCaptured 降级面板
│   ├── router/
│   │   └── index.js                   # 路由表：/ 与 /:pathMatch(.*)*
│   ├── stores/
│   │   └── trajectory.js              # useTrajectoryStore：state / getters / actions
│   ├── api/
│   │   ├── http.js                    # fetch 封装、超时、错误归一化 {status, code, message, details}
│   │   └── trajectoryApi.js           # fetchDataset / importDataset / deleteSession
│   ├── domain/                        # WP-002 纯函数（无 Vue/DOM/Pinia 依赖）
│   │   ├── validation.js              # validateTrajectory / loadTrajectory
│   │   ├── metrics.js                 # computeSessionSummary
│   │   ├── callViewModel.js           # buildCallViewModels
│   │   ├── tree.js                    # buildCallTree
│   │   ├── filters.js                 # filterCalls
│   │   └── format.js                  # formatDuration/Timestamp/Offset/Token/Throughput(+相对时间)
│   ├── layouts/
│   │   └── AppShell.vue               # 三栏布局 + 响应式 + 全局加载/空/错误状态容器
│   ├── views/
│   │   └── TrajectoryWorkspaceView.vue# 主页面：连接 store 与各组件、弹窗/提示条/滚动定位
│   ├── components/
│   │   ├── sidebar/                   # WP-004 / WP-007
│   │   │   ├── SidebarPanel.vue
│   │   │   ├── WorkspaceGroup.vue
│   │   │   ├── SessionItem.vue
│   │   │   └── ImportDialog.vue
│   │   ├── main/                      # WP-003 / WP-005
│   │   │   ├── TopStatsBar.vue
│   │   │   ├── TimelineOverview.vue
│   │   │   ├── FilterBar.vue
│   │   │   ├── RoundGroup.vue
│   │   │   ├── CallRow.vue
│   │   │   └── EmptyState.vue
│   │   ├── detail/                    # WP-006
│   │   │   ├── CallDetailPanel.vue
│   │   │   ├── DetailTabs.vue
│   │   │   ├── OverviewTab.vue
│   │   │   ├── PreviewTab.vue
│   │   │   └── RawTab.vue
│   │   └── common/                    # 通用
│   │       ├── TypeIcon.vue
│   │       ├── StatusBadge.vue
│   │       ├── JsonViewer.vue
│   │       └── BaseModal.vue
│   └── styles/
│       ├── tokens.css                 # 颜色/间距/圆角/字体/布局/z-index 设计令牌
│       └── base.css                   # reset、排版基线、focus-visible、sr-only、滚动条、动效降级
└── tests/
    ├── setup.js                       # jsdom 环境初始化与全局桩
    ├── domain/
    │   ├── validation.spec.js
    │   ├── metrics.spec.js
    │   ├── callViewModel.spec.js
    │   ├── tree.spec.js
    │   ├── filters.spec.js
    │   └── format.spec.js
    ├── api/
    │   ├── http.spec.js
    │   └── trajectoryApi.spec.js
    ├── stores/
    │   └── trajectory.spec.js
    └── components/
        ├── SidebarPanel.spec.js
        ├── ImportDialog.spec.js
        ├── TopStatsBar.spec.js
        ├── TimelineOverview.spec.js
        ├── RoundGroup.spec.js
        ├── CallRow.spec.js
        ├── CallDetailPanel.spec.js
        └── JsonViewer.spec.js
```

目录归属：`src/api/**`、`src/domain/**`、`src/stores/trajectory.js` 属于 `trajectory-data`（WP-002/WP-007 前端部分）；`src/layouts/**`、`src/views/**`、`src/router/**`、`src/components/**`、`src/styles/**` 属于 `trajectory-view`（WP-003~WP-006）；`tests/**` 属于 `delivery-quality`（WP-009）。

### 1.3 构建、代理与运行形态

| 项 | 开发态 | 生产/演示态 |
|----|--------|------------|
| 启动方式 | 后端 `uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`；前端 `npm run dev`（`http://127.0.0.1:5173`） | `npm run build` 生成 `frontend/dist/`，由 FastAPI 在 `FRONTEND_DIST_DIR` 存在时静态托管 |
| API 基址 | `http.js` 使用相对路径 `/api/v1`；Vite `server.proxy['/api'] = { target: 'http://127.0.0.1:8000', changeOrigin: true }` | 同源相对路径 `/api/v1`，无需代理、无需 CORS、无环境变量 |
| SPA 回退 | Vite 开发服务器对非静态路径回退 `index.html` | 后端对非 `/api/*`、非静态资源的 GET 请求回退 `index.html`；`/api/*` 未匹配返回 404 JSON |
| 外部资源 | 无 CDN、无外链字体/图标/脚本，离线可运行 | 同左 |

`vite.config.js` 关键约定：

- `plugins: [vue()]`
- `resolve.alias = { '@': '/src' }`（或 `fileURLToPath(new URL('./src', import.meta.url))`）
- `server = { host: '127.0.0.1', port: 5173, strictPort: true, proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } } }`
- `build = { outDir: 'dist', emptyOutDir: true }`
- `test = { environment: 'jsdom', setupFiles: ['./tests/setup.js'], include: ['tests/**/*.spec.js'], globals: true }`

`index.html` 与 `main.js` 约定：

- `<html lang="zh-CN">`；`<meta name="viewport" content="width=device-width, initial-scale=1">`；`<div id="app"></div>`；`<script type="module" src="/src/main.js"></script>`；不引入任何外部 `<link>`/`<script>`。
- `main.js`：引入 `styles/tokens.css`、`styles/base.css` → `createApp(App).use(createPinia()).use(router)` → 注册 `app.config.errorHandler`（仅输出 `[Vue error] name: message` 摘要，不输出轨迹内容）→ `mount('#app')`。

---

## 2. 路由设计

### 2.1 路由表

| 路径 | name | 组件/行为 | meta | 说明 |
|------|------|-----------|------|------|
| `/` | `trajectory-workspace` | `TrajectoryWorkspaceView`（渲染于 `App.vue` 的 `<RouterView />`） | `{ title: 'Agent Trajectory Visualizer' }` | 唯一业务页面：三栏轨迹可视化工作台 |
| `/:pathMatch(.*)*` | `not-found` | `redirect: '/'` | — | 任意未知路径重定向至主工作台 |

路由配置（`src/router/index.js`）：

- `createRouter({ history: createWebHistory(import.meta.env.BASE_URL), routes })`，`base` 为 `/`。
- 仅一条业务路由 + 一条兜底重定向；无嵌套路由、无异步路由拆分（首屏即工作台，避免额外网络往返）。
- `router.afterEach` 仅同步 `document.title`，不触达 store。

### 2.2 history 模式与 SPA 回退

- 采用 history 模式；直接访问 `/` 之外的任意路径（如 `/unknown/path`）时：
  - 开发态：Vite 对无扩展名的 HTML 请求返回 `index.html`，路由匹配 `/:pathMatch(.*)*` 并重定向至 `/`。
  - 生产态：FastAPI 静态托管对非 `/api/*` 的 GET 请求返回 `index.html`（SPA 回退），由前端路由完成重定向；`/api/v1/*` 不参与回退，未匹配时由后端返回 404 JSON。
- 构建产物静态资源使用绝对路径（`base: '/'`），与后端根路径托管一致。

### 2.3 URL 与状态的同步决策

- 不使用 query/hash 同步业务状态；`activeSessionId`、`selectedCallId`、`searchQuery`、`typeFilters`、`statusFilters`、`collapsedIds` 全部保存在 Pinia store（局部 UI 状态保存在组件内部）。
- 刷新页面或直接打开 `/` 时回到默认状态：主示例会话 + 首条调用 + 空搜索 + 无筛选 + 全部展开。
- 原因：本工具为单机单页工作台，选中/搜索/筛选变化频繁，若写入 URL 会产生大量 history 记录与序列化/解析复杂度；无分享深层链接需求。该决策与 WP-003「全局状态」定义一致。

---

## 3. 状态管理设计

### 3.1 Store 概览

- 文件：`src/stores/trajectory.js`
- 名称：`useTrajectoryStore`（`defineStore('trajectory', { state, getters, actions })`）
- 数据流：`trajectoryApi` → `loadTrajectory`（校验 + 摘要）→ `state.dataset / summaryBySession` → getters（视图模型/过滤/选中）→ 组件只读消费并通过 actions 变更状态。组件不直接调用 HTTP，不在组件内重复实现统计、比例、过滤算法。

### 3.2 State

| 字段 | 类型 | 初始值 | 说明 |
|------|------|--------|------|
| `dataset` | `Dataset \| null` | `null` | 已通过校验的原始数据集（含 API 派生字段 `session.source`），保持原始字段不做统计改写 |
| `summaryBySession` | `Record<string, SessionSummary>` | `{}` | `loadTrajectory` 输出的会话摘要映射（key 为 `session.id`） |
| `loading` | `boolean` | `false` | `fetchDataset` 进行中 |
| `loadError` | `{ status, code, message, details } \| null` | `null` | 数据集加载失败（API 或网络错误）的归一化错误；不影响已存在的 `dataset` |
| `validationErrors` | `Array<{ path, message }>` | `[]` | WP-002 阻断级校验错误 |
| `validationWarnings` | `Array<{ path, message }>` | `[]` | WP-002 容错级告警（不阻断渲染） |
| `activeSessionId` | `string \| null` | `null` | 当前会话 id |
| `selectedCallId` | `string \| null` | `null` | 当前选中调用 id；`null` 表示未选中（详情显示占位态） |
| `searchQuery` | `string` | `''` | 搜索关键词（原始输入，不过早 trim） |
| `typeFilters` | `string[]` | `[]` | 选中的调用类型（`user/llm/tool/system`），空数组表示不过滤 |
| `statusFilters` | `string[]` | `[]` | 选中的调用状态（`success/error/cancelled/running`），空数组表示不过滤 |
| `collapsedIds` | `string[]` | `[]` | 已折叠的父调用 id（默认全部展开；随会话切换清空） |
| `importing` | `boolean` | `false` | 导入请求进行中 |
| `importError` | `{ status, code, message, details } \| null` | `null` | 导入失败错误（前端预检错误在弹窗本地展示，不进入该字段；后端/网络错误进入该字段） |
| `lastImportResult` | `{ importId: string, importedCount: number, importedSessionIds: string[], importedWorkspaceIds: string[] } \| null` | `null` | 最近一次成功导入结果（记录后端 201 响应） |

> 约定：`source` 为后端派生字段（`sample` / `imported`）；前端以 `source === 'imported'` 判定导入会话，其余（含字段缺失）按内置示例对待（只读、不显示删除按钮）。

### 3.3 Getters

| Getter | 返回类型 | 计算规则 |
|--------|----------|----------|
| `workspaces` | `Workspace[]` | `dataset?.workspaces ?? []`，保持数据集顺序 |
| `sidebarItems` | `WorkspaceGroupVM[]`（`{ workspace, sessions: SidebarItemVM[], sessionCount }[]`） | 按工作区分组：① 非导入会话按 `workspaceId` 归入 `dataset.workspaces` 对应分组（按数据集顺序，仅保留有会话的分组，组内按 `startTime` 倒序）；② 全部导入会话（`source === 'imported'`）追加到虚拟分组 `{ id: '__imported__', name: '本地导入' }`（无导入会话时隐藏），组内按 `startTime` 倒序。每个 `SidebarItemVM` 含 `sessionId、workspaceId、title、roundCount、callCount、totalDurationMs、status、startTime、relativeTime、source`，数值来自 `summaryBySession`（与顶部统计栏同源），`relativeTime` 按 WP-004 相对时间规则生成 |
| `activeSession` | `Session \| null` | `dataset?.sessions.find(s => s.id === activeSessionId) ?? null` |
| `activeSummary` | `SessionSummary \| null` | `summaryBySession[activeSessionId] ?? (activeSession ? computeSessionSummary(activeSession) : null)` |
| `callViewModels` | `CallVM[]` | `activeSession ? buildCallViewModels(activeSession) : []`（按 WP-002 排序） |
| `filterResult` | `{ groups, matchedCount, totalCount }` | 内部 helper getter：`filterCalls(callViewModels, { query: searchQuery, types: typeFilters, statuses: statusFilters })`；并依据 `activeSession.rounds` 为各分组回填可选 `title` |
| `callGroups` | `FilterGroup[]` | `filterResult.groups`（`{ round, title?, calls, roundDurationMs }[]`，空匹配轮次已隐藏） |
| `matchedCount` | `number` | `filterResult.matchedCount` |
| `totalCount` | `number` | `filterResult.totalCount` |
| `visibleCallGroups` | `FilterGroup[]` | 在 `callGroups` 基础上应用折叠：任一层级祖先 id 在 `collapsedIds` 中的调用从 `calls` 中移除，空分组丢弃；`matchedCount/totalCount/roundDurationMs` 不受折叠影响 |
| `isFiltered` | `boolean` | `searchQuery.trim() !== '' \|\| typeFilters.length > 0 \|\| statusFilters.length > 0` |
| `selectedCall` | `CallVM \| null` | 从完整 `callViewModels` 中按 `selectedCallId` 查找；`selectedCallId` 为 `null` 或不存在时为 `null`。**选中调用被筛选或折叠隐藏时仍保留解析结果**，详情面板继续展示该调用 |
| `selectedParent` | `CallVM \| null` | `selectedCall?.parentId` 对应 `callViewModels` 中的调用；无父调用为 `null` |
| `selectedChildren` | `CallVM[]` | 按 `selectedCall.childrenIds` 顺序从 `callViewModels` 中取出的子调用；无则为 `[]` |

Getters 说明：

- Pinia getters 按依赖缓存：`callViewModels` 仅在 `activeSessionId/dataset` 变化时重算；`filterResult` 仅在 `callViewModels/searchQuery/typeFilters/statusFilters` 变化时重算；`visibleCallGroups` 仅在折叠变化时重算，满足 100 次调用规模下的流畅性要求。
- `matchedCount` 表示过滤匹配数，不因折叠而减少；列表头部展示的轮次调用数为该轮当前可见调用数（`group.calls.length`）。

### 3.4 Actions

| Action | 签名 | 行为 |
|--------|------|------|
| `fetchDataset` | `async fetchDataset({ preserveSelection = false, selectSessionId = null } = {}) → Promise<boolean>` | 置 `loading = true`、`loadError = null`；调用 `trajectoryApi.fetchDataset()` → `loadTrajectory(raw)`。① `errors.length > 0`：写入 `validationErrors/validationWarnings`，`dataset = null`、`summaryBySession = {}`、`activeSessionId/selectedCallId = null`，返回 `false`；② 校验通过：写入 `dataset`、`summaryBySession`、`validationWarnings`，`validationErrors = []`，并按优先级选择会话：`selectSessionId`（若存在于新数据集）→ 保留当前 `activeSessionId`（仅当 `preserveSelection` 且仍存在）→ 默认主示例会话；随后重置该会话的选中/筛选/折叠；③ 失败：`loadError = 归一化错误`，不清空已有 `dataset`（首次加载失败时页面展示错误态），返回 `false`；`finally` 复位 `loading = false` 与 `importing` 无关。 |
| `selectSession` | `selectSession(sessionId)` | 目标不存在或与当前相同则直接返回；否则 `activeSessionId = sessionId`、`selectedCallId = 该会话首条调用（callViewModels[0]?.id ?? null）`、`searchQuery = ''`、`typeFilters = []`、`statusFilters = []`、`collapsedIds = []`、`importError` 保持不变。 |
| `selectCall` | `selectCall(callId)` | `callId === null`：清空选中（`selectedCallId = null`）；否则仅当 `callViewModels` 存在该 id 时更新 `selectedCallId`，未知 id 忽略。`typeFilters/statusFilters/searchQuery/collapsedIds` 均不变。 |
| `setSearchQuery` | `setSearchQuery(query)` | `searchQuery = typeof query === 'string' ? query : ''`；不重置选中。 |
| `setTypeFilters` | `setTypeFilters(types)` | 以去重后的合法枚举值数组替换 `typeFilters`（非法值忽略）；空数组表示不过滤。 |
| `setStatusFilters` | `setStatusFilters(statuses)` | 同上，作用于 `statusFilters`。 |
| `clearFilters` | `clearFilters()` | `searchQuery = ''`、`typeFilters = []`、`statusFilters = []`（即 FilterBar「清除筛选」）。 |
| `toggleCollapse` | `toggleCollapse(callId)` | 在 `collapsedIds` 中切换该 id（存在则移除，不存在则追加）；不改变 `selectedCallId`。 |
| `importDataset` | `async importDataset(dataset) → Promise<{ success: boolean, importedSessionIds: string[], importedCount: number }>` | 置 `importing = true`、`importError = null`、`lastImportResult = null`；调用 `trajectoryApi.importDataset(dataset)`（后端 201 返回 `{ importId, importedCount, importedSessionIds, importedWorkspaceIds }`）。成功：记录完整响应到 `lastImportResult`，随后 `await fetchDataset({ selectSessionId: importedSessionIds[0] ?? null })`，选中首个导入会话及其首条调用并清空搜索/筛选/折叠；返回 `{ success: true, importedSessionIds, importedCount }`。失败：`importError = 归一化错误`，**不修改** `dataset/activeSessionId/selectedCallId/searchQuery/typeFilters/statusFilters/collapsedIds`，返回 `{ success: false, importedSessionIds: [], importedCount: 0 }`；`finally` 复位 `importing = false`。 |
| `deleteImportedSession` | `async deleteImportedSession(sessionId) → Promise<{ success: boolean, error: Object \| null }>` | 若目标 `source !== 'imported'` 直接返回失败（不发起请求）；调用 `trajectoryApi.deleteSession(sessionId)`；成功：`await fetchDataset()`（默认选中规则，回到主示例会话 + 首条调用，清空搜索/筛选/折叠），返回 `{ success: true, error: null }`；失败：不修改任何本地数据，返回 `{ success: false, error }`，由视图展示错误提示条。 |

### 3.5 默认选中与重置规则

1. **默认主示例会话**：`dataset.sessions` 中第一条 `source !== 'imported'` 的会话（示例数据中即 `sess-main`）；若全部为导入会话（无示例会话）则为第一条会话；无会话则 `activeSessionId = null`，页面进入空态。
2. **默认首条调用**：当前会话经 `buildCallViewModels` 排序后的第一条调用（`callViewModels[0].id`）；会话无调用则为 `null`。
3. **切换会话重置**：`selectedCallId` 重置为新会话首条调用；`searchQuery` 清空；`typeFilters/statusFilters` 清空；`collapsedIds` 清空。统计栏、概览条、列表、详情随 getters 自动联动。
4. **筛选后选中保留**：`filterCalls` 不修改 `selectedCallId`。若选中调用被筛选条件排除：`selectedCall` 仍从完整 `callViewModels` 解析，右侧详情仍显示该调用，时间概览条仍描边高亮，主列表无高亮行、不触发滚动定位；清除筛选后该行恢复高亮。
5. **折叠后选中保留**：折叠父调用只改变可见行集合；若选中调用被隐藏，详情与概览条高亮保留，列表无高亮行；展开后恢复。
6. **关闭详情**：详情面板关闭按钮调用 `selectCall(null)` 清空选中；列表与概览条不再高亮，详情显示占位态；再次点击任意行/色块恢复联动。
7. **导入成功**：刷新数据集后选中首个导入会话（`importedSessionIds[0]`）及其首条调用；若该 id 不在刷新结果中，回落到默认主示例会话。
8. **删除成功**：刷新数据集并回到默认主示例会话 + 首条调用，清空搜索/筛选/折叠。

### 3.6 局部 UI 状态（不入 Store）

| 状态 | 位置 | 说明 |
|------|------|------|
| `importDialogOpen` | `TrajectoryWorkspaceView` | 导入弹窗开关 |
| `confirmDeleteSession` | `TrajectoryWorkspaceView` | 已发起删除请求、等待用户确认的会话（`SidebarItemVM \| null`），驱动删除确认弹窗 |
| `toast` | `TrajectoryWorkspaceView` | 短暂提示（导入成功、删除失败），`{ type, message } \| null`，约 3 秒后自动消失，`role="status"/"alert"` |
| `detailCollapsed` / `isNarrow` | `AppShell` | 右侧面板折叠与窄屏抽屉状态（`window.matchMedia('(max-width: 1023px)')`，卸载时移除监听） |
| `collapsedWorkspaceIds` | `SidebarPanel` | 侧边栏工作区分组折叠（默认全部展开） |
| `hoveredCallId`、`timelineTicks` | `TimelineOverview` | 色块悬停提示与刻度（刻度由 `totalDurationMs` 生成 4~6 个 `{ ratio, label }`） |
| `activeTab`、`copyFeedback` | `CallDetailPanel` / `RawTab` | 详情标签页（`overview` 默认，切换调用时保持）与复制反馈 |
| `inputError`、`selectedFile`、`dragging` | `ImportDialog` | 前端预检错误、已选文件、拖拽态 |

---

## 4. 页面与组件设计

### 4.1 组件树

```text
App.vue
└── <RouterView>
    └── TrajectoryWorkspaceView.vue                # 连接 useTrajectoryStore，编排事件
        ├── AppShell.vue                           # 三栏布局 + 响应式 + 全局状态容器
        │   ├── slot #sidebar
        │   │   └── SidebarPanel.vue
        │   │       ├── [应用标识区 + 导入轨迹按钮]
        │   │       └── WorkspaceGroup.vue (v-for sidebarItems)
        │   │           └── SessionItem.vue (v-for group.sessions)
        │   ├── default slot（主区）
        │   │   ├── TopStatsBar.vue                # 吸顶统计栏 + 搜索框
        │   │   ├── TimelineOverview.vue           # 4 条类型泳道概览条
        │   │   ├── FilterBar.vue                  # 类型/状态筛选 + 匹配计数
        │   │   ├── RoundGroup.vue (v-for visibleCallGroups)
        │   │   │   └── CallRow.vue (v-for group.calls)
        │   │   └── EmptyState.vue                 # 无匹配 / 无调用
        │   └── slot #detail
        │       └── CallDetailPanel.vue
        │           ├── [头部：TypeIcon + 名称 + StatusBadge + 序号 + 关闭]
        │           ├── DetailTabs.vue             # 概述 / 预览 / 原始内容
        │           ├── OverviewTab.vue            # v-show activeTab==='overview'
        │           ├── PreviewTab.vue             # v-show activeTab==='preview'
        │           └── RawTab.vue                 # v-show activeTab==='raw' → JsonViewer.vue
        ├── ImportDialog.vue (v-if importDialogOpen) → BaseModal.vue
        └── BaseModal.vue（删除确认弹窗）
公共组件（被上述组件复用）：TypeIcon.vue、StatusBadge.vue、JsonViewer.vue、BaseModal.vue
```

### 4.2 组件职责总览

| 组件 | 文件 | 对应 WP | Props（摘要） | Emits（摘要） | 关键验收要点 |
|------|------|---------|---------------|----------------|--------------|
| `AppShell` | `layouts/AppShell.vue` | WP-003 | `status`、`loadError`、`validationErrors`、`validationWarnings` | `retry` | 1280×720 三栏完整；统计栏吸顶、总运行时长与轮次首屏可见；加载/空/校验错误有明确界面不白屏；无 CDN 请求 |
| `TopStatsBar` | `components/main/TopStatsBar.vue` | WP-003 | `session`、`summary`、`searchQuery`、`warningsCount`、`showDetailToggle`、`detailOpen` | `update:searchQuery`、`toggleDetail` | 总运行时长、轮次、调用数与 WP-002 一致；搜索词变化联动过滤；会话标题完整可悬停 |
| `TimelineOverview` | `components/main/TimelineOverview.vue` | WP-005 | `calls`、`totalDurationMs`、`selectedCallId` | `select(callId)` | 按类型分行（user/llm/tool/system）、无数据行隐藏；位置/宽度由 `offsetRatio/widthRatio` 换算；hover 提示、点击选中、选中描边 |
| `FilterBar` | `components/main/FilterBar.vue` | WP-005 | `typeFilters`、`statusFilters`、`matchedCount`、`totalCount`、`isFiltered` | `update:typeFilters`、`update:statusFilters`、`clear` | 类型/状态多选 chips；`匹配 N / 共 M 条` 与 `filterCalls` 一致；清除筛选可一键恢复 |
| `RoundGroup` | `components/main/RoundGroup.vue` | WP-005 | `group`、`selectedCallId`、`collapsedIds`、`showDate` | `select(callId)`、`toggleCollapse(callId)` | `第 N 轮`、轮次耗时、调用数、主题（如有）；空轮次已隐藏；轮内按 WP-002 排序 |
| `CallRow` | `components/main/CallRow.vue` | WP-005 | `call`、`selected`、`collapsed`、`hasChildren`、`childCount`、`showDate` | `select(callId)`、`toggleCollapse(callId)` | 展开箭头、类型图标、名称、摘要截断、开始时间 `HH:mm:ss.SSS`、持续时长、状态徽标、错误摘要、甘特条；父子缩进/连接线；缺失时长 `—` + 占位条 |
| `EmptyState` | `components/main/EmptyState.vue` | WP-003/005/007 | `variant`、`matchedCount`、`totalCount`、`isFiltered` | `clearFilters`、`openImport` | 无匹配时「未找到匹配的调用」+ 一键清除筛选；无调用/无会话引导文案 |
| `SidebarPanel` | `components/sidebar/SidebarPanel.vue` | WP-004 | `groups`、`activeSessionId` | `selectSession(sessionId)`、`openImport`、`deleteSession(sessionId)` | 应用标识、导入入口、工作区分组（默认展开）、会话项元信息、当前高亮、独立滚动、空态、键盘可操作 |
| `WorkspaceGroup` | `components/sidebar/WorkspaceGroup.vue` | WP-004 | `workspace`、`sessions`、`activeSessionId`、`collapsed` | `toggle(workspaceId)`、`selectSession(sessionId)`、`deleteSession(sessionId)` | 工作区名称 + 会话数；可折叠/展开（默认展开）；组内按 `startTime` 倒序 |
| `SessionItem` | `components/sidebar/SessionItem.vue` | WP-004/007 | `item`（`SidebarItemVM`）、`active` | `select(sessionId)`、`delete(sessionId)` | 标题单行省略 + `title` 完整标题；元信息 `N 轮 · M 次调用 · 时长`；状态圆点（附文字/aria）；相对时间；来源徽标；当前高亮（背景 + 左侧色条 + 字重 + `aria-current`）；导入会话显示删除按钮 |
| `ImportDialog` | `components/sidebar/ImportDialog.vue` | WP-007 | `open`、`importing`、`error`、`result` | `close`、`import(dataset)` | 仅 `.json`、≤5MB；前端校验失败不改动现有数据；错误明细（最多 10 条，含路径）；拖拽/选择；成功后关闭并选中新会话 |
| `CallDetailPanel` | `components/detail/CallDetailPanel.vue` | WP-006 | `call`、`parent`、`children` | `select(callId)`、`close()` | 三标签页可切换且切换调用时保持；未选中显示占位态；头部/标签栏吸顶、独立滚动 |
| `DetailTabs` | `components/detail/DetailTabs.vue` | WP-006 | `modelValue`、`tabs` | `update:modelValue` | `role="tablist"`，`aria-selected`，←/→/Home/End 键盘切换 |
| `OverviewTab` | `components/detail/OverviewTab.vue` | WP-006 | `call`、`parent`、`children` | `select(callId)` | 来源/状态/Token/类型/模型或工具；请求计时五项（缺失 `—`）；父子跳转；错误信息完整警示 |
| `PreviewTab` | `components/detail/PreviewTab.vue` | WP-006 | `preview` | — | 纯文本展示、保留换行/空白；JSON 字符串格式化；空值「暂无预览」；不执行 HTML |
| `RawTab` | `components/detail/RawTab.vue` | WP-006 | `raw` | — | 格式化 JSON、等宽字体、可滚动不截断；复制按钮与成功/失败反馈；空值「暂无原始内容」 |
| `TypeIcon` | `components/common/TypeIcon.vue` | 通用（WP-004/005/006） | `type`、`size` | — | 四种类型本地内联 SVG，形状可区分，颜色取类型令牌 |
| `StatusBadge` | `components/common/StatusBadge.vue` | 通用（WP-004/005/006） | `status`、`scope` | — | 状态文案映射；圆点/图标 + 文本，不只依赖颜色 |
| `JsonViewer` | `components/common/JsonViewer.vue` | 通用（WP-006） | `value`、`label` | — | `JSON.stringify(value, null, 2)` 文本节点输出；等宽字体；`<pre>` 可滚动；禁止 `v-html` |
| `BaseModal` | `components/common/BaseModal.vue` | 通用（WP-007） | `open`、`title`、`closable` | `close` | `Teleport` 到 body、`role="dialog"`、`aria-modal`、焦点陷阱、ESC/遮罩关闭、滚动锁定 |

### 4.3 布局与全局状态：`AppShell.vue`（WP-003）

- **Props**：`status: 'loading' | 'error' | 'empty' | 'ready'`（必填）；`loadError: Object | null`；`validationErrors: Array<{path,message}>`；`validationWarnings: Array<{path,message}>`（默认 `[]`）。
- **Emits**：`retry`。
- **Slots**：`#sidebar`（左栏）、默认插槽（中间主区）、`#detail`（右栏）；另提供作用域插槽参数 `toggleDetail`、`detailCollapsed`、`showDetailToggle` 供主区渲染详情切换按钮。
- **结构**：
  - `status === 'ready'`：`.app-shell` 三栏网格 `grid-template-columns: var(--layout-sidebar-width) minmax(0, 1fr) var(--layout-detail-width)`，高度 `100vh`，`overflow: hidden`；三栏各自 `overflow-y: auto` 独立滚动。左栏 `<aside>`/`nav`、主区 `<main>`、右栏 `<aside aria-label="调用详情">`。
  - `status === 'loading'`：全屏骨架（左栏 3 条会话骨架、主区统计栏胶囊骨架 + 概览条骨架 + 6 行列表骨架、右栏字段骨架），`aria-busy="true"`，附文本「正在加载轨迹数据…」（文本供屏幕阅读器读取）。
  - `status === 'error'`：居中错误面板（`role="alert"`），标题「轨迹数据加载失败」，显示归一化错误 `message`（及错误码 `code`），若存在 `validationErrors` 则以列表逐条展示 `{path}: {message}`（可滚动、不截断），提供「重试」按钮（触发 `retry`）；若存在 `validationWarnings` 则以次级区域展示。
  - `status === 'empty'`：居中空态（复用 `EmptyState` 的 `no-sessions` 形态或等价文案）「暂无可用会话」+「导入轨迹」引导按钮（`openImport` 通过事件上抛由视图处理，或渲染作用域插槽 `#empty-action`）。
- **响应式**：维护 `isNarrow`（`matchMedia('(max-width: 1023px)')`）与 `detailCollapsed`（默认 `false`）；<1280 时通过 `showDetailToggle` 在主区显示「详情」切换按钮；<1024 时右栏不占网格列，改为右侧抽屉（`position: fixed`，宽 380px，`max-width: 92vw`，带遮罩，选中调用不变），详见 §8。
- **验收对应（WP-003）**：1280×720 三栏完整展示；中间统计栏吸顶；总运行时长、轮次首屏可见；加载/空/校验失败界面明确；无外部 CDN 资源。

### 4.4 主页面：`TrajectoryWorkspaceView.vue`

- 使用 `useTrajectoryStore()` + `storeToRefs` 获取状态与 getters；不持有业务数据副本。
- `onMounted`：若 `dataset === null && !loading` 调用 `store.fetchDataset()`。
- 计算 `shellStatus`：`loading && !dataset` → `'loading'`；`(loadError || validationErrors.length > 0) && !dataset` → `'error'`；`dataset && dataset.sessions.length === 0` → `'empty'`；其余 `'ready'`。若加载失败但已有旧 `dataset`，保持 `ready` 并在顶部显示非阻断错误提示条（`role="alert"`）与「重试」。
- 计算 `showDate`：当前会话所有调用开始时间的本地日期集合数 > 1 时为 `true`（开始时间展示为 `MM-DD HH:mm:ss.SSS`），否则 `false`（`HH:mm:ss.SSS`）。
- 组装主区内容：`TopStatsBar` → `TimelineOverview`（传入完整 `callViewModels` 与 `activeSummary.totalDurationMs`）→ `FilterBar` → `RoundGroup` 列表（`visibleCallGroups`）→ `EmptyState`（`callGroups.length === 0` 且 `isFiltered` 显示 `no-match`；会话无调用显示 `no-calls`）。
- 事件处理：侧边栏/列表/概览条/详情父子链接 → `store.selectCall(id)`；会话切换 → `store.selectSession(id)`；筛选/搜索/清除 → 对应 action；折叠 → `store.toggleCollapse(id)`；导入按钮或空态按钮 → 打开 `ImportDialog`；删除按钮 → 设置 `confirmDeleteSession` 打开确认弹窗。
- 滚动定位：`watch(() => store.selectedCallId)`；当变化来自概览条或详情面板父子跳转而该行存在时，`nextTick` 后在主列表容器内查找 `[data-call-id="${CSS.escape(id)}"]` 并 `scrollIntoView({ block: 'nearest', behavior: 'smooth' })`；点击行本身因已可见无跳动；行被筛选/折叠隐藏时不滚动。
- 弹窗与提示：`ImportDialog`（传入 `importing/importError/lastImportResult`，监听 `import` → `await store.importDataset(dataset)`，成功关闭弹窗并展示 `toast`）；删除确认使用 `BaseModal`（标题「删除导入会话」，正文包含会话标题文本，按钮「取消」/「删除」）；`toast` 区域 `role="status"` 或 `role="alert"`，不输出原始轨迹内容。

### 4.5 顶部统计栏：`TopStatsBar.vue`（WP-003）

- **Props**：`session: Session | null`；`summary: SessionSummary | null`；`searchQuery: String`（默认 `''`）；`warningsCount: Number`（默认 `0`）；`showDetailToggle: Boolean`（默认 `false`）；`detailOpen: Boolean`（默认 `true`）。
- **Emits**：`update:searchQuery(query)`、`toggleDetail`。
- **内容与布局**（吸顶于主区顶部，`position: sticky; top: 0; z-index: var(--z-sticky)`，背景 `--color-bg`，底部 1px 分割线）：
  - 第一行：会话标题（`h1`，单行省略，`title` 完整标题）；会话状态 `StatusBadge`（`scope="session"`，映射 success→成功、failed→失败、cancelled→已取消、running→进行中）；右侧搜索框（`input type="search"`，`aria-label="搜索调用"`，占位「搜索名称、摘要、ID、类型…」，带内联放大镜 SVG 与清除按钮）与（窄屏时）「详情」切换按钮（`aria-expanded`）。
  - 第二行统计胶囊（对齐参考图「时长 / 轮次 / 调用」）：总运行时长 `formatDuration(summary.totalDurationMs)`；轮次 `summary.roundCount` 轮；调用 `summary.callCount` 次，后附状态细分「成功 `statusCounts.success` · 失败 `statusCounts.error`」（`cancelled/running` 大于 0 时追加），均使用等宽数字（`font-variant-numeric: tabular-nums`）。
  - 告警提示：`warningsCount > 0` 时显示琥珀色小徽标「N 条数据告警」，`title` 列出告警路径摘要（由视图传入或通过 store 只读展示，最多前 5 条文本）。
- **交互**：搜索框 `v-model` 语义通过 `:value` + `@input` 发出 `update:searchQuery`（Vue 原生处理输入法组合事件）；清除按钮发出空字符串。
- **验收对应（WP-003）**：总运行时长/轮次/调用数与 WP-002 计算结果一致；1280×720 首屏直接可见、不被滚动隐藏；切换会话同步刷新；数值缺失（无会话摘要）显示 `—`。

### 4.6 时间概览条：`TimelineOverview.vue`（WP-005）

- **Props**：`calls: CallVM[]`（当前会话完整调用视图模型，不受筛选/折叠影响）；`totalDurationMs: Number`；`selectedCallId: String | null`。
- **Emits**：`select(callId)`。
- **结构**：
  - 容器为卡片（`--radius-md`、1px 边框、背景 `--color-bg`），内部按固定顺序渲染泳道：`user`（输入）、`llm`（模型）、`tool`（工具）、`system`（系统）；某泳道在当前会话无调用时整行隐藏。每行左侧为固定宽度文本标签（中文名 + 类型色点/图标，宽度约 44px），右侧为相对定位轨道（`position: relative`，高度 14~18px，背景 `--color-bg-subtle`，`overflow: hidden`）。
  - 每个色块为该泳道内调用的 `<button type="button">`，`style` 仅由 `CallVM` 计算：`left: offsetRatio * 100%`，`width: max(widthRatio * 100%, 2px)`；背景为对应类型色令牌；`title` 与 `aria-label` 含「名称 / 摘要 / 开始时间 / 时长」；`aria-current="true"` 标记选中。
  - 选中态：`outline: 2px solid var(--color-text-primary); outline-offset: 1px; z-index: 2`；悬停态：提高不透明度或加 1px 深色描边，并显示自定义 tooltip（`role="tooltip"`，含名称、完整摘要截断两行、开始时间 `formatTimestamp(startAt)`、时长 `formatDuration(durationMs)`），`hoveredCallId` 为局部状态，鼠标移出或失焦隐藏。
  - 时长缺失（`durationMs === null`）：2px 宽灰色占位条（斜纹或 `--color-border-strong`），`title` 标注「时长缺失」。
- **交互**：点击色块（或键盘 Enter/Space）发出 `select(call.id)`；不修改筛选与折叠。
- **比例一致性**：色块位置/宽度严格使用 `CallVM.offsetRatio/widthRatio`（WP-002 已夹紧 `[0,1]`），不二次四舍五入；与主列表甘特条共用同一「时间占比」比例尺（同一会话 `[0, totalDurationMs]`），概览条自身任何像素宽度下的相对位置与甘特列一致。
- **性能**：100 次调用最多 100 个按钮节点；色块按类型分组渲染；悬停只更新 `hoveredCallId`，不触发 store 变更。
- **验收对应（WP-005）**：类型分行、无数据行隐藏；hover 提示、点击选中、选中描边；与主列表比例尺一致；时长缺失占位不崩溃。

### 4.7 筛选栏：`FilterBar.vue`（WP-005）

- **Props**：`typeFilters: string[]`；`statusFilters: string[]`；`matchedCount: Number`；`totalCount: Number`；`isFiltered: Boolean`。
- **Emits**：`update:typeFilters(types)`、`update:statusFilters(statuses)`、`clear()`。
- **内容**：
  - 类型 chips（多选，`aria-pressed`）：输入（user）、模型（llm）、工具（tool）、系统（system），每颗 chip 含类型色点 + 文案，选中态为浅色背景 + 边框 + 勾选图标。
  - 状态 chips（多选，`aria-pressed`）：已完成（success）、失败（error）、已取消（cancelled）、进行中（running），含状态色点 + 文案。
  - 计数区：`匹配 {matchedCount} / 共 {totalCount} 条`（`aria-live="polite"`，等宽数字）。
  - 「清除筛选」按钮：`isFiltered` 为真时可用（否则禁用），点击发出 `clear`（由视图调用 `store.clearFilters()` 同时清除搜索词与类型/状态筛选）。
- **交互语义**：chip 点击在数组中切换该枚举值（选中→移除，未选中→追加），发出新数组；空数组表示该维度不过滤。选中调用在筛选变化时保持不变。
- **验收对应（WP-005）**：类型/状态多选生效；匹配计数正确；无匹配时配合 `EmptyState` 提供一键清除。

### 4.8 轮次分组：`RoundGroup.vue`（WP-005）

- **Props**：`group: { round: Number, title?: String | null, calls: CallVM[], roundDurationMs: Number }`；`selectedCallId: String | null`；`collapsedIds: string[]`；`showDate: Boolean`。
- **Emits**：`select(callId)`、`toggleCollapse(callId)`。
- **结构**：
  - 轮次标题行（不可折叠轮次本身）：`第 {round} 轮`（`h2` 级语义或 `role="heading" aria-level="2"`）；若有 `title` 则显示「· {title}」；右侧显示轮次耗时 `formatDuration(roundDurationMs)`（缺失/0 显示 `—` 或 `0 ms`，按格式化规则）与调用数 `{calls.length} 次调用`；标题行背景 `--color-bg-subtle`，吸顶可选（不强制），与行保持对齐。
  - 轮内调用列表：`v-for call in group.calls` 渲染 `CallRow`，传入 `selected = call.id === selectedCallId`、`hasChildren = call.childrenIds.length > 0`、`childCount = call.childrenIds.length`、`collapsed = collapsedIds.includes(call.id)`；列表使用统一网格列宽，保证所有行甘特区对齐。
  - 轮次耗时口径：由 `filterCalls` 按该轮全部调用（过滤前）的最早 `startAt` 到最晚结束时间计算，过滤不改变轮次耗时。
- **验收对应（WP-005）**：每轮分组正确、与源数据轮次数一致；轮内顺序遵循 `round↑ → startAt↑ → seq↑`；空匹配轮次不渲染；并行调用各自成行不合并。

### 4.9 调用行：`CallRow.vue`（WP-005）

- **Props**：`call: CallVM`；`selected: Boolean`；`collapsed: Boolean`；`hasChildren: Boolean`；`childCount: Number`；`showDate: Boolean`。
- **Emits**：`select(callId)`、`toggleCollapse(callId)`。
- **行布局**（CSS Grid，单行高约 30~32px，紧凑信息密度；信息列 + 甘特列）：
  - 列 1（20px）：展开/折叠箭头按钮（仅 `hasChildren` 时渲染；`aria-expanded`、`aria-label` 为「折叠/展开 {name} 的子调用」；内联 chevron SVG，折叠旋转 -90°）；无子调用时占位不渲染按钮。
  - 列 2（18px）：`TypeIcon`（类型色 + 形状）。
  - 列 3（`minmax(0, 1fr)`）信息区：
    - 名称：模型名/工具名/调用名（`font-weight: 500`，单行省略，`title` 显示完整名称）；存在子调用时名称后附子调用数量徽标（如「子 3」）。
    - 摘要：`call.summary` 单行截断（`text-overflow: ellipsis`），`title` 显示完整摘要。
    - 开始时间：等宽字体，`showDate` 为真时 `MM-DD HH:mm:ss.SSS`，否则 `HH:mm:ss.SSS`（由 `call.startAt` 经 `formatTimestamp` 截取/格式化，不显示时区）；`title` 显示完整 `YYYY-MM-DD HH:mm:ss.SSS` 与相对偏移 `formatOffset(startOffsetMs)`。
    - 持续时长：`durationMs === null ? '—' : formatDuration(durationMs)`；等宽数字。
    - 状态：`StatusBadge`（`scope="call"`）。
    - 错误摘要：`hasError`（`status === 'error'` 或存在 `error`）时在行内显示错误消息单行截断（红褐色文字 + 警示图标，`title` 完整 `error.message`）；完整信息在详情面板。
  - 列 4（甘特列，宽度 `var(--layout-gantt-width)`，约 34%，最小 160px）：轨道（`position: relative; height: 10~12px; background: var(--color-bg-subtle); border-radius: 3px; overflow: hidden`）；横条为绝对定位 `span`：`left: offsetRatio * 100%`，`width: max(widthRatio * 100%, 2px)`，背景为类型色；`status === 'error'` 时叠加 1px 错误色边框与右上角小警示点；`durationMs === null` 时显示 2px 灰色占位条并保持 `—` 文本；tool 类型条补充 1px 深色描边以保证非文本对比度。
- **父子层级**：整行左内边距按 `call.depth` 递增（`padding-left: calc(var(--space-3) + var(--space-4) * depth)`）；`depth > 0` 时以 `::before` 伪元素绘制 L 形连接线（左侧竖线 + 短横线指向行，颜色 `--color-border-strong`），确保缩进与连接线同时可辨。
- **交互与语义**：行包装为 `<li role="listitem">`（列表容器 `role="list"` / `<ol>`）；展开按钮与选中按钮为同级 `<button type="button">`，选中按钮占满信息区+甘特区并设置 `aria-current="true"`（选中时）；整行点击与 Enter/Space 触发 `select(call.id)`；点击展开按钮 `@click.stop` 仅触发 `toggleCollapse`，不改变选中；选中行背景 `--color-bg-selected` + 左侧 2px 类型色/主色竖条 + 名称加粗（不只依赖颜色）。
- **验收对应（WP-005）**：开始时间、持续时长、摘要逐项与源数据一致；甘特条起点/宽度按 `offsetRatio/widthRatio` 比例绘制且所有行共享同一时间刻度；并行调用重叠可见；错误调用有醒目标记与摘要；时长缺失显示 `—`；极短调用最小 2px 可见；父调用折叠后隐藏全部后代；不渲染未转义 HTML。

### 4.10 空态：`EmptyState.vue`（WP-003/005/007）

- **Props**：`variant: 'no-match' | 'no-calls' | 'no-sessions'`（默认 `'no-match'`）；`matchedCount: Number`（默认 `0`）；`totalCount: Number`（默认 `0`）；`isFiltered: Boolean`（默认 `false`）。
- **Emits**：`clearFilters`、`openImport`。
- **形态**：
  - `no-match`：内联 SVG 空态图标 + 标题「未找到匹配的调用」+ 说明「匹配 0 / 共 {totalCount} 条，可调整关键词或清除筛选条件」+ 主按钮「清除筛选」（触发 `clearFilters`）。
  - `no-calls`：标题「当前会话暂无调用」+ 说明「请选择其他会话或导入新的轨迹数据」+ 次按钮「导入轨迹」（触发 `openImport`）。
  - `no-sessions`：标题「暂无会话」+ 说明「可导入本地轨迹 JSON 开始分析」+ 主按钮「导入轨迹」。
- **验收对应（WP-005/WP-007）**：全部被过滤时显示空态且可一键清除筛选；无会话时显示引导文案。

### 4.11 调用详情面板：`CallDetailPanel.vue`（WP-006）

- **Props**：`call: CallVM | null`；`parent: CallVM | null`；`children: CallVM[]`（默认 `[]`）。
- **Emits**：`select(callId)`、`close()`。
- **局部状态**：`activeTab: 'overview' | 'preview' | 'raw'`（默认 `'overview'`；切换调用时保持当前标签页；组件挂载期间不因 `call` 变化重置）。
- **占位态**（`call === null`）：面板显示居中占位内容（内联 SVG + 标题「未选中调用」+ 说明「在中间列表或时间概览中选择一条调用查看详情」），不渲染标签栏；无 `undefined`/`null` 文本。
- **头部**（吸顶）：`TypeIcon` + 调用名称（单行省略，`title` 完整）；`StatusBadge`（`scope="call"`）；序号摘要 `第 {round} 轮 · 第 {turn ?? seq} 步`；最右侧关闭按钮（`aria-label="关闭详情面板"`，内联 × 图标，点击发出 `close`）。
- **标签栏**（吸顶于头部下方）：`DetailTabs`，`tabs = [{ key: 'overview', label: '概述' }, { key: 'preview', label: '预览' }, { key: 'raw', label: '原始内容' }]`。
- **标签内容**：`OverviewTab` / `PreviewTab` / `RawTab`，使用 `v-show` 保持切换流畅，各自外层 `role="tabpanel"`（由面板包裹并绑定 `aria-labelledby`）内可独立纵向滚动；长内容不撑破面板宽度（`min-width: 0`、`overflow-wrap: anywhere`）。
- **独立滚动与尺寸**：面板宽度由 `AppShell` 布局令牌控制（≥1280 为 380px，1024~1279 为 320px 可折叠）；头部与标签栏 sticky，内容区滚动。
- **验收对应（WP-006）**：点击任意调用右侧内容与源数据一致；三标签页可切换且切调用保持；未选中占位态；无 `undefined`/`null` 文本；关闭按钮清空选中；父/子跳转联动。

#### 4.11.1 `DetailTabs.vue`

- **Props**：`modelValue: 'overview' | 'preview' | 'raw'`；`tabs: Array<{ key, label }>`。
- **Emits**：`update:modelValue(tab)`。
- **实现要点**：容器 `role="tablist"`（`aria-label="调用详情标签"`）；每个标签 `<button role="tab" :id="'detail-tab-' + tab.key" :aria-selected="tab.key === modelValue" :aria-controls="'detail-panel-' + tab.key" :tabindex="tab.key === modelValue ? 0 : -1">`；键盘 ←/→ 循环切换、Home/End 跳到首尾，并同步更新焦点（`nextTick` 聚焦新激活标签）与 `update:modelValue`；激活态以底部 2px 指示条 + 加粗字体 + `aria-selected` 三重区分；标签栏下方细分隔线。

#### 4.11.2 `OverviewTab.vue`

- **Props**：`call: CallVM`；`parent: CallVM | null`；`children: CallVM[]`。
- **Emits**：`select(callId)`。
- **内容分区**（`<dl>` 键值网格：左侧 72px 标签、右侧值；值缺失统一 `—`）：
  1. **基础信息**：
     | 展示项 | 来源字段 | 展示规则 |
     |--------|----------|----------|
     | 来源 | `round` / `turn` / `seq` | 主值 `请求 #{seq}`，附注 `第 {round} 轮` 及（`turn != null` 时）`第 {turn} 步` |
     | 状态 | `status` | `StatusBadge` + 文案（已完成/失败/已取消/进行中） |
     | Token | `tokenUsage.total`、`tokenUsage.input`、`tokenUsage.output` | 主值 `formatToken(total)`；存在 input/output 时补充「输入 N tok · 输出 M tok」；`tokenUsage` 为空显示 `—` |
     | 类型 | `type` | `TypeIcon` + 中文标签（输入/模型/工具/系统） |
     | 模型 / 工具 | `name`（按 `type` 动态标签：llm→模型，tool→工具，user/system→名称） | 完整文本，允许换行 |
  2. **请求计时**（小标题「请求计时」，五项齐全）：
     | 展示项 | 来源字段 | 缺失时 |
     |--------|----------|--------|
     | 开始时间 | `startAt` → `formatTimestamp` | `—` |
     | 总时长 | `durationMs` → `formatDuration` | `—` |
     | 首 token 延迟 | `timing.timeToFirstTokenMs` → `formatDuration` | `—` |
     | 生成耗时 | `timing.generationMs` → `formatDuration` | `—` |
     | 吞吐量 | `timing.throughputTokPerSec` → `formatThroughput` | `—` |
     值使用等宽字体；`timing` 为 `null` 时五项除开始时间/总时长外均显示 `—`。
  3. **父子调用**：
     - 父调用：`parent` 非空时渲染可点击按钮（`TypeIcon` + 父调用名称 + `#{parent.seq}`），点击发出 `select(parent.id)`；否则显示 `—`。
     - 子调用：`children` 非空时逐条渲染可点击按钮（同样式，显示类型/名称/状态/`#seq`），点击发出 `select(child.id)`；否则显示「无子调用」。
     - 跳转后详情面板切换为新调用，当前标签页保持为「概述」。
  4. **错误信息**：仅当 `call.hasError || call.status === 'error' || call.error` 时渲染独立警示区块（浅红底、左侧 3px 错误色竖条、`role="alert"` 或 `aria-label="错误信息"`）：错误码 `error.code`、消息 `error.message`、详情 `error.detail`（存在时展示，缺失则不显示该行）；完整展示不截断，`overflow-wrap: anywhere`。无错误时不渲染警告块。
- **验收对应（WP-006）**：字段与源数据一致；请求计时五项齐全且缺失显示 `—`；父子链接可点击联动；错误调用展示错误码与消息且有明显警示；不出现 `undefined`/`null`。

#### 4.11.3 `PreviewTab.vue`

- **Props**：`preview: string | null`（来自 `call.preview`）。
- **展示逻辑**：
  - `preview === null || preview === ''`：空态文本「暂无预览」。
  - 判断是否为 JSON：去空白后首字符为 `{` 或 `[`，尝试 `JSON.parse`；成功则通过 `JsonViewer`（`value = 解析结果`）格式化展示；失败则按普通文本展示。
  - 普通文本使用 `<pre class="preview-text">{{ preview }}</pre>`（`white-space: pre-wrap; overflow-wrap: anywhere; word-break: break-word`），保留换行与空白，面板内滚动（`max-height` 由面板决定）。
- **安全**：纯文本插值，`<script>`、`<img onerror=...>`、`</pre>` 等字符原样显示、不执行（验收点）。
- **验收对应（WP-006）**：空值提示、JSON 格式化、长内容滚动、不渲染 HTML。

#### 4.11.4 `RawTab.vue`

- **Props**：`raw: Object | string | null`（来自 `call.raw`）。
- **局部状态**：`copyFeedback: '' | '已复制' | '复制失败，请手动选择文本复制'`（`aria-live="polite"`，2 秒后清除）。
- **展示逻辑**：
  - `raw === null || raw === undefined || raw === ''`：空态文本「暂无原始内容」。
  - 格式化文本：`typeof raw === 'string'` 时尝试 `JSON.parse`，成功则 `JSON.stringify(parsed, null, 2)`，失败则原样字符串；对象则 `JSON.stringify(raw, null, 2)`；统一交给 `JsonViewer` 渲染（`<pre>` 等宽字体、`overflow: auto`、不截断、`tabindex="0"` 可键盘滚动）。
  - 右上角「复制」按钮（含复制图标，`aria-label="复制原始内容"`）：优先 `navigator.clipboard.writeText(formatted)`；成功后反馈「已复制」；API 不可用或拒绝时反馈「复制失败，请手动选择文本复制」，并自动选中 `<pre>` 内文本（`window.getSelection()` + `Range`）便于手动复制；不使用 `execCommand`。
- **验收对应（WP-006）**：原始内容完整展示且与源数据一致；可复制并有反馈；含 HTML/脚本字符时不执行。

### 4.12 侧边栏组件（WP-004 / WP-007）

#### 4.12.1 `SidebarPanel.vue`

- **Props**：`groups: WorkspaceGroupVM[]`；`activeSessionId: String | null`。
- **Emits**：`selectSession(sessionId)`、`openImport()`、`deleteSession(sessionId)`。
- **局部状态**：`collapsedWorkspaceIds: string[]`（默认空，全部展开）。
- **结构与行为**：
  - 应用标识区：内联 SVG 标识 + 产品名「Agent Trajectory Visualizer」（可缩为「Agent Trajectory」），白底/浅灰底区域，底部细分隔线。
  - 「导入轨迹」按钮（全宽次级按钮，含上传图标，`aria-label="导入轨迹"`），点击发出 `openImport`。
  - 工作区分组：`v-for group in groups` 渲染 `WorkspaceGroup`；传入 `collapsed = collapsedWorkspaceIds.includes(group.workspace.id)`；监听 `toggle` 切换分组折叠、`selectSession` 透传、`deleteSession` 透传。
  - 空态：`groups.length === 0` 时显示「暂无会话」+ 说明 +「导入轨迹」按钮。
  - 滚动：`<nav aria-label="工作区与会话">` 独立纵向滚动（`overflow-y: auto`），不挤压主区与详情面板；宽度由布局令牌控制（≥1280 为 260px）。
- **验收对应（WP-004）**：至少 2 工作区、3 会话正确分组与排序；元信息与源数据一致；当前会话高亮；独立滚动；空态；键盘可操作。

#### 4.12.2 `WorkspaceGroup.vue`

- **Props**：`workspace: { id, name }`；`sessions: SidebarItemVM[]`；`activeSessionId: String | null`；`collapsed: Boolean`。
- **Emits**：`toggle(workspaceId)`、`selectSession(sessionId)`、`deleteSession(sessionId)`。
- **结构**：分组头部为按钮（`aria-expanded="!collapsed"`、`aria-controls` 指向列表 id）：chevron（折叠旋转）+ 工作区名称（单行省略，`title` 完整）+ 会话数量徽标（`sessions.length`）；折叠时隐藏列表（`v-show` 或 `v-if`）。列表 `<ul>` 中渲染 `SessionItem`（导入虚拟分组 `id === '__imported__'` 使用文件夹/导入图标区分）。默认展开；分组折叠状态不影响会话选中态。
- **验收对应（WP-004）**：工作区名称 + 会话数；可折叠/展开默认展开；组内按 `startTime` 倒序。

#### 4.12.3 `SessionItem.vue`

- **Props**：`item: SidebarItemVM`；`active: Boolean`。
- **Emits**：`select(sessionId)`、`delete(sessionId)`。
- **展示**：
  - 容器为 `<li>`；主体为 `<button type="button" class="session-item__main" :aria-current="active ? 'true' : undefined" @click="emit('select', item.sessionId)">`（原生按钮支持 Enter/Space）。
  - 第一行：状态圆点（按会话状态语义着色：success 绿、failed 红、cancelled 灰、running 蓝；圆点旁 `.sr-only` 文本「状态：成功/失败/已取消/进行中」，`title` 同文案，颜色不作为唯一区分）+ 会话标题（单行 `ellipsis`，`title` 完整标题）+ 来源徽标（`sample` →「示例」灰底；`imported` →「本地导入」蓝底）。
  - 第二行元信息（小号次要文字）：`{roundCount} 轮 · {callCount} 次调用 · {formatDuration(totalDurationMs)}`，尾部为相对时间 `relativeTime`。
  - 当前高亮：背景 `--color-bg-selected`、左侧 3px 主色竖条、标题字重 600、`aria-current="true"`；悬停背景 `--color-bg-hover`；焦点可见 `focus-visible`。
  - 导入会话（`item.source === 'imported'`）右侧显示删除图标按钮（`aria-label="删除导入会话 {title}"`，`@click.stop` 发出 `delete(item.sessionId)`，不触发选中）；示例会话不显示删除按钮。
- **验收对应（WP-004/007）**：标题/轮次/调用数/时长/状态/相对时间与源数据一致；超长标题省略且悬停可见完整；当前项高亮同步；键盘可选择；导入会话可删除、示例会话不可删除。

#### 4.12.4 `ImportDialog.vue`（WP-007）

- **Props**：`open: Boolean`；`importing: Boolean`；`error: Object | null`（后端归一化错误 `{status, code, message, details}`）；`result: Object | null`（最近成功结果）。
- **Emits**：`close()`、`import(dataset: Object)`。
- **局部状态**：`selectedFile: File | null`、`dragging: Boolean`、`localErrors: Array<{path, message}>`、`localMessage: string`（非字段类提示）、`validating: Boolean`。
- **结构**（基于 `BaseModal`，`closable = !importing`，标题「导入轨迹」）：
  - 拖拽/选择区（虚线边框，`dragging` 时高亮）：文案「拖拽 `.json` 文件到此处，或点击选择文件」，视觉隐藏的 `<input type="file" accept=".json,application/json">`，点击区域触发 `input.click()`，键盘可达。
  - 已选文件信息（文本插值显示 `file.name`、大小 KB，不拼接为 HTML/路径）。
  - 格式说明：支持与 schema v1.0 一致的数据集 JSON（含 `schemaVersion`、`workspaces`、`sessions`），单文件 ≤ 5MB；格式文档路径 `docs/trajectory-schema.md` 以纯文本提示展示（不发起外部/网络请求）。
  - 错误明细区（`role="alert"`）：前端预检错误或 `error.details` 逐条展示 `{path}: {message}`，最多 10 条，超出时提示「另有 N 条错误未显示」；非字段类 `error.message`（含错误码）单独一行。
  - 底部按钮：取消（`importing` 时禁用）；导入（无文件或 `importing` 时禁用，`importing` 时显示「导入中…」并 `aria-busy="true"`）。
- **前端预检流程**（全部通过后才发出 `import`）：
  1. 扩展名校验：文件名（不区分大小写）以 `.json` 结尾，否则提示「仅支持 .json 文件」；
  2. 大小校验：`file.size <= 5 * 1024 * 1024`（5,242,880 字节，与后端 `MAX_IMPORT_BYTES` 一致），否则提示「文件大小超过 5MB 限制（当前 X.X MB）」；
  3. 读取文本：`await file.text()`（或 `FileReader`），`JSON.parse` 失败时提示「JSON 解析失败：{原生错误信息}」（不展示堆栈）；
  4. 结构预检：`validateTrajectory(parsed)`，`errors` 非空则展示前 10 条 `{path, message}` 并中止（不请求后端）；通过后发出 `import(parsed)`。
- **后端错误与结果展示**：由父组件传入 `error`/`result`；后端错误（如 `VALIDATION_ERROR`、`DUPLICATE_SESSION_ID`、`PAYLOAD_TOO_LARGE`、`STORAGE_ERROR`）在弹窗错误区展示 `message` + `details`（前 10 条），弹窗保持打开；成功后父组件关闭弹窗并展示 toast。
- **验收对应（WP-007）**：非 `.json`/超 5MB 被拒绝并提示；非法 JSON 或缺字段显示可读错误（含路径），现有数据与选中不变；关闭/取消不修改状态；导入中不可重复提交。

---

## 5. 数据层与领域计算模块

### 5.1 API 层

#### 5.1.1 `src/api/http.js`

统一封装 `fetch`：相对基址 `/api/v1`（开发经 Vite 代理，生产同源），统一超时、统一错误归一化。

| 项 | 设计 |
|----|------|
| 基址 | `const API_BASE = '/api/v1'`；请求路径为 `API_BASE + path`，始终相对同源，不读取外部主机配置 |
| 超时 | 默认 `DEFAULT_TIMEOUT_MS = 15000`；使用 `AbortController` + `setTimeout`，超时后 abort 并归一化为 `TIMEOUT` |
| 请求头 | 固定 `Accept: application/json`；存在 `body` 时设置 `Content-Type: application/json` 并 `JSON.stringify(body)`；不携带自定义认证头 |
| 返回 | 空响应体 → `null`；成功响应解析 JSON 返回（删除接口返回 200 JSON 结果） |
| 错误归一化 | 所有失败统一抛出普通对象 `{ status: number, code: string, message: string, details: Array<{path, message}> }` |

错误归一化规则：

| 场景 | `status` | `code` | `message` | `details` |
|------|----------|--------|-----------|-----------|
| `fetch` 因超时 abort | `0` | `TIMEOUT` | `请求超时，请稍后重试` | `[]` |
| `fetch` 网络失败（后端未启动、连接拒绝） | `0` | `NETWORK_ERROR` | `无法连接后端服务，请确认服务已在 127.0.0.1:8000 启动` | `[]` |
| 非 2xx 且响应体含 `error` 对象 | HTTP 状态码 | `body.error.code`（缺省按状态码映射） | `body.error.message`（缺省「请求失败（HTTP {status}）」） | 归一化为 `{path, message}[]`，非数组则 `[]` |
| 非 2xx 且响应体非 JSON 或无 `error` | HTTP 状态码 | 状态码映射缺省码：400→`INVALID_JSON`、403→`READONLY_SESSION`、404→`NOT_FOUND`、409→`DUPLICATE_SESSION_ID`、413→`PAYLOAD_TOO_LARGE`、422→`VALIDATION_ERROR`、500→`INTERNAL_ERROR`，其余 `HTTP_ERROR` | `请求失败（HTTP {status}）` | `[]` |
| 2xx 但响应体非合法 JSON | HTTP 状态码 | `INVALID_RESPONSE` | `服务端返回了无法解析的数据` | `[]` |
| 其他未知异常 | `0` | `UNKNOWN_ERROR` | `发生未知错误` | `[]` |

其他约束：

- 函数签名：
  ```js
  /**
   * @param {string} path 以 / 开头的接口路径（相对 /api/v1）
   * @param {{ method?: string, body?: unknown, timeoutMs?: number }} [options]
   * @returns {Promise<any>} 解析后的响应数据；空响应返回 null
   * @throws {{ status: number, code: string, message: string, details: Array<{path: string, message: string}> }}
   */
  export function request(path, options)
  ```
- 不记录请求体/响应体到控制台；日志仅允许输出 `method/path/status` 级别信息（生产默认静默），避免原始轨迹内容与敏感字段外泄。
- 超时定时器在 `finally` 中清理，避免悬挂。

#### 5.1.2 `src/api/trajectoryApi.js`

与 `04-api-design.md` 契约一致，响应错误一律为 §5.1.1 归一化对象，由 store 捕获处理。

| 函数 | 方法与路径 | 请求体 | 成功响应 | 可能错误（HTTP 状态/错误码） | 前端处理要点 |
|------|------------|--------|----------|------------------------------|--------------|
| `fetchDataset()` | `GET /api/v1/dataset` | 无 | `200`，`Dataset` JSON：`{ schemaVersion, generatedAt, workspaces: Workspace[], sessions: Session[] }`，每个 `session` 含派生字段 `source: 'sample' \| 'imported'` | `404 NOT_FOUND`、`500 STORAGE_ERROR / INTERNAL_ERROR`、`NETWORK_ERROR / TIMEOUT`、`INVALID_RESPONSE` | `request('/dataset')` → 返回原始 Dataset 交给 `loadTrajectory` 校验与摘要计算；不使用 `timeoutMs` 默认 15000ms |
| `importDataset(dataset)` | `POST /api/v1/sessions/import` | 请求体为 Dataset JSON（完整数据集结构，含 `workspaces`、`sessions` 的原始字段；不携带前端派生字段 `source`） | `201 Created`，`{ importId: string, importedCount: number, importedSessionIds: string[], importedWorkspaceIds: string[] }`；前端强依赖 `importedSessionIds`（缺失按 `[]` 处理），`importedCount` 缺失按 `importedSessionIds.length` 兜底，`importId` / `importedWorkspaceIds` 记入 `lastImportResult` | `400 INVALID_JSON`、`409 DUPLICATE_SESSION_ID`、`413 PAYLOAD_TOO_LARGE`、`422 VALIDATION_ERROR`（含 `details[]`）、`500 STORAGE_ERROR / INTERNAL_ERROR`、`NETWORK_ERROR / TIMEOUT` | 超时设为 `30000ms`；成功由 store 记录 `lastImportResult` 并以 `selectSessionId = importedSessionIds[0]` 重新拉取数据集；失败写入 `importError`，不改动现有数据 |
| `deleteSession(sessionId)` | `DELETE /api/v1/sessions/{session_id}` | 无 | `200 OK`，`{ deleted: true, sessionId: string }` | `403 READONLY_SESSION`、`404 SESSION_NOT_FOUND`、`500 STORAGE_ERROR / INTERNAL_ERROR`、`NETWORK_ERROR / TIMEOUT` | 路径参数使用 `encodeURIComponent(sessionId)` 拼接；成功由 store 重新拉取数据集并回到默认会话；失败返回错误给视图提示 |

函数签名：

```js
/** @returns {Promise<Object>} Dataset（含 session.source） */
export function fetchDataset()

/**
 * @param {Object} dataset 原始 Dataset JSON（workspaces + sessions）
 * @returns {Promise<{ importId: string, importedCount: number, importedSessionIds: string[], importedWorkspaceIds: string[] }>}
 */
export function importDataset(dataset)

/** @param {string} sessionId @returns {Promise<{ deleted: boolean, sessionId: string }>} */
export function deleteSession(sessionId)
```

### 5.2 领域层模块与公共类型

| 文件 | 导出函数 | 职责 |
|------|----------|------|
| `src/domain/validation.js` | `validateTrajectory`、`loadTrajectory` | 结构/枚举/时间/一致性/引用完整性校验；统一加载入口 |
| `src/domain/metrics.js` | `computeSessionSummary` | 会话摘要（总运行时长、轮次、调用数、状态/类型计数、Token 合计） |
| `src/domain/callViewModel.js` | `buildCallViewModels` | 调用视图模型（时间戳、时长、偏移、甘特比例、深度、指针与可选字段归一化） |
| `src/domain/tree.js` | `buildCallTree` | 父子树与 roots/childrenByParent，非法父引用降级为根 |
| `src/domain/filters.js` | `filterCalls` | 关键词/类型/状态过滤与轮次分组、匹配计数 |
| `src/domain/format.js` | `formatDuration`、`formatTimestamp`、`formatOffset`、`formatToken`、`formatThroughput`（及 WP-004 相对时间 `formatRelativeTime`） | 展示格式化纯函数 |

公共类型（JSDoc `@typedef`，仅作文档与类型提示，不引入 TypeScript）：

| 类型 | 结构 |
|------|------|
| `FieldIssue` | `{ path: string, message: string }`；`path` 采用 `sessions[0].calls[3].startTime` 形式，顶层字段用字段名，顶层非对象用 `$` |
| `SessionSummary` | `{ totalDurationMs: number, roundCount: number, callCount: number, statusCounts: { success, error, cancelled, running }, typeCounts: { user, llm, tool, system }, tokenTotal: number }` |
| `CallVM` | `{ id, parentId, childrenIds, round, turn, seq, type, name, status, summary, startAt, endAt, durationMs, startOffsetMs, offsetRatio, widthRatio, depth, tokenTotal, hasError, error, preview, raw, timing, tokenUsage }`（详见 §5.3.4） |
| `FilterGroup` | `{ round: number, title?: string \| null, calls: CallVM[], roundDurationMs: number }` |
| `SidebarItemVM` | `{ sessionId, workspaceId, title, roundCount, callCount, totalDurationMs, status, startTime, relativeTime, source }` |
| `WorkspaceGroupVM` | `{ workspace: { id: string, name: string }, sessions: SidebarItemVM[], sessionCount: number }` |

**纯函数约束**：`src/domain/**` 不引入 Vue、Pinia、DOM API，不读取当前系统时间（`formatRelativeTime` 的 `now` 由调用方显式传入并仅在显示层使用），不修改入参，相同输入必得相同输出；缺失可选字段时返回 `null` 或安全默认值，不抛异常。

### 5.3 函数签名与语义

#### 5.3.1 校验与加载

```js
/**
 * @param {unknown} raw 原始数据集 JSON（解析后的对象）
 * @returns {{ valid: boolean, errors: FieldIssue[], warnings: FieldIssue[] }}
 */
export function validateTrajectory(raw)

/**
 * @param {unknown} raw 原始数据集 JSON（接口返回或导入解析结果）
 * @returns {{
 *   dataset: Object | null,
 *   summaryBySession: Record<string, SessionSummary>,
 *   errors: FieldIssue[],
 *   warnings: FieldIssue[]
 * }}
 */
export function loadTrajectory(raw)
```

**`validateTrajectory` 校验规则**（`errors` 阻断渲染，`warnings` 容错且不阻断；允许未知附加字段，例如后端派生的 `session.source` 不作为错误）：

| 范围 | 规则 | 级别 |
|------|------|------|
| 顶层 | `raw` 为普通对象；`schemaVersion === '1.0'`；`generatedAt` 为合法 ISO 8601 字符串；`workspaces` 为非空数组；`sessions` 为非空数组 | error |
| Workspace | `id` 非空字符串且全局唯一；`name` 非空字符串 | error |
| Session | `id` 非空字符串且全局唯一；`workspaceId` 必须引用已存在的 `Workspace.id`；`title`、`agent`、`model` 为非空字符串；`status` ∈ `success \| failed \| cancelled \| running`；`startTime`/`endTime` 为合法 ISO 8601（带时区偏移、毫秒精度可解析）且 `endTime >= startTime`；`totalDurationMs` 若提供须为 ≥0 有限数字；`rounds` 若提供须为数组且每项 `round` 为 ≥1 整数；`calls` 必须为数组 | error |
| Call 必填 | `id` 非空字符串且同会话内唯一；`round` 为 ≥1 整数；`seq` 为正整数且同会话内唯一；`type` ∈ `user \| llm \| tool \| system`；`status` ∈ `success \| error \| cancelled \| running`；`name` 非空字符串；`summary` 为字符串；`startTime` 为合法 ISO 8601；`parentId` 为 `null` 或字符串 | error |
| Call 可选字段 | `turn` 若提供须为 ≥1 整数；`endTime` 若提供须为合法 ISO 8601 且 ≥ `startTime`；`durationMs` 若提供须为 ≥0 有限数字；`error` 若提供须含非空 `code` 与 `message`（`detail` 可选字符串）；`tokenUsage` 若提供须含有限数字 `total`（≥0），`input`/`output` 可选且 ≥0；`timing` 若提供其三字段（`timeToFirstTokenMs`、`generationMs`、`throughputTokPerSec`）若存在须为 ≥0 有限数字；`preview` 若提供须为字符串；`raw` 若提供须为对象或字符串 | error |
| Call 语义 | `status === 'error'` 时必须有 `error` 对象（含 `code`、`message`） | error |
| Call 告警 | `summary` 超过 200 字符或包含换行；`round` 出现跳号（未从 1 连续递增）；调用 `startTime` 落在会话 `[startTime, endTime]` 之外；`durationMs` 与 `endTime - startTime` 不一致（差值 > 1ms）；`rounds[].round` 与调用实际轮次不匹配 | warning |
| parentId 语义 | `parentId` 非 `null` 时：必须指向同会话存在且不同的调用；父调用 `startTime` 必须早于当前调用 `startTime`；父子关系不得成环。违反者降级为根调用（`parentId = null`）并产生 warning（`sessions[i].calls[j].parentId`） | warning |
| 附加字段 | `session.source`（若存在）允许为 `'sample' \| 'imported'`，其他附加字段忽略 | — |

- 返回 `valid = errors.length === 0`；当 `errors` 非空时 `warnings` 仍完整返回供展示。
- `path` 示例：`schemaVersion`、`workspaces[0].id`、`sessions[1].workspaceId`、`sessions[0].calls[4].startTime`、`sessions[0].calls[6].error.code`。

**`loadTrajectory` 流程**：

1. 调用 `validateTrajectory(raw)`。
2. 若 `errors.length > 0`：返回 `{ dataset: null, summaryBySession: {}, errors, warnings }`（阻断渲染，由页面错误态展示）。
3. 校验通过：构建不修改入参的规范化数据集对象（保留 `schemaVersion`、`generatedAt`、`workspaces`、`sessions` 及 `session.source` 等字段；不在此处重算/改写原始字段）；对每个 `session` 调用 `computeSessionSummary` 填充 `summaryBySession[session.id]`。
4. 返回 `{ dataset, summaryBySession, errors: [], warnings }`。
5. 对缺失可选字段的容错：使用不写入原对象的读取方式，缺失字段保持缺失/`undefined`，由后续 `buildCallViewModels` 归一化为 `null`。

#### 5.3.2 会话摘要

```js
/**
 * @param {Object} session 原始 Session 对象（可缺失可选字段）
 * @returns {SessionSummary}
 */
export function computeSessionSummary(session)
```

| 字段 | 计算规则 |
|------|----------|
| `totalDurationMs` | 优先 `Date.parse(session.endTime) - Date.parse(session.startTime)`（两者均有效且结果 ≥0）；否则回退为 `max(call.endAt) - min(call.startAt)`（仅统计有效时间戳的调用）；两者均无效时返回 `0`（数据异常由校验 errors 阻断）；结果向下取整且不小于 0 |
| `roundCount` | 会话内调用 `round` 去重后的数量（不取 `session.rounds.length`）；跳号时按实际去重数量展示，并已在校验阶段给出 warning |
| `callCount` | `session.calls.length`（`calls` 缺失/非法时按 `0`） |
| `statusCounts` | `{ success: 0, error: 0, cancelled: 0, running: 0 }` 初始化为 0，遍历调用按 `call.status` 累加（未知状态不计数） |
| `typeCounts` | `{ user: 0, llm: 0, tool: 0, system: 0 }` 初始化为 0，按 `call.type` 累加 |
| `tokenTotal` | 累加每个调用的 `call.tokenUsage?.total`（仅有限且 ≥0 的数字）；无任何 token 数据时返回 `0` |

- 边界：`session` 为 `null`/非对象时返回全 0 的安全默认对象，不抛异常。
- 顶部统计栏、侧边栏会话项均消费该对象，保证两处数值同源一致。

#### 5.3.3 父子树

```js
/**
 * @param {Object} session 原始 Session 对象
 * @returns {{ roots: string[], childrenByParent: Record<string, string[]> }}
 */
export function buildCallTree(session)
```

- **规则**：
  - 合法父调用判定：`parentId` 非空、指向同会话存在且不同的调用、父调用 `startTime` 早于子调用 `startTime`、且不存在环。非法/成环的 `parentId` 一律降级为根（该调用进入 `roots`，不再出现在任何父的 `childrenByParent` 中）。
  - 成环处理：按排序顺序逐节点向上追溯祖先链（带已访问集合），发现回到当前节点或链中重复节点时，将该节点的 `parentId` 降级为 `null`；重复判定直至无环。
  - `roots`：所有有效根调用的 id 数组，按 WP-002 排序（`round↑ → startAt↑ → seq↑`）。
  - `childrenByParent`：普通对象（键为父调用 id，值为子调用 id 数组），仅包含存在子调用的父；子调用顺序同样按 WP-002 排序。
  - 空会话或 `calls` 非法时返回 `{ roots: [], childrenByParent: {} }`。
- 校验一致性：`validateTrajectory` 中 parentId 的 warning 判定与 `buildCallTree` 使用同一套降级规则（不存在/自引用/父晚于子/成环 → 降级为根 + warning）。
- 深度 `depth`：由 `buildCallViewModels` 基于本函数结果从根向下计算，根为 0，子为父 + 1；DFS/BFS 带已访问保护以防异常数据。

#### 5.3.4 调用视图模型

```js
/**
 * @param {Object} session 原始 Session 对象
 * @returns {CallVM[]} 按 round↑ → startAt↑ → seq↑ 排序
 */
export function buildCallViewModels(session)
```

`CallVM` 字段定义与归一化规则：

| 字段 | 类型 | 来源与计算规则 |
|------|------|----------------|
| `id` | `string` | `call.id` |
| `parentId` | `string \| null` | 合法父调用 id；非法/成环/自引用降级为 `null`（与 `buildCallTree` 一致） |
| `childrenIds` | `string[]` | `buildCallTree(session).childrenByParent[call.id] ?? []`（按排序顺序） |
| `round` | `number` | `call.round` |
| `turn` | `number \| null` | `call.turn ?? null` |
| `seq` | `number` | `call.seq` |
| `type` | `'user' \| 'llm' \| 'tool' \| 'system'` | `call.type` |
| `name` | `string` | `call.name` |
| `status` | `'success' \| 'error' \| 'cancelled' \| 'running'` | `call.status` |
| `summary` | `string` | `call.summary ?? ''` |
| `startAt` | `number \| null` | `Date.parse(call.startTime)`，无效为 `null` |
| `endAt` | `number \| null` | `call.endTime` 存在且可解析时为 `Date.parse(call.endTime)`，否则 `null` |
| `durationMs` | `number \| null` | 见下方「时长口径」 |
| `startOffsetMs` | `number` | `startAt != null && sessionStart != null ? startAt - sessionStart : 0` |
| `offsetRatio` | `number` | `totalDurationMs > 0 && startAt != null` 时 `clamp01(startOffsetMs / totalDurationMs)`，否则 `0` |
| `widthRatio` | `number` | `totalDurationMs > 0 && durationMs != null` 时 `clamp01(durationMs / totalDurationMs)`，否则 `0` |
| `depth` | `number` | 到根调用的层数（根为 0，非法父引用降级后为 0） |
| `tokenTotal` | `number \| null` | `call.tokenUsage?.total ?? null` |
| `hasError` | `boolean` | `call.status === 'error' \|\| call.error != null` |
| `error` | `{ code: string, message: string, detail?: string } \| null` | `call.error` 存在时归一化：`code ?? ''`、`message ?? ''`、`detail` 存在则为字符串，否则省略或 `null`（展示层按缺失显示 `—`）；否则 `null` |
| `preview` | `string \| null` | `call.preview ?? null` |
| `raw` | `object \| string \| null` | `call.raw ?? null`（保留原始对象或字符串，不预先格式化） |
| `timing` | `{ timeToFirstTokenMs: number \| null, generationMs: number \| null, throughputTokPerSec: number \| null } \| null` | `call.timing` 缺失为 `null`；存在时各字段缺失归一化为 `null` |
| `tokenUsage` | `{ input: number \| null, output: number \| null, total: number \| null } \| null` | `call.tokenUsage` 缺失为 `null`；存在时缺失字段归一化为 `null` |

**时长口径（与 WP-002 一致）**：

1. 若 `call.durationMs` 为有限数字且 ≥0，并且 `endAt != null` 且 `Math.abs(durationMs - (endAt - startAt)) <= 1`：采用 `call.durationMs`；
2. 若 `call.durationMs` 与 `endTime - startTime` 不一致（差值 > 1ms）：以时间戳计算 `Math.max(0, endAt - startAt)`（校验阶段已产生 warning）；
3. 若 `call.durationMs` 缺失且 `endAt != null && startAt != null`：以 `Math.max(0, endAt - startAt)` 计算；
4. 若 `call.durationMs` 存在而 `endTime` 缺失：采用 `call.durationMs`；
5. 若 `durationMs` 与 `endAt` 均缺失（如 `running` 状态）：`null`，展示层显示 `—` 且甘特最小 2px 占位条。

**比例与总时长口径**：

- `totalDurationMs` 与 `computeSessionSummary` 完全同源：优先 `session.endTime - session.startTime`，回退所有调用最早 `startAt` 到最晚 `endAt` 的跨度；`<= 0` 或无效时不进行除法（比例一律 `0`），避免 `NaN/Infinity`。
- `offsetRatio = (startAt - sessionStart) / totalDurationMs`，`widthRatio = durationMs / totalDurationMs`；结果经 `Math.min(1, Math.max(0, v))` 夹紧到 `[0, 1]`，非有限数归 0。
- 宽高比例不在各组件中重复计算或另行四舍五入；全页（`TimelineOverview` 与 `CallRow` 甘特条）共用本函数输出。

**排序规则**：`round` 升序 → `startAt` 升序（`startAt` 为 `null` 时排在有效时间之后并按其 `seq` 参与比较）→ `seq` 升序；三者相同则以 `id` 字典序稳定排列。并行调用保留各自行，不合并、不去重。

#### 5.3.5 过滤

```js
/**
 * @param {CallVM[]} callVMs 会话完整调用视图模型（已按 WP-002 排序）
 * @param {{ query?: string, types?: string[], statuses?: string[] }} [filters]
 * @returns {{ groups: FilterGroup[], matchedCount: number, totalCount: number }}
 */
export function filterCalls(callVMs, { query = '', types = [], statuses = [] } = {})
```

- **归一化**：`q = String(query ?? '').trim().toLowerCase()`；`types`/`statuses` 仅保留合法枚举值并去重；数组为空表示该维度不过滤。
- **匹配条件**（全部满足）：
  - 类型：`types.length === 0 || types.includes(vm.type)`；
  - 状态：`statuses.length === 0 || statuses.includes(vm.status)`；
  - 关键词：`q === ''` 或 `[vm.id, vm.name, vm.summary, vm.type].some(v => String(v ?? '').toLowerCase().includes(q))`；使用子串匹配，不构造正则表达式。
- **分组**：按 `CallVM.round` 归组，轮次升序；组内保持原 `callVMs` 顺序；无匹配调用的轮次整轮不进入 `groups`（全部无匹配时 `groups: []`）。
- **`FilterGroup`**：`{ round, title?, calls, roundDurationMs }`：
  - `round`：轮次号；
  - `title`：可选，`filterCalls` 自身不接收 `session.rounds`，默认省略（`undefined`）；由 store 的 `filterResult` getter 依据 `activeSession.rounds` 回填（`rounds` 中存在同 `round` 且含 `title` 时填入，否则为 `null`）；
  - `calls`：该轮匹配的 `CallVM[]`；
  - `roundDurationMs`：按该轮**全部调用（过滤前）**的最早 `startAt` 到最晚结束时间（`endAt ?? (startAt != null && durationMs != null ? startAt + durationMs : startAt)`）计算，过滤不改变轮次耗时；该轮无有效时间时为 `0`。
- **计数**：`totalCount = callVMs.length`；`matchedCount` = 匹配调用总数；`matchedCount === 0` 时 `groups` 必为空数组。
- 纯函数，不修改入参 `callVMs` 与 `filters`。

#### 5.3.6 格式化

```js
/** @param {number | null | undefined} ms @returns {string} */
export function formatDuration(ms)

/** @param {string | number | null | undefined} isoOrMs @returns {string} */
export function formatTimestamp(isoOrMs)

/** @param {number | null | undefined} ms @returns {string} */
export function formatOffset(ms)

/** @param {number | null | undefined} n @returns {string} */
export function formatToken(n)

/** @param {number | null | undefined} v @returns {string} */
export function formatThroughput(v)

/** @param {string | number | null | undefined} isoOrMs @param {number} [now] @returns {string} */
export function formatRelativeTime(isoOrMs, now)
```

| 函数 | 规则 | 示例 |
|------|------|------|
| `formatDuration(ms)` | `null/undefined/NaN/非有限` → `—`；负值按 0 处理；`< 1000ms` → `${Math.round(ms)} ms`；`< 60000ms` → `${(ms / 1000).toFixed(2)} 秒`；`≥ 60000ms` → 分钟 = `Math.floor(ms / 60000)`，秒 = `Math.floor((ms % 60000) / 1000)` 补零两位 → `${分钟} 分 ${秒} 秒` | `0` → `0 ms`；`420` → `420 ms`；`3400` → `3.40 秒`；`80000` → `1 分 20 秒`；`null` → `—` |
| `formatTimestamp(isoOrMs)` | 接受 ISO 字符串或 epoch 毫秒；无效/空 → `—`；按本地时区输出 `YYYY-MM-DD HH:mm:ss.SSS`（手工补零，不依赖 `Intl` 区域设置，避免环境差异） | `2026-10-07 00:05:27.707` |
| `formatOffset(ms)` | 相对会话开始的偏移；空/无效 → `—`；负值保留 `-` 号，非负为 `+`；`mm = floor(abs/60000)` 至少两位补零，`ss` 两位，`SSS` 三位 | `+00:03.400`、`+01:20.050` |
| `formatToken(n)` | 空/无效 → `—`；`${Math.round(n)} tok` | `455` → `455 tok` |
| `formatThroughput(v)` | 空/无效 → `—`；`${Number(v).toFixed(1)} tok/s` | `241.9 tok/s` |
| `formatRelativeTime(isoOrMs, now = Date.now())` | WP-004 相对时间规则：无效 → `—`；`diff = now - ts`；`< 60s` → `刚刚`；`< 60min` → `${floor(diff/60000)} 分钟前`；`< 24h` → `${floor(diff/3600000)} 小时前`；`< 30d` → `${floor(diff/86400000)} 天前`；`≥ 30d` → 本地日期 `YYYY-MM-DD`（负差值按 `刚刚` 处理） | `刚刚`、`3 分钟前`、`2 小时前`、`5 天前`、`2026-09-01` |

展示层约定：可选字段缺失时统一 `—`（计时类/数值类）或「暂无预览 / 暂无原始内容」（内容类），不得出现 `undefined` / `null` 字样。

### 5.4 关键业务规则汇总（WP-002）

| 编号 | 规则 | 落地位置 |
|------|------|----------|
| R1 | **总运行时长**：优先 `session.endTime - session.startTime`；缺失或无效时回退为最早调用 `startTime` 到最晚调用 `endTime` 的跨度；两者均无效则校验 error，不进入渲染 | `validation.js`、`metrics.js`、`callViewModel.js` |
| R2 | **轮次**：`roundCount` 为调用 `round` 去重后的数量；`round` 须从 1 连续递增，跳号给出 warning 并按实际去重数量展示 | `validation.js`、`metrics.js` |
| R3 | **调用时长**：优先 `call.durationMs`；缺失或与 `endTime - startTime` 不一致时按时间戳计算并生成 warning；两者均缺失为 `null`（展示 `—`） | `validation.js`、`callViewModel.js` |
| R4 | **排序**：`round↑ → startTime↑ → seq↑`；并行/时间重叠调用各自保留、不合并、不去重 | `callViewModel.js` |
| R5 | **甘特比例**：`offsetRatio = (startAt - sessionStart) / totalDurationMs`，`widthRatio = durationMs / totalDurationMs`，夹紧 `[0, 1]`；`totalDurationMs <= 0` 时比例为 0；全页共用同一比例尺，禁止组件另起比例计算 | `callViewModel.js`（消费方仅读取两个比例字段） |
| R6 | **父子关系**：`parentId = null` 为根；指向不存在调用、指向自身、父调用未早于子调用或形成环时降级为根并生成 warning；`depth` 根为 0，逐层 +1；`childrenIds` 由 `buildCallTree` 生成 | `validation.js`、`tree.js`、`callViewModel.js` |
| R7 | **缺失值降级**：可选字段（`endTime`、`durationMs`、`error`、`tokenUsage`、`timing`、`preview`、`raw`、`turn`）缺失不抛异常，视图模型对应值为 `null`，展示层显示 `—` 或空态文案 | `callViewModel.js`、各展示组件 |
| R8 | **校验分级**：`errors` 非空阻断渲染并展示含字段路径的可读错误；仅 `warnings` 时正常渲染并保留告警提示 | `validation.js`、store、`AppShell`、`TopStatsBar` |
| R9 | **过滤**：关键词不区分大小写子串匹配 `id`、`name`、`summary`、`type`；类型/状态可多选（空数组不过滤）；仅保留有匹配调用的轮次；全部为空返回空分组与 `matchedCount = 0` | `filters.js` |
| R10 | **格式化**：时长 `<1000ms → XXX ms`、`<60s → X.XX 秒`、`≥60s → X 分 XX 秒`；时间戳 `YYYY-MM-DD HH:mm:ss.SSS`（本地时区）；偏移 `+mm:ss.SSS`；Token `N tok`；吞吐量 `X.X tok/s` | `format.js` |
| R11 | **纯函数**：计算层无 DOM/全局状态/网络请求依赖，不读取系统时间替代数据时间（相对时间除外且仅用于显示），不修改入参 | `domain/**` |

### 5.5 数据流水线

```text
GET /api/v1/dataset
        │
        ▼
trajectoryApi.fetchDataset()  ──(http.js：超时/错误归一化)
        │ Dataset（含 session.source）
        ▼
store.fetchDataset()
        │
        ├──► loadTrajectory(raw)
        │       ├── validateTrajectory(raw) ──► errors[] / warnings[]
        │       └── computeSessionSummary(session) × N ──► summaryBySession
        │
        ├─ errors 非空 ──► validationErrors ──► AppShell 错误页（阻断渲染）
        └─ 通过 ──► state.dataset / summaryBySession / validationWarnings
                         │
        ┌────────────────┼──────────────────────────────────┐
        ▼                ▼                                  ▼
  sidebarItems     activeSession / activeSummary     callViewModels
  (SidebarPanel)   (TopStatsBar)                     (buildCallViewModels)
                                                            │
                                           ┌────────────────┼───────────────────┐
                                           ▼                ▼                   ▼
                                   filterCalls       TimelineOverview    buildCallTree（已内嵌）
                                   { groups,         色块位置/宽度        depth/childrenIds
                                     matchedCount,   由 offsetRatio/      供 CallRow 缩进与
                                     totalCount }    widthRatio 决定      详情父子跳转
                                           │
                                           ▼
                               callGroups ──(应用 collapsedIds)──► visibleCallGroups
                                           │
                                           ▼
                             RoundGroup → CallRow（选中行高亮 + 甘特条）
                                           │ selectedCallId
                                           ▼
                                   selectedCall / selectedParent / selectedChildren
                                           │
                                           ▼
                                   CallDetailPanel（Overview/Preview/Raw）
```

---

## 6. 交互流程与状态联动

### 6.1 初始化流程

```text
main.js 创建 App / Pinia / Router
  └── TrajectoryWorkspaceView onMounted
        └── store.fetchDataset()
              ├── loading = true ──► AppShell status = 'loading'（三栏骨架）
              ├── GET /api/v1/dataset ──► 归一化错误?
              │       ├── 网络/超时/HTTP 错误 ──► loadError ──► AppShell status = 'error'（错误面板 + 重试）
              │       └── 成功 ──► loadTrajectory(raw)
              │               ├── validationErrors 非空 ──► AppShell status = 'error'（字段路径错误列表 + 重试）
              │               └── 通过 ──► dataset / summaryBySession / warnings
              │                       └── 默认选中：主示例会话 + 首条调用
              └── status = 'ready' ──► 三栏渲染：
                      SidebarPanel（工作区分组）
                      TopStatsBar（总运行时长 / 轮次 / 调用 / 搜索）
                      TimelineOverview（类型泳道概览）
                      RoundGroup* → CallRow*（含甘特条）
                      CallDetailPanel（选中调用概述）
```

- 刷新与重试均调用 `store.fetchDataset()`；`loading` 期间重试按钮禁用，避免并发重复请求。
- `validationWarnings` 非空不阻断渲染，`TopStatsBar` 展示告警徽标（`title` 汇总路径）。
- 首屏顺序保证：`dataset` 写入后 getters 同步可计算，`AppShell` 切到 `ready` 时统计栏、概览条、列表、详情同帧出现，总运行时长与轮次位于首屏可见区域。

### 6.2 会话切换

```text
点击 SessionItem（Enter/Space 或 click）
  └── emit selectSession(sessionId)
        └── store.selectSession(sessionId)
              ├── 目标不存在或与当前相同 ──► 直接返回（不重置搜索与选中）
              └── 否则：
                    activeSessionId = sessionId
                    selectedCallId  = 新会话 callViewModels[0]?.id ?? null
                    searchQuery = ''；typeFilters = []；statusFilters = []；collapsedIds = []
                      │
        ┌─────────────┼───────────────┬───────────────────┬────────────────────┐
        ▼             ▼               ▼                   ▼                    ▼
  Sidebar 高亮     TopStatsBar     TimelineOverview     RoundGroup*       CallDetailPanel
  切换当前项       刷新统计/搜索    重绘类型泳道与色块   重绘轮次/调用行    显示新会话首条调用
  aria-current     清空搜索框      （完整 callViewModels）（filterResult 全量）（activeTab 保持不变）
```

- 主区列表滚动位置重置到顶部（视图监听到会话变化后对主区滚动容器执行 `scrollTop = 0`）。
- 详情面板的 `activeTab` 在会话切换与调用切换时均保持当前标签页（WP-006 规则）。

### 6.3 调用选中的三处联动

| 触发来源 | 调用 | 结果 |
|----------|------|------|
| 点击 `CallRow`（或行内 Enter/Space） | `store.selectCall(call.id)` | 该行高亮（背景 + 左侧竖条 + 加粗 + `aria-current`）；`TimelineOverview` 对应色块描边并保持可见（轨道内高亮）；`CallDetailPanel` 刷新内容与父子关系 |
| 点击 `TimelineOverview` 色块（或 Enter/Space） | `store.selectCall(call.id)` | 色块描边；主列表对应行高亮，并触发主区滚动定位（若该行当前可见） |
| 点击详情面板父调用 / 子调用条目 | `store.selectCall(targetId)` | 详情切换到目标调用（当前标签页保持）；主列表目标行高亮并滚动定位；概览条目标色块描边 |
| 点击详情面板关闭按钮 | `store.selectCall(null)` | `selectedCallId = null`；列表无高亮行；概览条无描边；详情显示「未选中调用」占位态 |
| 切到其他会话 | `store.selectSession(id)` | 选中重置为新会话首条调用，三处同步为新默认选中 |

滚动定位细节：`TrajectoryWorkspaceView` 监听 `selectedCallId`；仅当存在对应 `[data-call-id]` 行（未被筛选/折叠隐藏）时调用 `scrollIntoView({ block: 'nearest', behavior: 'smooth' })`；来自行自身点击时行已在视口内不会产生跳动；行不存在时静默跳过，不改变选中状态。

### 6.4 搜索与筛选

```text
搜索框输入（TopStatsBar） ──► update:searchQuery ──► store.setSearchQuery(q)
类型/状态 chips 点击（FilterBar） ──► update:typeFilters / update:statusFilters ──► store.setTypeFilters / setStatusFilters
「清除筛选」（FilterBar / EmptyState） ──► store.clearFilters()（同时清空 searchQuery、typeFilters、statusFilters）
        │
        ▼
filterResult getter：filterCalls(callViewModels, { query, types, statuses })
        │
        ├── matchedCount / totalCount ──► FilterBar「匹配 N / 共 M 条」
        ├── groups（无匹配轮次隐藏）──► 应用折叠 ──► visibleCallGroups ──► RoundGroup / CallRow
        └── groups.length === 0 && isFiltered ──► EmptyState（no-match）「未找到匹配的调用」+「清除筛选」
```

- 搜索为纯客户端过滤，不发起网络请求；输入事件即时更新（本地 100 次调用规模无需防抖），中文输入法组合期间由原生输入事件/`v-model` 语义处理，不在输入阶段 trim（`filterCalls` 内部 trim）。
- 类型/状态 chips 为多选：空数组表示不过滤；chips 选中态通过 `aria-pressed` 与视觉（背景/边框/勾选）双重表达。
- 筛选变化**不修改** `selectedCallId`：选中调用若被过滤掉，详情与概览条高亮保留，列表无高亮行；清除筛选后行恢复高亮。
- 切换会话会清空搜索与筛选（见 §6.2）；`matchedCount/totalCount` 仅统计过滤，不受父子折叠影响。

### 6.5 父子折叠

```text
点击 CallRow 展开/折叠箭头（仅 hasChildren） ──► emit toggleCollapse(call.id)
  └── store.toggleCollapse(callId) ──► collapsedIds 增/删
        └── visibleCallGroups：计算 hiddenIds（祖先链上任一 id 在 collapsedIds 中）
              ├── 从各分组 calls 中移除 hiddenIds，空分组丢弃
              └── 轮次耗时（roundDurationMs）、matchedCount、totalCount 保持不变
```

- 默认全部展开（`collapsedIds = []`）。
- 折叠父调用隐藏其全部后代（可跨轮次），不影响其他轮次中非后代调用。
- 折叠/展开不改变 `selectedCallId`：选中调用被折叠隐藏时，详情面板与概览条继续高亮，列表无高亮行；展开后恢复；列表不因折叠触发滚动。
- 切换会话时清空 `collapsedIds`。
- 箭头按钮使用 `aria-expanded` 表达展开/折叠状态，并设置明确 `aria-label`（含调用名称）。

### 6.6 导入流程

```text
点击「导入轨迹」（侧边栏 / 空态） ──► importDialogOpen = true ──► ImportDialog 打开（BaseModal）
        │
        ├── 选择文件（input[type=file]）或拖拽文件到弹窗
        ▼
前端预检（ImportDialog 本地完成）
  ① 扩展名：必须 .json ────────────── 失败 ──► 弹窗提示「仅支持 .json 文件」，不请求后端
  ② 大小：≤ 5MB（5,242,880 字节）──── 失败 ──► 弹窗提示超限（含当前大小），不请求后端
  ③ 读取文本 + JSON.parse ────────── 失败 ──► 弹窗提示「JSON 解析失败：…」，不请求后端
  ④ validateTrajectory(parsed) ───── errors 非空 ──► 弹窗展示前 10 条 {path, message}，不请求后端
  ⑤ 通过 ──► emit import(parsed)
        │
        ▼
store.importDataset(parsed)
  ├── importing = true；importError = null；lastImportResult = null
  ├── POST /api/v1/sessions/import（body = Dataset JSON，超时 30s）
  │     ├── 失败（400/409/413/422/500/网络/超时）
  │     │      └── importError = 归一化错误；弹窗保持打开，展示 message + details（前 10 条）
  │     │          现有 dataset / activeSessionId / selectedCallId / 搜索 / 筛选 / 折叠 均不变
  │     └── 成功 201 { importId, importedCount, importedSessionIds, importedWorkspaceIds }
  │            ├── lastImportResult 记录结果
  │            ├── fetchDataset({ selectSessionId: importedSessionIds[0] ?? null })
  │            │      └── 重新 GET /api/v1/dataset → loadTrajectory → 校验通过 → 选中首个导入会话 + 首条调用
  │            ├── 弹窗关闭（父组件收到 success 后关闭）
  │            └── 顶部 toast「已导入 N 个会话，已选中「{title}」」
  └── finally：importing = false
```

- 弹窗交互细节：`importing` 为真时禁用取消/关闭按钮与文件选择、禁止重复提交，遮罩点击与 ESC 不关闭；成功路径关闭弹窗后焦点返回触发按钮（`BaseModal` 负责焦点管理）。
- 拖拽仅接受单个文件，多文件时取第一个并提示仅支持单文件；`dragover` 阻止默认行为并高亮拖拽区，`dragleave/drop` 复位。
- 错误展示上限：字段级明细最多展示前 10 条，超出显示「另有 N 条错误未显示」；非字段级错误（如文件大小/扩展名/JSON 解析/409 冲突/500）以独立提示行展示。
- 导入成功后「本地导入」虚拟分组自动出现并包含新会话（见 §3.3 `sidebarItems`），新会话自动选中，轨迹主视图与详情同步刷新。
- 实际后端校验与持久化为最终权威；前端预检用于快速反馈并保证非法文件不触发网络请求与状态变更。

### 6.7 删除导入会话

```text
点击 SessionItem 删除按钮（仅 source === 'imported' 显示）
  └── emit deleteSession(sessionId) ──► confirmDeleteSession = 该会话（BaseModal 二次确认）
        ├── 取消 / ESC / 遮罩 ──► 关闭弹窗，无任何变更
        └── 确认「删除」
              └── store.deleteImportedSession(sessionId)
                    ├── 校验 source === 'imported'（否则直接失败，不发请求）
                    ├── DELETE /api/v1/sessions/{encodeURIComponent(sessionId)}
                    │     ├── 失败（403 READONLY_SESSION / 404 SESSION_NOT_FOUND / 500 / 网络）
                    │     │      └── 不改动本地状态；视图展示错误提示条（role="alert"）：message
                    │     └── 成功 200 { deleted: true, sessionId }
                    │            └── fetchDataset() ──► 默认选中主示例会话 + 首条调用
                    │                 清空搜索/筛选/折叠；「本地导入」分组为空时隐藏
                    └── 关闭确认弹窗
```

- 内置示例会话（`source !== 'imported'`）不渲染删除按钮；即使被异常触发，store 也会拒绝且不发起请求（与后端 403 规则一致）。
- 删除当前正在查看的导入会话或非当前会话，成功后均回到默认主示例会话（符合「删除后回到默认示例会话」规则）。
- 删除确认弹窗文案包含会话标题（文本插值）、影响范围（该会话及其轨迹将从本地存储移除）与「取消 / 删除」按钮；默认焦点在「取消」按钮。

### 6.8 异常与空态汇总

| 场景 | 判定条件 | 展示 | 恢复操作 |
|------|----------|------|----------|
| 首次加载中 | `loading && dataset === null` | `AppShell` 三栏骨架 + `aria-busy="true"` +「正在加载轨迹数据…」 | 等待请求完成 |
| 加载 API/网络失败（无数据） | `loadError && dataset === null` | `AppShell` 错误面板：错误 `message`、`code`（网络/超时给出后端启动提示） | 「重试」→ `fetchDataset()` |
| 加载 API/网络失败（已有数据） | `loadError && dataset !== null` | 保持三栏可用，主区顶部非阻断错误条（`role="alert"`） | 「重试」或忽略 |
| 校验失败（阻断） | `validationErrors.length > 0` | `AppShell` 错误面板：`path: message` 文本列表（可滚动完整展示）+ 计数 | 「重试」重新拉取；数据修复后再次加载 |
| 仅校验告警 | `validationWarnings.length > 0` 且无 errors | 正常渲染；`TopStatsBar` 显示「N 条数据告警」徽标（`title` 含前 5 条路径） | — |
| 无会话 | `dataset.sessions.length === 0` | `AppShell` 空态 / `EmptyState(no-sessions)`：「暂无会话」+ 导入引导 | 「导入轨迹」 |
| 当前会话无调用 | `callViewModels.length === 0` | 主区 `EmptyState(no-calls)`「当前会话暂无调用」；统计栏显示 0；详情占位 | 切换会话或导入 |
| 无匹配调用 | `callGroups.length === 0 && isFiltered` | 主区 `EmptyState(no-match)`「未找到匹配的调用」+ 匹配计数 | 「清除筛选」→ `clearFilters()` |
| 未选中调用 | `selectedCallId === null` 或解析为空 | 详情面板占位态「未选中调用」 | 点击任意行/色块 |
| 详情字段缺失 | 可选字段为 `null` | 计时/数值显示 `—`；内容类显示「暂无预览」/「暂无原始内容」；父调用 `—`、子调用「无子调用」 | — |
| 导入预检失败 | 扩展名/大小/JSON/校验错误 | 弹窗内错误提示/明细（最多 10 条，含路径），不发请求 | 更换或修正文件后重试 |
| 导入后端失败 | `importError` 非空 | 弹窗错误区展示 `message` + `details`（前 10 条）；现有数据与选中不变 | 修正后重新导入或取消 |
| 删除失败 | action 返回 `error` | 顶部错误提示条（`role="alert"`），现有数据不变 | 重试或取消 |
| 组件渲染异常 | `onErrorCaptured` / `errorHandler` 捕获 | `App.vue` 降级面板「页面渲染出现异常」+ 错误摘要文本 +「重新加载」按钮，不白屏 | 重新加载页面 |
| 复制失败 | Clipboard API 不可用或被拒绝 | 「复制失败，请手动选择文本复制」并自动选中文本 | 手动 Ctrl+C 复制 |

---

## 7. 视觉规范与设计令牌

### 7.1 视觉原则与参考图对齐

- **主题**：浅色主题（`color-scheme: light`）；紧凑信息密度；细分割线；小圆角卡片；无外部图片/字体资源。
- **对齐参考图 `requirements/image.png` 的信息层次**：
  - 左栏：顶部应用标识区（对应参考图左上品牌区）→ 主操作按钮（「导入轨迹」对应参考图「新会话」位置）→ 工作区分组标题（对应「工作区」）→ 会话卡片列表（当前会话圆角高亮背景）；
  - 中间：顶部统计行（左侧标题/状态 + `时长` / `轮次` / `调用` 胶囊，右侧搜索框，对应参考图顶部统计条）→ 类型时间概览条（输入/模型/工具/系统四条泳道密度条，对应参考图密度条区域）→ 轮次分组调用列表（类型图标 + 名称 + 摘要 + 时间/时长/状态列 + 甘特列）；
  - 右栏：面板头部（类型图标 + 名称 + 状态 + 序号摘要 + 关闭按钮）→ 标签栏（概述 / 预览 / 原始内容，对应参考图右栏标签）→ 键值信息（来源/状态/Token/类型/模型或工具）→ 请求计时（开始时间/总时长/首 token 延迟/生成耗时/吞吐量，对应参考图右栏下半部分）→ 父子调用 → 错误警示（如有）。
- 数值与时间列使用 `font-variant-numeric: tabular-nums`，保证行间对齐；时间、ID、路径、JSON 使用等宽字体。

### 7.2 颜色令牌（`src/styles/tokens.css`）

**类型色（语义固定，用于图标、色块、甘特条、圆点、强调边框）**：

| 令牌 | 色值 | 用途 |
|------|------|------|
| `--color-type-user` | `#4A90E2` | user（输入）类型图标/色块/甘特条 |
| `--color-type-llm` | `#7C6CF0` | llm（模型）类型图标/色块/甘特条 |
| `--color-type-tool` | `#F5A623` | tool（工具）类型图标/色块/甘特条 |
| `--color-type-system` | `#8C8C8C` | system（系统）类型图标/色块/甘特条 |

**类型文字色（小号文本在白/浅底上达到 ≥4.5:1，用于类型标签、文字强调）**：

| 令牌 | 色值 | 说明 |
|------|------|------|
| `--color-type-user-text` | `#2A6BB0` | 白底对比度约 5.5:1 |
| `--color-type-llm-text` | `#5B4BD0` | 白底对比度约 6.2:1 |
| `--color-type-tool-text` | `#9A6200` | 白底对比度约 5.1:1 |
| `--color-type-system-text` | `#5F6368` | 白底对比度约 5.9:1 |

**类型浅底/描边**：

| 令牌 | 色值 | 用途 |
|------|------|------|
| `--color-type-user-bg` | `rgba(74, 144, 226, 0.12)` | 类型徽标/选中浅底 |
| `--color-type-llm-bg` | `rgba(124, 108, 240, 0.12)` | 同上 |
| `--color-type-tool-bg` | `rgba(245, 166, 35, 0.14)` | 同上 |
| `--color-type-system-bg` | `rgba(140, 140, 140, 0.14)` | 同上 |
| `--color-type-tool-border` | `#B87A00` | tool 甘特条/色块 1px 描边，提升非文本图形对比度 |

**状态色（语义固定）**：

| 令牌 | 色值 | 用途 |
|------|------|------|
| `--color-status-success` | `#2EA44F` | 成功圆点/甘特错误无关标记/状态图标 |
| `--color-status-error` | `#D73A49` | 失败圆点、错误按钮、甘特错误边框、错误竖条 |
| `--color-status-cancelled` | `#9AA0A6` | 已取消圆点/条 |
| `--color-status-running` | `#1677FF` | 进行中圆点/条、主强调色 |
| `--color-status-success-text` | `#1E7B37` | 成功徽标文字（白/浅底 ≥4.5:1） |
| `--color-status-error-text` | `#C02637` | 失败徽标/错误摘要文字（白底约 5.9:1） |
| `--color-status-cancelled-text` | `#5F6368` | 已取消徽标文字 |
| `--color-status-running-text` | `#0E5FD1` | 进行中徽标文字 |
| `--color-status-success-bg` | `#E6F4EA` | 成功徽标浅底 |
| `--color-status-error-bg` | `#FDECEE` | 失败徽标/错误警示区浅底 |
| `--color-status-cancelled-bg` | `#F1F3F4` | 已取消徽标浅底 |
| `--color-status-running-bg` | `#E8F1FF` | 进行中徽标浅底 |

**背景、表面、边框与文字**：

| 令牌 | 色值 | 用途 |
|------|------|------|
| `--color-bg` | `#FFFFFF` | 页面/面板主背景、吸顶栏背景 |
| `--color-bg-subtle` | `#F7F8FA` | 侧边栏背景、轮次标题行、轨道、卡片次级背景、输入框底 |
| `--color-bg-hover` | `#EEF2F7` | 列表行/会话项/按钮悬停背景 |
| `--color-bg-selected` | `#E8F1FF` | 当前会话项、选中调用行背景 |
| `--color-bg-overlay` | `rgba(15, 23, 42, 0.40)` | 弹窗/抽屉遮罩 |
| `--color-border` | `#E5E8EE` | 卡片、输入框、面板分割边框 |
| `--color-border-strong` | `#C9CFDA` | 树形连接线、轨道描边、强调边框 |
| `--color-divider` | `#EEF0F4` | 行间分割线、面板内分隔线 |
| `--color-text-primary` | `#1F2329` | 正文、标题（白底对比度约 15:1） |
| `--color-text-secondary` | `#4E5969` | 次要说明、元信息（白底约 7.4:1） |
| `--color-text-tertiary` | `#6B7280` | 提示文字、占位符（白底约 4.8:1） |
| `--color-text-inverse` | `#FFFFFF` | 主按钮文字 |
| `--color-text-link` | `#0E5FD1` | 可点击链接/跳转（白底 ≥5.5:1） |
| `--color-focus` | `#1677FF` | `:focus-visible` 焦点环（外扩 2px，配 2px 白色间隔） |

**告警色（非阻断校验告警）**：`--color-warning: #F5A623`（点/条）、`--color-warning-text: #9A6200`（文字 ≥4.5:1）、`--color-warning-bg: #FFF6E5`。

对比度说明：文字类一律使用 `-text` 变体或文本层级令牌（在白底与对应浅底上 ≥4.5:1）；语义基础色（`#4A90E2`、`#7C6CF0`、`#F5A623`、`#8C8C8C` 等）用于圆点、图标、甘特条、色块等图形元素，并配以文字标签/图标形状/描边，不单独承担文字传达；tool 类型图形补充 `--color-type-tool-border` 1px 描边保证非文本图形可辨。

### 7.3 间距、圆角、边框、阴影与层级

| 类别 | 令牌 | 值 |
|------|------|----|
| 间距刻度 | `--space-1` / `--space-2` / `--space-3` / `--space-4` / `--space-5` / `--space-6` / `--space-8` | `4px` / `8px` / `12px` / `16px` / `20px` / `24px` / `32px` |
| 圆角 | `--radius-sm` / `--radius-md` / `--radius-lg` / `--radius-pill` | `4px` / `6px` / `8px` / `999px` |
| 边框 | `--border-width` | `1px` |
| 阴影 | `--shadow-sm` / `--shadow-md` | `0 1px 2px rgba(15,23,42,0.06)` / `0 8px 24px rgba(15,23,42,0.14)`（弹窗、抽屉、tooltip） |
| 层级 | `--z-sticky` / `--z-tooltip` / `--z-drawer` / `--z-modal` / `--z-toast` | `10` / `30` / `60` / `100` / `120` |
| 动效 | `--transition-fast` | `120ms ease`（悬停/选中过渡）；`prefers-reduced-motion: reduce` 时全部禁用动画与平滑滚动 |

### 7.4 字体与排版

| 令牌 | 值 | 用途 |
|------|----|------|
| `--font-sans` | `-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans SC", "Helvetica Neue", Arial, sans-serif` | 全局界面文字（系统字体栈，无外部字体） |
| `--font-mono` | `ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", "Courier New", monospace` | 时间戳、偏移、ID、路径、JSON 原始内容、Token 数值 |
| `--font-size-xs` | `11px`（行高 1.4） | 徽标、辅助标签、序号摘要 |
| `--font-size-sm` | `12px`（行高 1.45） | 列表行、元信息、筛选 chips、表格值 |
| `--font-size-md` | `13px`（行高 1.5） | 正文、详情键值、输入框 |
| `--font-size-lg` | `14px`（行高 1.5） | 面板标题、统计值基础字号 |
| `--font-size-xl` | `16px`（行高 1.4） | 会话标题 |
| `--font-size-2xl` | `20px`（行高 1.3，字重 600） | 统计栏核心数值（时长/轮次/调用） |
| `--font-weight-regular` / `--font-weight-medium` / `--font-weight-semibold` | `400` / `500` / `600` | 正文 / 名称、chips / 标题、当前选中项、统计数值 |

排版细则：

- 全局基础字号 `--font-size-md`（13px），紧凑密度；正文不启用两端对齐；长文本 `overflow-wrap: anywhere`。
- 省略规则：会话标题、调用名称、摘要、错误摘要单行截断（`white-space: nowrap; overflow: hidden; text-overflow: ellipsis`）并提供 `title` 完整文本；详情面板值、错误详情、预览/原始内容允许换行或滚动，不做省略。
- 等宽区域：开始时间、持续时长、`formatOffset`、`formatTimestamp`、Token、吞吐量、JSON 查看器、ID。

### 7.5 三栏布局基线与关键尺寸

| 令牌 | 值 | 说明 |
|------|----|------|
| `--layout-sidebar-width` | `260px` | ≥1280 左栏宽度（基线 240~300px 内） |
| `--layout-sidebar-width-md` | `232px` | 1024~1279 左栏宽度 |
| `--layout-detail-width` | `380px` | ≥1280 右栏宽度（基线 320~460px 内） |
| `--layout-detail-width-md` | `320px` | 1024~1279 右栏宽度 |
| `--layout-main-min-width` | `640px` | 主区最小宽度（<1024 横向滚动基准） |
| `--layout-gantt-width` | `34%`（且 `min-width: 160px`） | 调用行甘特列宽度；所有行一致以对齐 |
| `--row-height` | `32px` | 调用行最小高度（紧凑密度与点击目标平衡） |
| `--stats-bar-height` | `56px`（两行内容自适应） | 顶部统计栏高度基准 |

- **吸顶统计栏**：`TopStatsBar` 在主区滚动容器内 `position: sticky; top: 0; z-index: var(--z-sticky); background: var(--color-bg)`，底部 1px 分割线；1280×720 视口下总运行时长与轮次直接可见。
- **面板头部吸顶**：`CallDetailPanel` 头部与标签栏 `position: sticky; top: 0`，内容在其下滚动。
- **卡片**：时间概览条、轮次分组容器、详情内部分区使用 `--color-bg` + 1px `--color-border` + `--radius-md`（8px）；轮次标题行背景 `--color-bg-subtle`。
- **分割线**：侧边栏右边界、详情面板左边界、统计栏底部、标签栏底部均使用 `--color-border`/`--color-divider` 1px 细线，不使用重阴影。
- **行内信息层次**（从左到右）：展开箭头（20px）→ 类型图标（18px）→ 名称（加粗，可截断）→ 摘要（次要色，弹性截断）→ 开始时间（等宽，固定宽约 80px / 跨天约 112px）→ 持续时长（等宽，固定宽约 64px）→ 状态徽标（约 56px）→ 甘特列（34%）。错误摘要位于名称/摘要下方第二行（仅错误调用，行高自适应）。
- **详情键值网格**：标签列 76px（次要色 `--font-size-sm`），值列自适应（主色 `--font-size-md`），行间距 `--space-2`（8px）；分区之间 `--space-4`（16px）+ 1px 分割线。

---

## 8. 响应式与可访问性

### 8.1 响应式断点与布局策略

| 视口 | 左栏（SidebarPanel） | 中间主区 | 右栏（CallDetailPanel） | 说明 |
|------|----------------------|----------|--------------------------|------|
| **≥1280px**（基线 1280×720） | `260px` 固定，独立滚动 | `minmax(0, 1fr)` 自适应，独立滚动；统计栏吸顶 | `380px` 固定，独立滚动 | 三栏完整展示；总运行时长与轮次首屏可见；无折叠按钮（或隐藏） |
| **1024–1279px** | `232px` 固定 | `minmax(0, 1fr)` 自适应，信息列等比收窄、摘要省略 | `320px`，可通过「详情」按钮折叠为 `0`（默认展开） | 右侧可收窄/折叠；折叠后主区占满；统计栏与筛选栏允许换行不重叠 |
| **<1024px** | `220px`（可经顶栏「会话」按钮收起为 0） | `minmax(0, 1fr)`；内部内容最小宽度 `720px`，主区允许横向滚动以完整查看时间/时长/甘特列 | 不占网格列；默认折叠，选中调用或点击「详情」按钮时以右侧抽屉展示（`position: fixed`，宽 `380px`，`max-width: 92vw`，带遮罩，`--z-drawer`） | 右栏折叠或横向滚动，不出现内容重叠；抽屉为独立覆层（带遮罩），关闭后不占位；滚动容器与抽屉互不挤压 |

实现要点：

- 断点通过 CSS 媒体查询与 `--layout-*` 令牌覆盖实现；仅窄屏抽屉开关依赖 `window.matchMedia('(max-width: 1023px)')` 的 `isNarrow` 状态（`addEventListener('change', ...)`，组件卸载时移除监听）。
- 三栏容器使用 `minmax(0, 1fr)` 与 `min-width: 0`，防止长文本/长 JSON 把列撑破；各栏独立滚动（`overflow-y: auto; overscroll-behavior: contain`），根容器 `height: 100vh; overflow: hidden`。
- 主区内容最小宽度：当视口 <1024 时给主区内部容器设 `min-width: 720px`，由主区 `overflow-x: auto` 承载横向滚动；顶部统计栏随主区一起横向滚动或单独保持宽度，与列表对齐。
- 弹窗（`BaseModal`）宽度 `min(480px, calc(100vw - 2 * var(--space-4)))`，高度 `max-height: 85vh`，内容区滚动。
- 触摸/小屏目标尺寸：可点击行高 ≥32px，图标按钮 ≥28×28px，chips 高度 ≥28px。
- 详情抽屉在 <1024 下：打开时锁定主区滚动，焦点移入抽屉（关闭按钮），关闭时恢复焦点；选中调用本身不会自动反复弹出抽屉（仅在用户点击「详情」或选中调用且抽屉已打开时更新内容）。

### 8.2 可访问性清单

| 类别 | 实现要求 |
|------|----------|
| 语义结构 | `index.html` 设置 `<html lang="zh-CN">`；页面顶部 `TopStatsBar` 中会话标题为 `h1`（或主区域 `h1`）；侧边栏 `<nav aria-label="工作区与会话">`；主区 `<main aria-label="轨迹时间轴">`；详情 `<aside aria-label="调用详情">`；轮次标题 `h2`/`role="heading" aria-level="2"`；详情分区使用 `<section>` + 标题 |
| `aria-current` | 当前会话项按钮 `aria-current="true"`（非当前不输出）；当前选中调用行的选中按钮 `aria-current="true"`；时间概览条选中色块 `aria-current="true"` |
| `aria-selected` | 详情标签页 `role="tab"` + `aria-selected="true|false"` + `aria-controls` + `id`，面板 `role="tabpanel"` + `aria-labelledby`；`DetailTabs` 键盘 ←/→ 循环、Home/End 首尾切换并同步聚焦（roving tabindex：激活标签 `tabindex="0"`，其余 `-1`） |
| 展开/折叠语义 | 工作区分组头部按钮 `aria-expanded` + `aria-controls`；`CallRow` 展开箭头按钮 `aria-expanded`（初始 `false` 表示未折叠）与含调用名称的 `aria-label` |
| 按钮与键盘 | 会话项、调用行选中区、色块、chips、标签页、弹窗按钮全部使用原生 `<button type="button">`；Enter/Space 可触发；Tab 顺序符合视觉顺序（侧边栏 → 统计栏 → 概览条 → 筛选栏 → 列表 → 详情）；弹窗打开时焦点陷阱（Tab 在弹窗内循环），ESC 关闭（非导入中），关闭后焦点返回触发元素 |
| `focus-visible` | 全局：`:focus-visible { outline: 2px solid var(--color-focus); outline-offset: 2px; border-radius: var(--radius-sm) }`；禁止无替代的 `outline: none`；选中行/色块/标签页均需清晰可见的焦点环（深色背景元素使用外扩 + 白色间隔） |
| 状态不只靠颜色 | `StatusBadge` 含圆点/图标 + 文字文案（已完成/失败/已取消/进行中；会话：成功/失败/已取消/进行中）；会话项状态圆点附 `.sr-only` 状态文字与 `title`；类型由图标形状 + 类型色 +（在标签/筛选/详情中）文字标签共同区分；当前会话与选中行使用「背景 + 左侧色条 + 字重 + aria 属性」；错误调用含文字摘要与警示图标；tool 甘特条加描边 |
| hover 完整标题 | 被截断的会话标题、调用名称、摘要、错误摘要、工作区名称、字段值均设置 `title` 属性；时间概览色块使用自定义 tooltip（`role="tooltip"`），悬停与键盘聚焦均可显示，tooltip 不接收指针事件、不抢焦点 |
| 屏幕阅读器辅助 | `.sr-only` 工具类；统计数值配可见标签文本（不依赖视觉布局）；`匹配 N / 共 M 条` 使用 `aria-live="polite"`；复制反馈 `aria-live="polite"`；导入/删除提示 `role="status"` / `role="alert"`；加载态 `aria-busy="true"`；装饰性 SVG 图标 `aria-hidden="true"`，具语义的 `TypeIcon` 由相邻文本提供名称 |
| 对比度 | 正文与所有文字令牌按 WCAG AA ≥4.5:1 选择（见 §7.2 `-text` 变体）；大号统计数值 ≥3:1 且实际 ≥4.5:1；非文本图形（甘特条、图标、边框）≥3:1 或配文字/描边 |
| 动效与滚动 | `@media (prefers-reduced-motion: reduce)` 下禁用过渡与 `scroll-behavior: smooth`（滚动定位改用 `behavior: 'auto'` 或由 CSS 尊重用户偏好）；不使用闪烁动画 |
| 点击目标尺寸 | 交互控件最小 24×24 CSS px（图标按钮 28×28px，行高 ≥32px，chips ≥28px 高） |
| 表单可访问性 | 搜索框有 `aria-label="搜索调用"` 与可见占位符；文件输入关联 `<label>`；弹窗标题通过 `aria-labelledby` 关联；错误文本与输入区域通过 `aria-describedby` 关联 |

---

## 9. 安全渲染与错误处理

### 9.1 安全渲染规则

| 规则 | 要求 | 落地方式 |
|------|------|----------|
| 纯文本插值 | 所有轨迹内容（会话标题、调用 `name`/`summary`/`preview`/`raw`/`error.code`/`error.message`/`error.detail`、类型/状态、路径、文件名、后端错误消息与 `details` 的 `path/message`）一律使用 `{{ }}` 文本插值输出，或通过 DOM `textContent` 写入 | 模板内不出现 `v-html`；ESLint `vue/no-v-html` 设为 `error` |
| 禁止危险 DOM API | 禁止 `v-html`、`innerHTML`、`outerHTML`、`insertAdjacentHTML`、`document.write`、`eval`、`new Function`、动态 `<script>`/`<style>`/`<iframe>`/`<object>`/`<embed>` 创建 | 代码评审与 ESLint 规则约束；不使用 `v-bind:href`/`v-bind:src` 绑定任何轨迹字段 |
| JSON 展示 | `raw`、`preview` 中的 JSON 统一用 `JSON.stringify(obj, null, 2)` 生成字符串，再由 `JsonViewer` 通过 `{{ formatted }}` 放入 `<pre><code>` 文本节点；字符串无法解析时按原文本显示 | `JsonViewer.vue` 仅接收值并纯文本渲染；不使用高亮库注入 HTML |
| 不执行导入内容 | 导入 JSON 只作为数据处理与渲染；不把导入字段拼接到 CSS（`v-bind:style` 仅使用经 `CallVM` 计算并夹紧的数值比例）、不属于 `:href`/`:src`/`:action`、不作为组件名或动态标签名；SVG 图标路径全部为本地静态常量，不接收外部内容 | `CallViewModel` 数值夹紧 `[0,1]`；`TypeIcon` 仅按枚举映射固定 path |
| 错误展示不渲染 HTML | 本地预检错误、API 错误 `message`、`details[].path/message`、Vue 错误摘要均以文本插值/属性（`title`、`aria-label`）呈现，不拼接 HTML | `AppShell`、`ImportDialog`、`toast` 均文本插值 |
| 不展示未脱敏敏感字段 | 前端不读取、不保存、不打印凭据；不在 `console` 输出原始 `raw`/`preview`/请求体/Token；示例数据使用占位符（如 `sk-****`、`Bearer <REDACTED>`）；不主动展示或推断隐藏字段 | `http.js` 不记录请求/响应体；`main.js` 错误处理器仅输出 `name/message/stack` 摘要；日志不包含轨迹内容 |
| 导入文件安全 | 仅读取用户选择的本地文件文本；仅向同源 `POST /api/v1/sessions/import` 发送；不写入 `localStorage`、不向任何第三方发送请求；不渲染文件名 HTML（文本插值并可截断）；不将文件路径用于 DOM 选择器或请求 URL | `ImportDialog.vue`、`trajectoryApi.js` |
| 请求路径安全 | `deleteSession(sessionId)` 对路径参数执行 `encodeURIComponent`；其余接口路径为固定常量；不拼接用户输入为查询参数或路径片段 | `trajectoryApi.js` |
| 无外部资源 | 不加载 CDN 字体/图标/脚本/图片；不发起外链请求；离线可运行 | `index.html` 无外链；依赖仅本地 npm 包打包产物 |
| CSP 与事件处理器 | 不使用内联事件属性（`onclick="..."` 等）；不使用 `javascript:` 协议；生产环境可配合后端安全响应头（详见 `08-security-design.md`） | 全部事件通过 Vue `@click`/`@keydown` 绑定 |

**验收性测试点**（与 WP-006/WP-007 一致）：导入数据或 `raw`/`preview` 含 `<script>alert(1)</script>`、`<img src=x onerror=alert(1)>`、`</pre><b>x</b>`、`{{ constructor }}` 等字符时，界面原样显示为文本，不执行脚本、不破坏 DOM 结构、不产生多余元素。

### 9.2 错误处理

**API 错误归一化展示矩阵**（错误对象统一为 `{ status, code, message, details }`）：

| 场景 / 错误码 | 出现位置 | 用户可见展示 | 是否影响现有数据 |
|---------------|----------|--------------|------------------|
| `NETWORK_ERROR`、`TIMEOUT` | 加载/导入/删除 | 加载：错误页（提示检查后端 127.0.0.1:8000 是否启动）+ 重试；导入：弹窗错误区；删除：顶部错误提示条 | 不影响（保留已有 `dataset`、选中、搜索筛选） |
| `INVALID_JSON`（400） | 导入 | 弹窗错误区「JSON 无法解析」（前端预检通常已先行拦截） | 不影响 |
| `VALIDATION_ERROR`（422，含 `details`） | 导入 | 弹窗错误区展示 `message` + `details` 前 10 条 `{path}: {message}`，超出提示「另有 N 条错误未显示」 | 不影响 |
| `DUPLICATE_SESSION_ID`（409） | 导入 | 弹窗提示会话 ID 冲突，请修改 `sessions[].id` 后重试 | 不影响 |
| `PAYLOAD_TOO_LARGE`（413） | 导入 | 弹窗提示请求体超过 5MB 限制 | 不影响 |
| `READONLY_SESSION`（403） | 删除 | 顶部提示「内置示例会话不可删除」；正常界面不显示示例会话删除按钮 | 不影响 |
| `SESSION_NOT_FOUND`（404） | 删除 | 顶部提示「会话不存在或已被删除」，提示重新加载 | 不影响本地状态，可重试刷新 |
| `NOT_FOUND`（404）、`STORAGE_ERROR` / `INTERNAL_ERROR`（500） | 加载/导入/删除 | 加载：错误页 + 重试；导入：弹窗错误区；删除：顶部提示；仅展示 `message`，不展示堆栈/文件路径 | 不影响已有数据 |
| `INVALID_RESPONSE` | 加载/导入/删除 | 加载：错误页「服务端返回了无法解析的数据」+ 重试；导入/删除：错误提示 | 不影响 |
| `UNKNOWN_ERROR` | 任意 | 通用提示「发生未知错误」 | 不影响 |

**校验失败的可读错误展示**：

- 数据源校验失败（`loadTrajectory.errors`）：`AppShell` 错误面板逐条显示 `path: message`（例如 `sessions[0].calls[3].startTime: 开始时间不是合法的 ISO 8601 时间`），最多不截断、区域可滚动，同时显示错误总数与「重试」按钮；不渲染三栏业务内容，不出现空白页。
- 导入校验失败：弹窗内展示前 10 条 `path: message`，含路径可定位到具体字段；错误明细以 `<ul>` 文本列表渲染（不使用 HTML）。
- 告警（`warnings`）：不影响渲染，`TopStatsBar` 告警徽标展示数量与前若干条路径（`title`）。

**异常不白屏保障**：

| 层级 | 措施 |
|------|------|
| 全局根组件 | `App.vue` 使用 `onErrorCaptured` 捕获子组件渲染/生命周期异常，设置本地 `renderError` 状态并渲染降级面板（「页面渲染出现异常」+ 错误摘要文本 + 「重新加载」按钮）；`main.js` 的 `app.config.errorHandler` 仅输出错误摘要到控制台（不输出轨迹内容），不阻碍降级界面展示 |
| 视图与组件 | 所有可选数据使用可选链/空值判断（`activeSession`、`activeSummary`、`selectedCall`、`timing`、`tokenUsage`、`error`）；数组渲染前保证为数组；空集合渲染 `EmptyState` 或占位态；组件不假设 DOM 查询结果一定存在 |
| Store | `fetchDataset`/`importDataset`/`deleteImportedSession` 全部使用 `try/catch/finally`，捕获归一化错误并写入对应错误状态或作为返回值；`finally` 确保 `loading`/`importing` 复位；不产生未处理的 Promise rejection；导入/删除失败绝不改动 `dataset` 与选中/筛选状态 |
| 领域层 | `validateTrajectory`、`loadTrajectory`、`computeSessionSummary`、`buildCallViewModels`、`buildCallTree`、`filterCalls` 与格式化函数对 `null/undefined`/非法类型返回安全默认值（空数组、全 0 摘要、`null`、`—`），不抛异常；`totalDurationMs <= 0` 时比例为 0，避免 `NaN` 传播到样式 |
| API 层 | `http.js` 统一捕获网络异常、超时、非 JSON 响应与非 2xx 响应并转换为归一化对象；`fetch` 调用始终有 `catch`；超时定时器 `finally` 清理 |
| 详情与内容 | `raw`/`preview` 格式化失败（如字符串非 JSON）自动降级为原文本；缺失内容显示占位文案；`navigator.clipboard` 不可用时给出降级提示并选中文本 |
| 错误文案规范 | 中文、可操作（说明原因与下一步建议）、保留错误码便于排查（如 `[VALIDATION_ERROR]`）；绝不包含后端堆栈、服务器绝对路径、原始请求体或凭据 |
