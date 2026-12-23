# Agent Trajectory Visualizer 设计说明

- 文档版本：v1.0
- 所属项目：Agent Trajectory Visualizer（系统代号 `agent-trajectory`）
- 对应工作包：WP-008（交付文档）
- 上游依据：`agent_trajectory/design/05-frontend-design.md`、`03-database-design.md`、`04-api-design.md`、`07-deployment-design.md`、`requirements/q5.md`、`check/01-requirements.md`

本文回答作业要求的三点：**轨迹图包含的信息**、**设计思路**、**实现方式**，并附需求追溯与敏感信息检查记录。

---

## 1. 轨迹图包含的信息清单

### 1.1 对话级（会话级统计，中栏顶部统计栏 + 左栏会话项）

| 信息 | 来源 / 计算 | 展示位置 |
|------|-------------|----------|
| 总运行时长 | `Session.endTime - Session.startTime`（缺失时回退为最早调用开始到最晚调用结束的跨度） | 顶部统计栏「时长」胶囊、左栏会话项元信息 |
| 轮次（Round） | 会话内调用 `round` 去重后的数量 | 顶部统计栏「轮次」胶囊、左栏会话项元信息 |
| 调用次数 | `session.calls.length` | 顶部统计栏「调用」胶囊、左栏会话项元信息 |
| 状态细分 | 按 `Call.status` 统计成功 / 失败 / 已取消 / 进行中数量 | 顶部统计栏「成功 N · 失败 M」及追加项 |
| 类型计数 | 按 `Call.type` 统计输入 / 模型 / 工具 / 系统数量 | 时间概览条泳道（无数据的类型整行隐藏） |
| Token 合计 | 累加各调用 `tokenUsage.total` | 会话摘要 `SessionSummary.tokenTotal`（视图模型） |
| 会话状态 | `Session.status`（`success` / `failed` / `cancelled` / `running`） | 顶部统计栏与左栏会话项状态徽标 / 圆点 |
| 轮次主题与轮次耗时 | `session.rounds[].title`；轮内全部调用最早开始到最晚结束的跨度 | 轮次分组标题行 |

### 1.2 调用级（中栏调用列表 + 甘特条 + 右栏详情面板）

| 信息 | 来源字段 | 展示位置 |
|------|----------|----------|
| 开始时间 | `Call.startTime`（ISO 8601 带时区、毫秒精度） | 列表行 `HH:mm:ss.SSS`（跨天时 `MM-DD HH:mm:ss.SSS`）；悬停显示完整时间与相对偏移 `+mm:ss.SSS`；详情「开始时间」 |
| 持续时长 | `Call.durationMs` 或 `endTime - startTime` | 列表行时长列、甘特条宽度、详情「总时长」；缺失显示 `—` |
| 内容摘要 | `Call.summary`（单行 ≤200 字符） | 列表行摘要列（单行截断，悬停显示全文）；搜索匹配字段 |
| 完整内容预览 | `Call.preview` | 详情「预览」标签页（纯文本，JSON 自动格式化） |
| 原始请求 / 响应 | `Call.raw` | 详情「原始内容」标签页（格式化 JSON + 复制按钮） |
| 调用类型 | `Call.type`（`user` / `llm` / `tool` / `system`） | 类型图标、泳道、色块与甘特条颜色、详情「类型」 |
| 调用状态 | `Call.status`（`success` / `error` / `cancelled` / `running`） | 状态徽标、错误摘要、详情「状态」 |
| 模型 / 工具名称 | `Call.name` | 列表行名称、详情「模型 / 工具」 |
| 序号与所属轮次 | `Call.seq`、`Call.round`、`Call.turn` | 详情「来源：请求 #seq / 第 N 轮 / 第 M 步」；搜索匹配 `id` |
| Token 用量 | `Call.tokenUsage`（`input` / `output` / `total`） | 详情「Token」（合计与输入 / 输出） |
| 请求计时 | `Call.timing`：`timeToFirstTokenMs`、`generationMs`、`throughputTokPerSec` | 详情「请求计时」：首 Token 延迟、生成耗时、吞吐量（`X.X tok/s`） |
| 错误信息 | `Call.error`：`code`、`message`、`detail` | 列表行错误摘要（单行截断）；详情错误警示块（完整展示） |
| 父子关系 | `Call.parentId` → `parentId` / `childrenIds` / `depth` | 列表缩进与连接线、折叠箭头、详情「父子调用」可点击跳转 |
| 时间先后关系 | 相对会话开始的 `startOffsetMs`、`offsetRatio`、`widthRatio` | 时间概览条色块与列表甘特条（共享比例尺） |

