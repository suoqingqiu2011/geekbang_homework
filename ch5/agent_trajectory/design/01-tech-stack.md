# 01 技术栈选型

> 项目：Agent Trajectory Visualizer（系统代号 `agent-trajectory`，版本 v1.0）
> 依据：`_design-context.md`、`_module-split.md`、`_technical-decisions.md`（TD-01 ~ TD-12）、`requirements/q5.md`
> 说明：本文档选型与 `_technical-decisions.md` 完全一致；版本号给出兼容区间，最终以 `deliverables/backend/requirements.txt`、`deliverables/backend/requirements-dev.txt` 与 `deliverables/frontend/package-lock.json` 锁定版本为准。

## 1. 选型原则

| 原则 | 说明 | 对应决策 |
|------|------|---------|
| 贴合用户约束 | 后端使用 Python，前端使用 JavaScript（ES2022+，不使用 TypeScript）；架构为单体（monolith），不拆分微服务 | TD-01、TD-02、TD-03 |
| 轻量、无中间件 | 数据量小（KB~MB 级）、单机单用户，采用 JSON 文件存储，不引入数据库与消息队列 | TD-04 |
| 离线可运行 | 运行时不依赖外部 CDN / 网络资源；图标使用本地内联 SVG，样式使用原生 CSS | TD-03、TD-08 |
| 职责清晰 | 后端只做存储、读取、边界校验、删除与静态托管；业务校验、统计计算、视图模型、过滤与格式化由前端领域层纯函数完成 | TD-06 |
| 易于测试 | 后端接口可用 `TestClient` 直接测试；前端领域函数为纯函数，可用 Vitest 单测 | TD-10 |
| 易于运行与交付 | 开发态双进程启动，生产态前端产物由 FastAPI 静态托管，提供多阶段 Dockerfile | TD-09 |
| 版本可复现 | 依赖声明区间 + 锁文件（`requirements.txt` / `package-lock.json`），环境变量通过 `.env.example` 说明 | TD-12 |

## 2. 总体技术栈

| 层次 | 技术 | 版本 | 用途 |
|------|------|------|------|
| 前端 | JavaScript（ES2022+） | ES2022+ | 前端开发语言，明确不使用 TypeScript |
| 前端 | Vue 3（Composition API，`<script setup>`） | `^3.5` | 页面与组件框架 |
| 前端 | Vite | `^6` | 开发服务器、构建打包、`/api` 代理 |
| 前端 | Vue Router | `^4.5` | 前端路由（`/` 主工作台 + 兜底重定向） |
| 前端 | Pinia | `^2.3` | 全局状态管理（`useTrajectoryStore`） |
| 前端 | 原生 CSS + CSS 变量 | CSS3 / 自定义属性 | 样式与设计令牌，不引入 UI 组件库 |
| 前端 | 原生 `fetch` + 内联 SVG | 浏览器标准能力 | HTTP 请求封装与图标，不引入 axios 与图标字体/CDN |
| 后端 | Python | `>=3.11`（开发环境 3.14.7） | 后端开发语言与运行时 |
| 后端 | FastAPI | `>=0.115,<1.0` | Web 框架与依赖注入、OpenAPI 文档 |
| 后端 | Uvicorn（`uvicorn[standard]`） | `>=0.30,<1.0` | ASGI 服务器 |
| 后端 | Pydantic v2 | `>=2.7,<3` | 数据模型、请求体与结构校验、配置模型 |
| 后端 | pydantic-settings | `>=2.3,<3` | 环境变量 / `.env` 配置读取 |
| 存储 | JSON 文件（schema v1.0） | 数据 schema `1.0` | 内置示例只读数据 + 导入持久化数据，无关系型数据库、无 SQLite |
| 测试 | pytest + pytest-cov | `pytest>=8,<9`；`pytest-cov>=5,<7` | 后端单元测试与覆盖率 |
| 测试 | httpx | `>=0.27,<1.0` | FastAPI `TestClient` 底层 HTTP 客户端 |
| 测试 | Vitest + @vitest/coverage-v8 | `vitest ^3`；`@vitest/coverage-v8 ^3` | 前端单元测试与覆盖率 |
| 测试 | @vue/test-utils + jsdom | `^2.4`；`^26` | Vue 组件挂载与 DOM 环境模拟 |
| 质量 | ruff | `>=0.6,<1.0` | 后端 lint 与格式检查 |
| 质量 | ESLint（扁平配置，`eslint.config.js`） | `^9` | 前端 lint（含 Vue 规则） |
| 部署 | 开发态双进程 | Uvicorn 8000 + Vite 5173 | 本地开发与热更新 |
| 部署 | FastAPI 静态托管 | 生产 `frontend/dist/` | 生产/演示单进程同源服务 |
| 部署 | Docker 多阶段构建 + Docker Compose | Node 构建阶段 → Python slim 运行阶段 | 容器化交付与 `imported` 数据卷持久化 |

