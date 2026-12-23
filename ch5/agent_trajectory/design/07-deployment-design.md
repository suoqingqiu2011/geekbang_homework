# 07 部署设计

- 项目：Agent Trajectory Visualizer（系统代号 `agent-trajectory`）
- 版本：v1.0
- 生成时间：2026-12-16
- 生成角色：架构师
- 关联决策：TD-01（单体架构）、TD-02（Python/FastAPI/Uvicorn）、TD-03（Vue 3/Vite）、TD-04（JSON 文件存储）、TD-08（安全策略）、TD-09（部署运维）、TD-12（配置方式）
- 关联文档：`02-system-architecture.md §3/§6`、`04-api-design.md §3`、`08-security-design.md`

本系统为本地单机工具，采用单体架构：同一套后端代码同时支撑「开发态双进程」与「生产/演示态单进程静态托管」，并额外提供多阶段 Docker 镜像与 docker-compose 编排作为可选的容器化交付形态。运行时不依赖任何外部中间件、数据库或 CDN 资源。

## 1. 运行模式

系统支持两种本地运行模式与一种可选的容器化运行形态，三者共享同一份后端代码与 `/api/v1` 接口契约。

### 1.1 开发态（双进程）

- 后端进程：FastAPI 应用由 Uvicorn 启动，监听 `http://127.0.0.1:8000`，开启 `--reload` 热重载。
- 前端进程：Vite Dev Server 监听 `http://127.0.0.1:5173`，`vite.config.js` 中配置 `server.proxy['/api'] → http://127.0.0.1:8000`。
- 请求链路：浏览器访问 `http://127.0.0.1:5173/`，页面与静态资源由 Vite 提供（支持 HMR）；前端代码始终以相对路径 `/api/v1/...` 发起请求，经 Vite 代理转发到后端 8000 端口。
- CORS：后端通过 `CORS_ORIGINS` 白名单允许 `http://127.0.0.1:5173`、`http://localhost:5173`，用于直连后端的调试场景。
- 适用场景：本地开发、断点调试、单元测试联调。

### 1.2 生产 / 演示态（单进程静态托管）

- 前端先执行 `npm run build`，产物输出到 `deliverables/frontend/dist/`（由 Vite 默认 `outDir` 决定）。
- 后端启动时检测 `FRONTEND_DIST_DIR`（默认 `../frontend/dist`，相对后端工作目录 `deliverables/backend` 解析）。目录存在时由 FastAPI 托管静态资源：
  - `GET /assets/*` 等静态文件直接返回对应文件；
  - 非 `/api/v1/*`、非静态文件的路径回退返回 `index.html`，由 Vue Router 接管（根路由 `/` 及 `/:pathMatch(.*)*` 重定向至 `/`）；
  - `/api/v1/*` 路由优先级高于静态回退，始终由接口层处理。
- 单进程单端口：仅启动 Uvicorn，监听 `http://127.0.0.1:8000`（默认值），前后端同源，无需 CORS。
- 适用场景：演示、评分、单命令本地运行。

### 1.3 容器化运行形态（可选）

- 通过 `deliverables/ops/Dockerfile` 多阶段构建镜像：Node 阶段构建前端 `dist`，Python slim 阶段运行后端并内置 `dist`。
- 通过 `deliverables/ops/docker-compose.yml` 编排，默认仅映射 `127.0.0.1:8000:8000`，并挂载导入数据卷持久化。
- 详见 §4 容器化设计。

### 1.4 运行模式对比

| 对比项 | 开发态（双进程） | 生产 / 演示态（单进程） | 容器化形态（单容器） |
|--------|------------------|--------------------------|----------------------|
| 适用场景 | 本地开发、调试、联调 | 演示、评分、本地单命令运行 | 可复现交付、隔离运行、跨机器演示 |
| 启动方式 | 后端 `uvicorn app.main:app --reload`；前端 `npm run dev` | 先 `npm run build`，再启动后端 `uvicorn app.main:app`（或 `docker compose up`） | `docker compose up --build` |
| 进程数 | 2（Uvicorn + Vite） | 1（Uvicorn） | 1（容器内 Uvicorn） |
| 后端端口 | 8000 | 8000 | 容器内 8000，宿主机映射 `127.0.0.1:8000` |
| 前端端口 | 5173（Vite Dev Server） | 8000（由后端托管） | 8000（由后端托管） |
| 访问地址 | `http://127.0.0.1:5173/` | `http://127.0.0.1:8000/` | `http://127.0.0.1:8000/` |
| 跨域 | `/api` 经 Vite 代理，同源访问；后端 CORS 白名单兜底 | 同源，无需 CORS | 同源，无需 CORS |
| 前端资源 | Vite 内存服务，支持 HMR | `frontend/dist/` 由 FastAPI 静态托管 | 镜像内 `/app/frontend/dist`，由 FastAPI 静态托管 |
| 数据目录 | `deliverables/backend/data/` | `deliverables/backend/data/` | 容器内 `/app/data/`，导入目录挂载宿主机卷 |
| 监听地址 | `127.0.0.1` | `127.0.0.1`（默认） | 容器内 `0.0.0.0`，宿主侧绑定 `127.0.0.1` |