### 1.3 会话级（左栏 + 顶部）

| 信息 | 来源字段 | 展示位置 |
|------|----------|----------|
| 工作区 / 会话分组与切换 | `Workspace`、`Session.workspaceId`、`Session.title` | 左栏工作区分组（可折叠）与会话项 |
| 来源标识 | API 派生 `Session.source`（`sample` / `imported`） | 会话项来源徽标（「示例」/「本地导入」）、导入会话删除入口 |
| 会话相对时间 | `Session.startTime` | 会话项元信息尾部（`刚刚` / `N 分钟前` / `N 小时前` / `N 天前` / `YYYY-MM-DD`） |
| 数据校验告警 | `validateTrajectory` 的 `warnings` | 顶部统计栏「N 条数据告警」徽标 |

---

## 2. 设计思路

### 2.1 对齐参考图的三栏布局与信息层次

参考图 `agent_trajectory/requirements/image.png`（DeepSeek Harness 对话轨迹可视化界面）为「左会话列表 / 中时间轴调用列表 / 右调用详情」三栏结构。本项目按其信息层次对齐：

| 区域 | 参考图对应 | 本项目实现 |
|------|-----------|------------|
| 左栏 | 品牌区 + 新会话按钮 + 工作区 + 会话列表 | 应用标识区 →「导入轨迹」主操作按钮 → 工作区分组标题（含会话数量徽标）→ 会话卡片列表（当前会话中性灰圆角高亮） |
| 中栏 | 顶部统计（时长 / 轮次 / 调用）+ 类型密度条 + 按时间排列的调用列表 | 吸顶统计栏（会话标题 / 状态 / 搜索框 / 时长 · 轮次 · 调用胶囊）→ 类型时间概览条（4 条泳道）→ 筛选栏 → 按轮次分组的调用列表（类型图标 + 名称 + 摘要 + 开始时间 + 时长 + 状态 + 甘特列） |
| 右栏 | 详情面板（概述 / 预览 / 原始内容标签 + 请求计时） | 面板头部（类型图标 + 名称 + 状态 + 序号摘要 + 关闭）→ 标签栏（概述 / 预览 / 原始内容）→ 键值信息 → 请求计时五项 → 父子调用 → 错误警示 |

视觉风格统一对齐参考界面：白色主画布（`#FFFFFF`）+ 浅灰侧栏与次级表面（`#F7F9FA`），品牌蓝 `#456CE2` 作为主按钮、选中态与激活标签下划线的强调色；调用类型以柔和粉彩圆角徽标承载，标签页使用蓝色下划线激活态，卡片与弹窗采用 8 / 10 / 14 / 18px 递进圆角、细边框与轻阴影。

信息层次与紧凑密度：

- 全局基础字号 13px，列表行高约 38px，紧凑排版；细分割线（1px）、圆角（8 / 10 / 14 / 18px）与轻阴影替代重描边。
- 核心数值（总运行时长 / 轮次 / 调用数）以统计胶囊形式置于首屏顶部吸顶区域，使用等宽数字（`tabular-nums`），1280×720 视口下直接可见。
- 时间、时长、偏移、Token、吞吐量、JSON、ID 使用等宽字体；被截断的标题 / 名称 / 摘要均提供 `title` 完整文本。
- 颜色只承担语义辅助，状态同时配有文字 / 图标；选中态使用「背景 + 左侧色条 + 字重 + `aria-current`」多重表达。

### 2.2 可视化形式选择：顶部概览条 + 列表甘特条

- **顶部类型时间概览条**：按调用类型分 4 条泳道（输入 / 模型 / 工具 / 系统），把整段对话的调用密度与分布压缩到一屏；无调用的类型泳道整行隐藏，减少空白。
- **轮次分组调用列表**：以轮次（Round）为一级分组，组内按 `round↑ → startTime↑ → seq↑` 排序，直接回答「这次对话有几轮、每轮发生了什么、先后顺序如何」。
- **行内甘特条**：每行右侧用水平条表示该调用的时间区间，与顶部概览条共享同一时间比例尺；并行 / 重叠调用各自成行，重叠区间一目了然。
- **右侧详情面板**：列表保持紧凑摘要，完整内容（预览、原始 JSON、错误详情、请求计时）在详情面板按标签页展开，避免列表被长文本撑开。
- **错误与状态的可视化**：失败调用在列表行显示错误摘要，甘特条叠加错误色边框与警示点，详情面板展示独立错误警示块（错误码、消息、详情）。