## 3. 后端技术栈（Python）

### 3.1 运行依赖（`deliverables/backend/requirements.txt`）

| 库名 | 版本区间 | 用途 |
|------|---------|------|
| fastapi | `>=0.115,<1.0` | 路由、参数解析、依赖注入、异常处理、OpenAPI 文档、静态资源挂载 |
| uvicorn[standard] | `>=0.30,<1.0` | ASGI 服务器（开发态 `--reload`，生产态直接运行） |
| pydantic | `>=2.7,<3` | 轨迹数据模型（Dataset / Workspace / Session / Call / ErrorInfo / TokenUsage / Timing）、请求体与边界校验 |
| pydantic-settings | `>=2.3,<3` | 读取环境变量与 `.env`，映射为配置对象（`APP_HOST`、`APP_PORT`、`DATA_DIR`、`CORS_ORIGINS`、`MAX_IMPORT_BYTES`、`FRONTEND_DIST_DIR`、`LOG_LEVEL`） |

### 3.2 开发依赖（`deliverables/backend/requirements-dev.txt`）

| 库名 | 版本区间 | 用途 |
|------|---------|------|
| pytest | `>=8,<9` | 后端测试框架 |
| pytest-cov | `>=5,<7` | 覆盖率统计（行 ≥80%、分支 ≥70%） |
| httpx | `>=0.27,<1.0` | 供 FastAPI `TestClient` 发起接口测试请求 |
| ruff | `>=0.6,<1.0` | 代码 lint 与格式检查 |

### 3.3 运行时与职责说明

- **Python 运行时**：要求 `>=3.11`，理由为 Pydantic v2 与 FastAPI 现代语法特性（`X | None`、内置泛型）可用；开发环境实测为 3.14.7，容器运行镜像使用 `python:3.12-slim`（同时满足 `>=3.11` 且生态兼容性稳定）。
- **FastAPI 职责**：
  - 承载 `/api/v1` 下 4 个端点：`GET /api/v1/health`、`GET /api/v1/dataset`、`POST /api/v1/sessions/import`、`DELETE /api/v1/sessions/{session_id}`（契约见 `04-api-design.md`）。
  - 统一异常处理与统一错误体 `{ "error": { "code", "message", "details" } }`（`INVALID_JSON`、`SESSION_NOT_FOUND`、`NOT_FOUND`、`READONLY_SESSION`、`DUPLICATE_SESSION_ID`、`PAYLOAD_TOO_LARGE`、`VALIDATION_ERROR`、`STORAGE_ERROR`、`INTERNAL_ERROR`）。
  - CORS 白名单（默认 `http://127.0.0.1:5173`、`http://localhost:5173`）；生产态挂载前端 `dist` 并提供 SPA 回退。
  - 不承担统计计算与视图模型计算（`SessionSummary` / `CallVM` 仅由前端领域层计算），避免两套计算口径。
- **Pydantic v2 职责**：
  - 定义 schema v1.0 的请求/响应模型，通过 `ConfigDict(populate_by_name=True)` 等按需配置保持字段 camelCase 与前端一致。
  - 执行导入边界校验：顶层结构（`schemaVersion` 固定 `"1.0"`、`generatedAt`、`workspaces`、`sessions`）、工作区与会话必填字段、枚举值（`Call.type` / `Call.status` / `Session.status`）、`Session.workspaceId` 引用完整性、时间格式与 `endTime >= startTime`、`Call.error` 在 `status=error` 时必填等。
  - 将校验错误映射为 `VALIDATION_ERROR`(422) 与 `details[].path` / `details[].message` 列表返回。
