# 轨迹数据格式规范（schema v1.0）

- 文档版本：v1.0
- 适用对象：内置示例数据集 `deliverables/backend/data/samples/dataset.json`、导入文件 `deliverables/backend/data/imported/*.json`、`POST /api/v1/sessions/import` 请求体、`GET /api/v1/dataset` 响应体
- 关联文档：[`DESIGN.md`](DESIGN.md)、[`../README.md`](../README.md)、`agent_trajectory/design/03-database-design.md §3/§5`、`04-api-design.md §4/§5`

本项目不使用数据库，数据以 UTF-8 编码的 JSON 文件存储。字段命名统一 camelCase，`schemaVersion` 固定为 `"1.0"`。

---

## 1. 通用约定

### 1.1 时间格式

- 所有时间字段为 **ISO 8601 带时区偏移、毫秒精度** 的字符串，例如 `2026-12-15T09:30:00.000+08:00`。
- 校验正则：`^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}(?:Z|[+-]\d{2}:\d{2})$`，且必须能被解析为合法时间戳。
- 比较起止顺序与先后关系时，按解析后的绝对时间戳比较，不按字符串比较。
- 前端展示时转换为本地时区：完整格式 `YYYY-MM-DD HH:mm:ss.SSS`；列表行默认 `HH:mm:ss.SSS`（跨天时 `MM-DD HH:mm:ss.SSS`）。

### 1.2 枚举定义

| 枚举 | 适用字段 | 取值 | 说明 |
|------|----------|------|------|
| `CallType` | `Call.type` | `user` \| `llm` \| `tool` \| `system` | 用户输入 / 模型调用 / 工具调用 / 系统事件 |
| `CallStatus` | `Call.status` | `success` \| `error` \| `cancelled` \| `running` | 成功 / 失败 / 已取消 / 进行中 |
| `SessionStatus` | `Session.status` | `success` \| `failed` \| `cancelled` \| `running` | 会话级状态；**会话失败为 `failed`，调用失败为 `error`，二者不可混用**。日志转换工具按时间顺序最后一个调用的状态推导（末次 `error`→`failed`、末次 `cancelled`→`cancelled`、末次 `running`→`running`、其余→`success`）；中途失败但已恢复的调用仍保留 `error`，不影响最终为 `success` 的会话 |
| `SessionSource` | `Session.source`（API 派生） | `sample` \| `imported` | 内置示例 / 本地导入；仅存在于 `GET /api/v1/dataset` 响应，不落盘 |

### 1.3 类型说明

字段类型使用 JSON 类型：`string`、`number`、`integer`（JSON number 中的整数）、`boolean`、`object`、`array`、`null`。「必填」列中：是 = 必填；否 = 可选；—（API 派生）= 由后端在响应中附加。

---

## 2. 实体字段定义

### 2.1 Dataset（顶层数据集）

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `schemaVersion` | string | 是 | 固定 `"1.0"`，大小写与格式严格匹配 | 数据模型版本号 |
| `generatedAt` | string | 是 | ISO 8601 带时区、毫秒精度，可解析 | 数据集生成时间 |
| `workspaces` | Workspace[] | 是 | 非空数组（≥1）；`workspace.id` 在数据集 / 请求内唯一 | 工作区列表 |
| `sessions` | Session[] | 是 | 非空数组（≥1）；`session.id` 全局唯一 | 会话列表 |

### 2.2 Workspace

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `id` | string | 是 | 非空字符串；数据集 / 请求内唯一；导入时允许复用已有 workspace id | 工作区唯一标识 |
| `name` | string | 是 | 非空字符串 | 工作区显示名称 |