### 2.3 颜色语义

类型色（用于图标、色块、甘特条、圆点、强调边框）：

| 类型 | 令牌 | 色值 | 语义 |
|------|------|------|------|
| `user`（输入） | `--color-type-user` | `#587CE4` 蓝 | 用户输入 |
| `llm`（模型） | `--color-type-llm` | `#7A5CAE` 紫 | 模型调用 |
| `tool`（工具） | `--color-type-tool` | `#D9772B` 橙 | 工具调用 |
| `system`（系统） | `--color-type-system` | `#7C828C` 灰 | 系统事件 |

状态色：

| 状态 | 令牌 | 色值 | 语义 |
|------|------|------|------|
| `success` | `--color-status-success` | `#2F9E5B` 绿 | 成功 / 已完成 |
| `error` | `--color-status-error` | `#E5484D` 红 | 失败 |
| `cancelled` | `--color-status-cancelled` | `#9CA3AA` 灰 | 已取消 |
| `running` | `--color-status-running` | `#456CE2` 蓝 | 进行中 / 主强调色 |

类型粉彩徽标底（`--color-type-*-bg`）：输入 `#DCE4FC`、模型 `#EAE2F4`、工具 `#FCF1DD`、系统 `#F1F3F5`；调用行类型图标、时间概览条色块与详情面板头部类型图标共用同一组粉彩底与类型色。

文字对比度：

- 文字类一律使用 `-text` 变体令牌（如 `--color-type-user-text: #2F55D4`、`--color-status-error-text: #C0262F`），在白底与对应浅底上达到 WCAG AA ≥4.5:1；正文 `#16181D` 对比度约 17:1。
- 语义基础色用于图形元素（圆点、图标、甘特条、色块），不单独承担文字传达；tool 类型图形补充 1px 深色描边（`--color-type-tool-border`）提升非文本图形可辨性。
- 状态徽标同时包含圆点 / 图标与中文文案；会话项状态圆点附屏幕阅读器文本；类型在筛选、详情与图标形状上共同区分。

### 2.4 时间比例尺设计

- 全页共用同一时间基准 `[session.startTime, session.startTime + totalDurationMs]`，由领域层 `buildCallViewModels` 统一计算：
  - `offsetRatio = clamp01((startAt - sessionStart) / totalDurationMs)`
  - `widthRatio = clamp01(durationMs / totalDurationMs)`
  - `clamp01` 夹紧到 `[0, 1]`，非有限数归 `0`；`totalDurationMs <= 0` 时比例为 `0`，避免 `NaN` / `Infinity`。
- 时间概览条色块与列表甘特条只消费 `offsetRatio` / `widthRatio`（`left: offsetRatio * 100%`、`width: max(widthRatio * 100%, 2px)`），不在组件中另行换算或四舍五入，保证两处比例尺完全一致。
- 最短 2px 保证极短调用仍可见；时长缺失（`durationMs === null`，如 `running` 状态）显示 2px 灰色占位条与 `—` 文本。
- 列表开始时间按本地时区展示为 `HH:mm:ss.SSS`；当会话内调用跨多个本地日期时自动切换为 `MM-DD HH:mm:ss.SSS`，悬停显示完整 `YYYY-MM-DD HH:mm:ss.SSS` 与相对偏移 `+mm:ss.SSS`。

### 2.5 父子层级缩进与连接线

- 由 `buildCallTree` 计算合法父子关系与 `depth`（根为 0，子为父 + 1）；非法父引用（指向不存在调用、自引用、父调用晚于子调用、成环）降级为根并产生校验告警，不阻断渲染。
- 调用行左内边距随 `depth` 递增；`depth > 0` 时以 `::before` 伪元素绘制 L 形连接线（左侧竖线 + 短横线指向行），缩进与连接线同时可辨。
- 父调用行首提供展开 / 折叠箭头（仅存在子调用时渲染），折叠隐藏其全部后代（可跨轮次）；折叠不改变选中调用与轮次耗时、匹配计数。
- 详情面板「父子调用」区域提供父调用与子调用可点击条目，点击后联动选中并滚动定位（行被筛选 / 折叠隐藏时不滚动）。

### 2.6 响应式与可访问性

响应式断点：

