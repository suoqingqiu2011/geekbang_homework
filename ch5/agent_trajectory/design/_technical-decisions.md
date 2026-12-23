# 技术决策清单（_technical-decisions）

- 生成时间：2026-12-16
- 生成角色：架构师
- 决策依据：用户明确要求「Python 后端 + JavaScript 前端」；架构类型、后端框架、前端框架、存储方案、模块划分已由用户通过交互确认。

## 决策汇总

| 决策ID | 类别 | 决策项 | 结论 | 状态 |
|--------|------|--------|------|------|
| TD-01 | 架构形态 | 系统架构 | 单体架构（monolith） | ✅ 已确认 |
| TD-02 | 技术选型 | 后端语言与框架 | Python 3.11+ / FastAPI / Uvicorn / Pydantic v2 | ✅ 已确认 |
| TD-03 | 技术选型 | 前端语言与框架 | JavaScript（ES2022+，不使用 TypeScript）/ Vue 3 / Vite / Vue Router / Pinia | ✅ 已确认 |
| TD-04 | 技术选型 | 数据存储 | JSON 文件存储（samples 只读 + imported 可写），无关系型数据库 | ✅ 已确认 |
| TD-05 | 技术选型 | API 风格 | RESTful JSON，前缀 `/api/v1`，统一错误体 | ✅ 已确认 |
| TD-06 | 架构决策 | 前后端职责边界 | 后端：存储/读取/边界校验/删除/静态托管；前端：业务校验、统计计算、视图渲染、交互 | ✅ 已确认 |
| TD-07 | 架构决策 | 模块划分 | 按业务域聚合 3 模块（`trajectory-data`、`trajectory-view`、`delivery-quality`） | ✅ 已确认 |
| TD-08 | 安全认证 | 认证与安全策略 | 本地无认证、默认绑定 127.0.0.1、CORS 白名单、导入 ≤5MB、纯文本渲染 | ✅ 已确认 |
| TD-09 | 部署运维 | 运行与部署方式 | 开发双进程 + 生产静态托管；Docker 多阶段构建 | ✅ 已确认 |
| TD-10 | 质量 | 测试与代码规范 | pytest/httpx/ruff；Vitest/@vue/test-utils/ESLint；覆盖率 ≥80%/70% | ✅ 已确认 |
| TD-11 | 命名规范 | 包/组件/API/字段命名 | Python snake_case；JSON camelCase；Vue PascalCase；API 复数 kebab-case | ✅ 已确认 |
| TD-12 | 部署运维 | 配置方式 | 环境变量 + `.env.example`；无硬编码凭据；`.env` 与导入数据不入库 | ✅ 已确认 |

---

## TD-01 架构形态：单体架构

- **背景**：项目为本地运行的 Agent 对话轨迹可视化工具，功能聚焦（数据读取/校验/展示/导入），单机单用户。
- **备选**：单体架构 / 微服务架构。
- **决策**：单体架构。单个 FastAPI 应用承载全部后端接口与存储访问；前端为独立 SPA，生产构建产物由 FastAPI 静态托管；开发态前后端分离启动（Vite 代理 `/api`）。
- **影响**：
  - 设计文档不生成 `_application-architecture.md`（仅微服务需要），不生成 `06-mobile-design.md`。
  - 服务端口默认 `8000`（后端）与 `5173`（前端开发）。
  - 无需注册中心、网关、配置中心。

## TD-02 后端：Python + FastAPI

- **背景**：用户要求 Python 后端；团队熟悉 FastAPI（异步、Pydantic 校验、OpenAPI 自动文档）。
- **决策**：
  - 运行环境：Python 3.11+（开发环境实测 3.14.7）。
  - Web 框架：FastAPI；ASGI 服务器：Uvicorn。
  - 数据模型与校验：Pydantic v2（`BaseModel`，`ConfigDict(populate_by_name=True)` 等按需）。
  - 测试：pytest + FastAPI `TestClient`（httpx）。
  - 代码规范：ruff（lint + format 检查）。
- **影响**：后端代码位于 `deliverables/backend/app/`；依赖声明在 `requirements.txt`（运行）与 `requirements-dev.txt`（开发/测试）；配置通过环境变量（TD-12）。

## TD-03 前端：JavaScript + Vue 3 + Vite