### 2.3 Session

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `id` | string | 是 | 非空字符串；全局唯一（示例、已导入、同一导入请求内均不重复） | 会话唯一标识 |
| `workspaceId` | string | 是 | 必须引用存在的 `Workspace.id`；导入请求的 `workspaces` 须覆盖所引用的 `workspaceId` | 所属工作区 |
| `title` | string | 是 | 非空字符串 | 会话标题 |
| `agent` | string | 是 | 非空字符串 | Agent 名称 / 标识 |
| `model` | string | 是 | 非空字符串 | 默认模型名称 |
| `status` | SessionStatus | 是 | `success` \| `failed` \| `cancelled` \| `running` | 会话状态 |
| `startTime` | string | 是 | ISO 8601 带时区、毫秒精度、可解析 | 会话开始时间 |
| `endTime` | string | 是 | ISO 8601 带时区、毫秒精度、可解析；`endTime ≥ startTime` | 会话结束时间 |
| `totalDurationMs` | number | 否 | 整数毫秒，≥0；若提供应与 `endTime - startTime` 一致；缺失时由前端回退计算 | 会话总运行时长 |
| `rounds` | Round[] | 否 | 数组；每项 `round` 为 ≥1 整数，建议按轮次升序 | 轮次概览（供轮次标题展示与一致性检查） |
| `calls` | Call[] | 是 | 数组；数据模型约定至少 1 条（导入边界强制非空数组）；会话内 `call.id` 唯一、`seq` 唯一 | 调用列表 |
| `source` | `"sample"` \| `"imported"` | —（API 派生） | 仅 `GET /api/v1/dataset` 响应附加；不写入示例 / 导入文件；导入请求中的 `source` 被忽略 | 数据来源标识（见 §4.1） |

### 2.4 Round

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `round` | integer | 是 | ≥1；从 1 起连续编号；对应 `calls[].round` | 轮次号 |
| `title` | string | 否 | 字符串，建议非空 | 轮次主题 / 标题 |
| `startTime` | string | 否 | ISO 8601 带时区、毫秒精度；若提供应落在所属会话 `[startTime, endTime]` 内且 `endTime ≥ startTime` | 轮次开始时间 |
| `endTime` | string | 否 | 同上 | 轮次结束时间 |
| `callIds` | string[] | 否 | 数组；元素应引用同一会话中存在的 `call.id` | 该轮包含的调用 id 列表 |

### 2.5 Call

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `id` | string | 是 | 非空字符串；同一会话内唯一 | 调用唯一标识 |
| `parentId` | string \| null | 是 | `null` 表示顶层；非空时必须为同一会话中**更早开始**（父调用 `startTime` 严格早于当前调用）的 `call.id`；禁止自引用与父子环 | 父调用 id |
| `round` | integer | 是 | ≥1；从 1 起连续编号；同一轮调用共享相同 `round` | 所属轮次 |
| `turn` | integer | 否 | ≥1 | 轮内步序号 |
| `seq` | integer | 是 | 正整数 ≥1；同一会话内唯一且按时间递增 | 会话内全局序号 |
| `type` | CallType | 是 | `user` \| `llm` \| `tool` \| `system` | 调用类型 |
| `name` | string | 是 | 非空字符串 | 调用名称：模型名（llm）、工具名（tool）、输入 / 系统事件名称等 |
| `status` | CallStatus | 是 | `success` \| `error` \| `cancelled` \| `running` | 调用状态 |
| `startTime` | string | 是 | ISO 8601 带时区、毫秒精度、可解析；应落在所属会话 `[startTime, endTime]` 内 | 调用开始时间 |
| `endTime` | string | 否 | ISO 8601 带时区、毫秒精度、可解析；若提供须 `endTime ≥ startTime` 且落在会话范围内；`running` 状态可省略 | 调用结束时间 |
| `durationMs` | number | 否 | 整数毫秒，≥0；优先使用；若提供且与 `endTime - startTime` 不一致（差值 > 1ms），前端以时间戳计算并产生 warning；`endTime` 与 `durationMs` 均缺失时按空值降级 | 调用持续时长 |
| `summary` | string | 是 | 非空单行文本，不含换行，长度 ≤200 字符；完整内容由 `preview` / `raw` 承载 | 内容摘要（列表单行展示） |
| `preview` | string | 否 | 字符串；可为多行文本或 JSON 片段；前端按纯文本渲染 | 预览内容 |
| `raw` | object \| string | 否 | JSON 对象或字符串；前端格式化为文本展示，不执行 | 原始请求 / 响应内容 |
| `error` | ErrorInfo | 否 | `status === "error"` 时必填；`error.code`、`error.message` 非空 | 错误信息 |
| `tokenUsage` | TokenUsage | 否 | 若提供则 `total` 必填 | Token 用量 |
| `timing` | Timing | 否 | 各子字段均可选；若提供须为有限数 ≥0 | 请求计时 |