| 视口 | 左栏 | 中栏 | 右栏 |
|------|------|------|------|
| ≥1280px（基准 1280×720） | 260px 固定，独立滚动 | `minmax(0, 1fr)` 自适应，统计栏吸顶 | 380px 固定，独立滚动 |
| 1024–1279px | 232px | 自适应，摘要省略 | 320px，可通过「详情」按钮折叠 |
| <1024px | 220px | 自适应，内部最小宽度 720px，可横向滚动 | 不占网格列，改为右侧抽屉 / 隐藏，不重叠 |

可访问性要点：

- 语义结构：`<html lang="zh-CN">`；左栏 `<nav aria-label="工作区与会话">`、中栏 `<main aria-label="轨迹时间轴">`、右栏 `<aside aria-label="调用详情">`；轮次标题为二级标题语义。
- 状态与选中：当前会话项、选中调用行、选中色块设置 `aria-current="true"`；折叠箭头与工作区分组设置 `aria-expanded`；详情标签页使用 `role="tablist"` / `role="tab"` / `aria-selected` / `aria-controls` 与 `role="tabpanel"`，支持 ←/→/Home/End 键盘切换。
- 键盘与焦点：交互元素使用原生 `<button type="button">`，Enter / Space 可触发；全局 `:focus-visible` 焦点环；弹窗焦点陷阱、ESC / 遮罩关闭、关闭后焦点归还。
- 屏幕阅读器辅助：`.sr-only` 文本、`aria-live="polite"` 匹配计数与复制反馈、`role="alert"` 错误提示、`aria-busy="true"` 加载态；装饰性 SVG `aria-hidden="true"`。
- 动效降级：`@media (prefers-reduced-motion: reduce)` 下禁用过渡与平滑滚动。

### 2.7 安全渲染

- 所有轨迹内容（会话标题、调用 `name` / `summary` / `preview` / `raw`、`error.*`、文件名、后端错误消息与 `details`）一律使用 `{{ }}` 文本插值输出，禁止 `v-html`、`innerHTML`、`outerHTML`、`insertAdjacentHTML`、`eval` 等危险 API；ESLint 将 `vue/no-v-html` 设为 `error`。
- `preview` / `raw` 中的 JSON 通过 `JSON.stringify(value, null, 2)` 生成字符串后放入 `<pre><code>` 文本节点展示，不引入 HTML 高亮注入；无法解析为 JSON 的字符串按原文本显示。
- 导入 JSON 仅作为数据处理与展示，不拼接进 CSS / URL / 动态标签名；`raw` / `preview` 中出现 `<script>`、`<img onerror=...>`、`</pre>` 等字符时原样显示、不执行。
- 前端不读取、不保存、不打印凭据；`http.js` 不记录请求 / 响应体；全局错误处理器仅输出错误名称与消息摘要。

---

## 3. 实现方式

### 3.1 技术栈

| 类别 | 选型 | 说明 |
|------|------|------|
| 前端语言 | JavaScript（ES2022+） | 不使用 TypeScript，无 `tsconfig.json`、无 `.ts` 文件 |
| 视图框架 | Vue 3 | Composition API + `<script setup>`，单文件组件 |
| 构建工具 | Vite 6 + `@vitejs/plugin-vue` | 开发端口 5173，产物 `frontend/dist/`，`/api` 代理到 `127.0.0.1:8000` |
| 路由 | Vue Router 4 | `createWebHistory`，`/` 与 `/:pathMatch(.*)*` 重定向 |
| 状态管理 | Pinia 2 | 单 store `useTrajectoryStore` |
| 样式 | 原生 CSS + CSS 变量 | `styles/tokens.css` 设计令牌、`styles/base.css` 基础样式、组件 `<style scoped>`；不引入 UI 库 |
| HTTP | 原生 `fetch` | `api/http.js` 统一封装，超时 + 错误归一化；不引入 axios |
| 图标 | 本地内联 SVG | `TypeIcon.vue` 等固定路径，不引入图标字体 / 图标库 |
| 测试 | Vitest + `@vue/test-utils` + jsdom | 测试目录 `frontend/tests/` |
| 代码规范 | ESLint 扁平配置 + `eslint-plugin-vue` | `vue/no-v-html` 为 error |
| 后端 | Python 3.11+ + FastAPI + Uvicorn + Pydantic v2 + pydantic-settings | 单体服务，JSON 文件存储（无数据库 / 无 SQL） |

### 3.2 模块划分