- **Uvicorn 职责**：开发态 `--reload`；生产态以单进程运行，配合存储层进程内锁保证并发写安全。

## 4. 前端技术栈（JavaScript）

### 4.1 语言约定

- 前端统一使用 **JavaScript（ES2022+）**，**不使用 TypeScript**：不创建 `tsconfig.json`，组件为 `.vue`（`<script setup>`，不写 `lang="ts"`），脚本为 `.js`，不引入 `.ts` / `.d.ts` / 类型声明包。
- 组件命名 `PascalCase.vue`，组合式函数 `useXxx`，普通模块 `camelCase.js`，CSS 变量 `--color-*`、`--space-*`、`--font-*`（见 TD-11）。
- 数据请求字段为 camelCase，与后端 JSON 一致，前端无需字段名转换层。

### 4.2 依赖清单（`deliverables/frontend/package.json`）

**运行时依赖**

| 库名 | 版本区间 | 用途 |
|------|---------|------|
| vue | `^3.5` | 组件框架（Composition API / `<script setup>`） |
| vue-router | `^4.5` | 路由：`/` → `TrajectoryWorkspaceView`；`/:pathMatch(.*)*` 兜底重定向至 `/` |
| pinia | `^2.3` | 全局状态 `useTrajectoryStore`（数据集、会话、选中调用、搜索筛选、加载与错误状态） |

**开发依赖**

| 库名 | 版本区间 | 用途 |
|------|---------|------|
| vite | `^6` | 开发服务器（5173，`/api` 代理到 `http://127.0.0.1:8000`）与生产构建 |
| @vitejs/plugin-vue | `^5.2` | Vite 的 Vue 单文件组件编译插件 |
| vitest | `^3` | 前端单元测试运行器 |
| @vitest/coverage-v8 | `^3` | 覆盖率统计（行 ≥80%、分支 ≥70%） |
| @vue/test-utils | `^2.4` | Vue 组件挂载与交互测试 |
| jsdom | `^26` | Vitest 的浏览器 DOM 模拟环境 |
| eslint | `^9` | lint（扁平配置 `eslint.config.js`） |
| @eslint/js | `^9` | ESLint 官方基础规则集 |
| eslint-plugin-vue | `^9.28` | Vue 单文件组件规则 |
| globals | `^15` | 浏览器/Node 全局变量定义（扁平配置使用） |

**浏览器原生能力（零依赖）**

| 能力 | 用途 | 说明 |
|------|------|------|
| 原生 `fetch` | HTTP 客户端 | 封装于 `src/api/http.js`：JSON 解析、统一错误体解析、超时/异常处理；`src/api/trajectoryApi.js` 暴露 `fetchDataset`、`importDataset`、`deleteSession` |
| 原生 CSS + CSS 变量 | 布局与视觉令牌 | `src/styles/**`，精确对齐参考图，无预处理器 |
| 内联 SVG | 图标（`TypeIcon.vue` 等） | 不引用图标字体、不加载外部 CDN |
| `File` / `FileReader` / 拖拽事件 | 导入交互预检 | 仅接受 `.json`、≤5MB 前端预检 |

### 4.3 为何不引入 UI 组件库

- **精确对齐参考图**：界面为三栏工作台、密集时间轴、共享刻度甘特条与自定义概览条，通用组件库的默认尺寸、间距与配色反而增加覆盖成本。
- **减少依赖体积**：原生 CSS + CSS 变量即可实现三栏布局、响应式与主题令牌，避免引入 Element Plus 等重型组件库及其主题体系。
- **减少构建与离线风险**：不依赖组件库的按需加载、字体或远程资源，保证运行时可离线（TD-08）。
- **可测试性**：样式与交互由本项目组件控制，测试不依赖第三方组件的内部结构。

### 4.4 为何不引入 axios

- 项目仅有 4 个同源 `/api/v1` 接口，原生 `fetch` 已覆盖 GET/POST/DELETE 与 JSON 处理需求。
- 统一错误体（`error.code` / `error.message` / `error.details`）与状态码映射在 `src/api/http.js` 中集中封装，逻辑可控且无需拦截器体系。
- 减少一个运行时依赖，降低依赖面与供应链风险；测试中可直接 mock `globalThis.fetch`。

