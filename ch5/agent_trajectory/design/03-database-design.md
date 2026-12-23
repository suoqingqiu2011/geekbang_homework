# 03 数据库设计

- 项目：Agent Trajectory Visualizer（系统代号 `agent-trajectory`）
- 文档版本：v1.0
- 生成时间：2026-12-16
- 生成角色：架构师
- 所属模块：`trajectory-data`
- 覆盖工作包：WP-001、WP-002、WP-007；覆盖功能：F-01、F-02、F-03、F-08
- 上游依据：`_design-context.md`、`_module-split.md`、`_technical-decisions.md`、`requirements/q5.md`、`plans/WP-001`、`plans/WP-002`、`plans/WP-007`、`check/01-rules-extracted.md`
- 关联文档：`04-api-design.md`（接口契约）、`02-system-architecture.md`（存储分层与异常处理）、`05-frontend-design.md`（前端视图模型消费）、`08-security-design.md`（安全与脱敏）

---

## 1. 存储方案概述

本项目**不使用关系型数据库，不编写任何 SQL**，无表结构、无索引、无数据库迁移脚本；`deliverables/sql/README.md` 仅用于说明本项目无 SQL/数据库。系统采用 **JSON 文件存储（schema v1.0）**，对应技术决策 **TD-04**。

### 1.1 选型理由

| 维度 | 说明 |
|------|------|
| 使用场景 | 本地单机单用户工具，数据读写量小，无多租户、无事务、无复杂查询需求 |
| 数据规模 | 内置示例数据集与导入数据均为 KB~MB 级，单文件可整体载入内存 |
| 无中间件依赖 | 无需安装或维护数据库服务，不引入 SQLite / MySQL / Redis / Kafka 等组件，默认配置即可启动 |
| 易于演示与评审 | 示例数据以纯文本 JSON 随代码提交，可直接审阅、对照与复现 |
| 易隔离与恢复 | 导入数据以独立 UUID 文件落盘，与只读示例文件物理隔离；删除或清理只作用于导入文件 |
| 低成本并发安全 | 本地单进程场景下，进程内互斥锁 + 临时文件 + 原子替换即可保证写入不产生半成品 |

### 1.2 存储组成

| 组成 | 说明 |
|------|------|
| 内置示例数据 | `data/samples/dataset.json`，schema v1.0，只读，随代码提交，是默认演示与验收对照的唯一来源 |
| 导入持久化数据 | `data/imported/<import_id>.json`，可写，服务端 UUID 文件名，运行数据不入库（仅保留 `.gitkeep`） |
| 读取合并层 | `dataset_service` 在读取时合并示例与全部导入文件、按 id 去重，并为每个会话附加 API 派生字段 `source`（`sample` / `imported`） |
| 写入路径 | `storage_service` 在进程内 `threading.Lock` 保护下，先写同目录临时文件，再以 `os.replace` 原子替换目标文件 |
| 浏览器端存储 | 不使用 `localStorage` 保存轨迹数据；WP-007 原 localStorage 持久化方案按 TD-04 修正为由后端持久化到 `data/imported/` |

### 1.3 配置与边界

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `DATA_DIR` | `./data` | 数据根目录（相对后端运行目录），下含 `samples/` 与 `imported/` |
| `MAX_IMPORT_BYTES` | `5242880`（5MB） | 导入请求体最大字节数，与前端预检上限一致 |

- 持久化编码：UTF-8 编码的 JSON 文本；字段命名统一 camelCase（TD-11）；schema 版本固定 `"1.0"`。
- 后端不计算 `SessionSummary`、`CallVM`、甘特比例、轮次统计等业务派生数据，避免与前端两套口径（TD-06）。

---

## 2. 存储目录与文件清单

路径均相对 `deliverables/backend/`。

| 路径 | 类型 | 读写属性 | 是否入库 | 内容与规则 |
|------|------|---------|---------|-----------|
| `data/samples/dataset.json` | 文件（JSON） | 只读 | 是 | 内置示例数据集（schema v1.0）：至少 2 个工作区、3 个会话；内容为虚构数据；禁止任何写入操作；其中会话派生 `source = "sample"` |
| `data/imported/` | 目录 | 可写 | 仅保留 `.gitkeep` | 导入数据持久化目录；运行数据不入库 |
| `data/imported/.gitkeep` | 占位文件 | 只读 | 是 | 保证目录在版本库中存在；不参与数据集读取 |
| `data/imported/<import_id>.json` | 文件（JSON） | 可写 | 否 | 单次导入的持久化文件；`<import_id>` 为服务端生成的 UUID（v4，小写带连字符）；内容为 Dataset JSON（不含 `source` 与任何视图模型） |
| `data/imported/.tmp-<import_id>.json` | 临时文件 | 写入后替换 | 否 | 原子写入中间文件：完整写入并关闭后经 `os.replace` 替换为目标文件；异常时清理，读取时忽略 |
| `.env` | 配置文件 | — | 否 | 本地环境变量，不入库；仅提交不含密钥的 `.env.example` |

### 2.1 仓库忽略规则

- 在 `backend/.gitignore`（或仓库根 `.gitignore`）中配置忽略规则：`data/imported/*.json`（覆盖导入文件与临时文件），并显式保留 `data/imported/.gitkeep`（`!data/imported/.gitkeep`）；同时忽略 `.env`。
- `data/samples/dataset.json` 必须入库，不匹配任何忽略规则。
- 等价做法：在 `data/imported/.gitignore` 中写入忽略 `*.json`、保留 `!.gitkeep`；无论采用哪种位置，效果均为「导入运行数据不入库、目录占位保留」。

### 2.2 导入文件结构

- 导入文件内容为与导入请求体一致的 Dataset JSON：`{ "schemaVersion": "1.0", "generatedAt": "<请求中的 generatedAt>", "workspaces": [...], "sessions": [...] }`。
- 文件内 `workspaces` 为该请求中的工作区列表，`sessions` 为该请求中的会话列表；均保留原始字段，不写入派生字段 `source`、不写入 `SessionSummary` / `CallVM` 等视图模型。
- 文件内 `sessions` 由导入校验保证非空；删除流程会把移除最后一个会话后的导入文件整体删除，因此正常运行时磁盘上不残留空会话导入文件。

### 2.3 读取合并规则

`GET /api/v1/dataset` 由 `dataset_service` 在读取时合并示例与导入数据，规则固定如下：

| 步骤 | 规则 |
|------|------|
| 1. 读取示例 | 读取 `data/samples/dataset.json`；缺失、不可读或 JSON/结构非法 → `STORAGE_ERROR`(500) |
| 2. 读取导入 | 遍历 `data/imported/` 下的 `*.json` 文件（忽略 `.gitkeep`、隐藏文件、`.tmp-*` 临时文件）；文件名按字典序升序处理；单个文件缺失、不可读、JSON 非法或结构非法 → `STORAGE_ERROR`(500)；结构合法但 `sessions` 为空的文件按无贡献跳过 |
| 3. 合并工作区 | 先加入示例文件的 `workspaces`，再按导入文件顺序加入各导入文件的 `workspaces`；按 `workspace.id` 去重，保留先出现的定义（示例优先），不覆盖已有名称 |
| 4. 合并会话 | 先加入示例文件的 `sessions`，再按导入文件顺序加入各导入文件的 `sessions`（文件内保持原数组顺序）；`session.id` 由导入阶段保证全局不重复 |
| 5. 派生 source | 为来自示例文件的每个会话附加 `"source": "sample"`，为来自导入文件的每个会话附加 `"source": "imported"`；`source` 仅存在于接口响应中，不写回任何文件 |
| 6. 生成结果 | 输出 Dataset：`schemaVersion = "1.0"`、`generatedAt` 取内置示例文件的 `generatedAt`（不取当前系统时间，保证同一磁盘状态下响应稳定）、合并后的 `workspaces` 与 `sessions` |