| 模块 | 目录 / 文件 | 职责 |
|------|-------------|------|
| `trajectory-data`（数据层） | `src/api/http.js`、`src/api/trajectoryApi.js` | 统一请求封装、超时控制、错误归一化 `{ status, code, message, details }`；封装 3 个数据接口调用 |
| `trajectory-data`（领域层） | `src/domain/validation.js`、`metrics.js`、`callViewModel.js`、`tree.js`、`filters.js`、`format.js` | 纯函数：校验与加载、会话摘要、调用视图模型（排序 / 时长 / 比例 / depth）、父子树与降级、过滤与轮次分组、格式化；无 Vue / DOM / Pinia 依赖，不修改入参 |
| `trajectory-data`（状态层） | `src/stores/trajectory.js` | `useTrajectoryStore`：`state`（dataset、summaryBySession、选中 / 搜索 / 筛选 / 折叠 / 导入状态等）、`getters`（侧边栏分组、过滤结果、可见分组、选中调用及父子）、`actions`（拉取、切换会话、选中、筛选、折叠、导入、删除） |
| `trajectory-view`（布局 / 视图 / 组件 / 样式） | `src/layouts/AppShell.vue`、`src/views/TrajectoryWorkspaceView.vue`、`src/router/index.js`、`src/components/{sidebar,main,detail,common}/`、`src/styles/` | 三栏布局与响应式、主页面编排、侧边栏 / 统计栏 / 概览条 / 筛选栏 / 轮次分组 / 调用行 / 详情面板 / 通用组件与设计令牌 |
| `delivery-quality`（测试 / 文档） | `tests/`、`docs/`、`README.md` | 单元测试（领域层、API 层、Store、组件）与交付文档 |
| 后端服务 | `deliverables/backend/app/` | FastAPI 应用：路由、CORS / 请求体大小限制 / 请求日志中间件、统一错误体、静态托管与 SPA 回退；`services/` 负责读取合并、边界校验与原子持久化 |

### 3.3 数据流

```text
① 初始化加载
TrajectoryWorkspaceView onMounted
  └── store.fetchDataset()
        ├── trajectoryApi.fetchDataset() ──► GET /api/v1/dataset（http.js：超时 / 错误归一化）
        ├── loadTrajectory(raw)
        │     ├── validateTrajectory(raw) ──► errors[] / warnings[]
        │     └── computeSessionSummary(session) × N ──► summaryBySession
        ├── errors 非空 ──► validationErrors ──► 错误面板（阻断渲染）
        └── 校验通过 ──► dataset / summaryBySession / validationWarnings
                          └── 默认选中主示例会话 sess-main + 首条调用
                                │
        ┌───────────────────────┼───────────────────────────┐
        ▼                       ▼                           ▼
  sidebarItems            activeSummary               callViewModels
  (SidebarPanel)          (TopStatsBar)               (buildCallViewModels：
                                                      排序 / 时长 / 比例 / depth)
                                                            │
                              ┌─────────────────────────────┼──────────────────┐
                              ▼                             ▼                  ▼
                        filterCalls                  TimelineOverview     RoundGroup / CallRow
                        { groups, matchedCount,      色块位置 / 宽度由      行内甘特条、缩进、
                          totalCount }               offsetRatio /         折叠、选中高亮
                              │                      widthRatio 决定
                              ▼
                  callGroups ──(应用 collapsedIds)──► visibleCallGroups
                              │
                              ▼
                  selectedCall / selectedParent / selectedChildren
                              │
                              ▼
                  CallDetailPanel（概述 / 预览 / 原始内容）

② 搜索与筛选
搜索框 / 类型 chips / 状态 chips ──► store actions ──► filterResult getter
  ──► FilterBar 匹配计数、visibleCallGroups 列表、无匹配时 EmptyState（no-match）

③ 导入
ImportDialog 前端预检（.json / ≤5MB / JSON.parse / validateTrajectory）
  ──► store.importDataset(parsed)
        └── trajectoryApi.importDataset(parsed) ──► POST /api/v1/sessions/import
              ├── 失败 ──► importError 展示，现有数据 / 选中 / 筛选不变
              └── 成功 ──► 记录 lastImportResult
                          └── fetchDataset({ selectSessionId: importedSessionIds[0] })
                                └── 刷新数据集，选中首个导入会话 + 首条调用

④ 删除导入会话
二次确认 ──► store.deleteImportedSession(sessionId)
  └── trajectoryApi.deleteSession(sessionId) ──► DELETE /api/v1/sessions/{sessionId}
        ├── 失败 ──► 错误提示条，本地状态不变
        └── 成功 ──► fetchDataset() 刷新，回到默认主示例会话 + 首条调用
```