- **背景**：用户要求 JavaScript 前端；不使用 TypeScript（降低构建与上手成本）。
- **决策**：
  - 语言：JavaScript（ES2022+），组件内使用 `<script setup>`。
  - 框架：Vue 3（Composition API）；构建：Vite；路由：Vue Router 4；状态：Pinia。
  - 样式：原生 CSS + CSS 变量设计令牌（不引入 Element Plus 等重型 UI 库，便于精确对齐参考图）。
  - HTTP：原生 `fetch` 封装（`src/api/http.js`），不引入 axios。
  - 图标：本地内联 SVG 组件（不引用图标字体/CDN）。
  - 测试：Vitest + @vue/test-utils + jsdom；Lint：ESLint（扁平配置）。
- **影响**：
  - 不使用 `tsconfig.json`；脚手架需提供 `eslint.config.js`、`vite.config.js`（`server.proxy['/api'] → http://127.0.0.1:8000`）。
  - 组件文件使用 `.vue` + `.js`（不使用 `.ts`）。
  - 视觉规范见 `05-frontend-design.md §7`。

## TD-04 数据存储：JSON 文件（无数据库）

- **背景**：数据量小（示例数据集 KB~MB 级），需"易于运行"、无外部中间件依赖；PM 也定义为本地静态数据工具。
- **决策**：
  - 内置示例：`deliverables/backend/data/samples/dataset.json`（只读，schema v1.0，随代码提交）。
  - 导入数据：`deliverables/backend/data/imported/<import_id>.json`（服务端生成 UUID 文件名；`data/imported/` 运行数据不入库，仅保留 `.gitkeep`）。
  - 读取：`GET /api/v1/dataset` 合并示例与全部导入文件，按 `id` 去重（冲突在导入阶段已拦截），为每个会话附加派生字段 `source`（`sample` / `imported`）。
  - 写入：进程内 `threading.Lock` 串行化 + 临时文件 + `os.replace` 原子替换；写入前完成 JSON 序列化。
  - 不引入 SQLite / MySQL / Redis / Kafka 等中间件；`deliverables/sql/` 仅放说明文件（无 SQL）。
- **影响**：
  - `03-database-design.md` 以"数据存储设计"形式描述文件结构、实体字段、派生字段、一致性与生命周期。
  - 导入持久化由后端负责（不再使用浏览器 localStorage，修正 WP-007 原方案）。

## TD-05 API 风格：RESTful + 统一错误体

- **决策**：
  - 路径前缀 `/api/v1`；资源使用复数名词：`/dataset`、`/sessions/import`、`/sessions/{session_id}`。
  - 成功响应：直接返回资源 JSON（HTTP 2xx），不额外包壳。
  - 错误响应：HTTP 4xx/5xx + `{ "error": { "code": "...", "message": "...", "details": [ { "path": "...", "message": "..." } ] } }`；`details` 可选（校验类错误必填）。
  - JSON 字段统一 camelCase，与前端 schema v1.0 一致。
  - 接口清单与详细定义见 `04-api-design.md`。
- **错误码**：`INVALID_JSON`(400)、`SESSION_NOT_FOUND`(404)、`NOT_FOUND`(404)、`READONLY_SESSION`(403)、`DUPLICATE_SESSION_ID`(409)、`PAYLOAD_TOO_LARGE`(413)、`VALIDATION_ERROR`(422)、`STORAGE_ERROR`(500)、`INTERNAL_ERROR`(500)。

## TD-06 前后端职责边界

- **后端**（`trajectory-data` 后端部分）：
  - 读取/合并 JSON 数据集并返回；
  - 导入边界校验：JSON 可解析、请求体 ≤5MB、顶层结构（schemaVersion/workspaces/sessions）、会话/工作区必填字段结构检查、session id 与 workspace id 引用完整性、重复 session id 检查；
  - 原子持久化、删除导入会话（禁止删除内置示例）；
  - 健康检查、静态资源托管、CORS、统一异常处理、请求日志（不记录敏感内容）。
- **前端**（保持 PM 计划）：
  - WP-002：对接口返回的数据执行业务校验与统计计算（`domain/*` 纯函数），生成 `SessionSummary`、`CallVM`、父子树、过滤结果与格式化输出；
  - WP-003~WP-006：渲染、交互、状态管理、视觉规范；
  - WP-007：导入交互（文件选择/拖拽、前端大小/类型预检、错误展示、删除确认）。