- 同一份示例/导入文件状态下，`GET /api/v1/dataset` 返回内容稳定（幂等），不修改任何存储文件。
- 合并结果不附带任何统计或比例字段；这些由前端领域层在加载后计算（见 §5）。

---

## 3. 数据实体与字段定义

本系统无数据库表，以下「实体」指 JSON 数据文件与接口响应中的对象结构。字段类型使用 JSON 类型（`string` / `number` / `boolean` / `object` / `array` / `null`）；`?` 表示可选字段；所有时间字段均为 **ISO 8601 带时区偏移、毫秒精度** 的字符串（如 `2026-12-15T09:30:00.000+08:00`）。字段定义与 WP-001 完全一致。

### 3.1 枚举定义

| 枚举 | 适用字段 | 取值 | 说明 |
|------|---------|------|------|
| `CallType` | `Call.type` | `user` \| `llm` \| `tool` \| `system` | 用户输入 / 模型调用 / 工具调用 / 系统事件 |
| `CallStatus` | `Call.status` | `success` \| `error` \| `cancelled` \| `running` | 成功 / 失败 / 已取消 / 进行中 |
| `SessionStatus` | `Session.status` | `success` \| `failed` \| `cancelled` \| `running` | 会话级状态；注意会话失败为 `failed`，调用失败为 `error`，二者不可混用 |
| `SessionSource` | `Session.source`（API 派生） | `sample` \| `imported` | 内置示例 / 本地导入；仅接口响应存在，不持久化（见 §5.1） |

### 3.2 Dataset

顶层数据集结构，对应示例文件、导入文件与 `GET /api/v1/dataset` 响应。

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `schemaVersion` | string | 是 | 固定 `"1.0"`；大小写与格式严格匹配 | 数据模型版本号 |
| `generatedAt` | string | 是 | ISO 8601 带时区、毫秒精度 | 数据集生成时间 |
| `workspaces` | Workspace[] | 是 | 数组且非空（≥1）；内置示例 ≥2；`workspace.id` 全局唯一 | 工作区列表 |
| `sessions` | Session[] | 是 | 数组且非空（≥1）；内置示例 ≥3；`session.id` 全局唯一 | 会话列表 |

> 说明：接口响应中的 `sessions[]` 额外包含 API 派生字段 `source`（见 §5.1）；示例文件与导入文件中不包含该字段。

### 3.3 Workspace

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `id` | string | 是 | 非空字符串；同一数据集内唯一；导入请求内唯一；允许导入时复用已有 workspace id | 工作区唯一标识 |
| `name` | string | 是 | 非空字符串 | 工作区显示名称 |

### 3.4 Session

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `id` | string | 是 | 非空字符串；全局唯一（内置示例、全部导入文件、同一导入请求内均不重复）；导入重复返回 `DUPLICATE_SESSION_ID`(409) | 会话唯一标识 |
| `workspaceId` | string | 是 | 必须引用存在的 `Workspace.id`；导入请求内 `workspaces` 须覆盖其引用的 `workspaceId` | 所属工作区 |
| `title` | string | 是 | 非空字符串 | 会话标题 |
| `agent` | string | 是 | 非空字符串 | Agent 名称/标识 |
| `model` | string | 是 | 非空字符串 | 默认模型名称 |
| `status` | SessionStatus | 是 | `success` \| `failed` \| `cancelled` \| `running` | 会话状态 |
| `startTime` | string | 是 | ISO 8601 带时区、毫秒精度、可解析 | 会话开始时间 |
| `endTime` | string | 是 | ISO 8601 带时区、毫秒精度、可解析；`endTime ≥ startTime` | 会话结束时间 |
| `totalDurationMs` | number | 否 | 整数毫秒，≥0；若提供应与 `endTime - startTime` 一致；缺失时由前端回退计算 | 会话总运行时长 |
| `rounds` | Round[] | 否 | 数组；每项 `round` 为 ≥1 整数，建议按轮次升序；供轮次概览与标题回填 | 轮次概览（可选） |
| `calls` | Call[] | 是 | 数组；数据模型约定至少 1 条（导入边界强制非空数组）；会话内 `call.id` 唯一、`seq` 唯一递增 | 调用列表 |
| `source` | `"sample"` \| `"imported"` | —（API 派生） | 仅 `GET /api/v1/dataset` 响应附加，不写入数据文件 | 数据来源标识（见 §5.1） |

### 3.5 Round

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `round` | number | 是 | 整数，≥1；从 1 起连续编号；对应 `calls[].round` | 轮次号 |
| `title` | string | 否 | 字符串；建议非空 | 轮次主题/标题 |
| `startTime` | string | 否 | ISO 8601 带时区、毫秒精度；若提供应落在所属会话 `[startTime, endTime]` 内且 `endTime ≥ startTime` | 轮次开始时间 |
| `endTime` | string | 否 | ISO 8601 带时区、毫秒精度；若提供 `endTime ≥ startTime` 且落在会话范围内 | 轮次结束时间 |
| `callIds` | string[] | 否 | 数组；元素须引用同一会话中存在的 `call.id` | 该轮包含的调用 id 列表 |

### 3.6 Call

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `id` | string | 是 | 非空字符串；同一会话内唯一 | 调用唯一标识 |
| `parentId` | string \| null | 是 | `null` 表示顶层；非空时必须为同一会话中**更早开始**（父调用 `startTime` 严格早于当前调用）的 `call.id`；禁止自引用与父子环 | 父调用 id |
| `round` | number | 是 | 整数，≥1；从 1 起连续编号；同一轮调用共享相同 `round` | 所属轮次 |
| `turn` | number | 否 | 整数，≥1 | 轮内步序号 |
| `seq` | number | 是 | 正整数 ≥1；同一会话内唯一且按时间递增 | 会话内全局序号 |
| `type` | CallType | 是 | `user` \| `llm` \| `tool` \| `system` | 调用类型 |
| `name` | string | 是 | 非空字符串 | 调用名称：模型名（llm）、工具名（tool）、输入/系统事件名称等 |
| `status` | CallStatus | 是 | `success` \| `error` \| `cancelled` \| `running` | 调用状态 |
| `startTime` | string | 是 | ISO 8601 带时区、毫秒精度、可解析；约定落在所属会话 `[startTime, endTime]` 内 | 调用开始时间 |
| `endTime` | string | 否 | ISO 8601 带时区、毫秒精度、可解析；若提供须 `endTime ≥ startTime` 且落在会话范围内；`running` 状态可省略 | 调用结束时间 |
| `durationMs` | number | 否 | 整数毫秒，≥0；优先使用；若提供且与 `endTime - startTime` 不一致（差值 > 1ms），前端以时间戳计算并产生 warning；`endTime` 与 `durationMs` 均缺失时按空值降级 | 调用持续时长 |
| `summary` | string | 是 | 非空单行文本，不含换行，长度 ≤200 字符；完整内容由 `preview` / `raw` 承载 | 内容摘要（列表单行展示） |
| `preview` | string | 否 | 字符串；可为多行文本或 JSON 片段；前端按纯文本渲染 | 预览内容 |
| `raw` | object \| string | 否 | JSON 对象或字符串；前端格式化为文本展示，不执行 | 原始请求/响应内容 |
| `error` | ErrorInfo | 否 | `status === "error"` 时必填；`error.code`、`error.message` 非空 | 错误信息 |
| `tokenUsage` | TokenUsage | 否 | 若提供则 `total` 必填 | Token 用量 |
| `timing` | Timing | 否 | 各子字段均可选；若提供须为有限数 ≥0 | 请求计时 |