后端数据流：`GET /api/v1/dataset` 在进程内互斥锁下读取只读的 `data/samples/dataset.json` 与全部 `data/imported/*.json`，合并工作区（按 `id` 去重、示例优先）与会话（示例在前、导入按文件名顺序），并为每个会话附加派生字段 `source`（`sample` / `imported`）；导入通过边界校验后以「同目录临时文件 + `os.replace`」原子写入；删除只作用于导入文件，并在文件无剩余会话时删除该文件。

### 3.4 关键计算

| 计算项 | 规则 | 实现位置 |
|--------|------|----------|
| 总运行时长 | 优先 `Date.parse(session.endTime) - Date.parse(session.startTime)`（两者有效且结果 ≥0）；否则回退为 `max(call.endTime) - min(call.startTime)`（仅统计有效时间戳调用）；两者均无效返回 `0`；结果向下取整且不小于 0 | `domain/metrics.js` `resolveSessionTotalDurationMs` |
| 轮次 | 会话内调用 `round` 去重后的数量（不取 `session.rounds.length`）；`round` 跳号时按实际去重数量展示并产生 warning | `domain/metrics.js` `computeSessionSummary` |
| 调用时长（5 条口径） | ① `durationMs` 有效且与 `endTime - startTime` 差值 ≤1ms → 采用 `durationMs`；② 差值 >1ms → 按 `max(0, endAt - startAt)` 计算（校验阶段产生 warning）；③ `durationMs` 缺失且起止时间有效 → 按时间戳计算；④ `durationMs` 存在而 `endTime` 缺失 → 采用 `durationMs`；⑤ 两者均缺失（如 `running`）→ `null`，展示 `—` 与 2px 占位条 | `domain/callViewModel.js` `resolveCallDuration` |
| 排序 | `round` 升序 → `startAt` 升序（`null` 排后并按 `seq` 参与比较）→ `seq` 升序 → `id` 字典序稳定排列；并行 / 时间重叠调用各自保留、不合并、不去重 | `domain/tree.js` `compareCalls`、`domain/callViewModel.js` |
| 父子树与 depth | `parentId` 非空时须指向同会话存在且不同的调用、父调用 `startTime` 严格早于子调用、且不成环；否则降级为根并产生 warning；`depth` 从根 BFS 计算（根 0，子为父 + 1）；`childrenIds` 由 `childrenByParent` 生成 | `domain/tree.js` `resolveCallRelations` / `buildCallTree`、`domain/callViewModel.js` |
| 甘特比例 | `offsetRatio = clamp01((startAt - sessionStart) / totalDurationMs)`；`widthRatio = clamp01(durationMs / totalDurationMs)`；`totalDurationMs <= 0` 或时间无效时比例为 0；全页共用，组件不重复计算 | `domain/callViewModel.js` |
| 过滤 | 关键词 `trim().toLowerCase()` 后对 `id`、`name`、`summary`、`type` 做不区分大小写子串匹配（不构造正则）；类型 / 状态多选，空数组不过滤；仅保留有匹配调用的轮次；`matchedCount` 不受折叠影响 | `domain/filters.js` `filterCalls` |
| 轮次耗时 | 该轮**全部调用（过滤前）**最早 `startAt` 到最晚结束时间（`endAt ?? startAt + durationMs ?? startAt`）的跨度；过滤不改变轮次耗时 | `domain/filters.js` `computeRoundDurations` |
| 格式化 | 时长：`<1000ms → XXX ms`、`<60s → X.XX 秒`、`≥60s → X 分 XX 秒`；时间戳：本地时区 `YYYY-MM-DD HH:mm:ss.SSS`；偏移：`±mm:ss.SSS`；Token：`N tok`；吞吐量：`X.X tok/s`；相对时间：`刚刚` / `N 分钟前` / `N 小时前` / `N 天前` / `YYYY-MM-DD`；缺失统一 `—` | `domain/format.js` |
| 校验分级 | `errors` 阻断渲染并展示 `path: message`；`warnings` 容错（`summary` 超长 / 换行、`round` 跳号、`rounds` 与实际轮次不一致、调用时间落在会话外、`durationMs` 与时间戳不一致、`parentId` 非法降级）不阻断，顶部展示告警徽标 | `domain/validation.js` `validateTrajectory` / `loadTrajectory` |

### 3.5 可扩展点

