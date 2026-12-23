# 架构类型决策（architecture-decision）

- 决策时间：2026-12-16
- 决策角色：架构师
- 用户指定技术栈：Python 后端 + JavaScript 前端
- 架构类型：**单体架构（monolith）**
- 决策依据：
  1. 项目为 Agent 对话轨迹可视化工具，功能聚焦、团队规模小、部署环境为本地/单机；
  2. 单体架构下 FastAPI 后端可同时提供 REST API 与前端构建产物静态托管，启动与演示成本最低；
  3. 需求与工作包（WP-001~WP-009）按模块内聚即可满足，无需独立部署与服务治理。
- 部署形态：
  - 开发态：后端 `uvicorn`（默认 `127.0.0.1:8000`）+ 前端 Vite Dev Server（默认 `127.0.0.1:5173`，`/api` 代理至后端）；
  - 生产/演示态：前端构建产物（`deliverables/frontend/dist/`）由 FastAPI 静态托管，单进程访问。
- 影响范围：设计文档（`design/`）、开发任务设计（`plans/DES-*.md`）、代码框架（`deliverables/backend/`、`deliverables/frontend/`、`deliverables/ops/`）。