### 3.7 ErrorInfo

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `code` | string | 是 | 非空字符串，建议大写蛇形（如 `TOOL_TIMEOUT`） | 错误码 |
| `message` | string | 是 | 非空字符串 | 错误摘要消息 |
| `detail` | string | 否 | 字符串 | 补充详情 |

### 3.8 TokenUsage

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `input` | number | 否 | 有限数，≥0 | 输入 Token 数 |
| `output` | number | 否 | 有限数，≥0 | 输出 Token 数 |
| `total` | number | 是（若提供 `tokenUsage`） | 有限数，≥0；建议等于 `input + output`（非强制） | Token 合计；纳入会话 `tokenTotal` 累加 |

### 3.9 Timing

| 字段 | 类型 | 必填 | 约束 / 默认 | 说明 |
|------|------|------|-------------|------|
| `timeToFirstTokenMs` | number | 否 | 有限数，≥0，单位毫秒 | 首 Token 延迟 |
| `generationMs` | number | 否 | 有限数，≥0，单位毫秒 | 生成耗时 |
| `throughputTokPerSec` | number | 否 | 有限数，≥0，单位 tok/s（可含小数） | 生成吞吐量 |

### 3.10 全局字段约束清单

| 编号 | 约束 | 适用范围 |
|------|------|---------|
| G-01 | 时间字段采用 ISO 8601 带时区偏移、毫秒精度（如 `2026-12-15T09:30:00.000+08:00`）；比较时按解析后的绝对时间戳 | `generatedAt`、`Session.startTime/endTime`、`Round.startTime/endTime`、`Call.startTime/endTime` |
| G-02 | 起止顺序：`endTime ≥ startTime` | Session（必填）、Round（若提供）、Call（若提供） |
| G-03 | 调用 `startTime`（及 `endTime`）应落在所属会话 `[Session.startTime, Session.endTime]` 内 | Call |
| G-04 | 会话内 `call.id` 唯一；会话内 `seq` 唯一；`seq` 为正整数并随时间递增 | Call |
| G-05 | `round` 从 1 起连续编号（整数 ≥1）；`Round.round` 与 `calls[].round` 对应 | Round、Call |
| G-06 | `parentId` 为 `null` 或同一会话中更早开始的调用 id；禁止自引用和环 | Call |
| G-07 | `summary` 为单行文本、≤200 字符；完整内容由 `preview` / `raw` 承载 | Call |
| G-08 | `status === "error"` 时必须提供 `error` 对象，且 `code`、`message` 非空 | Call |
| G-09 | `durationMs` 为 ≥0 的整数毫秒；与 `endTime - startTime` 一致（容差 ≤1ms） | Call |
| G-10 | `totalDurationMs` 若提供为 ≥0 整数毫秒，并应与 `Session.endTime - Session.startTime` 一致 | Session |
| G-11 | `schemaVersion` 固定为 `"1.0"`；`workspaces`、`sessions` 为非空数组；导入请求内 `session.id`、`workspace.id` 唯一 | Dataset |
| G-12 | `workspace.id` 全局唯一；`session.workspaceId` 必须引用存在的 `Workspace.id` | Workspace、Session |
| G-13 | 可选字段缺失时不报错（`endTime`、`durationMs`、`error`、`tokenUsage`、`timing`、`preview`、`raw`、`turn` 等），由前端降级展示 | Call、Session |

---

## 4. 实体关系

### 4.1 实体关系图

```mermaid
erDiagram
    DATASET ||--|{ WORKSPACE : "包含 workspaces"
    DATASET ||--|{ SESSION : "包含 sessions"
    WORKSPACE ||--o{ SESSION : "id = workspaceId"
    SESSION ||--|{ CALL : "包含 calls"
    SESSION ||--o{ ROUND : "可选概览 rounds"
    CALL ||--o{ CALL : "parentId 自关联（0..1 父 → 0..N 子）"
    CALL ||--o| ERRORINFO : "error（status=error 必填）"
    CALL ||--o| TOKENUSAGE : "tokenUsage"
    CALL ||--o| TIMING : "timing"
    ROUND ||--o{ CALL : "callIds 可选引用"
```

### 4.2 关系说明

| 关系 | 基数 | 关联键 | 说明 |
|------|------|--------|------|
| Dataset — Workspace | 1 — N（≥1） | 包含关系 | 一个数据集文件包含一个 `workspaces` 数组 |
| Dataset — Session | 1 — N（≥1） | 包含关系 | 一个数据集文件包含一个 `sessions` 数组 |
| Workspace — Session | 1 — N（0..N） | `Session.workspaceId = Workspace.id` | 一个工作区可包含多个会话；会话必须归属一个存在的工作区；合并时允许跨来源复用同一 workspace id |
| Session — Call | 1 — N（数据模型要求 ≥1；前端渲染层容忍空数组并显示空态） | `Session.calls[]` 包含关系 | 会话全部调用位于其 `calls` 数组内，调用不独立于会话存在 |
| Session — Round | 1 — N（可选） | `Round.round = Call.round`；`Round.callIds` 引用 `Call.id` | `rounds` 是可选的概览信息，用于展示轮次标题；`roundCount` 不由 `rounds` 长度决定，而由调用 `round` 去重得到 |
| Call — Call（自关联） | 父（0..1）— 子（0..N） | `Call.parentId = 父调用.id` | `parentId = null` 为根调用；非空时指向同会话中更早开始的调用；形成父子树；无效或成环引用由前端降级为根并产生 warning |
| Call — ErrorInfo | 1 — 0..1 | 内嵌对象 `Call.error` | `status = "error"` 时必须存在；其他状态可选 |
| Call — TokenUsage | 1 — 0..1 | 内嵌对象 `Call.tokenUsage` | 可选；`total` 用于会话 Token 合计 |
| Call — Timing | 1 — 0..1 | 内嵌对象 `Call.timing` | 可选；各计时字段可选 |

### 4.3 文件级关联与合并规则

JSON 文件没有外键约束，实体关系依赖 `id` 引用与校验规则维持；文件级别关系如下：