### 2.6 ErrorInfo

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `code` | string | 是 | 非空字符串，建议大写蛇形（如 `TOOL_TIMEOUT`） | 错误码 |
| `message` | string | 是 | 非空字符串 | 错误摘要消息 |
| `detail` | string | 否 | 字符串 | 补充详情 |

### 2.7 TokenUsage

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `input` | number | 否 | 有限数，≥0 | 输入 Token 数 |
| `output` | number | 否 | 有限数，≥0 | 输出 Token 数 |
| `total` | number | 是（若提供 `tokenUsage`） | 有限数，≥0；建议等于 `input + output`（非强制） | Token 合计；纳入会话 `tokenTotal` 累加 |

### 2.8 Timing

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `timeToFirstTokenMs` | number | 否 | 有限数，≥0，单位毫秒 | 首 Token 延迟 |
| `generationMs` | number | 否 | 有限数，≥0，单位毫秒 | 生成耗时 |
| `throughputTokPerSec` | number | 否 | 有限数，≥0，单位 tok/s（可含小数） | 生成吞吐量 |

---

## 3. 关键约束

| 编号 | 约束 | 适用范围 |
|------|------|----------|
| G-01 | 时间字段采用 ISO 8601 带时区偏移、毫秒精度；比较时按解析后的绝对时间戳 | `generatedAt`、`Session.startTime/endTime`、`Round.startTime/endTime`、`Call.startTime/endTime` |
| G-02 | 起止顺序：`endTime ≥ startTime` | Session（必填）、Round（若提供）、Call（若提供） |
| G-03 | 调用 `startTime`（及 `endTime`）应落在所属会话 `[Session.startTime, Session.endTime]` 内 | Call |
| G-04 | 会话内 `call.id` 唯一；会话内 `seq` 唯一；`seq` 为正整数并随时间递增 | Call |
| G-05 | `round` 从 1 起连续编号（整数 ≥1）；`Round.round` 与 `calls[].round` 对应 | Round、Call |
| G-06 | `parentId` 为 `null` 或同一会话中更早开始的调用 id；禁止自引用和父子环 | Call |
| G-07 | `summary` 为单行文本、≤200 字符；完整内容由 `preview` / `raw` 承载 | Call |
| G-08 | `status === "error"` 时必须提供 `error` 对象，且 `code`、`message` 非空 | Call |
| G-09 | `durationMs` 为 ≥0 的整数毫秒；与 `endTime - startTime` 一致（容差 ≤1ms） | Call |
| G-10 | `totalDurationMs` 若提供为 ≥0 整数毫秒，并应与 `Session.endTime - Session.startTime` 一致 | Session |
| G-11 | `schemaVersion` 固定为 `"1.0"`；`workspaces`、`sessions` 为非空数组；导入请求内 `session.id`、`workspace.id` 唯一 | Dataset |
| G-12 | `workspace.id` 全局唯一；`session.workspaceId` 必须引用存在的 `Workspace.id` | Workspace、Session |
| G-13 | 可选字段缺失时不报错（`endTime`、`durationMs`、`error`、`tokenUsage`、`timing`、`preview`、`raw`、`turn`、`rounds`、`totalDurationMs` 等），由前端降级展示 | Call、Session |

补充说明：

- **id 唯一性**：`Workspace.id` 在数据集 / 导入请求内唯一；`Session.id` 在示例、全部导入文件、同一导入请求内全局唯一（重复导入返回 `409 DUPLICATE_SESSION_ID`）；`Call.id` 在同一会话内唯一。
- **parentId 语义**：`parentId` 非空时须指向同会话存在且不同的调用、父调用 `startTime` 严格早于子调用 `startTime`、且父子链不成环；违反者在前端降级为根调用（`parentId = null`）并产生校验 warning，不阻断渲染。
- **durationMs 与时间戳一致**：`durationMs` 与 `endTime - startTime` 差值 ≤1ms 时采用 `durationMs`；差值 >1ms 时按时间戳计算并产生 warning；两者均缺失（如 `running` 状态）时视图模型为 `null`，界面显示 `—`。
- **summary**：必填字符串；超过 200 字符或包含换行时产生 warning（仍正常渲染）。
- **附加字段**：前端允许未知附加字段（如 `source`）；后端导入时忽略并忽略不落盘 `source` 等派生字段。