- **新增调用类型 / 状态**：在 `Call.type` / `Call.status` 枚举、`tokens.css` 类型 / 状态色令牌、`TypeIcon` / `StatusBadge` 映射、`filters.js` 枚举白名单与 `validation.js` 枚举校验中同步扩展即可；泳道、筛选 chips、图例自动跟随。
- **后端接入真实轨迹**：只需将真实轨迹转换为 schema v1.0 的 Dataset JSON（或通过导入接口写入），前端校验、统计、排序、比例与展示逻辑无需改动；后端也可在不改变 `/api/v1/dataset` 契约的前提下替换 `dataset_service` 的数据来源。
- **更多视图**：`CallVM` 已包含时间戳、比例、深度、Token、错误、计时等完整视图字段，可在其上扩展瀑布图、火焰图、统计面板或导出能力；领域层纯函数可直接复用。
- **更多筛选维度**：`filterCalls` 的过滤条件可扩展模型 / 工具名、轮次范围、Token 阈值等；store getter 与 `FilterBar` 按同一模式接入。
- **持久化 / 部署**：前端不依赖 localStorage，数据统一经后端接口读写；生产态由 FastAPI 静态托管 `dist`，也可用 `ops/docker-compose.yml` 容器化运行。

---

## 4. 需求追溯

需求编号引用 `agent_trajectory/check/01-requirements.md`。

| 需求 ID | 需求 | 覆盖情况 |
|---------|------|----------|
| REQ-001 | 对话总运行时长 | 顶部统计栏「时长」胶囊首屏可见；`computeSessionSummary.totalDurationMs` 优先会话起止时间、缺失回退调用跨度；左栏会话项同源展示 |
| REQ-002 | 对话轮次 | 顶部统计栏「轮次」胶囊（调用 `round` 去重）；轮次分组标题「第 N 轮」 |
| REQ-003 | 全局统计概览 | 顶部统计栏调用数与状态细分（成功 / 失败 / 已取消 / 进行中）；会话摘要含 Token 合计与类型计数 |
| REQ-004 | 每次调用开始时间 | 列表行 `HH:mm:ss.SSS`（跨天含日期），悬停完整时间与相对偏移；详情「请求计时 · 开始时间」 |
| REQ-005 | 每次调用持续时长 | 列表行时长列、甘特条宽度、详情「总时长」；统一格式化，缺失显示 `—` |
| REQ-006 | 每次调用内容 / 摘要 | 列表行单行摘要（悬停全文）；详情「预览」纯文本 / JSON 与「原始内容」格式化 JSON |
| REQ-007 | 调用类型、状态与模型 / 工具名 | 四类型图标与颜色、四状态徽标与文案；列表名称与详情「模型 / 工具」展示 `name` |
| REQ-008 | 父子调用关系 | `buildCallTree` 构建父子树；列表缩进 + 连接线 + 折叠；详情父子调用可点击跳转 |
| REQ-009 | 错误信息展示 | 失败调用行内错误摘要；甘特条错误边框与警示点；详情错误警示块（`code` / `message` / `detail`） |
| REQ-010 | 时间先后关系可视化 | 顶部时间概览条 + 列表甘特条共享 `offsetRatio` / `widthRatio` 比例尺；按 `round↑ → startAt↑ → seq↑` 排序；并行调用各自成行 |
| REQ-011 | 轮次分组与时间刻度 | `RoundGroup` 按轮次分组，标题行展示轮次主题、轮次耗时与调用数；所有行甘特区列宽一致 |
| REQ-012 | 顶部时间概览条 | `TimelineOverview` 按 user / llm / tool / system 四泳道展示全部调用色块，悬停提示、点击选中、选中描边 |
| REQ-013 | 调用详情面板 | `CallDetailPanel` 三标签（概述 / 预览 / 原始内容）；概述含基础信息、请求计时五项、父子跳转、错误信息；原始内容可复制 |
| REQ-014 | 调用搜索与筛选 | 关键词搜索（id / name / summary / type）；类型与状态多选 chips；`匹配 N / 共 M 条` 计数；一键清除；无匹配空态 |
| REQ-015 | 工作区 / 会话列表与切换 | 左栏工作区分组（可折叠）与会话项（状态、元信息、相对时间、来源徽标、当前高亮）；点击切换并重置选中 / 搜索 / 筛选 / 折叠 |
| REQ-016 | 内置示例对话数据与演示入口 | `backend/data/samples/dataset.json`：2 工作区、3 会话（`sess-main` 3 轮 22 调用、`sess-error` 2 轮 10 调用、`sess-quick` 1 轮 5 调用）；默认打开即加载 `sess-main` 与首条调用 |
| REQ-017 | 自定义轨迹 JSON 导入 | 导入弹窗前端预检 + 后端边界校验；导入成功归入「本地导入」分组并自动选中；导入会话二次确认删除；内置示例只读 |
| REQ-018 | README 文档 | `agent_trajectory/README.md`：依赖说明、运行方式（开发 / 生产 / Docker / 测试）、使用说明、示例入口、数据格式、目录结构、常见问题 |
| REQ-019 | 运行截图或录屏 | 已提供 4 张基于最终构建运行后截取的截图：`deliverables/frontend/docs/screenshots/01-main-workspace.png`、`02-error-call-detail.png`、`03-raw-content-tab.png`、`04-preview-tab.png` |
| REQ-020 | 简要说明文档 | 本文 `deliverables/frontend/docs/DESIGN.md`：轨迹图包含的信息、设计思路、实现方式 |
| REQ-021 | 敏感信息脱敏与安全 | 示例数据仅使用 `sk-****`、`Bearer <REDACTED>` 占位符；前端纯文本插值、禁止 `v-html`；后端日志不记录请求体与轨迹原文；见 §5 检查记录 |
| REQ-022 | 清晰可读、便于分析 | 对齐参考图三栏布局与信息层次；浅色主题、紧凑密度、类型 / 状态色语义、等宽数字对齐、键盘与屏幕阅读器支持 |

