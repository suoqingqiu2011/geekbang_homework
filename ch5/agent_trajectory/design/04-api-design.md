# 04 API 设计

- 项目：Agent Trajectory Visualizer（系统代号 `agent-trajectory`）
- 后端服务：`agent-trajectory-api`，版本 `1.0.0`
- 文档版本：v1.0
- 生成时间：2026-12-16
- 生成角色：架构师
- 所属模块：`trajectory-data`
- 覆盖工作包：WP-001、WP-002、WP-007；覆盖功能：F-03、F-08
- 上游依据：`_design-context.md`、`_module-split.md`、`_technical-decisions.md`、`03-database-design.md`、`plans/TASK-001.md`、`plans/TASK-002.md`
- 关联文档：`02-system-architecture.md`（异常处理器与运行形态）、`05-frontend-design.md`（API 层与 Store 消费）、`08-security-design.md`（输入校验与日志安全）

---

## 1. 接口规范（通用约定）

本接口遵循 **TD-05**（RESTful JSON + 统一错误体）与 **TD-08**（本地安全策略）。

| 约定项 | 规则 |
|--------|------|
| Base URL | `/api/v1`（开发态后端 `http://127.0.0.1:8000/api/v1`，前端经 Vite `/api` 代理使用相对路径；生产态同源） |
| 协议与编码 | HTTP/1.1；请求与响应均为 `application/json; charset=utf-8`；JSON 文本 UTF-8 编码 |
| 字段命名 | JSON 字段统一 camelCase（如 `workspaceId`、`startTime`、`tokenUsage`）；路径参数使用 snake_case（`{session_id}`）；Python 内部使用 snake_case，模型层负责映射（TD-11） |
| 资源路径 | 复数名词、kebab-case：`/dataset`、`/sessions/import`、`/sessions/{session_id}` |
| 成功响应 | 直接返回资源 JSON，不额外包 `data`/`code`/`message` 外壳；成功状态码仅使用 `200 OK` 与 `201 Created`；**不使用 `204 No Content`**（删除成功返回 `200 OK` + JSON） |
| 错误响应 | 所有 4xx/5xx 使用统一错误体 `{ "error": { "code": "...", "message": "...", "details": [ { "path": "...", "message": "..." } ] } }`；`details` 仅校验类错误必填（`INVALID_JSON`、`PAYLOAD_TOO_LARGE`、`DUPLICATE_SESSION_ID`、`VALIDATION_ERROR`），其余错误省略或为空数组；字段说明见 §7 |
| 认证与鉴权 | 无登录、无 Token、无多角色权限模型；本地单机工具，服务默认仅监听 `127.0.0.1` |
| CORS | 仅允许白名单来源：环境变量 `CORS_ORIGINS` 配置，默认 `http://127.0.0.1:5173,http://localhost:5173`；允许方法 `GET`、`POST`、`DELETE`、`OPTIONS`；允许请求头 `Content-Type`、`Accept`；不使用通配 `*`；生产态前后端同源，无需额外跨域来源 |
| 请求体上限 | `MAX_IMPORT_BYTES` 默认 `5242880`（5MB），作用于 `POST /api/v1/sessions/import` 的请求体原始字节数；超限返回 `413 PAYLOAD_TOO_LARGE`；请求体大小在中间件层先于 JSON 解析判定 |
| 请求体格式 | 仅 `POST /api/v1/sessions/import` 接受 JSON 请求体；`GET` 与 `DELETE` 无请求体（`GET` 无查询参数） |
| 幂等性 | `GET /health`、`GET /dataset` 为安全且幂等（同存储状态下响应稳定）；`POST /sessions/import` 因会话 ID 全局唯一而非幂等（重复导入返回 409）；`DELETE` 采用非幂等语义（重复删除返回 404），详见 §6.5 |
| 时间与字段类型 | 时间字段为 ISO 8601 带时区偏移、毫秒精度字符串（如 `2026-12-15T09:30:00.000+08:00`）；数据实体字段与约束以 `03-database-design.md §3` 为准 |
| 未知路由 | `/api/v1` 下未匹配的路径由 FastAPI 404 异常处理器转换为 `404 NOT_FOUND` 统一错误体；生产态非 `/api` 路径可回退前端 SPA 入口，不返回错误 JSON |
| 日志与安全 | 日志只记录方法、路径、状态码、耗时等元信息，不记录请求体、`raw`/`preview` 原文或 Token；错误响应不暴露堆栈、绝对路径与内部 UUID 文件名 |

---

## 2. 接口清单

| 方法 | 路径 | 用途 | 成功状态码 | 归属 TASK | 所属模块 |
|------|------|------|-----------|-----------|---------|
| GET | `/api/v1/health` | 健康检查（存活探测） | 200 | TASK-001 | `trajectory-data` |
| GET | `/api/v1/dataset` | 获取合并后的轨迹数据集（内置示例 + 导入数据，会话含派生 `source`） | 200 | TASK-001 | `trajectory-data` |
| POST | `/api/v1/sessions/import` | 导入数据集 JSON（边界校验 + 原子持久化到 `data/imported/`） | 201 | TASK-002 | `trajectory-data` |
| DELETE | `/api/v1/sessions/{session_id}` | 删除导入会话（内置示例会话只读，返回 403） | 200 | TASK-002 | `trajectory-data` |

> 4 个端点均由 FastAPI 单体服务 `agent-trajectory-api` 提供，前缀 `/api/v1`；读接口归 TASK-001，写接口归 TASK-002（见 `_module-split.md §5`）。

---

## 3. 健康检查 GET /api/v1/health

- **用途**：存活探测与服务标识确认；供本地启动检查、容器 HEALTHCHECK、运维/脚本判断后端进程是否就绪。不读取任何数据文件，不依赖存储目录状态。
- **请求**：无路径参数、无查询参数、无请求体、无认证头。
- **成功响应**：`200 OK`，`Content-Type: application/json; charset=utf-8`

```json
{
  "status": "ok",
  "service": "agent-trajectory-api",
  "version": "1.0.0"
}
```

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `status` | string | 是 | 固定 `"ok"` | 服务存活状态 |
| `service` | string | 是 | 固定 `"agent-trajectory-api"` | 后端服务名 |
| `version` | string | 是 | 固定 `"1.0.0"` | 后端版本号 |

- **无鉴权说明**：本工具为本地单机应用，端点不要求任何认证；服务默认仅绑定 `127.0.0.1`，通过 CORS 白名单限制浏览器跨域来源（§1）。
- **错误**：正常路径不返回业务错误；若发生未预期异常由兜底处理器返回 `500 INTERNAL_ERROR`（统一错误体，不含堆栈）。

---

## 4. 获取轨迹数据集 GET /api/v1/dataset

- **用途**：返回合并后的完整数据集（内置示例 + 全部导入文件），供前端加载、校验、统计计算与渲染；会话附加 API 派生字段 `source`。
- **请求**：无路径参数、**无查询参数**、无请求体、无认证头。
- **成功响应**：`200 OK`，`Content-Type: application/json; charset=utf-8`