---

## 4. 派生字段说明

本节区分**数据文件原生字段**、**API 派生字段**、**前端视图模型字段**。后两类均不写入 `data/samples/dataset.json` 或 `data/imported/*.json`，也不要求在导入请求中携带。

### 4.1 API 派生字段：`Session.source`

| 项 | 内容 |
|----|------|
| 字段 | `Session.source` |
| 类型 | `"sample"` \| `"imported"` |
| 生成方 | 后端 `dataset_service`（读取合并时派生） |
| 生成规则 | 来自 `data/samples/dataset.json` 的会话 → `"sample"`；来自 `data/imported/*.json` 的会话 → `"imported"` |
| 是否持久化 | 否。示例文件、导入文件均不含该字段；导入请求中的 `source` 被忽略且不落盘 |
| 前端用途 | `source === "imported"` 的会话归入左栏「本地导入」虚拟分组、显示「本地导入」徽标与删除按钮；其余（含缺失）按内置示例对待（只读、不显示删除按钮） |

### 4.2 前端视图模型（不落盘、后端不返回）

**`SessionSummary`**（由 `src/domain/metrics.js` 的 `computeSessionSummary(session)` 计算）：

| 字段 | 类型 | 计算规则 |
|------|------|----------|
| `totalDurationMs` | number | 优先 `Session.endTime - Session.startTime`（两者有效且结果 ≥0）；否则回退为 `max(call.endTime) - min(call.startTime)`（仅统计有效时间戳调用）；均无效返回 `0`；向下取整且不小于 0 |
| `roundCount` | number | 会话内调用 `round` 去重后的数量（不取 `session.rounds.length`） |
| `callCount` | number | `session.calls.length`（缺失 / 非法按 0） |
| `statusCounts` | `{ success, error, cancelled, running }` | 按 `Call.status` 累加，初始均为 0 |
| `typeCounts` | `{ user, llm, tool, system }` | 按 `Call.type` 累加，初始均为 0 |
| `tokenTotal` | number | 累加各调用 `tokenUsage.total`（仅有限且 ≥0 的数字）；无数据时为 0 |

**`CallVM`**（由 `src/domain/callViewModel.js` 的 `buildCallViewModels(session)` 与 `src/domain/tree.js` 的 `buildCallTree(session)` 计算）：

`CallVM{ id, parentId, childrenIds, round, turn, seq, type, name, status, summary, startAt, endAt, durationMs, startOffsetMs, offsetRatio, widthRatio, depth, tokenTotal, hasError, error, preview, raw, timing, tokenUsage }`

| 字段 | 类型 | 来源与计算规则 |
|------|------|----------------|
| `id` | string | `call.id` |
| `parentId` | string \| null | 合法父调用 id；非法 / 成环 / 自引用降级为 `null` |
| `childrenIds` | string[] | `buildCallTree(session).childrenByParent[call.id] ?? []`，按排序顺序 |
| `round` / `turn` / `seq` | number / number \| null / number | `call.round` / `call.turn ?? null` / `call.seq` |
| `type` / `name` / `status` / `summary` | string | 对应原始字段；`summary` 缺失归一化为 `""` |
| `startAt` / `endAt` | number \| null | `Date.parse(call.startTime)` / `Date.parse(call.endTime)`，无效为 `null`（epoch 毫秒） |
| `durationMs` | number \| null | 见 §3 时长口径；两者均缺失为 `null` |
| `startOffsetMs` | number | `startAt - sessionStart`（均有效时），否则 `0` |
| `offsetRatio` | number | `totalDurationMs > 0 && startAt != null` 时 `clamp01((startAt - sessionStart) / totalDurationMs)`，否则 `0` |
| `widthRatio` | number | `totalDurationMs > 0 && durationMs != null` 时 `clamp01(durationMs / totalDurationMs)`，否则 `0` |
| `depth` | number | 到根调用的层级（根为 0，子为父 + 1；非法父引用降级后为 0） |
| `tokenTotal` | number \| null | `call.tokenUsage?.total ?? null` |
| `hasError` | boolean | `call.status === "error"` 或 `call.error != null` |
| `error` | `{ code, message, detail? }` \| null | `call.error` 归一化结果，否则 `null` |
| `preview` | string \| null | `call.preview ?? null` |
| `raw` | object \| string \| null | `call.raw ?? null`（保留原始对象或字符串，不预先格式化） |
| `timing` | `{ timeToFirstTokenMs, generationMs, throughputTokPerSec }` \| null | 缺失子字段归一化为 `null` |
| `tokenUsage` | `{ input, output, total }` \| null | 缺失子字段归一化为 `null` |