## 5. 数据与存储

### 5.1 存储形态

- 采用 **JSON 文件存储（schema v1.0）**，**不引入关系型数据库、不引入 SQLite、无 SQL 脚本**；`deliverables/sql/README.md` 仅说明无数据库。
- 数据实体：`Dataset`（`schemaVersion`、`generatedAt`、`workspaces`、`sessions`）、`Workspace`、`Session`、`Round`、`Call`、`ErrorInfo`、`TokenUsage`、`Timing`；派生字段 `Session.source`（`sample` | `imported`）由 API 返回时附加，不写回原始文件。完整字段定义见 `03-database-design.md §3`。
- 持久化格式为 UTF-8 编码的 JSON 文本；示例数据与导入数据遵循同一 schema，导入文件只包含用户上传的数据集结构。

### 5.2 数据目录

| 路径（相对 `deliverables/backend/`） | 读写属性 | 内容与规则 |
|--------------------------------------|---------|-----------|
| `data/samples/dataset.json` | 只读（随代码提交） | 内置示例数据集：多工作区、多会话、多轮次、多类型调用、错误与父子关系；`source` 派生为 `sample`，禁止删除（尝试删除返回 `READONLY_SESSION` 403） |
| `data/imported/.gitkeep` | 占位文件（入库） | 保证目录存在；目录内运行数据不入库（`.gitignore` 忽略） |
| `data/imported/<uuid>.json` | 可写 | 导入数据持久化文件；文件名由服务端生成 UUID，不使用用户输入拼接路径；`source` 派生为 `imported` |

- `DATA_DIR` 环境变量默认 `./data`，服务端据此拼出 `samples/dataset.json` 与 `imported/`；缺失或损坏文件在读取时返回 `STORAGE_ERROR`(500)，不影响另一来源的数据读取。

### 5.3 写入与一致性

- 读取：`GET /api/v1/dataset` 读取示例数据集与 `imported/*.json` 全部文件，按 `Dataset` 结构合并 `workspaces` 与 `sessions`，为每个会话附加派生字段 `source`。
- 写入：导入时先完成 Pydantic 结构校验与重复会话 ID 检查（`DUPLICATE_SESSION_ID` 409），随后在进程内 `threading.Lock` 保护下，将完整 JSON 序列化写入同目录临时文件，再通过 `os.replace` 原子替换为目标文件；写入失败不改动现有数据。
- 删除：校验目标会话 `source == imported` 后移除对应导入文件内容；若导入文件已无会话则删除该文件；示例会话只读保护。
- 并发边界：服务按单进程（单 worker）运行，锁作用于进程内；不承诺多进程/多实例并发写（见 §9 风险 R-03）。

### 5.4 数据校验分工

| 环节 | 负责方 | 内容 |
|------|--------|------|
| 导入边界校验 | 后端（Pydantic + 服务层） | JSON 可解析、请求体 ≤5MB（`MAX_IMPORT_BYTES=5242880`）、schema 结构与必填字段、枚举值、时间格式、`workspaceId` 引用完整性、重复会话 ID |
| 业务校验与计算 | 前端领域层（WP-002） | `validateTrajectory` 完整校验（允许附加字段如 `source`）、`loadTrajectory`、`computeSessionSummary`、`buildCallViewModels`、`buildCallTree`、`filterCalls`、格式化函数 |

## 6. 测试与质量工具

### 6.1 工具清单

| 领域 | 工具 | 版本区间 | 用途 |
|------|------|---------|------|
| 后端测试 | pytest | `>=8,<9` | 测试用例组织与执行（`deliverables/backend/tests/`） |
| 后端接口测试 | httpx（经 FastAPI `TestClient`） | `>=0.27,<1.0` | 覆盖 4 个端点的成功/错误分支 |
| 后端覆盖率 | pytest-cov | `>=5,<7` | 行/分支覆盖率报告 |
| 后端规范 | ruff | `>=0.6,<1.0` | lint 与格式检查（配置在 `pyproject.toml`） |
| 前端测试 | Vitest | `^3` | 领域纯函数与组件测试（`deliverables/frontend/tests/`） |
| 前端组件测试 | @vue/test-utils | `^2.4` | 挂载组件、触发交互、断言渲染输出 |
| 前端 DOM 环境 | jsdom | `^26` | Vitest 的 `environment: 'jsdom'` |
| 前端覆盖率 | @vitest/coverage-v8 | `^3` | 行/分支覆盖率报告 |
| 前端规范 | ESLint + @eslint/js + eslint-plugin-vue | `eslint ^9`、`@eslint/js ^9`、`eslint-plugin-vue ^9.28` | 脚本与 `.vue` 文件 lint（扁平配置 `eslint.config.js`） |

