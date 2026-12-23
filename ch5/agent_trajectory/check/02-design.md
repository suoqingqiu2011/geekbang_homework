# 设计审查检查单 (Design Review Checklist)

- 项目/模块：Agent Trajectory Visualizer（Agent 对话轨迹可视化工具）
- 生成时间：2026-12-16
- 生成角色：架构师（阶段3）
- 设计文档来源：`design/_design-context.md`、`design/_module-split.md`、`design/_technical-decisions.md`、`design/01-tech-stack.md`、`design/02-system-architecture.md`、`design/03-database-design.md`、`design/04-api-design.md`、`design/05-frontend-design.md`、`design/07-deployment-design.md`、`design/08-security-design.md`；任务设计 `plans/DES-001-*.md`、`plans/DES-002-*.md`

> 说明：结论列在阶段4逐条核对后填写（待填 / ✅ / ❌）。

## 检查项

### 后端

| 编号 | 维度 | 检查项描述 | 设计依据(章节) | 验证方式 | 结论 | 备注 |
|------|------|-----------|---------------|---------|------|------|
| D-001 | 架构类型 | 是否采用单体架构：单个 FastAPI 服务承载全部后端接口，前端构建产物静态托管 | `_technical-decisions.md` TD-01/02；`02-system-architecture.md §1/§3` | 核对设计文档与目录 | ✅ | 见 04-review.md D-001
| D-002 | 架构分层 | 是否按「路由 → 服务 → 存储」分层（`api/v1/routes` → `services` → `data`），公共配置/错误处理位于 `core/` | `02-system-architecture.md §2/§5` | 检查包结构 | ✅ | 见 04-review.md D-002
| D-003 | 模块职责 | `trajectory-data` 后端服务是否只承担读取/合并/导入边界校验/删除/静态托管，不在后端计算 SessionSummary/CallVM | `_module-split.md §3.1`；`_technical-decisions.md` TD-06 | 审查服务方法 | ✅ | 见 04-review.md D-003
| D-004 | 接口签名 | `GET /api/v1/health` 返回 `{status:"ok", service:"agent-trajectory-api", version:"1.0.0"}` | `04-api-design.md §3` | 核对响应 | ✅ | 见 04-review.md D-004
| D-005 | 接口签名 | `GET /api/v1/dataset` 返回 Dataset（schemaVersion/generatedAt/workspaces/sessions），每个 session 含派生 `source`（sample/imported） | `04-api-design.md §4`；`03-database-design.md §5` | 核对响应 JSON | ✅ | 见 04-review.md D-005
| D-006 | 接口签名 | `POST /api/v1/sessions/import` 请求体为 Dataset JSON，成功 201 返回 `{importId, importedCount, importedSessionIds, importedWorkspaceIds}` | `04-api-design.md §5`；`DES-002 §3` | 核对路由与响应 | ✅ | 见 04-review.md D-006
| D-007 | 接口签名 | `DELETE /api/v1/sessions/{session_id}` 成功 200 返回 `{deleted: true, sessionId}`；示例会话 403 `READONLY_SESSION`；不存在 404 `SESSION_NOT_FOUND` | `04-api-design.md §6`；`DES-002 §3` | 核对路由与分支 | ✅ | 见 04-review.md D-007
| D-008 | 错误处理 | 统一错误体 `{"error":{"code","message","details"?}}`；9 个错误码齐全（INVALID_JSON 400、READONLY_SESSION 403、SESSION_NOT_FOUND 404、NOT_FOUND 404、DUPLICATE_SESSION_ID 409、PAYLOAD_TOO_LARGE 413、VALIDATION_ERROR 422、STORAGE_ERROR 500、INTERNAL_ERROR 500）；请求体 >5MB 返回 413 | `04-api-design.md §1/§7`；`02-system-architecture.md §6` | 核对异常处理器 + 接口测试 | ✅ | 见 04-review.md D-008
| D-009 | 数据模型 | Entity JSON schema v1.0 字段、类型、必填、约束与 WP-001 一致（Dataset/Workspace/Session/Round/Call/ErrorInfo/TokenUsage/Timing 及枚举） | `03-database-design.md §3`；`DES-001 §4` | 核对 schemas 与示例数据 | ✅ | 见 04-review.md D-009
| D-010 | 数据校验 | 导入边界校验顺序与规则：大小 413 → JSON 400 → 结构/引用 422/409（必填、枚举、workspaceId 引用、session id 重复、error 必填、endTime ≥ startTime）；details 含 path/message 且上限 50 条 | `04-api-design.md §5.2`；`03-database-design.md §6` | 核对校验服务 + 测试 | ✅ | 见 04-review.md D-010
| D-011 | 数据存储 | JSON 文件存储：`data/samples/dataset.json` 只读；`data/imported/<uuid>.json` 可写；合并读取与 `source` 派生；无 SQL/数据库 | `03-database-design.md §1/§2/§7` | 核对 storage_service 与 data 目录 | ✅ | 见 04-review.md D-011
| D-012 | 约束边界 | 并发与原子性：`threading.Lock` 串行化写入 + 临时文件 + `os.replace`；失败不落地；删除后空导入文件清理；损坏文件返回 `STORAGE_ERROR` | `03-database-design.md §7`；`DES-002 §4` | 核对实现 + 并发/失败测试 | ✅ | 见 04-review.md D-012
| D-013 | 业务流程 | 页面初始化：读取示例 + 导入 → 合并附加 source；读取失败返回 500 `STORAGE_ERROR`，不返回 200 残缺数据 | `02-system-architecture.md §4.1`；`04-api-design.md §4` | 核对代码分支 | ✅ | 见 04-review.md D-013
| D-014 | 业务流程 | 导入：失败分支（400/409/413/422/500）不写入、不改动现有数据；成功分支原子写入并返回 201 | `02-system-architecture.md §4.2`；`04-api-design.md §5` | 核对代码分支 + 测试 | ✅ | 见 04-review.md D-014
| D-015 | 业务流程 | 删除：示例会话 403、不存在 404、导入会话成功移除并清理空文件 | `02-system-architecture.md §4.3`；`04-api-design.md §6` | 核对代码分支 + 测试 | ✅ | 见 04-review.md D-015
| D-016 | 约束边界 | 服务默认绑定 `127.0.0.1`；CORS 白名单来自配置（默认仅本地 Vite 源）；`MAX_IMPORT_BYTES` 默认 5242880；错误不泄漏堆栈 | `_technical-decisions.md` TD-08/12；`08-security-design.md §4/§5` | 核对 config 与中间件 | ✅ | 见 04-review.md D-016
| D-017 | 安全 | 示例数据脱敏（`sk-****`、`Bearer <REDACTED>`）；日志不输出请求体原文/Token；`.env` 不入库且无硬编码凭据 | `08-security-design.md §2/§5`；`03-database-design.md §9` | 检索 + 代码检查 | ✅ | 见 04-review.md D-017
| D-018 | 安全 | 静态托管：仅暴露 `frontend/dist`，SPA 回退到 `index.html`；`session_id` 不用于构造文件路径（导入文件名服务端 UUID） | `08-security-design.md §4`；`07-deployment-design.md §1` | 代码检查 | ✅ | 见 04-review.md D-018
| D-019 | 部署 | Dockerfile 多阶段（Node 构建 dist → python:3.12-slim）、非 root 用户、EXPOSE 8000、HEALTHCHECK `/api/v1/health`；compose 挂载 imported 卷、端口仅绑定 127.0.0.1 | `07-deployment-design.md §4`；`DES-002 §9` | 核对 ops 文件 | ✅ | 见 04-review.md D-019
| D-020 | 部署配置 | 7 个环境变量默认值与 `.env.example` 一致；`requirements.txt` / `package.json` 完整；无 SQL 文件（`sql/README.md` 说明） | `07-deployment-design.md §2/§6`；`01-tech-stack.md §8` | 核对配置文件 | ✅ | 见 04-review.md D-020