### 4.1 响应结构

响应为 Dataset JSON（字段完整定义见 `03-database-design.md §3`），其中 `sessions[]` 额外包含 API 派生字段 `source`：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `schemaVersion` | string | 是 | 固定 `"1.0"` |
| `generatedAt` | string | 是 | 数据集生成时间（ISO 8601 带时区、毫秒精度）；取内置示例文件的 `generatedAt`，不取当前系统时间 |
| `workspaces` | Workspace[] | 是 | 合并去重后的工作区列表（示例优先，其次按导入文件名字典序） |
| `sessions` | Session[] | 是 | 合并后的会话列表（示例在前、导入按文件名顺序），每项含原始字段 + 派生 `source` |
| `sessions[].source` | `"sample"` \| `"imported"` | 是（API 派生） | `sample`：来自 `data/samples/dataset.json`；`imported`：来自 `data/imported/*.json` |

- 合并规则、去重规则与 `source` 生成规则见 `03-database-design.md §2.3`、`§5.1`。
- 后端不返回 `SessionSummary`、`CallVM`、甘特比例等前端派生数据。

### 4.2 精简响应示例

以下示例为 1 个工作区、1 个会话、2 次调用（含 `error`、`tokenUsage`、`timing`、`preview`、`raw`、`rounds` 等字段），结构合法且字段齐全：

```json
{
  "schemaVersion": "1.0",
  "generatedAt": "2026-12-15T11:05:00.000+08:00",
  "workspaces": [
    { "id": "ws-demo", "name": "示例工作区" }
  ],
  "sessions": [
    {
      "id": "sess-demo",
      "workspaceId": "ws-demo",
      "title": "查询北京天气",
      "agent": "demo-agent",
      "model": "deepseek-chat",
      "status": "failed",
      "startTime": "2026-12-15T09:00:00.000+08:00",
      "endTime": "2026-12-15T09:00:03.500+08:00",
      "totalDurationMs": 3500,
      "rounds": [
        {
          "round": 1,
          "title": "查询天气",
          "startTime": "2026-12-15T09:00:00.000+08:00",
          "endTime": "2026-12-15T09:00:03.500+08:00",
          "callIds": ["call-llm-1", "call-tool-1"]
        }
      ],
      "calls": [
        {
          "id": "call-llm-1",
          "parentId": null,
          "round": 1,
          "turn": 1,
          "seq": 1,
          "type": "llm",
          "name": "deepseek-chat",
          "status": "success",
          "startTime": "2026-12-15T09:00:00.300+08:00",
          "endTime": "2026-12-15T09:00:02.800+08:00",
          "durationMs": 2500,
          "summary": "模型决定调用天气工具查询北京当日天气",
          "preview": "好的，我来帮你查询北京今天的天气。",
          "raw": {
            "request": {
              "model": "deepseek-chat",
              "messages": [
                { "role": "user", "content": "北京今天天气怎么样？" }
              ]
            },
            "response": {
              "content": "好的，我来帮你查询北京今天的天气。"
            }
          },
          "tokenUsage": { "input": 120, "output": 64, "total": 184 },
          "timing": {
            "timeToFirstTokenMs": 480,
            "generationMs": 2010,
            "throughputTokPerSec": 31.8
          }
        },
        {
          "id": "call-tool-1",
          "parentId": "call-llm-1",
          "round": 1,
          "turn": 2,
          "seq": 2,
          "type": "tool",
          "name": "get_weather",
          "status": "error",
          "startTime": "2026-12-15T09:00:02.900+08:00",
          "endTime": "2026-12-15T09:00:03.400+08:00",
          "durationMs": 500,
          "summary": "调用天气工具失败，返回超时错误",
          "preview": "{\"city\":\"Beijing\",\"error\":\"timeout\"}",
          "raw": {
            "tool": "get_weather",
            "arguments": { "city": "Beijing" },
            "error": "timeout"
          },
          "error": {
            "code": "TOOL_TIMEOUT",
            "message": "工具调用超时",
            "detail": "get_weather 在 500ms 内未返回结果"
          }
        }
      ],
      "source": "sample"
    }
  ]
}
```

- 示例自洽说明：`totalDurationMs = 3500` 等于会话 `endTime - startTime`；`call-llm-1` 时长 `2500ms = 02.800 - 00.300`；`call-tool-1` 时长 `500ms = 03.400 - 02.900`；`parentId = "call-llm-1"` 指向更早开始的同会话调用；全部调用落在会话时间范围内。

### 4.3 行为与错误

| 项 | 说明 |
|----|------|
| 合并来源 | 读取 `data/samples/dataset.json` 与 `data/imported/*.json` 并在进程内锁下合并；工作区按 `id` 去重（示例优先）；会话顺序为示例在前、导入按文件名字典序；会话附加 `source` |
| 无查询参数 | 不支持筛选、分页、排序等查询参数；全部过滤与统计由前端领域层完成（TD-06） |
| 幂等 | 无副作用；同一存储文件状态下多次调用返回相同内容 |
| `500 STORAGE_ERROR` | 示例文件缺失/不可读/损坏，任一导入文件不可读/JSON 损坏/结构非法，或数据目录不可访问；响应统一错误体，不返回部分数据，不崩溃，不修改任何文件 |
| `500 INTERNAL_ERROR` | 未预期异常兜底，不暴露堆栈与内部路径 |
| `404 NOT_FOUND` | 仅当请求了未定义的 API 路径时由框架 404 处理器返回，不适用于本端点正常路径 |

```json
{
  "error": {
    "code": "STORAGE_ERROR",
    "message": "轨迹数据存储读取失败"
  }
}
```

---

## 5. 导入轨迹 POST /api/v1/sessions/import

- **用途**：导入一份完整的 Dataset JSON，后端完成请求体大小、JSON 解析、结构与字段/枚举/error/时间校验、工作区引用覆盖与 `session.id` 去重后，将数据原子持久化为 `data/imported/<importId>.json`；导入数据在前端归入「本地导入」分组。
- **归属**：TASK-002（WP-007）。
- **请求**：无路径参数、无查询参数；`Content-Type: application/json`（UTF-8）；请求体为 Dataset JSON，完整结构见 `03-database-design.md §3`；请求体原始字节数 ≤ `MAX_IMPORT_BYTES`（默认 5MB = 5,242,880 字节）。

### 5.1 请求示例

精简但结构合法的 Dataset JSON（1 个工作区、1 个会话、1 次调用；`rounds` 与可选字段可省略）：