```text
data/samples/dataset.json（只读）
  ├── workspaces[]  ──(id)──┐
  └── sessions[]            │  workspaceId 引用
        └── calls[]         │
                            ▼
data/imported/<uuid-1>.json（可写）
  ├── workspaces[]  ──(id 复用/新增，合并去重)──► 合并后的数据集 workspaces[]
  └── sessions[]（source = "imported"）
        └── calls[]（会话内自洽，parentId 仅引用同会话调用，不跨会话/跨文件）
data/imported/<uuid-2>.json ...
```

| 规则 | 说明 |
|------|------|
| 会话不跨文件 | 一个会话的 `calls`、`rounds` 完整存在于同一个文件（示例或某个导入文件）中；导入文件是删除与清理的最小持久化单元 |
| 调用不跨会话 | `Call.parentId` 只能指向同一会话内的调用，不能跨会话或跨文件引用 |
| 会话 id 全局唯一 | 示例文件与全部导入文件之间、同一导入请求内部，`session.id` 均不得重复（导入阶段强制拦截） |
| 工作区 id 可跨文件复用 | 导入请求中的 workspace id 可以与示例或已有导入数据相同；合并时按 `workspace.id` 去重，示例优先保留原定义 |
| 删除影响范围 | 删除导入会话只改动该会话所在的导入文件；不修改示例文件与其他导入文件；仅当该导入文件无剩余会话时删除该文件 |
| 来源标识 | 文件来源决定 API 派生 `source`：来自示例文件 → `sample`，来自导入目录 → `imported`；不写入文件 |

---

## 5. 派生字段与视图模型

本节严格区分三类数据：**数据文件原生字段**、**API 派生字段**、**前端视图模型字段**。后两类均不写入 `data/samples/dataset.json` 或 `data/imported/*.json`，也不在 `POST /api/v1/sessions/import` 请求中要求携带。

### 5.1 API 派生字段：`Session.source`

| 项 | 内容 |
|----|------|
| 字段 | `Session.source` |
| 类型 | `"sample"` \| `"imported"` |
| 生成方 | 后端 `dataset_service`（读取合并时派生） |
| 生成规则 | 来自 `data/samples/dataset.json` 的会话 → `"sample"`；来自 `data/imported/*.json` 的会话 → `"imported"` |
| 是否持久化 | 否。示例文件、导入文件均不含该字段；导入请求中的 `source` 等附加字段被忽略且不落盘 |
| 前端约定 | 前端 `validateTrajectory` 允许附加属性，不把 `source` 视为错误字段；`source === "imported"` 的会话归入侧边栏「本地导入」虚拟分组并显示删除入口；其余（含缺失）按内置示例对待（只读） |
| 消费位置 | `sidebarItems` 分组与来源徽标、删除按钮显示条件、只读判定、`SessionItem` 元信息 |

### 5.2 前端视图模型：`SessionSummary`

由前端领域层 `computeSessionSummary(session)`（`src/domain/metrics.js`，WP-002）基于原始 `Session` 计算；**不持久化，后端不计算**。

| 字段 | 类型 | 计算规则 |
|------|------|---------|
| `totalDurationMs` | number | 优先 `Session.endTime - Session.startTime`（两者有效且结果 ≥0）；缺失或无效时回退为 `max(call.endTime) - min(call.startTime)`（仅统计有效时间戳的调用）；两者均无效时返回 `0` 并由校验错误阻断渲染；结果向下取整且不小于 0 |
| `roundCount` | number | 会话内调用 `round` 去重后的数量；不取 `session.rounds.length`；跳号时按实际去重数量展示并已产生 warning |
| `callCount` | number | `session.calls.length`（缺失/非法按 0） |
| `statusCounts` | `{ success: number, error: number, cancelled: number, running: number }` | 初始化四项为 0，遍历调用按 `Call.status` 累加 |
| `typeCounts` | `{ user: number, llm: number, tool: number, system: number }` | 初始化四项为 0，遍历调用按 `Call.type` 累加 |
| `tokenTotal` | number | 累加每个调用的 `tokenUsage.total`（仅有限且 ≥0 的数字）；无 Token 数据时为 0 |

- 消费位置：`TopStatsBar`（总运行时长、轮次、调用数、状态细分）、侧边栏会话项元信息（`SidebarItemVM` 的 `roundCount`、`callCount`、`totalDurationMs`）、过滤匹配计数辅助信息。
- 所有计算为纯函数，不依赖 DOM / 全局状态 / 当前系统时间；相同输入必得相同输出。

### 5.3 前端视图模型：`CallVM`

由前端领域层 `buildCallViewModels(session)`（`src/domain/callViewModel.js`）与 `buildCallTree(session)`（`src/domain/tree.js`）基于原始 `Session` 计算；**不持久化，后端不计算**。字段集合与 WP-002 一致：

`CallVM{ id, parentId, childrenIds, round, turn, seq, type, name, status, summary, startAt, endAt, durationMs, startOffsetMs, offsetRatio, widthRatio, depth, tokenTotal, hasError, error, preview, raw, timing, tokenUsage }`

| 字段 | 类型 | 来源与计算规则 |
|------|------|----------------|
| `id` | string | `call.id` |
| `parentId` | string \| null | 合法父调用 id；不存在/自引用/父晚于子/成环时降级为 `null`（与 `buildCallTree` 一致）并产生 warning |
| `childrenIds` | string[] | `buildCallTree(session).childrenByParent[call.id] ?? []`，子调用按 WP-002 排序顺序 |
| `round` | number | `call.round` |
| `turn` | number \| null | `call.turn ?? null` |
| `seq` | number | `call.seq` |
| `type` | `"user"` \| `"llm"` \| `"tool"` \| `"system"` | `call.type` |
| `name` | string | `call.name` |
| `status` | `"success"` \| `"error"` \| `"cancelled"` \| `"running"` | `call.status` |
| `summary` | string | `call.summary ?? ""` |
| `startAt` | number \| null | `Date.parse(call.startTime)`（epoch 毫秒），无效为 `null` |
| `endAt` | number \| null | `call.endTime` 存在且可解析时为 `Date.parse(call.endTime)`，否则 `null` |
| `durationMs` | number \| null | 时长口径：① `call.durationMs` 与 `endAt - startAt` 差值 ≤1ms 时采用 `call.durationMs`；② 不一致（>1ms）时按 `max(0, endAt - startAt)` 计算并产生 warning；③ `durationMs` 缺失且 `endAt` 有效时按 `max(0, endAt - startAt)` 计算；④ `durationMs` 存在而 `endTime` 缺失时采用 `call.durationMs`；⑤ 两者均缺失（如 `running`）为 `null` |
| `startOffsetMs` | number | `startAt` 与会话开始时间均有效时 `startAt - sessionStart`，否则 `0` |
| `offsetRatio` | number | `totalDurationMs > 0 && startAt != null` 时 `clamp01((startAt - sessionStart) / totalDurationMs)`，否则 `0`；夹紧到 `[0, 1]` |
| `widthRatio` | number | `totalDurationMs > 0 && durationMs != null` 时 `clamp01(durationMs / totalDurationMs)`，否则 `0`；夹紧到 `[0, 1]` |
| `depth` | number | 到根调用的层级（根为 `0`，子为父 + 1；非法父引用降级后为 `0`） |
| `tokenTotal` | number \| null | `call.tokenUsage?.total ?? null` |
| `hasError` | boolean | `call.status === "error"` 或 `call.error != null` 时为 `true`，否则为 `false` |
| `error` | `{ code: string, message: string, detail?: string }` \| null | `call.error` 存在时归一化（缺失字段以安全默认补齐），否则 `null` |
| `preview` | string \| null | `call.preview ?? null` |
| `raw` | object \| string \| null | `call.raw ?? null`（保留原始对象或字符串，不预先格式化） |
| `timing` | `{ timeToFirstTokenMs: number \| null, generationMs: number \| null, throughputTokPerSec: number \| null }` \| null | `call.timing` 缺失为 `null`；存在时各缺失子字段归一化为 `null` |
| `tokenUsage` | `{ input: number \| null, output: number \| null, total: number \| null }` \| null | `call.tokenUsage` 缺失为 `null`；存在时缺失子字段归一化为 `null` |