### 6.2 覆盖率目标

| 范围 | 行覆盖率 | 分支覆盖率 | 说明 |
|------|---------|-----------|------|
| 后端服务层与接口层（`app/services/**`、`app/api/**`、`app/schemas/**`） | ≥80% | ≥70% | 软门禁：低于目标需在测试报告说明原因 |
| 前端领域计算层（`src/domain/**`）与 `src/api/**`、`src/stores/**` | ≥80% | ≥70% | 领域纯函数为核心数据准确性保障，重点覆盖 |
| 展示型组件（`AppShell`、`TimelineOverview`、`CallRow` 等） | 关键交互覆盖为主 | — | 覆盖选中联动、搜索筛选、折叠、标签页切换、导入/删除确认 |

### 6.3 命令约定

| 场景 | 命令（在对应目录执行） |
|------|----------------------|
| 后端测试 | `python -m pytest`（`deliverables/backend/`） |
| 后端覆盖率 | `python -m pytest --cov=app --cov-branch --cov-report=term-missing` |
| 后端 lint | `ruff check app tests` 与 `ruff format --check app tests` |
| 前端测试 | `npm test`（`deliverables/frontend/`，等价 `vitest run`） |
| 前端覆盖率 | `npm run coverage`（`vitest run --coverage`） |
| 前端 lint | `npm run lint`（`eslint .`） |
| 前端构建验证 | `npm run build`（`vite build`） |

- 命名与目录：后端测试位于 `deliverables/backend/tests/`，前端测试统一位于 `deliverables/frontend/tests/`（与 TD-10 一致）。

## 7. 部署与运维

### 7.1 开发态：双进程 + 代理

| 进程 | 命令 | 端口 | 说明 |
|------|------|------|------|
| 后端 | `uvicorn app.main:app --reload --host 127.0.0.1 --port 8000` | 8000 | 在 `deliverables/backend/` 下执行，绑定回环地址 |
| 前端 | `npm run dev` | 5173 | 在 `deliverables/frontend/` 下执行；`vite.config.js` 配置 `server.proxy['/api'] = 'http://127.0.0.1:8000'` |

- 浏览器访问 `http://127.0.0.1:5173`，`/api/v1/*` 请求由 Vite 代理转发至后端；后端 CORS 白名单默认允许 `http://127.0.0.1:5173`、`http://localhost:5173`。

### 7.2 生产 / 演示态：静态托管单进程

- 构建：`cd deliverables/frontend && npm run build`，产物输出到 `deliverables/frontend/dist/`。
- 启动：`uvicorn app.main:app --host 127.0.0.1 --port 8000`；当 `FRONTEND_DIST_DIR`（默认 `../frontend/dist`）存在时，FastAPI 挂载静态资源，`/` 返回 `index.html`，未知非 `/api` 路径回退到 `index.html` 以支持前端路由。
- 同源部署无需跨域配置；未构建前端时后端接口仍可独立工作（例如仅运行接口测试）。

### 7.3 容器化：Docker 多阶段构建

- 产物：`deliverables/ops/Dockerfile`、`deliverables/ops/docker-compose.yml`、`deliverables/ops/.dockerignore`。
- 多阶段流程：

| 阶段 | 基础镜像 | 动作 |
|------|---------|------|
| `frontend-builder` | `node:22-alpine` | 拷贝 `frontend/`，`npm ci` 后 `npm run build` 生成 `dist/` |
| `runtime` | `python:3.12-slim` | 拷贝 `backend/` 与上一阶段 `dist/`，`pip install --no-cache-dir -r requirements.txt`，以非 root 方式运行 `uvicorn app.main:app --host 0.0.0.0 --port 8000` |