```json
{
  "schemaVersion": "1.0",
  "generatedAt": "2026-12-16T10:00:00.000+08:00",
  "workspaces": [
    { "id": "ws-import-1", "name": "导入工作区" }
  ],
  "sessions": [
    {
      "id": "sess-import-1",
      "workspaceId": "ws-import-1",
      "title": "导入示例：解释快速排序",
      "agent": "custom-agent",
      "model": "deepseek-chat",
      "status": "success",
      "startTime": "2026-12-16T09:00:00.000+08:00",
      "endTime": "2026-12-16T09:00:02.500+08:00",
      "totalDurationMs": 2500,
      "calls": [
        {
          "id": "import-call-1",
          "parentId": null,
          "round": 1,
          "seq": 1,
          "type": "llm",
          "name": "deepseek-chat",
          "status": "success",
          "startTime": "2026-12-16T09:00:00.100+08:00",
          "endTime": "2026-12-16T09:00:02.400+08:00",
          "durationMs": 2300,
          "summary": "用示例解释快速排序的基本思路"
        }
      ]
    }
  ]
}
```

请求体要求：

| 字段 | 要求 |
|------|------|
| 顶层结构 | 必须是 JSON 对象，包含 `schemaVersion`（固定 `"1.0"`）、`generatedAt`（ISO 8601 带时区、毫秒精度）、`workspaces`（非空数组）、`sessions`（非空数组） |
| `workspaces[]` | 每项包含非空字符串 `id`、`name`；请求内 `id` 唯一；允许与已有示例/导入数据的 workspace id 相同（复用已有工作区） |
| `sessions[]` | 每项包含必填字段 `id`、`workspaceId`、`title`、`agent`、`model`、`status`、`startTime`、`endTime`、`calls`；`status` 为 `Session.status` 枚举；`startTime`/`endTime` 可解析且 `endTime ≥ startTime` |
| `workspaceId` 引用 | 请求内 `workspaces` 必须覆盖其 `sessions` 引用的全部 `workspaceId`（每个被引用的 `workspaceId` 须出现在请求的 `workspaces[].id` 中） |
| `session.id` 唯一性 | 不得与现有示例/已导入会话重复，也不得在本次请求内重复；冲突返回 `409 DUPLICATE_SESSION_ID` |
| `sessions[].calls[]` | 非空数组；每项包含必填字段 `id`、`parentId`、`round`、`seq`、`type`、`name`、`status`、`startTime`、`summary` |
| 枚举 | `Call.type ∈ {user, llm, tool, system}`；`Call.status ∈ {success, error, cancelled, running}`；`Session.status ∈ {success, failed, cancelled, running}` |
| `error` | `status === "error"` 的调用必须提供 `error` 对象，且 `error.code`、`error.message` 为非空字符串 |
| 时间 | 所有提供的时间字段可解析为 ISO 8601 带时区、毫秒精度；会话与提供 `endTime` 的调用均满足 `endTime ≥ startTime` |
| 附加字段 | 不要求也不持久化 `source` 等前端派生字段；若请求中出现 `source` 等未知附加字段，服务端忽略且不写入落盘文件 |
| 可选字段类型 | `turn`、`endTime`、`durationMs`、`error`（非 error 状态时可选）、`tokenUsage`、`timing`、`preview`、`raw`、`rounds` 等若提供，按 Pydantic 模型做基础类型与取值范围校验；失败归入 `422 VALIDATION_ERROR` |

### 5.2 后端边界校验（按顺序）

请求体大小由中间件在解析前先行判定（与 `02-system-architecture.md §4.2`、`§6.4` 一致，避免将超大请求体读入内存）；通过大小限制后，服务层按以下顺序校验，任一阶段失败立即返回对应错误且不进入落盘：

| 顺序 | 阶段 | 校验内容 | 失败响应 | `details` |
|------|------|---------|---------|----------|
| 1 | 请求体大小（中间件） | 累计读取字节数（及 `Content-Length`）≤ `MAX_IMPORT_BYTES`（默认 5MB = 5,242,880 字节）；超限不继续读取完整请求体 | `413 PAYLOAD_TOO_LARGE` | 是：`[{ "path": "$", "message": "请求体大小超过 5242880 字节上限" }]` |
| 2 | JSON 可解析 | 请求体可 UTF-8 解码并成功解析为 JSON，且顶层为对象；空请求体、编码错误、语法错误均视为失败 | `400 INVALID_JSON` | 是：`[{ "path": "$", "message": "JSON 解析失败：<简要原因>" }]`（不回显原始请求体） |
| 3 | 顶层结构 | `schemaVersion === "1.0"`；`generatedAt` 为合法 ISO 8601 字符串；`workspaces`、`sessions` 均为非空数组 | `422 VALIDATION_ERROR` | 是：字段路径（如 `schemaVersion`、`workspaces`、`sessions`） |
| 4 | 工作区必填与唯一 | `workspaces` 每项为对象；`id`、`name` 为非空字符串；请求内 `workspace.id` 唯一 | `422 VALIDATION_ERROR` | 是：`workspaces[i].id`、`workspaces[i].name` 等 |
| 5 | 会话必填字段 | 每项为对象；`id`、`workspaceId`、`title`、`agent`、`model` 为非空字符串；`status` 为合法 `Session.status`；`startTime`、`endTime` 可解析为带时区的 ISO 8601 且 `endTime ≥ startTime`；`calls` 存在且为数组 | `422 VALIDATION_ERROR` | 是：`sessions[i].<field>` |
| 6 | 工作区引用覆盖 | 请求内 `workspaces[].id` 覆盖其 `sessions[].workspaceId` 引用的全部值（允许复用已有 workspace id） | `422 VALIDATION_ERROR` | 是：`sessions[i].workspaceId`（说明未在请求的 `workspaces` 中定义） |
| 7 | 会话 ID 去重 | `session.id` 与现有示例/已导入会话（在进程内锁内基于当前磁盘数据复核）及本次请求内其他 `session.id` 均不重复 | `409 DUPLICATE_SESSION_ID` | 是：每个冲突项的 `sessions[i].id` 与原因（与示例冲突 / 与已导入冲突 / 请求内重复） |
| 8 | 调用列表非空与必填字段 | `calls` 为非空数组；每项为对象；`id` 为非空字符串；`parentId` 字段存在且为字符串或 `null`；`round` 为 ≥1 整数；`seq` 为正整数 ≥1；`name` 为非空字符串；`summary` 为非空字符串；`startTime` 字段存在且为字符串；`type`、`status` 字段存在 | `422 VALIDATION_ERROR` | 是：`sessions[i].calls[j].<field>` |
| 9 | 枚举合法 | `Call.type ∈ {user, llm, tool, system}`；`Call.status ∈ {success, error, cancelled, running}`（`Session.status` 已在步骤 5 校验） | `422 VALIDATION_ERROR` | 是：`sessions[i].calls[j].type` / `status` |
| 10 | 错误信息必填 | `status === "error"` 时 `error` 必须存在且为对象，`error.code`、`error.message` 为非空字符串 | `422 VALIDATION_ERROR` | 是：`sessions[i].calls[j].error` / `error.code` / `error.message` |
| 11 | 调用时间可解析与顺序 | `call.startTime` 可解析为带时区的 ISO 8601；`call.endTime` 若提供须可解析且 `endTime ≥ startTime` | `422 VALIDATION_ERROR` | 是：`sessions[i].calls[j].startTime` / `endTime` |
| 12 | 可选字段基础类型 | `turn`、`durationMs`、`error`（非 error 状态若提供）、`tokenUsage`、`timing`、`preview`、`raw`、`rounds` 等若提供，须符合基础类型与取值约束（Pydantic 模型校验） | `422 VALIDATION_ERROR` | 是：对应字段路径 |
| 13 | 全部通过 | 进入落盘（§5.3） | — | — |