**排序规则**：`round` 升序 → `startAt` 升序（`startAt` 为 `null` 时排在有效时间之后，按其 `seq` 参与比较）→ `seq` 升序；三者均相同按 `id` 字典序稳定排列。并行/时间重叠调用各自保留，不合并、不去重。

**父子树 `buildCallTree`**：输出 `{ roots: string[], childrenByParent: Record<string, string[]> }`；非法父引用或成环的调用降级为根；`depth` 与 `childrenIds` 由该结果派生。

**其他前端派生结构（不持久化）**：

| 视图模型 | 主要字段 | 来源 |
|----------|---------|------|
| `SidebarItemVM` | `sessionId`、`workspaceId`、`title`、`roundCount`、`callCount`、`totalDurationMs`、`status`、`startTime`、`relativeTime`、`source` | 由 `Session` + `SessionSummary` + `source` 组合，供侧边栏使用 |
| `WorkspaceGroupVM` | `workspace`、`sessions`、`sessionCount` | 工作区分组 + `SidebarItemVM` 列表；导入会话统一追加到虚拟分组「本地导入」 |
| `FilterGroup` | `round`、`title?`、`calls`、`roundDurationMs` | `filterCalls` 输出，按轮次保留匹配调用 |

### 5.4 持久化边界汇总

| 类别 | 字段示例 | 是否写入数据文件 | 生成方 |
|------|---------|-----------------|--------|
| 原生字段 | `Dataset.*`、`Workspace.*`、`Session` 除 `source` 外的字段、`Round.*`、`Call.*`、`ErrorInfo`、`TokenUsage`、`Timing` | 是 | 示例数据作者 / 导入请求 |
| API 派生字段 | `Session.source` | 否 | 后端 `dataset_service` |
| 前端视图模型字段 | `SessionSummary.*`、`CallVM.*`（`childrenIds`、`startAt`、`endAt`、`startOffsetMs`、`offsetRatio`、`widthRatio`、`depth`、`tokenTotal`、`hasError` 等）、`SidebarItemVM`、`WorkspaceGroupVM`、`FilterGroup` | 否 | 前端 `src/domain/**` / `src/stores/trajectory.js` |

---

## 6. 数据校验与一致性规则

校验职责按 **TD-06** 划分：

- **后端（边界校验）**：JSON 可解析、请求体大小、顶层结构与必填字段、工作区/会话/调用必填字段与类型、枚举、`workspaceId` 引用覆盖、`session.id` 重复检查、`status=error` 时 `error` 必填、时间可解析与起止顺序；失败不写入任何文件。
- **前端（业务校验与降级）**：`validateTrajectory` 执行完整 schema 业务校验（含 id 唯一性、`seq` 唯一、`round` 连续性、`parentId` 语义、摘要长度、`durationMs` 一致性等），`errors` 阻断渲染、`warnings` 容错；`domain` 纯函数负责统计、排序、比例、空值降级与格式化。

### 6.1 一致性规则表

