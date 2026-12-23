# 功能模块拆分清单（_module-split）

- 生成时间：2026-12-16
- 生成角色：架构师
- 划分方案：按业务域聚合（用户确认）
- 架构类型：单体架构（monolith）

## 1. 模块总览

| 模块标识 | 模块名称 | 覆盖工作包 | 主要技术层 | 优先级 |
|---------|---------|-----------|-----------|--------|
| `trajectory-data` | 轨迹数据管理 | WP-001、WP-002、WP-007 | 后端 FastAPI + 前端数据/领域层 | P0 |
| `trajectory-view` | 轨迹可视化 | WP-003、WP-004、WP-005、WP-006 | 前端 Vue 3（JavaScript） | P0 |
| `delivery-quality` | 交付与质量保障 | WP-008、WP-009 + 部署配置 | 测试 / 文档 / 运维 | P0 |

## 2. 业务功能 → 模块映射

| 功能ID | 业务功能 | 工作包 | 所属模块 |
|--------|---------|--------|---------|
| F-01 | 轨迹数据模型与示例数据集 | WP-001 | `trajectory-data` |
| F-02 | 数据加载、校验与统计计算 | WP-002 | `trajectory-data` |
| F-03 | 轨迹数据服务接口与存储 | WP-001/002/007（架构扩展） | `trajectory-data` |
| F-04 | 页面整体布局与全局统计栏 | WP-003 | `trajectory-view` |
| F-05 | 工作区与会话侧边栏 | WP-004 | `trajectory-view` |
| F-06 | 轨迹时间轴与调用列表主视图 | WP-005 | `trajectory-view` |
| F-07 | 调用详情面板 | WP-006 | `trajectory-view` |
| F-08 | 自定义轨迹导入与多会话管理 | WP-007 | `trajectory-data` |
| F-09 | 交付文档与演示素材 | WP-008 | `delivery-quality` |
| F-10 | 单元测试与数据准确性验证 | WP-009 | `delivery-quality` |

## 3. 模块职责与边界

### 3.1 `trajectory-data` 轨迹数据管理

- **职责**
  1. 定义轨迹数据模型 schema v1.0 与内置示例数据集（WP-001；因引入 Python 后端，示例数据文件存放于 `deliverables/backend/data/samples/dataset.json`，由 `GET /api/v1/dataset` 提供）。
  2. 后端 FastAPI 接口：健康检查、数据集读取、会话导入、会话删除；JSON 文件存储与原子写入（F-03、F-08）。
  3. 前端数据访问层（`src/api/*`）与领域计算层（`src/domain/*`）：数据校验、统计计算、调用视图模型、父子树、过滤、格式化（WP-002）。
- **边界（不包含）**
  - 不包含页面布局、可视化组件与交互渲染（归 `trajectory-view`）。
  - 不包含测试与交付文档（归 `delivery-quality`）。
- **关键产物**
  - 后端：`deliverables/backend/app/**`、`deliverables/backend/data/**`
  - 前端：`deliverables/frontend/src/api/**`、`deliverables/frontend/src/domain/**`、`deliverables/frontend/src/stores/trajectory.js`
  - 文档：`deliverables/frontend/docs/trajectory-schema.md`

### 3.2 `trajectory-view` 轨迹可视化

- **职责**
  1. 应用外壳与三栏布局、顶部统计栏、搜索框、全局状态展示（WP-003）。
  2. 工作区/会话侧边栏、会话切换与导入入口（WP-004）。
  3. 顶部时间概览条、按轮次分组的调用列表、共享时间刻度的甘特条、搜索筛选、父子折叠、选中联动（WP-005）。
  4. 调用详情面板：概述 / 预览 / 原始内容标签页、请求计时、父子跳转、错误展示、原始内容复制（WP-006）。
- **边界（不包含）**
  - 不直接调用后端 HTTP（统一经 `stores` / `api` 层）。
  - 不在组件内重复实现统计计算、比例计算、过滤算法（消费 `trajectory-data` 的 `domain` 输出）。
- **关键产物**
  - `deliverables/frontend/src/layouts/**`、`src/views/**`、`src/router/**`、`src/components/**`、`src/styles/**`

### 3.3 `delivery-quality` 交付与质量保障

- **职责**
  1. 单元测试与数据准确性验证：前端纯函数单测、核心交互测试、后端接口测试、验收清单、覆盖率报告（WP-009）。
  2. 交付文档与演示素材：README（运行方式/依赖说明/使用说明）、DESIGN.md（信息、设计思路、实现方式）、运行截图或录屏、敏感信息检查（WP-008）。
  3. 部署配置：`ops/` 下 Dockerfile、docker-compose.yml、.dockerignore。
- **边界（不包含）**
  - 不包含业务功能代码实现。
- **关键产物**
  - `deliverables/backend/tests/**`、`deliverables/frontend/tests/**`
  - `deliverables/frontend/README.md`、`deliverables/frontend/docs/**`
  - `deliverables/ops/**`

## 4. 模块依赖关系

```text
┌──────────────────────────┐
│     trajectory-view      │  Vue 组件 / 视图 / 路由 / 样式
└───────────┬──────────────┘
            │ 调用 store actions / domain 视图模型 / api 客户端
            ▼
┌──────────────────────────┐        HTTP /api/v1        ┌─────────────────────────┐
│     trajectory-data      │ ─────────────────────────► │ FastAPI 后端（同模块）   │
│ 前端 api/domain/stores    │ ◄───────────────────────── │ 接口 + JSON 文件存储     │
└──────────────────────────┘                            └─────────────────────────┘
            ▲
            │ 测试 / 文档 / 部署（横切）
┌───────────┴──────────────┐
│    delivery-quality      │
└──────────────────────────┘
```

- 依赖方向单向：`trajectory-view` → `trajectory-data`；`delivery-quality` 横切验证业务模块。
- 无循环依赖；模块间通过明确的 `domain` 函数签名与 `/api/v1` 契约交互。

## 5. 与工作包 / 开发任务（TASK）的对应

| TASK | 包含工作包 | 涉及模块 | 说明 |
|------|-----------|---------|------|
| TASK-001 Agent 对话轨迹可视化核心实现 | WP-001 ~ WP-006 | `trajectory-data`（WP-001、WP-002 + 后端健康检查/数据集读取/存储骨架）、`trajectory-view`（WP-003~WP-006） | 后端由架构决策新增：`GET /health`、`GET /dataset` 与存储服务归入本任务 |
| TASK-002 导入增强、验收测试与交付材料 | WP-009、WP-007、WP-008 | `delivery-quality`（WP-009、WP-008）、`trajectory-data`（WP-007 + 后端导入/删除接口） | `POST /sessions/import`、`DELETE /sessions/{session_id}` 归入本任务 |

> 说明：WP 编号沿用 PM 阶段拆分结果；引入 Python 后端后，F-03 作为架构扩展映射到 `trajectory-data`，后端接口按 TASK 归属拆分（读接口归 TASK-001，写接口归 TASK-002）。