**校验职责与错误收集约定**：

- **错误收集与数量上限**：步骤 3~6 为第一批结构校验，服务端**收集该批全部字段级错误并一次性返回** `422 VALIDATION_ERROR`；步骤 8~12 为第二批调用校验，同样**收集该批全部字段级错误并一次性返回** `422 VALIDATION_ERROR`。每批响应的 `details` 均返回全部错误但**最多 50 条**；超过 50 条时仅返回前 50 条，并在 `error.message` 中注明「错误数量超过 50 条，仅返回前 50 条」。`details[]` 每项为 `{ "path": string, "message": string }`；`path` 采用点号与数组下标（顶层整体错误用 `"$"`，如 `schemaVersion`、`workspaces[0].id`、`sessions[1].calls[2].startTime`）。前端 `ImportDialog` 仅展示其中前 10 条并在超出时提示剩余数量。
- **顺序与短路**：严格按上表顺序执行并短路：步骤 1（413）→ 步骤 2（400）→ 步骤 3~6（422）→ 步骤 7（409）→ 步骤 8~12（422）→ 落盘。步骤 3~6 存在任何错误时直接返回 422，不进入去重与调用校验；步骤 3~6 通过后，步骤 7 在进程内锁内基于当前磁盘数据复核去重，存在冲突返回 409；步骤 7 通过后执行步骤 8~12。落盘前在锁内再次复核 `session.id` 去重结果，避免两次检查之间被并发导入抢占，复核或写入失败按 `500 STORAGE_ERROR` 处理。`DUPLICATE_SESSION_ID` 的 `details` 列出全部冲突项，最多 50 条（超出时在 `error.message` 注明）。
- **非后端强制项**：`call.id` 会话内唯一、`seq` 会话内唯一递增、`round` 连续编号、`parentId` 早于关系与成环、`summary` 超长/换行（warning）、`durationMs` 与时间戳一致性等业务规则由前端 `validateTrajectory`（WP-002）负责；前端在发起导入前会先执行 `validateTrajectory` 预检，避免明显业务错误进入后端持久化。后端边界校验不因 `durationMs` 与时间戳不一致而拒绝导入。
- **Pydantic 请求模型校验失败**：路由层的 `RequestValidationError` 由统一异常处理器转换为 `422 VALIDATION_ERROR`，`details[].path` 由错误 `loc` 转为字段路径，`message` 为可读说明。
- **失败不落盘**：任何 4xx 失败均不创建、不修改、不删除任何文件；现有示例与导入数据保持不变。

### 5.3 业务规则

| 规则 | 说明 |
|------|------|
| 归组 | 导入数据在前端统一归入「本地导入」分组（前端按 `Session.source === "imported"` 归组），不修改内置示例数据 |
| 持久化路径 | `data/imported/<importId>.json`；`importId` 为服务端生成的 UUID（v4，小写带连字符），文件内容为 Dataset JSON（`schemaVersion`、`generatedAt`、请求的 `workspaces` 与 `sessions` 原始字段）；不写入 `source` 与任何视图模型 |
| 原子写入 | 请求体解析与校验完成后，在进程内 `threading.Lock` 保护下完成：复核 `session.id` 重复 → 序列化完整 JSON → 写入同目录临时文件 `.tmp-<importId>.json` → 关闭后 `os.replace(tmp, <importId>.json)`；任一步失败清理临时文件并返回 `500 STORAGE_ERROR`，现有数据不变、不产生半成品文件 |
| 并发 | 锁作用于进程内，读取合并、导入写入、删除串行执行；服务按单进程单 worker 运行（TD-04、01 §5.3） |
| 文件命名安全 | 文件名仅由服务端 UUID 生成，不使用任何用户输入拼接路径 |
| 响应内容 | 返回服务端生成的 `importId`、导入会话数量、导入会话 ID 列表、导入工作区 ID 列表；不返回文件系统路径 |
| 成功语义 | 201 表示文件已原子落盘；前端随后重新请求 `GET /api/v1/dataset` 获取合并后的数据集并选中首个新导入会话 |

**处理流程**：

```text
POST /api/v1/sessions/import（Content-Type: application/json）
  │
  ├─ 请求体大小 > MAX_IMPORT_BYTES（默认 5MB） ─────────────► 413 PAYLOAD_TOO_LARGE
  │
  ├─ JSON 不可解析 / 空体 / 顶层非对象 ─────────────────────► 400 INVALID_JSON
  │
  ├─ schemaVersion / 顶层数组 / 工作区 / 会话 / 引用覆盖等
  │   结构校验存在错误 ─────────────────────────────────────► 422 VALIDATION_ERROR
  │                                                            （details 为全部错误，最多 50 条）
  ├─ 加锁：session.id 与示例、已导入、本次请求内重复 ───────► 409 DUPLICATE_SESSION_ID
  │
  ├─ 调用列表非空 / call 必填字段 / 枚举 / error 必填 / 时间
  │   等校验存在错误 ───────────────────────────────────────► 422 VALIDATION_ERROR
  │
  ├─ 序列化 → 写临时文件 → os.replace 原子替换
  │     └─ IO / 替换失败 → 清理临时文件 → 500 STORAGE_ERROR（既有数据不变）
  │
  └─ 201 Created { importId, importedCount, importedSessionIds, importedWorkspaceIds }
```

> 说明：上图中「结构校验」对应 §5.2 步骤 3~6，「调用校验」对应步骤 8~12；各批内部收集全部错误后一次性返回 422（最多 50 条）；步骤 7 去重命中返回 409；落盘前会在锁内再次复核 `session.id` 去重结果。

### 5.4 成功响应（201 Created）

```json
{
  "importId": "3f2b8c1e-6a4d-4f9b-9c2e-1a7d5e8b4c30",
  "importedCount": 1,
  "importedSessionIds": ["sess-import-1"],
  "importedWorkspaceIds": ["ws-import-1"]
}
```