**排序规则**：`round` 升序 → `startAt` 升序（`startAt` 为 `null` 时排在有效时间之后并按 `seq` 参与比较）→ `seq` 升序 → `id` 字典序稳定排列；并行 / 时间重叠调用各自保留，不合并、不去重。

**其他前端派生结构**（不落盘）：`SidebarItemVM`（会话项元信息与相对时间）、`WorkspaceGroupVM`（工作区分组 + 导入会话虚拟分组「本地导入」）、`FilterGroup`（`round`、`title?`、`calls`、`roundDurationMs`，由 `filterCalls` 输出）、`selectedCall` / `selectedParent` / `selectedChildren`。

---

## 5. 完整精简示例

以下为 1 个工作区、1 个会话、2 次调用的完整合法示例（schema v1.0），可直接作为导入文件模板（保存为 `.json` 后通过页面「导入轨迹」导入；导入前请将 `session.id` / `workspace.id` 改为未与现有数据冲突的值）。示例自洽说明：`totalDurationMs = 3500 = 09:00:03.500 - 09:00:00.000`；`call-llm-1` 时长 `2500ms = 02.800 - 00.300`；`call-tool-1` 时长 `500ms = 03.400 - 02.900`；`call-tool-1.parentId = "call-llm-1"` 指向更早开始的同会话调用；全部调用落在会话时间范围内；凭据字段仅使用占位符 `Bearer <REDACTED>`。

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
              "headers": {
                "Authorization": "Bearer <REDACTED>"
              },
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
      ]
    }
  ]
}
```

> 说明：以上为数据文件 / 导入请求的结构，不含 `source`。通过 `GET /api/v1/dataset` 获取时，响应中的该会话会额外带 `"source": "sample"`（内置示例）或 `"source": "imported"`（导入数据）。

---

## 6. 导入校验说明

校验职责分为两层：**前端预检**（快速反馈、避免明显错误进入后端）与**后端边界校验**（最终权威、失败不落盘）。前端预检通过不代表后端一定通过（例如 `session.id` 与现有数据重复由后端判定）。

### 6.1 前端校验：`validateTrajectory(raw)`

返回 `{ valid, errors, warnings }`，每项为 `{ path, message }`，`path` 形如 `sessions[0].calls[1].startTime`、顶层字段用字段名、顶层非对象用 `$`。`errors` 非空即阻断渲染 / 中止导入（弹窗展示前 10 条，超出提示剩余条数）；`warnings` 仅提示、不阻断。

**阻断级（error）**：

| 范围 | 规则 |
|------|------|
| 顶层 | 必须为 JSON 对象；`schemaVersion === "1.0"`；`generatedAt` 为合法 ISO 8601（带时区、毫秒精度）；`workspaces`、`sessions` 为非空数组 |
| Workspace | `id`、`name` 为非空字符串；`id` 在数据集内唯一 |
| Session | `id` 非空且全局唯一；`workspaceId` 引用存在的 `Workspace.id`；`title`、`agent`、`model` 非空；`status` ∈ 会话状态枚举；`startTime`、`endTime` 合法 ISO 8601 且 `endTime ≥ startTime`；`totalDurationMs` 若提供须为 ≥0 有限数字；`rounds` 若提供须为数组且每项 `round` 为 ≥1 整数；`calls` 必须为数组 |
| Call 必填 | `id` 非空且同会话内唯一；`parentId` 存在且为字符串或 `null`；`round` 为 ≥1 整数；`seq` 为正整数且同会话内唯一；`type` ∈ `user/llm/tool/system`；`status` ∈ `success/error/cancelled/running`；`name` 非空；`summary` 为字符串；`startTime` 合法 ISO 8601 |
| Call 可选 | `turn` 若提供须为 ≥1 整数；`endTime` 若提供须合法 ISO 8601 且 ≥ `startTime`；`durationMs` 若提供须为 ≥0 有限数字；`error` 若提供须为对象且 `code`、`message` 非空（`detail` 若提供为字符串）；`tokenUsage` 若提供须为对象且 `total` 为 ≥0 有限数字，`input`/`output` 若提供须 ≥0 有限数字；`timing` 若提供三字段（`timeToFirstTokenMs`、`generationMs`、`throughputTokPerSec`）若存在须为 ≥0 有限数字；`preview` 若提供须为字符串；`raw` 若提供须为对象或字符串 |
| Call 语义 | `status === "error"` 时必须提供 `error` 对象（含非空 `code`、`message`） |

**容错级（warning）**：

| 场景 | 处理 |
|------|------|
| `summary` 超过 200 字符或包含换行 | 提示并正常渲染 |
| `round` 未从 1 连续递增（跳号） | 提示；`roundCount` 按实际去重数量展示 |
| `rounds[].round` 与调用实际轮次不一致 | 提示并正常渲染 |
| 调用 `startTime` 落在会话 `[startTime, endTime]` 之外 | 提示并正常渲染 |
| `durationMs` 与 `endTime - startTime` 不一致（差值 > 1ms） | 提示；按时间戳计算时长 |
| `parentId` 指向不存在调用、自引用、父调用晚于子调用或形成环 | 提示；该调用降级为根调用（`parentId = null`） |

### 6.2 后端边界校验与错误码

`POST /api/v1/sessions/import` 按以下顺序短路校验，任一阶段失败即返回错误且**不写入任何文件、不修改现有数据**：

| 顺序 | 阶段 | 失败响应 | 是否有 `details` |
|------|------|----------|------------------|
| 1 | 请求体大小 ≤ `MAX_IMPORT_BYTES`（默认 5,242,880 字节，中间件先行判定） | `413 PAYLOAD_TOO_LARGE` | 是（`path: "$"`） |
| 2 | UTF-8 可解码、JSON 可解析且顶层为对象 | `400 INVALID_JSON` | 是（`path: "$"`） |
| 3 | 顶层结构：`schemaVersion === "1.0"`、`generatedAt` 合法、`workspaces` / `sessions` 非空数组 | `422 VALIDATION_ERROR` | 是 |
| 4 | 工作区必填与请求内唯一 | `422 VALIDATION_ERROR` | 是 |
| 5 | 会话必填字段、状态枚举、起止时间可解析且顺序正确、`calls` 为数组 | `422 VALIDATION_ERROR` | 是 |
| 6 | 请求内 `workspaces` 覆盖所有 `sessions[].workspaceId` 引用 | `422 VALIDATION_ERROR` | 是 |
| 7 | `session.id` 与示例、已导入、本次请求内其他会话不重复（进程内锁内复核） | `409 DUPLICATE_SESSION_ID` | 是（冲突会话路径与原因） |
| 8 | `calls` 非空、调用必填字段与类型 | `422 VALIDATION_ERROR` | 是 |
| 9 | `Call.type` / `Call.status` 枚举合法 | `422 VALIDATION_ERROR` | 是 |
| 10 | `status === "error"` 时 `error` 必填且 `code`、`message` 非空 | `422 VALIDATION_ERROR` | 是 |
| 11 | 调用 `startTime` 可解析、`endTime` 若提供可解析且 ≥ `startTime` | `422 VALIDATION_ERROR` | 是 |
| 12 | 可选字段基础类型与取值范围（`turn`、`durationMs`、`error`、`tokenUsage`、`timing`、`preview`、`raw`、`rounds` 等） | `422 VALIDATION_ERROR` | 是 |
| 13 | 全部通过 → 原子写入 `data/imported/<importId>.json` | `201 Created` | — |

- 步骤 3~6、8~12 各为一批校验：批内收集全部字段级错误一次性返回，`details` 最多 50 条（超出时在 `error.message` 注明）；前端仅展示前 10 条。
- 落盘失败（IO / 临时文件 / `os.replace` 等）返回 `500 STORAGE_ERROR`，不产生半成品文件。
- 未预期异常返回 `500 INTERNAL_ERROR`，不暴露堆栈与内部路径。
- 后端不做 `call.id` 会话内唯一、`seq` 唯一递增、`round` 连续性、`parentId` 语义、`summary` 超长 / 换行、`durationMs` 一致性等业务拒绝，这些由前端 `validateTrajectory` 处理（前端预检会先拦截）。

其他接口错误码（与导入相关）：

| 方法 / 路径 | 状态码 | `error.code` | 场景 |
|-------------|--------|--------------|------|
| `DELETE /api/v1/sessions/{session_id}` | 403 | `READONLY_SESSION` | 删除内置示例会话（只读） |
| `DELETE /api/v1/sessions/{session_id}` | 404 | `SESSION_NOT_FOUND` | 会话不存在或已被删除 |
| `DELETE /api/v1/sessions/{session_id}` | 500 | `STORAGE_ERROR` | 导入文件读取 / 回写 / 删除失败 |
| `GET /api/v1/dataset` | 500 | `STORAGE_ERROR` | 示例或任一导入文件缺失 / 损坏 / 不可读 |
| 任意未匹配路径 | 404 | `NOT_FOUND` | `/api/v1` 下未定义路径 |

统一错误体结构：

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "轨迹数据校验失败",
    "details": [
      { "path": "sessions[0].calls[1].startTime", "message": "startTime 必须为合法的 ISO 8601 时间字符串（带时区偏移与毫秒精度）" }
    ]
  }
}
```