| 编号 | 一致性规则 | 规则来源 | 执行方 | 违反时处理 |
|------|-----------|---------|--------|-----------|
| DC-01 | 顶层结构与必填字段：`schemaVersion === "1.0"`；`workspaces`、`sessions` 为非空数组；Workspace 的 `id`/`name` 非空且唯一；Session 的 `id`/`workspaceId`/`title`/`agent`/`model`/`status`/`startTime`/`endTime`/`calls` 必填；Call 的 `id`/`parentId`/`round`/`seq`/`type`/`name`/`status`/`startTime`/`summary` 必填；必填字段缺失或类型错误判为无效并给出字段路径 | RULE-001、WP-001 | 后端（导入边界，422 VALIDATION_ERROR）+ 前端（validateTrajectory，errors 阻断） | 后端拒绝导入且不落盘；前端阻断渲染并展示 `path: message` |
| DC-02 | 时间格式与起止顺序：全部时间字段为可解析的 ISO 8601 带时区、毫秒精度；Session/Call/Round 的 `endTime ≥ startTime`；会话必填起止时间两者均可解析 | RULE-001、WP-001 | 后端（导入边界）+ 前端（业务校验） | 非法格式或起止倒置 → 后端 422 / 前端 error；调用时间落在会话范围外 → 前端 warning（不阻断） |
| DC-03 | 枚举合法性：`Call.type ∈ {user, llm, tool, system}`；`Call.status ∈ {success, error, cancelled, running}`；`Session.status ∈ {success, failed, cancelled, running}`；会话 `failed` 与调用 `error` 不可混用 | WP-001、RULE-011 | 后端（导入边界）+ 前端（业务校验） | 后端 422 VALIDATION_ERROR；前端 error 阻断 |
| DC-04 | 标识唯一性与序号：`Workspace.id` 在数据集/请求内唯一；`Session.id` 全局唯一；同一会话内 `Call.id` 唯一；同一会话内 `Call.seq` 为唯一正整数并随时间递增；`Call.round` 为 ≥1 整数 | WP-001、RULE-003 | 后端（`session.id` 重复 → 409 DUPLICATE_SESSION_ID；请求内重复也在边界内拦截）+ 前端（会话内 `call.id`、`seq`、`round` 类型等由 validateTrajectory 校验，errors 阻断） | 冲突返回 409（含 details）且不落盘；前端对应 error 阻断 |
| DC-05 | `parentId` 语义：为 `null` 或同会话中更早开始的调用 id；禁止指向不存在调用、自引用与父子环；层级 `depth` 根为 0 | RULE-003、WP-001、WP-002 | 后端仅校验字段存在与类型（string \| null）；语义由前端 `validateTrajectory` / `buildCallTree` / `buildCallViewModels` 检查 | 后端不做语义拒绝；前端将非法引用降级为根调用并产生 warning（`sessions[i].calls[j].parentId`），不阻断渲染 |
| DC-06 | 轮次编号与轮次统计：`round` 从 1 起连续编号；`roundCount` 为会话内调用 `round` 去重后的数量；`rounds[].round` 与调用实际轮次一致 | RULE-005、WP-002 | 前端（`validateTrajectory` 产生 warning；`computeSessionSummary` 计算 `roundCount`） | `round` 跳号、`rounds` 与实际轮次不一致 → warning，正常渲染并按实际去重数量展示；调用 `round` 非 ≥1 整数 → error |
| DC-07 | 错误信息：`Call.status === "error"` 时 `error` 必填，且 `error.code`、`error.message` 为非空字符串；error 调用展示错误码与消息并红色警示 | WP-001、RULE-011 | 后端（导入边界）+ 前端（业务校验与展示） | 后端 422 VALIDATION_ERROR；前端 error 阻断或按 error 渲染警示块 |
| DC-08 | 摘要约束：`Call.summary` 必填、为字符串；约定单行且 ≤200 字符；完整内容放 `preview` / `raw` | WP-001、RULE-001 / RULE-010 | 后端校验存在与类型；前端 `validateTrajectory` 校验长度与换行 | 缺失/类型错 → 后端 422、前端 error；超过 200 字符或含换行 → 前端 warning；示例数据必须全部满足 |
| DC-09 | 调用时长口径：`durationMs ≥ 0` 且与 `endTime - startTime` 一致（容差 ≤1ms）；优先使用 `call.durationMs`；缺失或与时间戳不一致时以 `endTime - startTime` 计算 | RULE-002、WP-001、WP-002 | 前端 `validateTrajectory` / `buildCallViewModels` | 不一致（差值 > 1ms）→ warning 并按时间戳计算；`endTime` 与 `durationMs` 均缺失（如 `running`）→ `null`，展示 `—`；后端不因不一致拒绝导入（由前端 warning 处理） |
| DC-10 | 总运行时长：优先 `Session.endTime - Session.startTime`；缺失或无效时回退为最早调用 `startTime` 至最晚调用 `endTime` 的跨度；均无效则 error 阻断渲染；`Session.totalDurationMs` 若提供应与时间戳差一致 | RULE-004、WP-002 | 前端 `computeSessionSummary`（`loadTrajectory` 配套校验） | 结果向下取整且 ≥0；均无效 → error 阻断；`totalDurationMs` 缺失时回退计算，且回退与 `computeSessionSummary` 同源 |
| DC-11 | 排序与并行：调用按 `round↑ → startTime↑ → seq↑` 排序（相同以 `id` 字典序稳定排列）；并行/时间重叠调用不合并、不去重 | RULE-006、WP-002 | 前端 `buildCallViewModels` / `filterCalls` | 严格按规则排序输出，时间重叠调用各自成行 |
| DC-12 | 甘特比例：`offsetRatio = (startTime - session.startTime) / totalDurationMs`；`widthRatio = durationMs / totalDurationMs`；结果夹紧 `[0, 1]`；全页共用同一比例尺；`totalDurationMs ≤ 0` 或无效时比例为 0 | RULE-007、WP-002 | 前端 `buildCallViewModels`（消费方只读取比例字段，不重复计算） | 非有限数归 0；比例越界夹紧；组件不得另行换算 |
| DC-13 | 时长展示格式：`<1000ms` 显示 `XXX ms`；`<60s` 显示 `X.XX 秒`；`≥60s` 显示 `X 分 XX 秒`；缺失时长显示 `—` | RULE-008、WP-002 | 前端 `formatDuration` | 由展示层消费格式化结果；不出现 `undefined`/`null` 文本 |
| DC-14 | 空值降级：可选字段（`endTime`、`durationMs`、`error`、`tokenUsage`、`timing`、`preview`、`raw`、`turn` 等）缺失时不抛异常；视图模型对应值为 `null`；展示层显示 `—` 或占位文案 | RULE-014、WP-002 | 前端 `buildCallViewModels` 与展示组件 | 不崩溃、不阻断；不出现 `undefined`/`null` 字样 |
| DC-15 | 后端导入边界校验：按 04 §5.2 顺序短路执行：请求体大小（413）→ JSON 可解析（400）→ schemaVersion/非空数组/generatedAt → workspace 必填与唯一 → session 必填字段 → workspace 引用覆盖 → session.id 去重（409）→ calls 非空与 call 必填字段 → 枚举 → error 必填 → 时间可解析与顺序 → 可选字段基础类型 → 落盘；两批 422 校验（步骤 3~6、8~12）各自收集全部字段级错误一次性返回，`details` 最多 50 条并在超出时于 `error.message` 注明截断；前端仅展示 `details` 前 10 条 | TD-06、TD-05、04 §5 | 后端 `validation_service` / 请求校验异常处理器 | 任一阶段失败即返回对应错误码，不进入落盘；现有示例与导入数据保持不变 |
| DC-16 | 重复会话 ID：导入的 `session.id` 与现有示例、已导入数据或本次请求内其他会话重复 | TD-04、WP-007、04 §5 | 后端（在进程内锁内基于当前磁盘数据复核） | 返回 409 `DUPLICATE_SESSION_ID`，`details` 列出冲突路径与说明（最多 50 条），不写入任何文件 |
| DC-17 | 导入原子性与失败不改动数据：序列化在写入前完成；写入采用 进程内锁 + 同目录临时文件 + `os.replace`；任一环节失败清理临时文件 | TD-04、WP-007、04 §5 | 后端 `storage_service` | 失败返回 `STORAGE_ERROR`(500)，不产生半成品文件、不修改既有数据 |
| DC-18 | 内置示例只读：`data/samples/dataset.json` 不被任何接口写入；删除示例会话返回 403 `READONLY_SESSION`；删除接口只处理导入会话 | TD-04、WP-007、04 §6 | 后端（强制）+ 前端（示例会话不显示删除按钮，仅作体验优化） | 403 `READONLY_SESSION`；示例文件字节级不变 |
| DC-19 | 工作区覆盖与合并去重：导入请求内 `workspaces` 须覆盖其 `sessions` 引用的全部 `workspaceId`；允许复用已有 workspace id；合并时按 `workspace.id` 去重（示例优先）；会话按文件来源派生 `source` | WP-001、TD-04、04 §5 | 后端（导入边界 + `dataset_service`） | 覆盖不足 → 422 VALIDATION_ERROR；引用缺失 → 422；合法复用 → 合并成功 |
| DC-20 | 读取健壮性：示例文件或任一导入文件缺失、不可读、JSON 损坏或结构非法时返回 `STORAGE_ERROR`(500)，不返回部分数据、不崩溃、不修改任何文件；服务进程不因读取异常退出 | TD-04、01 §5.2、04 §4 | 后端 `dataset_service` / `storage_service` | 统一转换为 500 统一错误体，错误详情仅写服务端日志（不含原始内容） |
| DC-21 | 并发写安全：所有数据读取、导入写入、删除操作在同一进程内互斥锁下获取一致快照或串行执行；服务按单进程单 worker 运行；不承诺多进程并发写 | TD-04、01 §5.3 | 后端 `storage_service` | 写入失败或冲突按 DC-16 / DC-17 处理，既有数据不受影响 |
| DC-22 | 删除导入会话与空文件清理：仅从对应导入文件移除该会话及该文件内的孤立工作区；文件无剩余会话时删除该文件；重复删除已不存在会话返回 404 `SESSION_NOT_FOUND` | WP-007、04 §6 | 后端 `storage_service` | 403 / 404 / 500 按 04 §6 返回；其他文件与示例文件不受影响 |

### 6.2 校验分级