| 字段 | 类型 | 必填 | 约束 | 说明 |
|------|------|------|------|------|
| `importId` | string | 是 | 服务端生成的 UUID（v4，小写带连字符）；对应导入文件名（不含 `.json`） | 本次导入批次标识 |
| `importedCount` | number | 是 | 非负整数；等于 `importedSessionIds.length` | 本次导入的会话数量 |
| `importedSessionIds` | string[] | 是 | 本次请求 `sessions[].id` 列表，保持请求顺序，去重后与请求一一对应 | 导入的会话 ID 列表；前端依赖该字段选中首个新导入会话（`importedSessionIds[0]`）并展示导入结果 |
| `importedWorkspaceIds` | string[] | 是 | 本次请求 `workspaces[].id` 列表，按请求顺序去重 | 导入请求涉及的工作区 ID 列表 |

> 字段名必须严格保持为 `importId`、`importedCount`、`importedSessionIds`、`importedWorkspaceIds`；前端强依赖 `importedSessionIds`。

### 5.5 错误列表

| HTTP 状态码 | `error.code` | 场景 | `details` |
|------------|--------------|------|-----------|
| 400 | `INVALID_JSON` | 请求体为空、非合法 UTF-8、JSON 语法错误或顶层非对象 | 是（`path: "$"`，附简要解析原因） |
| 409 | `DUPLICATE_SESSION_ID` | `session.id` 与内置示例、已导入会话或本次请求内其他会话重复 | 是（每个冲突会话的 `path` 与原因，最多 50 条） |
| 413 | `PAYLOAD_TOO_LARGE` | 请求体超过 `MAX_IMPORT_BYTES`（默认 5MB = 5,242,880 字节） | 是（`path: "$"`） |
| 422 | `VALIDATION_ERROR` | 顶层结构、必填字段、类型、枚举、`status=error` 缺 `error`、时间不可解析/顺序错误、`workspaceId` 引用覆盖不足、调用列表为空等；以及 FastAPI/Pydantic `RequestValidationError` | 是（全部错误，最多 50 条；超出时在 `message` 注明） |
| 500 | `STORAGE_ERROR` | 进程内锁/临时文件创建/写入/`os.replace`/序列化失败，数据目录不可写 | 否 |
| 500 | `INTERNAL_ERROR` | 未预期异常兜底；不暴露堆栈、绝对路径与内部文件名 | 否 |

---

## 6. 删除导入会话 DELETE /api/v1/sessions/{session_id}

- **用途**：删除指定导入会话；内置示例会话只读（返回 403）；删除后同步清理该导入文件中的孤立工作区，并在文件无剩余会话时删除该导入文件。
- **归属**：TASK-002（WP-007）。

### 6.1 请求

| 项 | 规则 |
|----|------|
| 方法与路径 | `DELETE /api/v1/sessions/{session_id}` |
| 路径参数 `session_id` | string，必填；非空；服务端按 URL 解码后的值精确匹配会话 `id`；前端发送前对 `sessionId` 执行 `encodeURIComponent` |
| 查询参数 | 无 |
| 请求体 | 无（不要求 `Content-Type`，不解析请求体） |
| 认证 | 无 |

- `session_id` 仅用于匹配内部会话标识，不映射为文件路径（TD-08）。
- 路径参数类型校验失败由 Pydantic/FastAPI 转换为 `422 VALIDATION_ERROR`；路径不匹配任何路由（如空段）由框架处理器返回 `404 NOT_FOUND`。

### 6.2 处理规则

后端在进程内锁内按以下顺序处理：

```text
DELETE /api/v1/sessions/{session_id}
  │
  ├─ 加锁
  ├─ 1. session_id 属于内置示例（samples/dataset.json） ──────► 403 READONLY_SESSION
  │       （示例文件绝对只读，不修改）
  ├─ 2. 在 data/imported/*.json 中查找该会话
  │       └─ 未找到 ──────────────────────────────────────────► 404 SESSION_NOT_FOUND
  ├─ 3. 命中该会话所在导入文件：
  │       · 从 sessions 中移除该会话
  │       · 移除该文件内不再被任何剩余会话引用的孤立 workspace 定义
  │         （仅限该导入文件内；不影响示例及其他导入文件）
  │       · 若文件无剩余 session → 删除该导入文件（不残留空文件；.gitkeep 保留）
  │       · 否则 → 写临时文件 + os.replace 原子回写该导入文件
  ├─ 4. 读取/解析/写入/删除失败 ──────────────────────────────► 500 STORAGE_ERROR（原状态不被破坏）
  └─ 5. 成功 → 200 OK { "deleted": true, "sessionId": "<session_id>" }
```

| 场景 | 处理 |
|------|------|
| 内置示例会话 | 读取示例文件判定归属，若命中直接返回 `403 READONLY_SESSION`；示例文件字节级不变 |
| 会话不存在 | 示例与全部导入文件均未命中 → `404 SESSION_NOT_FOUND` |
| 导入会话 | 从对应导入文件的 `sessions` 中移除该会话；同步移除该文件内因此产生的孤立 `workspaces` 定义（该 `workspace.id` 不再被该文件任何剩余会话引用）；若该文件 `sessions` 为空则删除该文件；否则原子回写文件 |
| 损坏文件 | 读取/解析导入文件失败或其他 IO 失败 → `500 STORAGE_ERROR`；不修改任何文件 |
| 并发 | 删除与导入写入、读取合并在同一进程内锁下串行；并发重复删除同一会话时，先到者成功，后到者返回 404 |
| 其他数据 | 不修改内置示例文件、不修改其他导入文件、不创建空导入文件；`.gitkeep` 始终保留 |

### 6.3 成功响应（200 OK）

```json
{
  "deleted": true,
  "sessionId": "sess-import-1"
}
```

| 字段 | 类型 | 必填 | 约束 | 说明 |
|------|------|------|------|------|
| `deleted` | boolean | 是 | 固定 `true` | 删除成功标识 |
| `sessionId` | string | 是 | 与路径参数 `session_id`（URL 解码后）一致的被删除会话 id | 被删除的会话 ID |

- 成功状态码固定为 `200 OK`，响应体为上述 JSON；**不使用 `204 No Content`**。
- 前端收到成功响应后重新调用 `GET /api/v1/dataset` 刷新合并数据集，并回到默认主示例会话。

### 6.4 错误列表

| HTTP 状态码 | `error.code` | 场景 | `details` |
|------------|--------------|------|-----------|
| 403 | `READONLY_SESSION` | 目标 `session_id` 属于内置示例会话，不允许删除 | 否 |
| 404 | `SESSION_NOT_FOUND` | 目标 `session_id` 不存在于示例或任何导入文件 | 否 |
| 500 | `STORAGE_ERROR` | 数据文件读取/解析/原子回写/删除失败 | 否 |

> 未预期异常由兜底处理器返回 `500 INTERNAL_ERROR`（见 §7）。

### 6.5 幂等性说明

本端点采用**非幂等语义**，显式约定如下：

- 首次删除存在的导入会话：返回 `200 OK` + `{ "deleted": true, "sessionId": "<session_id>" }`。
- 重复调用同一 `session_id`（会话已被删除）：返回 `404 SESSION_NOT_FOUND`，不返回成功。
- 对内置示例会话：无论调用多少次均返回 `403 READONLY_SESSION`。
- 前端不依赖重复删除作为幂等确认：删除成功后立即重新拉取 `/api/v1/dataset` 刷新界面；若收到 404，提示会话不存在或已被删除并刷新数据集。