- **约定**：后端返回原始字段 + 派生 `source`；前端 `validateTrajectory` 不把 `source` 当作错误字段（允许附加属性）。后端不计算 `SessionSummary`/`CallVM`（避免两套计算口径）。

## TD-07 模块划分

见 `_module-split.md`。按业务域聚合：`trajectory-data`、`trajectory-view`、`delivery-quality`。模块名与标识在全部设计文档中必须一致。

## TD-08 安全策略

- 本地单机工具：无登录/鉴权；服务默认仅监听 `127.0.0.1`。
- CORS：仅允许配置的前端开发源（默认 `http://127.0.0.1:5173`、`http://localhost:5173`），生产同源无需 CORS。
- 导入：仅 JSON、≤5MB（`MAX_IMPORT_BYTES`）、结构校验；文件名由服务端 UUID 生成，不使用用户输入拼路径。
- 前端：所有轨迹内容使用文本插值 / `textContent` 渲染，禁止 `v-html`/`innerHTML`；原始 JSON 通过格式化文本展示。
- 敏感信息：示例数据使用占位符脱敏；日志不输出原始请求体与 token；配置不含硬编码密钥。
- 详见 `08-security-design.md`。

## TD-09 部署运维

- 开发态：后端 `uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`；前端 `npm run dev`（5173，`/api` 代理 8000）。
- 生产/演示态：`npm run build` 生成 `frontend/dist/`；FastAPI 在存在 `FRONTEND_DIST_DIR` 时挂载静态资源（`/` 返回 `index.html`，SPA 回退）。
- 容器化：`deliverables/ops/Dockerfile` 多阶段构建（Node 构建前端 → Python slim 运行后端并内置 `dist`）；`docker-compose.yml` 暴露 `8000:8000`，挂载 `backend/data/imported` 卷以持久化导入数据。
- 环境变量：`APP_HOST`、`APP_PORT`、`DATA_DIR`、`CORS_ORIGINS`、`MAX_IMPORT_BYTES`、`FRONTEND_DIST_DIR`、`LOG_LEVEL`；`.env.example` 提供默认值，`.env` 不入库。
- 详见 `07-deployment-design.md`。

## TD-10 测试与规范

- 后端：pytest（`backend/tests/`），用 `TestClient` 测接口；`ruff check app tests`。
- 前端：Vitest + @vue/test-utils + jsdom（`frontend/tests/` 或 `src/__tests__/`，由脚手架约定统一为 `frontend/tests/`）；`npm run lint`（ESLint）、`npm run build`（Vite 构建验证）。
- 覆盖率目标：数据计算层/后端服务层行覆盖率 ≥80%，分支覆盖率 ≥70%（软门禁）。
- 命令统一：后端 `python -m pytest`；前端 `npm test` / `npm run coverage`。

## TD-11 命名规范

- **后端**：模块/函数/变量 `snake_case`；类 `PascalCase`；常量 `UPPER_SNAKE_CASE`；包结构 `app.api.v1.routes`、`app.schemas`、`app.services`、`app.core`。
- **前端**：组件文件 `PascalCase.vue`；组合式函数 `useXxx`；store `useTrajectoryStore`；普通 JS 文件 `camelCase.js`；CSS 变量 `--color-*`、`--space-*`、`--font-*`。
- **API**：资源路径复数 kebab-case；路径参数 `{session_id}`（snake_case）；JSON 字段 camelCase。
- **数据文件**：示例 `data/samples/dataset.json`；导入 `<uuid>.json`。

## TD-12 配置方式

- 后端使用环境变量（可读取 `.env`，但不提交 `.env`）；默认值保证"开箱即跑"：
  - `APP_HOST=127.0.0.1`
  - `APP_PORT=8000`
  - `DATA_DIR=./data`
  - `CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173`
  - `MAX_IMPORT_BYTES=5242880`
  - `FRONTEND_DIST_DIR=../frontend/dist`
  - `LOG_LEVEL=INFO`
- 前端开发代理固定指向 `http://127.0.0.1:8000`（`vite.config.js`）；生产同源无需配置。
- 不硬编码任何 API Key / Token；示例数据仅使用占位符。