前端 `src/api/http.js` 将响应归一化为 `{ status, code, message, details }`，由导入弹窗 / 错误面板 / 提示条以纯文本展示。

---

## 7. 与后端示例数据的对应关系

内置示例数据集位于 `deliverables/backend/data/samples/dataset.json`，遵循本规范 schema v1.0，只读、随代码提交，是默认演示与数据准确性验收的对照基线。

- `schemaVersion`: `"1.0"`
- `generatedAt`: `2026-12-15T11:05:00.000+08:00`
- `workspaces`: 2 个

| 工作区 id | 名称 | 包含会话 |
|-----------|------|----------|
| `ws-1` | `agent-core 研发工作区` | `sess-main`、`sess-error` |
| `ws-2` | `sandbox 快速验证` | `sess-quick` |

- `sessions`: 3 个

| 会话 id | 工作区 | 标题 | 轮次 | 调用数 | 会话状态 | 时间范围（+08:00） | 总运行时长 | 覆盖要点 |
|---------|--------|------|------|--------|----------|--------------------|------------|----------|
| `sess-main` | `ws-1` | 排查并修复支付回调超时 | 3 | 22 | `success` | `09:30:00.000` ~ `09:31:52.000` | 112000 ms | 四种调用类型齐全；并行重叠调用；LLM → 工具父子调用；1 次工具调用失败（`TOOL_TIMEOUT`）后重试成功；含 `tokenUsage` 与 `timing` |
| `sess-error` | `ws-1` | 同步库存数据并处理批量写入 | 2 | 10 | `failed` | `10:15:00.000` ~ `10:15:18.000` | 18000 ms | 工具调用失败（`DB_WRITE_TIMEOUT`）、会话 `status=failed` |
| `sess-quick` | `ws-2` | 查询北京今日天气 | 1 | 5 | `running` | `11:00:00.000` ~ `11:00:04.000` | 4000 ms | 短会话；含 1 条 `running` 调用（省略 `endTime` 与 `durationMs`，验证空值降级显示 `—`） |

与本文档的关系：

- §5 的精简示例用于展示 schema v1.0 的全部字段形态（含 `error`、`tokenUsage`、`timing`、`preview`、`raw`、`rounds`），是可直接导入的最小自洽样本；后端示例数据是同一 schema 下规模更大、覆盖更全的 2 工作区 / 3 会话数据集。
- 示例数据文件本身不包含 `source` 字段；启动后端后 `GET /api/v1/dataset` 会为 3 个示例会话附加 `"source": "sample"`，导入的会话附加 `"source": "imported"`，合并返回给前端。
- 示例数据中所有凭据均为占位符（`sk-****`、`Bearer <REDACTED>`），全部会话内容为虚构；后端测试 `tests/test_sample_dataset.py` 对 schema 自洽性与脱敏占位符进行了自动化断言。
- 导入数据持久化在 `deliverables/backend/data/imported/<importId>.json`（文件名由服务端 UUID 生成，内容为不含 `source` 与前端视图模型的 Dataset JSON），已被 `.gitignore` 忽略。