---

## 7. 错误码与错误响应

### 7.1 错误响应结构

所有 4xx / 5xx 响应均为 `Content-Type: application/json; charset=utf-8`，统一结构如下：

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "轨迹数据校验失败",
    "details": [
      {
        "path": "sessions[0].calls[1].startTime",
        "message": "startTime 必须为带时区偏移的 ISO 8601 时间"
      },
      {
        "path": "sessions[0].calls[1].endTime",
        "message": "endTime 不能早于 startTime"
      }
    ]
  }
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `error` | object | 是 | 错误容器，唯一顶层键 |
| `error.code` | string | 是 | 稳定的大写蛇形错误码（见 §7.2），前端据此分支处理与提示 |
| `error.message` | string | 是 | 人类可读的简短错误摘要；不包含内部堆栈、绝对路径、内部文件名或原始请求体 |
| `error.details` | array | 视错误码 | 字段级明细数组；仅校验类错误必填（`INVALID_JSON`、`PAYLOAD_TOO_LARGE`、`DUPLICATE_SESSION_ID`、`VALIDATION_ERROR`），其余错误省略或为空；单次响应最多 50 条（超出时在 `error.message` 注明） |
| `error.details[].path` | string | 是（有 `details` 时） | 出错位置：点号 + 数组下标路径（如 `sessions[0].calls[1].startTime`、`workspaces[0].id`）；顶层整体错误用 `"$"`，顶层字段用字段名（如 `schemaVersion`） |
| `error.details[].message` | string | 是（有 `details` 时） | 该字段的错误说明，中文可读、可操作；前端以纯文本展示 |

非校验类错误示例（无 `details`）：

```json
{
  "error": {
    "code": "READONLY_SESSION",
    "message": "内置示例会话为只读，不可删除"
  }
}
```

### 7.2 错误码表

| HTTP 状态码 | `error.code` | `message` 示例 | 触发场景 | 是否有 `details` | 适用端点 |
|------------|--------------|---------------|---------|-----------------|---------|
| 400 | `INVALID_JSON` | `请求体不是合法的 JSON` | 导入请求体为空、非 UTF-8、JSON 语法错误或顶层非对象 | 是（`path: "$"` + 简要原因） | `POST /api/v1/sessions/import` |
| 403 | `READONLY_SESSION` | `内置示例会话为只读，不可删除` | 删除内置示例会话（`source = "sample"`） | 否 | `DELETE /api/v1/sessions/{session_id}` |
| 404 | `SESSION_NOT_FOUND` | `会话不存在或已被删除` | 删除目标 `session_id` 不存在（含重复删除已删除会话） | 否 | `DELETE /api/v1/sessions/{session_id}` |
| 404 | `NOT_FOUND` | `接口路径不存在` | 访问 `/api/v1` 下未定义的路径；由 FastAPI 404 处理器转换为统一错误体（含 405 等框架层 HTTP 异常按最接近错误码映射） | 否 | 任意未匹配路由 |
| 409 | `DUPLICATE_SESSION_ID` | `会话 ID 已存在：sess-main` | 导入的 `session.id` 与内置示例、已导入会话或本次请求内其他会话重复 | 是（冲突会话的 `path` 与原因，最多 50 条） | `POST /api/v1/sessions/import` |
| 413 | `PAYLOAD_TOO_LARGE` | `请求体大小超过 5MB 限制` | 导入请求体原始字节数超过 `MAX_IMPORT_BYTES`（默认 5,242,880 字节） | 是（`path: "$"` + 上限说明） | `POST /api/v1/sessions/import` |
| 422 | `VALIDATION_ERROR` | `轨迹数据校验失败` | 导入的 `schemaVersion`、顶层结构、工作区/会话/调用必填字段与类型、枚举、`status=error` 缺 `error`、时间格式与顺序、`workspaceId` 引用覆盖、`calls` 为空等校验失败；以及 FastAPI/Pydantic `RequestValidationError`（路径/查询/请求体参数校验失败，如路径参数类型错误） | 是（全部错误路径与说明，最多 50 条） | 所有端点（主要 `POST /api/v1/sessions/import`；参数校验失败的所有端点） |
| 500 | `STORAGE_ERROR` | `轨迹数据存储读取或写入失败` | 数据目录/文件不可读或不可写；示例或导入 JSON 损坏/结构非法；临时文件写入、`os.replace`、原子回写或删除文件失败 | 否 | `GET /api/v1/dataset`、`POST /api/v1/sessions/import`、`DELETE /api/v1/sessions/{session_id}` |
| 500 | `INTERNAL_ERROR` | `服务内部错误` | 未捕获的未预期异常（兜底）；响应不泄漏堆栈与内部路径，详情仅写服务端日志 | 否 | 所有端点 |

### 7.3 异常转换约定

| 异常来源 | 转换结果 |
|---------|---------|
| 领域异常（`InvalidJsonError`、`PayloadTooLargeError`、`ValidationError`、`DuplicateSessionIdError`、`ReadonlySessionError`、`SessionNotFoundError`、`StorageError` 等，定义于 `app/core/errors.py`） | 按异常携带的 `code`、HTTP 状态码、`message`、`details` 输出统一错误体 |
| 请求体大小限制中间件 | 超限时抛出领域异常 → `413 PAYLOAD_TOO_LARGE`（不读取完整请求体入内存） |
| `fastapi.exceptions.RequestValidationError`（Pydantic 请求体/路径/查询参数校验失败） | 转换为 `422 VALIDATION_ERROR`，`details[].path` 由错误 `loc` 转为字段路径，`message` 为可读说明 |
| `starlette.exceptions.HTTPException`（框架层 404/405 等） | 404 映射为 `NOT_FOUND`；其余按状态码映射到最接近的错误码，并输出统一错误体 |
| 未捕获异常 `Exception` | 兜底处理器记录服务端 `ERROR` 日志（不含请求体、轨迹原文与 Token），返回 `500 INTERNAL_ERROR` 通用文案 |

- 路由处理函数只抛出领域异常或返回模型，不自行拼装错误 JSON；错误体构造集中在 `core/errors.py`。
- 所有错误响应均不暴露 Python 堆栈、绝对文件路径、导入文件 UUID 文件名或原始请求体；需要排查时记录服务端日志（日志脱敏要求见 `03-database-design.md §9`、`08-security-design.md`）。
- 前端 `src/api/http.js` 将响应体解析并归一化为 `{ status, code, message, details }`；响应体非 JSON 或无 `error` 对象时按 HTTP 状态码映射缺省错误码（见 §8）。

---

## 8. 前后端字段映射

### 8.1 端点 → 前端调用链