---

## 5. 敏感信息检查记录

### 5.1 检查范围与约定

- 检查范围：`deliverables/` 下的示例数据、前端 / 后端源码、测试、运维配置，以及 `docs/` 文档（含本文件与 `trajectory-schema.md`、`README.md`）。
- 约定：任何可能承载凭据的字段仅允许使用占位符：
  - API Key 占位：`sk-****`
  - Authorization / 凭据占位：`Bearer <REDACTED>`
- 本仓库不需要任何真实凭据即可运行；示例数据全部为虚构对话。

### 5.2 检索方法与结果

检索关键词（不区分大小写）：`sk-`、`api_key`、`API_KEY`、`Authorization`、`Bearer`、`password`、`passwd`、`secret`。

```bash
# 在 deliverables/ 下检索（排除 node_modules、.venv、dist、__pycache__、缓存目录）
grep -rniE "sk-|api_key|authorization|bearer|password|passwd|secret" deliverables \
  --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=dist \
  --exclude-dir=__pycache__ --exclude-dir=.pytest_cache --exclude-dir=.ruff_cache
```

检索结果（2026-12-17 检查）：

| 位置 | 命中内容 | 判定 |
|------|----------|------|
| `backend/data/samples/dataset.json` | `"Authorization": "Bearer <REDACTED>"`（多处）、`"credentials": "Bearer <REDACTED>"`、`"note": "示例配置中的凭据已脱敏：sk-****"` | 均为占位符，合规 |
| `backend/tests/test_sample_dataset.py` | 正则断言 `sk-[A-Za-z0-9]{8,}` 与 `Bearer (?!<REDACTED>)[A-Za-z0-9._-]{8,}` 不得命中，并断言存在 `sk-****` 与 `Bearer <REDACTED>` | 测试断言，合规 |
| `backend/tests/test_main.py`、`test_import.py` | 测试夹具中的 `secret-marker`、`boom-secret-detail`、`TOP-SECRET`、`not-valid-json-secret-content` 等字面量，用于验证日志与错误响应不回显请求体 / 敏感内容 / 路径穿越 | 测试数据，非凭据，合规 |
| 前端源码 `src/` | 无真实 Key / Token；`http.js` 不记录请求体 / 响应体；`main.js` 错误处理器仅输出 `name` / `message` 摘要 | 合规 |
| `docs/DESIGN.md`、`docs/trajectory-schema.md`、`README.md` | 仅出现占位符 `sk-****`、`Bearer <REDACTED>` 及检索关键词本身 | 合规 |

结论：**未发现任何真实 API Key / Token / 密码 / Cookie 等敏感信息**；仓库运行与演示不依赖任何凭据。

### 5.3 后续维护要求

- 新增示例数据、测试夹具或文档时，凭据字段只能使用 `sk-****`、`Bearer <REDACTED>` 占位符，不得粘贴真实对话、真实凭据或内部地址。
- 运行截图 / 录屏须基于脱敏后的示例数据或自造脱敏数据截取；放入 `deliverables/frontend/docs/screenshots/` 后应按 §5.2 的检索方式复核（截图需人工目视确认画面中无凭据文本）。
- 导入的运行数据位于 `backend/data/imported/*.json`，已被 `.gitignore` 忽略，不得提交到版本库。