| 级别 | 触发条件 | 处理 |
|------|---------|------|
| 阻断（error） | schema 版本错误、必填字段缺失、类型/枚举错误、时间不可解析、会话起止顺序错误、会话/工作区 id 重复、调用 `id`/`seq` 重复、`round` 非 ≥1 整数、会话总时长与调用时间均无效、`status=error` 缺 `error` | 前端 `errors` 非空时阻断渲染并展示含字段路径的错误；后端导入返回 422 / 409 |
| 容错（warning） | `summary` 超长或含换行、`round` 跳号、`rounds` 与实际轮次不一致、调用时间落在会话外、`durationMs` 与时间戳不一致、`parentId` 非法/成环（降级为根）、`totalDurationMs` 与时间戳不一致 | 正常渲染并保留告警信息（`TopStatsBar` 显示告警数量与路径摘要） |
| 空值降级 | 可选字段缺失或为 `null` | 视图模型对应值为 `null`，展示 `—` 或占位文案，不报错 |

---

## 7. 数据生命周期与并发控制

### 7.1 数据生命周期

```text
① 初始化加载
   服务启动 → 解析 DATA_DIR → 读取 samples/dataset.json（只读）
   imported/ 目录不存在时按空导入集合处理；首次写入/启动时可确保目录存在
   不在启动时缓存数据集；每次 GET /api/v1/dataset 实时读取文件

② 写入前校验（导入）
   请求体大小 ≤ MAX_IMPORT_BYTES → JSON 可解析
   → 结构校验（schemaVersion/非空数组/工作区/会话必填/workspaceId 引用覆盖）
   → 加锁复核 session.id 重复（409）→ 调用/枚举/error/时间校验
   → 全部通过（并在落盘前于锁内再次复核去重）才进入落盘

③ 导入落盘
   importId = uuid4；组装待写入 Dataset JSON
   在锁内写入 data/imported/.tmp-<importId>.json → 关闭 → os.replace 为 <importId>.json
   任一步失败：清理临时文件，既有文件不变，返回错误

④ 合并读取
   加锁读取 samples + imported/*.json → 校验文件结构 → 合并 workspaces/sessions
   → 按 id 去重 → 会话附加 source → 返回 Dataset（响应不落盘）

⑤ 删除清理
   加锁定位会话来源：
     · 属于 samples → 403 READONLY_SESSION（示例文件只读）
     · 不存在 → 404 SESSION_NOT_FOUND
     · 属于某导入文件 → 移除该 session 及该文件内孤立 workspace
          · 文件无剩余 session → 删除该导入文件（不残留空文件）
          · 仍有剩余 session → 临时文件 + os.replace 原子回写
   成功后返回 200 JSON；失败返回 500 STORAGE_ERROR，原文件保持可用

⑥ 重启与恢复
   导入数据位于 data/imported/*.json，进程重启后仍可被合并读取
   .gitkeep 与 .tmp-* 被忽略；无内存缓存、无迁移脚本、无数据库状态
```

### 7.2 生命周期要点

| 阶段 | 关键规则 |
|------|---------|
| 初始化加载 | `samples/dataset.json` 缺失、不可读或结构非法 → 后续 `GET /dataset` 返回 `STORAGE_ERROR`(500)；`imported/` 目录缺失按空导入处理（写入前可自动创建目录，创建失败 → `STORAGE_ERROR`） |
| 导入校验 | 所有校验在内存中完成，不接触磁盘文件；结构校验与去重检查失败均不产生文件 |
| 导入落盘 | `importId` 由服务端 `uuid4` 生成，文件名 `<importId>.json`；不使用任何用户输入拼接路径；临时文件与目标文件位于同一目录，保证 `os.replace` 在同一文件系统内原子完成 |
| 合并读取 | 在锁内读取全部来源得到一致快照；会话顺序为示例在前、导入按文件名字典序；工作区按 id 去重且示例优先；`generatedAt` 取示例文件值，响应稳定幂等 |
| 删除清理 | 只允许删除导入会话；删除示例直接 403；孤立 workspace 仅在该导入文件内清理，不影响示例或其他导入文件中的同名工作区定义；空导入文件整体删除，仅保留 `.gitkeep` |
| 损坏文件处理 | 读取时捕获 IO/解码/JSON/结构异常并转换为 `STORAGE_ERROR`(500)；不导致进程崩溃；不自动改写或删除损坏的示例/导入文件（由使用者自行修复或删除导入文件） |
| 空导入文件处理 | 正常写入与删除流程不会产生空 `sessions` 导入文件；读取时若遇到 `sessions: []` 的合法导入文件，按无贡献跳过（不视为损坏、不改动文件）；删除流程会清理被删空的导入文件 |

### 7.3 并发控制

| 机制 | 设计 |
|------|------|
| 进程内互斥锁 | `storage_service` 持有单个 `threading.Lock`；`get_dataset` 的读取合并、导入的「复核重复 id + 写入」、删除的「定位 + 回写/删除」均在锁内执行，保证同一时刻只有一个读写操作访问数据目录，读取方不会观察到中间状态 |
| 锁持有时长 | 导入的请求解析、结构与字段校验在加锁前完成；仅在复核重复 id、序列化/写临时文件、`os.replace` 与必要清理期间持锁；锁内不做日志输出与网络 IO |
| 原子替换 | 先写同目录临时文件 `.tmp-<importId>.json`，刷新并关闭后调用 `os.replace(tmp, target)`；目标文件要么是旧完整版本，要么是新完整版本；异常时删除临时文件并返回 `STORAGE_ERROR` |
| 删除/回写原子性 | 从导入文件移除会话后：若仍有剩余会话，按「临时文件 + `os.replace`」回写；若无剩余会话，在锁内 `os.remove` 删除该文件；删除文件失败返回 `STORAGE_ERROR` |
| 损坏隔离 | 读取任一文件失败立即以 `STORAGE_ERROR` 结束本次请求，不返回部分合并结果；磁盘上的其他来源文件保持原样，不被覆盖或删除；恢复由修复/移除损坏导入文件完成 |
| 文件命名安全 | 导入文件名由服务端 UUID 生成；`importId` 仅由服务端产生，不接受客户端指定；`session_id` 仅用于匹配内部会话标识，不映射为文件路径，防止路径穿越 |
| 并发边界 | 服务按单进程单 worker 运行；互斥锁仅作用于进程内，不承诺多进程/多实例同时写同一 `DATA_DIR`；容器部署时挂载 `data/imported` 卷并保持单实例运行（详见 `07-deployment-design.md`） |
| 可重复读取 | `GET /api/v1/dataset` 无副作用，可在锁内安全并发排队读取；同一文件状态下多次调用返回相同内容 |

---

## 8. 初始化示例数据

内置示例数据集位于 `deliverables/backend/data/samples/dataset.json`，schema v1.0，只读，随代码提交。数据需满足 WP-001 的规模与覆盖要求，并作为前端数据准确性验收的对照基线；全部内容为虚构对话，不含真实凭据。

### 8.1 数据集顶层参数

| 字段 | 取值 |
|------|------|
| `schemaVersion` | `"1.0"` |
| `generatedAt` | `2026-12-15T11:05:00.000+08:00` |
| `workspaces` | 2 个工作区（`ws-1`、`ws-2`） |
| `sessions` | 3 个会话（`sess-main`、`sess-error`、`sess-quick`） |

### 8.2 工作区清单

| 工作区 id | 名称（示例） | 包含会话 |
|----------|-------------|---------|
| `ws-1` | `agent-core 研发工作区` | `sess-main`、`sess-error` |
| `ws-2` | `sandbox 快速验证` | `sess-quick` |