| API 端点 | 前端 API 层 | Store / 领域层消费 | 说明 |
|----------|-------------|-------------------|------|
| `GET /api/v1/health` | 非必需（可选探测） | 运维脚本 / 启动检查使用 | 前端首屏直接调用 `GET /dataset`，不阻塞于健康检查 |
| `GET /api/v1/dataset` | `trajectoryApi.fetchDataset()` | `store.fetchDataset()` → `loadTrajectory(raw)` / `validateTrajectory(raw)`；写入 `dataset`、`summaryBySession`；派生 `callViewModels`、`sidebarItems` 等 | 响应为 WP-002 `loadTrajectory` / `validateTrajectory` 的直接输入；校验 `errors` 非空时阻断渲染并展示错误态，失败保持原数据并提示 |
| `POST /api/v1/sessions/import` | `trajectoryApi.importDataset(dataset)` | `store.importDataset()`：成功记录 `lastImportResult`，随后 `fetchDataset({ selectSessionId: importedSessionIds[0] ?? null })` 自动选中新导入会话；失败写入 `importError`，现有数据、选中、筛选不变 | 请求体为原始 Dataset JSON；错误体 `message` 与 `details`（前 10 条）在导入弹窗展示 |
| `DELETE /api/v1/sessions/{session_id}` | `trajectoryApi.deleteSession(sessionId)` | `store.deleteImportedSession()`：成功关闭确认弹窗并提示，随后 `fetchDataset()` 刷新并回到默认主示例会话；失败保留本地状态并提示错误消息 | 示例会话在界面不显示删除入口；后端仍强制 403 |

### 8.2 API 字段 → 前端消费字段映射

| API 端点 / 字段 | 前端消费位置 | 消费方式与转换 | 字段性质 |
|-----------------|-------------|----------------|---------|
| `GET /dataset` 响应整体（`schemaVersion`、`generatedAt`、`workspaces`、`sessions`） | `src/api/trajectoryApi.js` → `loadTrajectory` / `validateTrajectory`（`src/domain/validation.js`） | 作为原始 Dataset 输入：校验 `schemaVersion === "1.0"`、`generatedAt` 合法、结构/必填/枚举/时间/引用；通过后写入 `store.dataset`，同时为每个会话计算 `summaryBySession` | 原始字段（`source` 除外） |
| `Dataset.workspaces[]`（`id`、`name`） | `store.workspaces` / `sidebarItems` / `WorkspaceGroup` | 非导入会话按 `workspaceId` 归入对应工作区分组；`name` 展示为分组标题；导入会话统一追加到虚拟分组「本地导入」 | 原始字段 |
| `Session.source`（`"sample"` \| `"imported"`） | `sidebarItems`、`SessionItem` 来源徽标、删除入口显示条件、只读判定 | `source === "imported"` 的会话归入「本地导入」分组、显示「本地导入」徽标与删除按钮；其余会话显示「示例」徽标、不显示删除按钮 | **API 派生字段**（不持久化到数据文件） |
| `Session.id`、`Session.workspaceId` | `store.activeSessionId`、侧边栏分组、`selectedCallId` 归属 | 会话标识与选中键；`workspaceId` 用于非导入会话工作区分组与引用校验 | 原始字段 |
| `Session.title`、`Session.agent`、`Session.model` | `TopStatsBar` 会话标题、`SessionItem` 标题、校验信息 | `title` 展示于顶栏与侧边栏（单行省略 + `title` 悬停全文）；`agent`/`model` 参与校验并可用于会话元信息展示 | 原始字段 |
| `Session.status` | `TopStatsBar` / `SessionItem` 状态徽标（`StatusBadge`） | 映射会话状态文案（成功/失败/已取消/进行中）；会话失败为 `failed`，与调用 `error` 区分 | 原始字段 |
| `Session.startTime`、`Session.endTime`、`Session.totalDurationMs` | `computeSessionSummary` → `SessionSummary.totalDurationMs`；`buildCallViewModels` 的会话时间基准 | `totalDurationMs` 优先 `endTime - startTime`；缺失时回退 `max(call.endTime) - min(call.startTime)`；`startTime` 作为 `startOffsetMs` / `offsetRatio` 的时间原点 | 原始字段 |
| `Session.rounds[]`（`round`、`title`、`startTime`、`endTime`、`callIds`） | `validateTrajectory`（一致性 warning）、`filterResult` 的 `FilterGroup.title` 回填、轮次概览 | 仅用于轮次标题展示与一致性检查；`SessionSummary.roundCount` 按调用 `round` 去重计算，不取 `rounds.length` | 原始字段（可选） |
| `Session.calls[]` | `computeSessionSummary`、`buildCallViewModels`、`buildCallTree`、`filterCalls` | 作为全部派生计算的输入，不直接渲染 | 原始字段 |
| `Call.id`、`Call.seq`、`Call.round`、`Call.turn` | `CallVM.id/seq/round/turn`、排序、选中键、详情序号摘要 | 排序键 `round↑ → startAt↑ → seq↑`；`selectedCallId` 与 `v-for` key；详情展示 `第 {round} 轮 · 第 {turn ?? seq} 步`；搜索匹配 `id` | 原始字段 |
| `Call.parentId` | `buildCallTree` → `CallVM.parentId`、`CallVM.childrenIds`、`CallVM.depth`；列表缩进/折叠；详情父子跳转 | 构建父子树；非法父引用降级为根并 warning；`depth` 根为 0；折叠与详情父/子链接均基于派生结果 | 原始字段 |
| `Call.type`、`Call.name`、`Call.status` | `CallVM.type/name/status`、`TypeIcon`、`StatusBadge`、`FilterBar`、搜索 | 类型图标/泳道分类；名称与摘要展示；状态计数（`statusCounts`）与状态筛选；搜索匹配 `name`、`type` | 原始字段 |
| `Call.summary` | `CallVM.summary`、`CallRow` 摘要列、搜索、详情 | 单行截断展示（`title` 完整文本）；搜索匹配字段；不渲染 HTML | 原始字段 |
| `Call.startTime`、`Call.endTime`、`Call.durationMs` | `buildCallViewModels` → `startAt`、`endAt`、`durationMs`、`startOffsetMs`、`offsetRatio`、`widthRatio`；列表时间列、甘特条、`TimelineOverview` | 解析为 epoch 毫秒并按 WP-002 时长口径归一；`formatTimestamp` / `formatDuration` 格式化展示；甘特条只消费 `offsetRatio` / `widthRatio` | 原始字段 |
| `Call.error`（`code`、`message`、`detail?`） | `CallVM.error`、`CallVM.hasError`、`CallRow` 错误摘要、`OverviewTab` 错误警示块 | `status === "error"` 或存在 `error` 时行内展示错误消息摘要；详情展示错误码、消息、详情（红色警示）；搜索匹配不含 error | 原始字段（可选） |
| `Call.tokenUsage`（`input?`、`output?`、`total`） | `CallVM.tokenUsage`、`CallVM.tokenTotal`、`SessionSummary.tokenTotal`、`OverviewTab` Token 项 | 会话 `tokenTotal` 累加 `tokenUsage.total`；详情展示合计与输入/输出；字段缺失显示 `—` | 原始字段（可选） |
| `Call.timing`（`timeToFirstTokenMs?`、`generationMs?`、`throughputTokPerSec?`） | `CallVM.timing`、`OverviewTab` 请求计时五项 | 首 Token 延迟、生成耗时按 `formatDuration` 展示，吞吐量按 `formatThroughput` 展示；缺失显示 `—` | 原始字段（可选） |
| `Call.preview` | `CallVM.preview`、`PreviewTab` | 纯文本展示（保留换行）；可解析为 JSON 时经 `JsonViewer` 格式化；空值显示「暂无预览」 | 原始字段（可选） |
| `Call.raw` | `CallVM.raw`、`RawTab` / `JsonViewer` | 对象或字符串经格式化文本展示，支持复制；不执行 HTML；空值显示「暂无原始内容」 | 原始字段（可选） |
| `SessionSummary`（`totalDurationMs`、`roundCount`、`callCount`、`statusCounts`、`typeCounts`、`tokenTotal`） | `TopStatsBar` 统计胶囊、`SessionItem` 元信息（经 `SidebarItemVM`）、`FilterBar`/`EmptyState` 计数辅助 | 由 `computeSessionSummary(session)` 计算；**不是 API 字段，不在响应中** | **前端派生**（不持久化） |
| `CallVM`（`childrenIds`、`startAt`、`endAt`、`durationMs`、`startOffsetMs`、`offsetRatio`、`widthRatio`、`depth`、`tokenTotal`、`hasError`、归一化 `error`/`timing`/`tokenUsage` 等） | `TimelineOverview`、`RoundGroup`、`CallRow`、`CallDetailPanel`、`filterCalls` | 由 `buildCallViewModels` / `buildCallTree` 计算；**不是 API 字段，不在响应中** | **前端派生**（不持久化） |
| `SidebarItemVM`、`WorkspaceGroupVM`、`FilterGroup`（`sessionId`、`relativeTime`、`roundDurationMs` 等） | `SidebarPanel`、`WorkspaceGroup`、`SessionItem`、`RoundGroup` | 由 `store` getters 基于 `Dataset` + `SessionSummary` + `filterCalls` 组合生成；**不是 API 字段** | **前端派生**（不持久化） |
| `POST /sessions/import` 响应 `importId` | `store.lastImportResult` / 导入结果提示 | 记录最近一次导入批次标识，用于提示或排查；不参与轨迹渲染 | 响应字段（非数据文件字段） |
| `POST /sessions/import` 响应 `importedCount` | 导入成功提示（toast） | 展示「已导入 {importedCount} 个会话」；与 `importedSessionIds.length` 一致 | 响应字段 |
| `POST /sessions/import` 响应 `importedSessionIds` | `store.lastImportResult` → `fetchDataset({ selectSessionId: importedSessionIds[0] ?? null })`、提示文案 | 重新拉取 `/dataset` 后自动选中首个新导入会话并重置选中/筛选；提示导入成功；前端强依赖该字段 | 响应字段（**前端依赖的核心字段**） |
| `POST /sessions/import` 响应 `importedWorkspaceIds` | 导入结果提示 / 调试记录（可选） | 标识本次导入涉及的工作区；界面以刷新后的合并 `workspaces` 与 `Session.source` 分组为准，不直接写入展示状态 | 响应字段 |
| `DELETE /sessions/{session_id}` 响应 `deleted` | 确认弹窗关闭、成功提示 | 以 `deleted === true` 判定删除成功；关闭二次确认弹窗并显示成功提示 | 响应字段 |
| `DELETE /sessions/{session_id}` 响应 `sessionId` | 提示文案、本地兜底校验、`fetchDataset()` 触发 | 确认被删除会话与请求一致；随后重新拉取 `/dataset`，回到默认主示例会话并清空搜索/筛选/折叠 | 响应字段 |
| 错误响应 `error.code`、`error.message`、`error.details[]` | `src/api/http.js` 归一化 → `store.loadError` / `importError` / 删除错误提示 → `AppShell`、`ImportDialog`、`Toast` | `http.js` 归一化为 `{ status, code, message, details: [{ path, message }] }`；`ImportDialog` 展示 `message` + `details` 前 10 条（超出提示剩余条数）；`AppShell` 展示加载错误；所有文本均纯文本插值展示 | 错误体（非数据字段） |