- 端口与环境变量：容器内监听 `8000`，`docker-compose.yml` 映射 `8000:8000`；通过环境变量设置 `FRONTEND_DIST_DIR`、`DATA_DIR`、`APP_HOST`、`APP_PORT`、`CORS_ORIGINS`、`MAX_IMPORT_BYTES`、`LOG_LEVEL`。
- 数据持久化：`docker-compose.yml` 将 `backend/data/imported` 挂载为命名卷，容器重建后导入数据仍保留；示例数据随镜像内置且只读。
- 健康检查：容器健康检查调用 `GET /api/v1/health`；日志输出到标准输出，按 `LOG_LEVEL` 控制级别（不输出请求体与敏感内容）。
- 详细步骤见 `07-deployment-design.md`。

## 8. 版本约束与依赖管理

### 8.1 Python 依赖管理

- 使用标准库 `venv` 创建隔离环境，`pip` 安装依赖：

```bash
cd deliverables/backend
python -m venv .venv
# Windows: .venv\Scripts\activate ；macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt   # 开发与测试环境
```

- `requirements.txt` 仅包含运行依赖（fastapi、uvicorn[standard]、pydantic、pydantic-settings），`requirements-dev.txt` 包含测试与 lint 依赖（pytest、pytest-cov、httpx、ruff）。
- 声明方式为兼容区间（如 `fastapi>=0.115,<1.0`），不写 `latest` 或浮动版本；**最终以 `requirements.txt` 中实际安装并验证的版本为准**，交付时同步锁定版本，升级依赖需重新运行全部后端测试。
- `deliverables/backend/pyproject.toml` 仅用于 ruff 与 pytest 配置（行宽、目标 Python 版本、testpaths、覆盖率参数），不承担打包发布职责。
- `__pycache__/`、`.venv/`、`.pytest_cache/`、`.ruff_cache/`、`.coverage`、`.env` 均不入库。

### 8.2 Node / npm 依赖管理

- 要求 Node.js `>=20`（推荐 Node 22 LTS；当前开发环境 v24.19.0）；`package.json` 中通过 `engines` 字段声明。
- 依赖版本采用 caret 区间（如 `vue ^3.5`、`vite ^6`），**最终以 `package-lock.json` 锁定版本为准**；安装统一使用 `npm ci` 以保证可复现构建，新增/升级依赖后提交更新的 `package-lock.json`。
- 依赖分层：`dependencies` 仅 `vue`、`vue-router`、`pinia`；其余构建、测试、lint 工具均置于 `devDependencies`，不会打入运行产物（Vite 构建输出为静态文件）。
- 构建产物 `dist/`、`node_modules/` 不入库；不提交本地环境相关文件。

### 8.3 配置与密钥管理

- 后端配置以环境变量为唯一来源，使用 `pydantic-settings` 读取；仓库提供 `deliverables/backend/.env.example`，包含全部变量及默认值：`APP_HOST=127.0.0.1`、`APP_PORT=8000`、`DATA_DIR=./data`、`CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173`、`MAX_IMPORT_BYTES=5242880`、`FRONTEND_DIST_DIR=../frontend/dist`、`LOG_LEVEL=INFO`。
- 本地运行时复制 `.env.example` 为 `.env` 按需覆盖；`.env` 明确列入 `.gitignore`，不入库。
- 默认值保证"开箱即跑"，不配置 `.env` 时开发与生产默认命令均可启动。
- 前端开发代理地址固定在前端 `vite.config.js` 中（`http://127.0.0.1:8000`），不提供额外前端环境变量；生产态同源访问。
- 严禁硬编码 API Key / Token / 密钥；示例数据仅使用占位符脱敏；应用日志不输出原始请求体与 token。

### 8.4 版本升级策略

| 依赖类别 | 升级约束 |
|---------|---------|
| 后端运行依赖（fastapi / pydantic / uvicorn） | 仅在同一主版本内接受小版本升级（区间上限排除下一个主版本）；升级后必须通过 `python -m pytest` 与 `ruff check` |
| 前端框架与构建（vue / vite / @vitejs/plugin-vue / pinia / vue-router） | 保持区间内兼容组合（Vue 3.5 + Vite 6 + plugin-vue 5 + Pinia 2 + Router 4.5）；升级后必须通过 `npm run lint`、`npm test`、`npm run build` 三项 |
| 测试与质量工具 | 随锁文件固定，不频繁升级；升级需验证覆盖率报告正常生成 |