> 说明：本地模式默认绑定 `127.0.0.1`（仅回环可访问）；容器内进程必须监听 `0.0.0.0` 才能接收来自宿主机的端口映射流量，但宿主侧通过 `127.0.0.1:8000:8000` 端口绑定保持仅本机可访问。两种地址的区别不得混淆。

---

## 2. 环境变量与配置

后端配置由 `app/core/config.py` 读取环境变量（支持读取本地 `.env` 文件，`.env` 不入库），所有变量均提供默认值，保证本地开箱可运行。

### 2.1 环境变量清单

| 变量名 | 说明 | 默认值 | 是否必需 | 使用位置 |
|--------|------|--------|----------|----------|
| `APP_HOST` | 服务监听地址 | `127.0.0.1` | 否（有默认值） | Uvicorn 启动配置 / 配置模块 |
| `APP_PORT` | 服务监听端口 | `8000` | 否（有默认值） | Uvicorn 启动配置 / 配置模块 |
| `DATA_DIR` | 数据根目录，包含只读的 `samples/` 与可写的 `imported/` | `./data` | 否（有默认值） | `config.py`、`storage_service.py`、`dataset_service.py` |
| `CORS_ORIGINS` | 允许跨域的前端源，逗号分隔 | `http://127.0.0.1:5173,http://localhost:5173` | 否（有默认值） | `main.py` 的 CORS 中间件 |
| `MAX_IMPORT_BYTES` | 导入请求体最大字节数 | `5242880`（5MB） | 否（有默认值） | 请求体大小限制中间件、`validation_service.py` |
| `FRONTEND_DIST_DIR` | 前端构建产物目录，相对后端工作目录解析 | `../frontend/dist` | 否（有默认值） | `main.py` 静态托管挂载 |
| `LOG_LEVEL` | 日志级别 | `INFO` | 否（有默认值） | 日志配置（`DEBUG`/`INFO`/`WARNING`/`ERROR`/`CRITICAL`） |

补充约束：

- `APP_PORT` 为 1~65535 的整数；`MAX_IMPORT_BYTES` 为正整数。
- `DATA_DIR` 相对后端运行目录（`deliverables/backend`）解析；当目录不可读或不可写时，读写接口返回 `STORAGE_ERROR`（500）。
- `FRONTEND_DIST_DIR` 指向的目录不存在时，后端跳过静态托管，仅提供 `/api/v1/*` 接口（可用于纯 API 调试），不影响后端启动。
- `CORS_ORIGINS` 仅开发态需要；生产/容器同源场景无需配置额外源。

### 2.2 `.env.example` 约定

- 后端目录提供 `deliverables/backend/.env.example`，内容与上表默认值一致，作为配置模板：

```dotenv
APP_HOST=127.0.0.1
APP_PORT=8000
DATA_DIR=./data
CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173
MAX_IMPORT_BYTES=5242880
FRONTEND_DIST_DIR=../frontend/dist
LOG_LEVEL=INFO
```

- `.env` 用于本地覆盖默认配置，**严禁提交到版本库**（由 `.gitignore` 忽略）；仅 `.env.example` 入库。
- 严禁在环境变量、`.env`、代码中硬编码任何 API Key、Token、密码等敏感凭据；本项目运行不需要任何密钥。

### 2.3 前端配置约定

- 前端不读取任何环境变量（不使用 `.env`）。
- 开发代理在 `vite.config.js` 中固定指向 `http://127.0.0.1:8000`：