### 前端

| 编号 | 维度 | 检查项描述 | 设计依据(章节) | 验证方式 | 结论 | 备注 |
|------|------|-----------|---------------|---------|------|------|
| F-001 | 页面结构 | `TrajectoryWorkspaceView` + `AppShell` 实现三栏布局；首屏可见总运行时长与轮次；加载/空/校验错误态齐全 | `05-frontend-design.md §4/§6`；`DES-001 §5` | 核对页面与组件 | ✅ | 见 04-review.md F-001
| F-002 | 路由 | `/` 指向主工作台，catch-all 重定向 `/`；history 模式，生产 SPA 回退 | `05-frontend-design.md §2` | 核对 `router/index.js` | ✅ | 见 04-review.md F-002
| F-003 | 组件划分 | 侧边栏（SidebarPanel/WorkspaceGroup/SessionItem/ImportDialog）、主区（TopStatsBar/TimelineOverview/FilterBar/RoundGroup/CallRow/EmptyState）、详情（CallDetailPanel/DetailTabs/OverviewTab/PreviewTab/RawTab）、公共组件均按设计实现 | `05-frontend-design.md §4`；`DES-001 §5`、`DES-002 §5` | 核对 `components/` | ✅ | 见 04-review.md F-003
| F-004 | 状态管理 | `useTrajectoryStore` state/getters/actions 与设计一致；默认主示例会话 + 首条调用；切换会话重置选中/搜索/筛选/折叠；筛选后选中保留规则 | `05-frontend-design.md §3` | 核对 `stores/trajectory.js` | ✅ | 见 04-review.md F-004
| F-005 | 接口对齐 | `src/api/http.js` 错误归一化为 `{status, code, message, details}`；`trajectoryApi.js` 对接 4 个接口（fetchDataset / importDataset / deleteSession / 健康检查可选）；导入 201 字段、删除 200 字段与 04 一致 | `05-frontend-design.md §5.1`；`04-api-design.md §8` | 核对 `api/` | ✅ | 见 04-review.md F-005
| F-006 | 领域计算 | `domain` 6 个模块函数齐全且语义正确：总时长/轮次/时长回退/排序/比例夹紧/父子树/过滤/格式化（含 `<1000ms`、`<60s`、`≥60s` 三档） | `05-frontend-design.md §5.2`；`03-database-design.md §6`；`DES-001 §8` | 核对函数 + 单元测试 | ✅ | 见 04-review.md F-006
| F-007 | 交互联动 | 点击行/概览色块选中同步列表、概览条、详情；父子折叠隐藏后代且不影响选中；搜索/类型/状态筛选与匹配计数、无匹配空态；切换会话联动刷新 | `05-frontend-design.md §6`；`DES-001 §8` | 核对交互实现 + 组件测试 | ✅ | 见 04-review.md F-007
| F-008 | 详情面板 | 概述/预览/原始内容三标签页；请求计时五项（开始时间、总时长、首 token 延迟、生成耗时、吞吐量）；Token、父子跳转、错误信息、复制原始内容；空值显示 "—" | `05-frontend-design.md §4`；`DES-001 §5` | 核对详情组件 | ✅ | 见 04-review.md F-008
| F-009 | 视觉规范 | 类型/状态颜色令牌正确；三栏宽度基线（左约 260px、右约 380px）；统计栏吸顶；文本对比度 ≥4.5:1；无外部 CDN 字体/图标/脚本 | `05-frontend-design.md §7`；`01-tech-stack.md §4` | 核对样式与构建产物 | ✅ | 见 04-review.md F-009
| F-010 | 响应式与可访问性 | ≥1280×720 三栏全显；≥1024px 可用；<1024 降级不重叠；aria-current/aria-selected、键盘操作、focus-visible、颜色非唯一区分 | `05-frontend-design.md §8` | 浏览器多分辨率检查 + 代码检查 | ✅ | 见 04-review.md F-010
| F-011 | 安全渲染 | 轨迹内容全部文本插值/`textContent`；无 `v-html`/`innerHTML`/`eval`；原始 JSON 通过 `JSON.stringify(..., null, 2)` 文本展示 | `05-frontend-design.md §9`；`08-security-design.md §4` | 代码检索 + 注入样例测试 | ✅ | 见 04-review.md F-011
| F-012 | 导入/删除交互 | 前端预检 `.json`/≤5MB/JSON 解析/validateTrajectory；错误明细前 10 条；导入中禁用操作；删除二次确认；失败不改动现有数据；`source==='imported'` 才可删除 | `05-frontend-design.md §6`；`DES-002 §5/§8` | 核对交互 + 组件测试 | ✅ | 见 04-review.md F-012