## 9. 技术风险与应对

| 编号 | 风险 | 影响 | 应对措施 |
|------|------|------|---------|
| R-01 | Python 3.14 较新，部分第三方轮子或工具链可能存在兼容性问题（开发环境实测 3.14.7） | 本地依赖安装失败或运行期异常 | ① 依赖仅选用纯 Python 或成熟轮子的库（FastAPI、Pydantic v2、Uvicorn），均已支持 Python 3.11+；② 容器运行镜像固定 `python:3.12-slim`，规避新版本兼容风险；③ 代码只使用 Python 3.11+ 稳定语法，不依赖 3.14 专有特性；④ 在 `pyproject.toml` 中设置 `target-version = "py311"`，确保代码在 3.11/3.12/3.14 下均可运行 |
| R-02 | 前端构建链依赖较多（Vite 6、plugin-vue 5、Vitest 3、jsdom 26），版本组合不匹配或 Node 版本过低会导致安装/构建失败 | 前端无法启动或无法构建交付产物 | ① `package.json` 声明 `engines.node >=20`；② 提交 `package-lock.json`，统一使用 `npm ci` 安装；③ 依赖版本采用任务确认的兼容组合（`vue ^3.5`、`vite ^6`、`@vitejs/plugin-vue ^5.2`、`pinia ^2.3`、`vitest ^3`、`jsdom ^26`）；④ 将 `npm run lint`、`npm test`、`npm run build` 作为交付前必跑项；⑤ 运行时不依赖 CDN，前端产物为纯静态文件 |
| R-03 | JSON 文件并发写：多个导入/删除请求同时到达，或未来以多 worker 方式启动 Uvicorn，可能导致文件覆盖或写入一半被读取 | 导入数据丢失或读取到不完整 JSON | ① 存储层使用进程内 `threading.Lock` 串行化所有写操作；② 采用"临时文件 + `os.replace` 原子替换"，读取方要么看到旧文件要么看到完整新文件；③ 写入前先完成整体序列化；④ 文档与启动命令明确单 worker 运行，不支持多进程并发写；⑤ 后端接口测试覆盖并发导入与写入失败场景（写入失败不改动现有数据） |
| R-04 | 导入文件体积过大或内容畸形（深层嵌套 JSON、超大字符串），造成解析耗时、内存占用或校验错误信息不清晰 | 接口响应变慢或前端报错不友好 | ① 请求体上限 `MAX_IMPORT_BYTES=5242880`（5MB），超限返回 `PAYLOAD_TOO_LARGE`(413)，前端预检提示；② Pydantic 校验失败统一映射为 `VALIDATION_ERROR`(422) 并返回 `details[].path` / `message`；③ 示例数据保持 KB~MB 量级，`GET /api/v1/dataset` 目标 1 秒内响应；④ 前端按纯文本渲染全部轨迹内容，不使用 `v-html` / `innerHTML`，避免恶意内容注入 |
| R-05 | 依赖供应链与离线运行风险：新增依赖或外部 CDN 资源导致离线环境下页面不可用，或引入不必要的依赖面 | 演示环境断网时页面空白、图标与字体缺失 | ① 不引入 UI 组件库、axios、图标字体与任何 CDN 资源；图标使用本地内联 SVG 组件，字体使用系统字体栈；② 锁定 `requirements.txt` 与 `package-lock.json`，不随意新增依赖；③ 交付前检查依赖清单，示例数据与日志中不得出现密钥或真实 Token |
| R-06 | 前后端两套校验口径不一致，导致后端接受的导入数据在前端校验失败或统计结果偏差 | 导入成功但页面无法展示或数据展示不一致 | ① 职责边界固定（TD-06）：后端只做边界结构校验，前端 `validateTrajectory` 做业务校验且允许附加字段（如 `source`）；② 数据结构统一采用 schema v1.0 + camelCase 字段；③ 后端接口测试与前端领域函数单测均使用同一份示例数据集夹具，覆盖校验边界与计算结果 |