### 8.3 会话清单

| 会话 id | 工作区 | 标题（示例） | 轮次 | 调用数 | 会话状态 | 时间范围（+08:00） | 覆盖要点 |
|---------|--------|-------------|------|--------|---------|------------------|---------|
| `sess-main` | `ws-1` | 排查并修复支付回调超时 | 3 | 22 | `success` | `2026-12-15T09:30:00.000+08:00` ~ `09:31:52.000+08:00`（`totalDurationMs = 112000`） | 覆盖 `user` / `llm` / `tool` / `system` 四种类型；至少 1 组时间重叠的并行调用；至少 1 组 LLM → 工具 父子调用；1 次工具调用失败（`status=error`，含 `error.code`/`error.message`）后重试成功；LLM 调用包含 `tokenUsage` 与 `timing`；`durationMs = endTime - startTime` 且全部调用落在会话范围内 |
| `sess-error` | `ws-1` | 同步库存数据并处理批量写入 | 2 | 10 | `failed` | `2026-12-15T10:15:00.000+08:00` ~ `10:15:18.000+08:00`（`totalDurationMs = 18000`） | 工具调用失败且会话 `status=failed`，含 `error.code` 与 `error.message`；8~12 次调用；所有时间与时长自洽 |
| `sess-quick` | `ws-2` | 查询北京今日天气 | 1 | 5 | `running` | `2026-12-15T11:00:00.000+08:00` ~ `11:00:04.000+08:00`（`totalDurationMs = 4000`） | 短会话（4~6 次调用）；含 1 条 `running` 状态调用（省略 `endTime` 与 `durationMs`，用于验证空值降级显示 `—`）；`running` 调用 `startTime` 落在会话范围内 |

### 8.4 主示例会话 `sess-main` 覆盖细则

| 要求 | 示例数据安排 |
|------|-------------|
| 轮次 ≥3 | 3 轮（round 1 / 2 / 3）；`rounds[]` 给出每轮 `title`、起止时间与 `callIds`，且与调用 `round` 一致 |
| 调用数 ≥20 | 22 次调用：`user` 3 次、`llm` 6 次、`tool` 10 次、`system` 3 次；`seq` 1~22 会话内唯一递增 |
| 四种调用类型 | `user`（用户输入）、`llm`（模型调用）、`tool`（工具调用）、`system`（上下文压缩/系统事件）均出现 |
| 并行时间重叠 | 至少 1 组同一 LLM 发起两个并行工具调用，两者的 `[startTime, endTime]` 有重叠，各自独立成行、不合并 |
| 父子调用 | 至少 1 组 `parentId` 指向同会话更早开始的 `llm` 调用（LLM → 工具），工具调用 `parentId` 不为 `null`；其余顶层调用 `parentId = null` |
| 错误与重试 | 1 次工具调用 `status=error`，带 `error.code`、`error.message`、`error.detail`；随后同一工具的重试调用 `status=success` |
| Token 与计时 | LLM 调用的 `tokenUsage` 含 `input`/`output`/`total`，`timing` 含 `timeToFirstTokenMs`/`generationMs`/`throughputTokPerSec`；部分工具调用可省略 `tokenUsage`/`timing` |
| 内容完整性 | LLM 与关键工具调用提供 `preview` 与 `raw`（虚构内容，敏感值使用占位符），`summary` 均为单行且 ≤200 字符 |
| 时间自洽 | 每个调用 `durationMs = endTime - startTime`（毫秒整数，≥0）；所有调用 `startTime`/`endTime` 落在会话 `[09:30:00.000, 09:31:52.000]` 内；会话 `totalDurationMs = 112000` |

### 8.5 示例数据自检清单

- [ ] 共 2 个工作区、3 个会话；`ws-1` 含 `sess-main` 与 `sess-error`，`ws-2` 含 `sess-quick`。
- [ ] `sess-main`：3 轮、22 次调用，四类型齐全，含并行重叠、LLM → 工具父子、1 次 error 后重试成功、`tokenUsage` 与 `timing`。
- [ ] `sess-error`：2 轮、10 次调用，会话 `status=failed`，含 `error.code`/`error.message`。
- [ ] `sess-quick`：1 轮、5 次调用，含 1 条 `running` 调用（省略 `endTime`/`durationMs`）。
- [ ] 全部调用 `durationMs = endTime - startTime`，且时间落在所属会话范围内；`seq` 会话内唯一递增；`round` 从 1 起连续。
- [ ] 经 WP-002 `validateTrajectory` 校验得到 0 条 `errors`；`summary` 均单行且 ≤200 字符。
- [ ] 示例数据与文档检索不含任何真实 API Key / Token / 密码，敏感值均为占位符（见 §9）。

---

## 9. 数据安全与脱敏

详细威胁模型、检查清单与处置见 `08-security-design.md`；本节给出数据存储层面的安全约定。

| 方面 | 要求 |
|------|------|
| 内容虚构 | 示例数据集中的会话标题、工具名、用户输入、模型输出、错误信息、请求/响应片段全部为虚构内容；不包含真实对话、个人信息、内部地址或业务敏感数据 |
| 凭据占位 | 任何可能承载凭据的字段一律使用占位符：API Key 形如 `sk-****`，Authorization 头形如 `Bearer <REDACTED>`；示例中不得出现可用的真实 Key / Token / 密码 / Cookie |
| 导入数据本地化 | 导入数据仅由本地后端写入 `data/imported/` 并在本地浏览器展示；不上传第三方服务、不发送外部请求、不写入 CDN / 分析服务；不使用浏览器 localStorage 持久化轨迹 |
| 运行数据不入库 | `data/imported/*.json` 与临时文件被 `.gitignore` 忽略，只保留 `.gitkeep`；`.env` 不入库，`.env.example` 不含任何密钥 |
| 只读保护 | 内置示例文件 `samples/dataset.json` 不提供任何写接口；删除示例会话在后端强制返回 403 `READONLY_SESSION`；导入与删除只作用于 `imported/` |
| 路径安全 | 导入文件名由服务端 UUID 生成；`session_id` 仅用于匹配内部标识，不用于拼接文件路径；读取范围限定在 `DATA_DIR` 下的 `samples/` 与 `imported/` |
| 日志脱敏 | 服务端日志不输出请求体、轨迹 `raw` / `preview` 原文、Token、Authorization 头或完整调用内容；仅记录请求方法、路径、状态码、耗时与错误码等元信息；错误响应不暴露堆栈、绝对文件路径与内部文件名 |
| 前端渲染安全 | 所有轨迹内容（标题、名称、摘要、预览、原始内容、错误信息）以文本插值或 `textContent` 渲染，禁止 `v-html` / `innerHTML`；`raw` / `preview` 仅作为格式化文本展示；详见 `05-frontend-design.md §9` 与 `08-security-design.md` |
| 示例校验 | 交付前全量检索示例数据与文档中的 `sk-`、`api_key`、`Authorization`、`Bearer` 等关键词，确认仅存在占位符；测试夹具同样仅使用占位符 |
| 错误信息最小化 | 对外错误消息只说明错误类型与可操作提示，不回显原始字段内容、凭据或磁盘路径；字段级 `details` 仅包含 `path` 与 `message` |