```js
// vite.config.js 关键片段
server: {
  host: '127.0.0.1',
  port: 5173,
  proxy: {
    '/api': {
      target: 'http://127.0.0.1:8000',
      changeOrigin: false,
    },
  },
}
```

- 前端 API 基地址统一为相对路径 `/api/v1`，开发态走代理、生产态同源，无需切换配置。
- 后端跨域白名单默认值与前端开发端口一致（`127.0.0.1:5173`、`localhost:5173`）；如修改 Vite 端口，需同步调整 `CORS_ORIGINS`。

---

## 3. 本地开发与生产运行

### 3.1 前置要求

| 组件 | 版本要求 | 说明 |
|------|----------|------|
| Python | 3.11+（开发环境实测 3.14.7） | 后端运行与测试 |
| Node.js | 20+（容器构建使用 `node:22-alpine`） | 前端开发、构建与测试 |
| npm | 随 Node.js 提供 | 前端依赖管理与脚本 |

### 3.2 后端启动（工作目录 `deliverables/backend`）

```powershell
# 进入后端目录
cd deliverables/backend

# 创建并激活虚拟环境（Windows PowerShell）
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 安装依赖（运行依赖）
pip install -r requirements.txt

# 安装开发/测试依赖（可选）
pip install -r requirements-dev.txt

# 开发态启动（热重载）
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 运行后端测试
python -m pytest

# 代码规范检查（ruff）
ruff check app tests
```

- 启动后可访问：
  - `GET http://127.0.0.1:8000/api/v1/health`（健康检查）
  - `GET http://127.0.0.1:8000/api/v1/dataset`（数据集）
  - `GET http://127.0.0.1:8000/docs`（FastAPI 自动接口文档，仅本地开发使用）
- 环境变量可通过本地 `.env` 或进程环境覆盖，详见 §2。

### 3.3 前端启动（工作目录 `deliverables/frontend`）

```powershell
# 进入前端目录
cd deliverables/frontend

# 安装依赖（干净环境可复现）
npm install

# 开发态启动（Vite Dev Server，127.0.0.1:5173）
npm run dev

# 单元测试
npm test

# 代码规范检查
npm run lint

# 生产构建（输出 dist/）
npm run build

# 本地预览生产构建产物（Vite preview，默认 4173 端口）
npm run preview
```

- 开发态访问 `http://127.0.0.1:5173/`，`/api/*` 由 Vite 代理至 `http://127.0.0.1:8000`，需先启动后端。
- 生产构建产物默认位于 `deliverables/frontend/dist/`。

### 3.4 生产模式运行（单进程）

```powershell
# 1) 构建前端
cd deliverables/frontend
npm install
npm run build

# 2) 启动后端并托管 dist（工作目录 deliverables/backend）
cd ../backend
pip install -r requirements.txt
$env:FRONTEND_DIST_DIR = "../frontend/dist"
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- 访问地址：`http://127.0.0.1:8000/`（前端页面）；`http://127.0.0.1:8000/api/v1/health`（健康检查）。
- `FRONTEND_DIST_DIR` 默认值即为 `../frontend/dist`，在默认目录结构与工作目录下可直接使用默认值启动。
- 任意非 `/api/v1/*` 路径（如 `/sessions/abc`）回退到 `index.html`，由前端路由处理。
- 如需清空导入数据，停止服务后删除 `deliverables/backend/data/imported/*.json`（保留 `.gitkeep`）即可；示例数据 `data/samples/dataset.json` 为只读，不应修改。

### 3.5 数据目录约定

| 路径 | 权限 | 说明 |
|------|------|------|
| `deliverables/backend/data/samples/dataset.json` | 只读 | 内置示例数据集（schema v1.0），随代码提交 |
| `deliverables/backend/data/imported/` | 可写 | 导入持久化目录，文件名由服务端 UUID 生成（`<uuid>.json`），运行数据不入库，仅保留 `.gitkeep` |
| `deliverables/backend/.env.example` | 只读模板 | 配置样例，`.env` 不入库 |

---

## 4. 容器化设计

运维产物位于 `deliverables/ops/`：`Dockerfile`、`docker-compose.yml`、`.dockerignore`。构建上下文为 `deliverables/`（`build.context: ..`），因此 Dockerfile 中的 `COPY` 路径均相对 `deliverables/`。

### 4.1 镜像设计（多阶段构建）