### 移动端（若有）

N/A - 本项目无移动端需求（`design/06-mobile-design.md` 不适用）。

### 设计与测试/交付文档

| 编号 | 维度 | 检查项描述 | 设计依据(章节) | 验证方式 | 结论 | 备注 |
|------|------|-----------|---------------|---------|------|------|
| Q-001 | 测试覆盖 | 后端 pytest 覆盖 health/dataset/import/delete 成功与失败分支；前端 Vitest 覆盖 WP-002 纯函数与核心交互；行覆盖 ≥80%、分支 ≥70% | `01-tech-stack.md §6`；`DES-002 §5` | 核对测试目录与覆盖率报告 | ✅ | 见 04-review.md Q-001
| Q-002 | 数据准确性 | 对照 `requirements/q5.md` 基本要求 1~5 与示例数据逐项核验（总时长、轮次、逐调用开始时间/时长/摘要、先后关系） | `DES-002 §8`；`check/01-rules-extracted.md` | 核对验收清单 + 运行验证 | ✅ | 见 04-review.md Q-002
| Q-003 | 交付文档 | README 含依赖说明/运行方式/使用说明且命令可复现；DESIGN.md 覆盖信息、设计思路、实现方式；≥2 张截图或 1 段录屏；敏感信息检查通过 | `DES-002 §8`；`08-security-design.md §7` | 文档检查 + 命令复现 | ✅ | 见 04-review.md Q-003