### 8.3 派生字段与非持久化字段标注

| 字段 / 结构 | 类别 | 生成方 | 是否写入数据文件 | 是否由 API 返回 | 说明 |
|------------|------|--------|-----------------|----------------|------|
| `Session.source`（`sample` \| `imported`） | API 派生 | 后端 `dataset_service` | 否 | 是（仅 `GET /dataset`） | 用于「本地导入」分组、来源徽标与只读/删除判定 |
| `SessionSummary` 全部字段（`totalDurationMs`、`roundCount`、`callCount`、`statusCounts`、`typeCounts`、`tokenTotal`） | 前端视图模型 | 前端 `computeSessionSummary` | 否 | 否 | 顶部统计栏、侧边栏元信息的数据源 |
| `CallVM` 全部派生字段（`childrenIds`、`startAt`、`endAt`、归一化 `durationMs`、`startOffsetMs`、`offsetRatio`、`widthRatio`、`depth`、`tokenTotal`、`hasError`、归一化 `error`/`timing`/`tokenUsage` 等） | 前端视图模型 | 前端 `buildCallViewModels` / `buildCallTree` | 否 | 否 | 列表、概览条、详情面板的唯一渲染输入 |
| `SidebarItemVM`、`WorkspaceGroupVM`、`FilterGroup`、`selectedCall` 等 | 前端视图模型 | 前端 Store getters / `filterCalls` | 否 | 否 | 仅存在于前端运行态 |
| 归一化错误对象 `{ status, code, message, details }` | 前端 API 层派生 | 前端 `src/api/http.js` | 否 | 否（API 返回的是统一错误体 `{ error: {...} }`） | 供 Store 与组件统一消费 |
| 原始 Dataset 字段（`schemaVersion`、`generatedAt`、`Workspace.*`、`Session` 除 `source` 外字段、`Round.*`、`Call.*`、`ErrorInfo`、`TokenUsage`、`Timing`） | 数据文件原生字段 | 示例作者 / 导入请求 | 是 | 是 | 字段定义与约束见 `03-database-design.md §3` |

> 请求侧约定：`POST /api/v1/sessions/import` 只接受原始 Dataset 字段（`schemaVersion`、`generatedAt`、`workspaces`、`sessions` 及其原始子字段）；前端不把 `Session.source`、`SessionSummary`、`CallVM` 等派生字段写入请求体；若请求中出现 `source` 等附加字段，后端忽略且不落盘。