- **stage1（前端构建）**：基础镜像 `node:22-alpine`，工作目录 `/web`；复制 `frontend/package*.json` 后执行 `npm ci`（使用 `package-lock.json` 保证可复现），再复制前端源码，执行 `npm run build` 产出 `dist`。
- **stage2（后端运行）**：基础镜像 `python:3.12-slim`；设置 `PYTHONDONTWRITEBYTECODE=1`、`PYTHONUNBUFFERED=1`；创建非 root 用户 `appuser`；复制 `backend/requirements.txt` 并 `pip install --no-cache-dir`；复制 `backend/app` 与 `backend/data/samples`；从 stage1 复制 `dist` 到 `/app/frontend/dist`；设置 `FRONTEND_DIST_DIR=/app/frontend/dist`、`DATA_DIR=/app/data`；创建 `/app/data/imported` 并授权给 `appuser`；切换为 `USER appuser`；`EXPOSE 8000`；配置 `HEALTHCHECK`；启动命令使用 Uvicorn 监听 `0.0.0.0:8000`。

`deliverables/ops/Dockerfile` 参考内容：

```dockerfile
# ---------- stage 1: 构建前端 ----------
FROM node:22-alpine AS web-build
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---------- stage 2: 运行后端并内置前端 dist ----------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FRONTEND_DIST_DIR=/app/frontend/dist \
    DATA_DIR=/app/data \
    APP_HOST=0.0.0.0 \
    APP_PORT=8000 \
    LOG_LEVEL=INFO

WORKDIR /app

# 创建非 root 运行用户
RUN groupadd --system appuser && useradd --system --gid appuser --home-dir /app appuser

# 安装后端运行依赖
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# 复制后端应用、只读示例数据与前端构建产物
COPY backend/app /app/app
COPY backend/data/samples /app/data/samples
COPY --from=web-build /web/dist /app/frontend/dist

# 创建可写导入目录并授权
RUN mkdir -p /app/data/imported && chown -R appuser:appuser /app/data

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

要点说明：

- 容器内需监听 `0.0.0.0`（与本地默认 `127.0.0.1` 区分），否则宿主机端口映射无法访问到容器内服务；对外可达范围由 compose 的端口绑定控制。
- 镜像内不包含 `backend/data/imported` 的宿主机数据与 `.env`、测试代码、开发依赖；导入数据通过卷挂载持久化（见 §4.2）。
- 使用 `npm ci` 与 `requirements.txt` 固定版本，保证构建可复现（见 `08-security-design.md §6`）。
- `HEALTHCHECK` 使用 Python 标准库 `urllib.request` 请求 `/api/v1/health`，不额外安装 curl。

### 4.2 编排设计（docker-compose）

`deliverables/ops/docker-compose.yml` 参考内容：

```yaml
services:
  agent-trajectory-api:
    build:
      context: ..
      dockerfile: ops/Dockerfile
    image: agent-trajectory-api:1.0.0
    container_name: agent-trajectory-api
    ports:
      - "127.0.0.1:8000:8000"
    environment:
      APP_HOST: 0.0.0.0
      APP_PORT: "8000"
      DATA_DIR: /app/data
      FRONTEND_DIST_DIR: /app/frontend/dist
      CORS_ORIGINS: ""
      MAX_IMPORT_BYTES: "5242880"
      LOG_LEVEL: INFO
    volumes:
      - ../backend/data/imported:/app/data/imported
    restart: unless-stopped
    healthcheck:
      test:
        - CMD
        - python
        - -c
        - "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3).status == 200 else 1)"
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 10s
```

要点说明：

- `build.context: ..`、`dockerfile: ops/Dockerfile`：构建上下文为 `deliverables/`，Dockerfile 位于 `deliverables/ops/`。
- 端口映射 `127.0.0.1:8000:8000`：默认仅绑定宿主机回环地址，与本地默认 `127.0.0.1` 安全策略一致；若需在局域网演示，可显式改为 `8000:8000`（属于部署注意事项，见 `08-security-design.md §1`）。
- 卷挂载 `../backend/data/imported:/app/data/imported`：将导入数据持久化到宿主机，容器重建后导入会话不丢失；示例数据 `samples` 只读打包在镜像内。
- 环境变量与 §2 默认值语义一致；容器内同源运行，`CORS_ORIGINS` 置空即可。
- `restart: unless-stopped`：异常退出后自动重启，手动停止后不再拉起。
- compose 健康检查与镜像 `HEALTHCHECK` 一致，使用 `docker compose ps` 可查看健康状态。

### 4.3 `.dockerignore` 建议

`deliverables/ops/.dockerignore`（构建上下文为 `deliverables/`，路径相对 `deliverables/`）：

```gitignore
# 通用
**/.git
**/.gitignore
**/.env
**/.env.*
**/*.md

# 前端
frontend/node_modules
frontend/dist
frontend/.vite
frontend/coverage

# 后端
backend/.venv
backend/__pycache__
backend/**/__pycache__
backend/**/*.pyc
backend/.pytest_cache
backend/.ruff_cache
backend/.env
backend/.env.*
backend/tests
backend/data/imported/*.json

# 运维与文档
ops/README.md
sql
```

说明：`tests` 可选排除，减小构建上下文并避免将测试依赖带入镜像；`backend/data/imported/*.json` 必须排除，避免本地运行数据被打包进镜像。

### 4.4 构建与运行命令（工作目录 `deliverables/ops`）

```powershell
# 构建并启动
docker compose up --build -d

# 查看状态与健康情况
docker compose ps

# 查看日志
docker compose logs -f

# 停止并移除容器
docker compose down
```

- 访问地址：`http://127.0.0.1:8000/`。
- 导入数据落在宿主机 `deliverables/backend/data/imported/*.json`，删除导入会话时对应文件同步清理。

---

## 5. 健康检查与日志

### 5.1 健康检查接口

- 路径：`GET /api/v1/health`
- 成功响应：HTTP 200，`Content-Type: application/json`，返回服务名称与版本等基础信息（详情以 `04-api-design.md §3` 为准）：

```json
{
  "status": "ok",
  "service": "agent-trajectory-api",
  "version": "1.0.0"
}
```

- 健康检查不读取数据集、不访问可写目录，仅反映进程存活与路由可用；用于本地排查、Docker `HEALTHCHECK` 与 compose 健康检查。

### 5.2 Docker 与 compose 健康检查

| 位置 | 配置 | 说明 |
|------|------|------|
| `Dockerfile` | `HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD python -c "..."` | 用标准库 `urllib.request` 请求 `http://127.0.0.1:8000/api/v1/health`，HTTP 200 判定健康 |
| `docker-compose.yml` | `healthcheck.test` 与镜像保持一致，另含 `start_period: 10s`、`retries: 3` | `docker compose ps` 显示 `healthy`/`unhealthy` |

- `start-period=10s` 覆盖应用启动与静态资源挂载时间；`retries=3` 容忍短暂抖动。
- `docker inspect --format='{{.State.Health.Status}}' agent-trajectory-api` 可查询健康状态。

### 5.3 日志设计

- 日志输出到标准输出/标准错误（stdout/stderr），由 Uvicorn 与容器运行时统一收集，不写本地日志文件；容器通过 `docker compose logs -f` 查看。
- 日志类型：
  - Uvicorn access log：记录方法、路径、状态码、耗时（默认关闭 `--no-access-log` 未启用，保持开启）；
  - 应用日志：通过 Python `logging` 输出关键业务事件（启动配置摘要、数据加载完成、导入成功/失败、删除成功/失败、未预期异常兜底）。
- 日志级别由 `LOG_LEVEL` 控制（默认 `INFO`）；`DEBUG` 仅用于本地排查，不用于演示与容器默认值。
- 日志内容约束（详见 `08-security-design.md §5`）：
  - 不输出请求体原文、导入文件内容、`raw`/`preview` 等轨迹原始内容；
  - 不输出任何 Token、API Key、Authorization 头；
  - 异常日志不包含完整堆栈到响应体，堆栈仅可记录到服务端 stderr 且只保留必要摘要信息。
- 示例日志（示意）：

```text
INFO  app.core.config    配置加载完成: host=127.0.0.1 port=8000 data_dir=./data max_import_bytes=5242880
INFO  app.services.storage_service  数据集加载完成: sample_sessions=3 imported_files=1 total_sessions=4
INFO  app.api.v1.routes.trajectory  导入成功: import_id=8f1c... imported_sessions=1
ERROR app.core.errors    请求处理异常: code=INTERNAL_ERROR path=/api/v1/sessions/import
```

### 5.4 本地排查建议

| 现象 | 可能原因 | 排查与处理 |
|------|----------|-----------|
| 后端启动报端口占用 | 8000 端口被其他进程占用 | 更换 `APP_PORT` 与启动端口，或结束占用进程：`netstat -ano \| findstr :8000` 后按 PID 终止 |
| 前端请求 `/api/v1/*` 失败（404/网络错误） | 后端未启动，或 Vite 代理目标不一致 | 确认后端监听 `127.0.0.1:8000`；确认 `vite.config.js` 代理 target 为 `http://127.0.0.1:8000` |
| 浏览器报 CORS 错误 | 前端使用了非默认端口，但未同步 `CORS_ORIGINS` | 在 `.env` 或环境中补充实际前端源；确认未使用 `*` |
| 访问 `http://127.0.0.1:8000/` 返回 404 或仅 API 可用 | `FRONTEND_DIST_DIR` 目录不存在（未执行 `npm run build` 或路径不对） | 在 `deliverables/frontend` 执行 `npm run build`；确认 `FRONTEND_DIST_DIR` 相对 `deliverables/backend` 指向 `../frontend/dist`；后端会跳过静态托管并继续提供 API |
| 刷新非根路径（如 `/sessions/x`）404 | 静态托管 SPA 回退未生效 | 确认请求未落在 `/api/*` 且 dist 中存在 `index.html`；确认使用单进程生产模式 |
| 导入报 `STORAGE_ERROR` | `DATA_DIR` 不可读/不可写，或 `data/samples/dataset.json` 损坏 | 检查目录权限与文件是否存在；容器内确认 `/app/data/imported` 已授权给 `appuser` |
| 导入报 `PAYLOAD_TOO_LARGE` | 文件超过 `MAX_IMPORT_BYTES`（默认 5MB） | 减小文件或（谨慎）调整 `MAX_IMPORT_BYTES`，同时保持前端预检与后端一致 |
| 容器 `unhealthy` | 容器内进程未监听 `0.0.0.0`，或健康检查 URL/端口不一致 | 确认 `APP_HOST=0.0.0.0`、`APP_PORT=8000`；`docker compose logs` 查看启动错误 |
| 容器重建后导入数据丢失 | 未挂载导入卷 | 确认 compose 中 `../backend/data/imported:/app/data/imported` 卷挂载存在 |

---

## 6. 运维产物清单

| 产物路径 | 说明 | 归属 |
|----------|------|------|
| `deliverables/ops/Dockerfile` | 多阶段构建镜像：Node 构建前端 dist → Python slim 运行后端并内置 dist，非 root 用户，`EXPOSE 8000`，内置 `HEALTHCHECK` | TASK-002（WP-008 / 运维） |
| `deliverables/ops/docker-compose.yml` | 单服务编排：`build.context: ..`、`dockerfile: ops/Dockerfile`、端口 `127.0.0.1:8000:8000`、环境变量、导入数据卷挂载、`restart: unless-stopped`、健康检查 | TASK-002（WP-008 / 运维） |
| `deliverables/ops/.dockerignore` | 构建上下文排除项：`node_modules`、`dist`、`__pycache__`、`.venv`、`tests`（可选）、`.env*`、`data/imported/*.json` 等 | TASK-002（WP-008 / 运维） |
| `deliverables/backend/.env.example` | 后端配置模板（7 个环境变量默认值）；`.env` 不入库 | TASK-002（WP-008 / 运维，配置项与 TASK-001 共用） |
| `deliverables/backend/requirements.txt` | 后端运行依赖声明（版本区间，见 `08-security-design.md §6`） | TASK-001 建立，TASK-002 维护 |
| `deliverables/backend/requirements-dev.txt` | 后端开发/测试依赖（pytest、httpx、ruff 等） | TASK-001 建立，TASK-002 维护 |
| `deliverables/sql/README.md` | 说明本项目无数据库、无 SQL（JSON 文件存储），不放置任何 SQL 脚本 | TASK-002（WP-008 / 运维） |

补充说明：

- 运行数据目录 `deliverables/backend/data/imported/` 不纳入版本库（仅保留 `.gitkeep`）。
- CI/CD 流水线（如自动执行 `python -m pytest`、`npm test`、`npm run lint`、`npm run build`、镜像构建）非本次交付必需项。本设计预留扩展方向：后续可按 `§3` 中的可复现命令接入任意 CI 平台，复用同一套环境变量与产物路径，无需改动业务代码。
- 运维产物与业务代码解耦：修改镜像或编排不影响 `deliverables/backend/app` 与 `deliverables/frontend/src`。
