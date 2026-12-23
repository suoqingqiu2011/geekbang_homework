# 代码与设计符合性审查报告（DBA 迭代级 - 数据层）

- 审查时间：2026-12-17
- 审查角色：数据库工程师（DBA）
- 审查对象：数据层实现（`deliverables/backend/`）——覆盖 TASK-001 读接口（`GET /api/v1/dataset`）与 TASK-002 写接口（`POST /api/v1/sessions/import`、`DELETE /api/v1/sessions/{session_id}`）及 WP-001 示例数据集
- 审查依据：`design/03-database-design.md`、`design/04-api-design.md`、`design/08-security-design.md`、`plans/WP-001`、`plans/WP-007`、`plans/DES-001`、`plans/DES-002`、`check/02-design.md`
- 审查轮次：第 1 轮

> 说明：本项目按 TD-04 采用 JSON 文件存储（无关系型数据库、无 SQL、无表结构/索引/迁移脚本），`deliverables/sql/README.md` 仅作说明。故本报告以「数据模型 / 存储 / 校验 / 接口契约 / 安全」维度对照设计核对，SQL 相关项不适用（N/A）。

## 总体结论

- 检查项总数：22
- 符合：22 ｜ 不符合：0
- 质量门禁：☑ 通过（设计符合性 100%，无不符合项）

## 逐条核对

| 编号 | 检查项 | 实际实现情况 | 结论 | 证据(文件:行号) | 整改建议 |
|------|--------|------------|------|----------------|---------|
| D-001 | 架构类型与分层：单体 FastAPI + 路由→服务→存储分层 | 路由 `routes/trajectory.py` 仅做请求读取与响应构造，业务在 `dataset_service` / `validation_service` / `storage_service`，与 `02-system-architecture.md §2/§5` 一致 | 符合 | `app/api/v1/routes/trajectory.py:20-55`、`app/services/dataset_service.py:58-194` | — |
| D-003 | 模块职责边界（TD-06）：后端只做读取合并/边界校验/存储/删除，不计算 SessionSummary/CallVM | `dataset_service` 仅返回原始字段 + 派生 `source`，无任何统计/比例计算；`storage_service` 仅文件 IO 与原子写入 | 符合 | `app/services/dataset_service.py:58-107` | — |
| D-009 | 数据模型：schema v1.0 实体字段、类型、必填、枚举与 `03-database-design.md §3` 一致 | `schemas/trajectory.py` 定义 CallType/CallStatus/SessionStatus/SessionSource 四个枚举及 ErrorInfo/TokenUsage/Timing/Round/Call/Session/SessionWithSource/Workspace/Dataset/DatasetResponse/ImportResponse/DeleteResponse；camelCase alias 映射；`extra="ignore"` | 符合 | `app/schemas/trajectory.py:22-182` | — |
| D-009b | 数据模型序列化保留原始字段集合 | 统一 `model_dump(by_alias=True, exclude_unset=True)`，缺失可选字段不注入 `null`，`parentId: null` 保留；示例数据集往返序列化与原文完全一致（单测断言） | 符合 | `app/services/dataset_service.py:30-32`、`tests/test_sample_dataset.py` | — |
| S-001 | 示例数据规模与覆盖（WP-001、03 §8）：2 工作区、3 会话 | `ws-1`/`ws-2`；`sess-main`/`sess-error`/`sess-quick`；`generatedAt=2026-12-15T11:05:00.000+08:00` | 符合 | `data/samples/dataset.json:1-18` | — |
| S-002 | `sess-main`：3 轮、22 次调用、四类型齐全、并行重叠、LLM→工具父子、error 后重试成功、tokenUsage/timing | 3 轮 22 次调用（user 3 / llm 6 / tool 10 / system 3）；4 组时间重叠并行；10 组父子调用；`c-main-07` TOOL_TIMEOUT 失败、`c-main-08` 重试成功；6 个 llm 调用均含完整 tokenUsage 与 timing；`totalDurationMs=112000` | 符合 | `data/samples/dataset.json`（`sess-main`）、`tests/test_sample_dataset.py:94-179` | — |
| S-003 | `sess-error`：2 轮 10 次调用、会话 failed、含 error.code/message | 2 轮 10 次调用；`status=failed`；`c-err-07`/`c-err-10` 含 `DB_WRITE_TIMEOUT` 与 detail；`totalDurationMs=18000` | 符合 | `data/samples/dataset.json`（`sess-error`）、`tests/test_sample_dataset.py:182-195` | — |
| S-004 | `sess-quick`：1 轮 5 次调用、含 running 调用（省略 endTime/durationMs） | 1 轮 5 次调用；`c-quick-05` 为 `running` 且无 `endTime`/`durationMs`，`startTime` 落在会话范围内；`totalDurationMs=4000` | 符合 | `data/samples/dataset.json`（`sess-quick`）、`tests/test_sample_dataset.py:198-215` | — |
| S-005 | 示例数据自洽：durationMs = endTime - startTime、时间落在会话范围内、seq 唯一递增、round 连续、summary 单行 ≤200 | 单测逐调用断言全部通过；`rounds[].callIds` 与调用 `round` 一致；`rounds[].startTime/endTime` 顺序合法 | 符合 | `tests/test_sample_dataset.py:44-78` | — |
| ST-001 | 存储目录与文件清单（03 §2）：samples 只读、imported 可写 UUID 文件名 | `samples/dataset.json` 只读（无任何写接口）；导入文件 `<uuid4>.json` 写入 `data/imported/`；`.gitkeep`/隐藏文件/`.tmp-*` 读取时忽略 | 符合 | `app/services/storage_service.py:46-104,152-158` | — |
| ST-002 | 读取合并规则（03 §2.3）：示例在前、导入按文件名字典序、工作区按 id 去重（示例优先）、会话附加 source、generatedAt 取示例、空 sessions 导入文件跳过 | 实现与规则逐条一致；`get_dataset()` 幂等且不修改任何文件；`source` 仅存在于响应中，不落盘 | 符合 | `app/services/dataset_service.py:58-107`、`tests/test_dataset.py:22-131` | — |
| ST-003 | 读取健壮性（DC-20）：示例缺失/损坏、导入文件损坏/结构非法 → 500 STORAGE_ERROR，不返回部分数据、不崩溃 | 所有读取异常统一转换为 `StorageError`（500，无 details，不泄漏路径/原文）；测试覆盖缺失示例、损坏 JSON、非法结构 | 符合 | `app/services/storage_service.py:87-131`、`tests/test_dataset.py:133-171` | — |
| ST-004 | 并发与原子写入（DC-17/DC-21）：进程内 `threading.Lock` + 临时文件 + `os.replace`，失败清理临时文件 | `storage_lock()` 单锁串行化读取合并/导入/删除；`_atomic_write_json` 先写 `.tmp-<name>`、`fsync`、`os.replace`，异常清理并抛 `StorageError`；写入前完成序列化 | 符合 | `app/services/storage_service.py:40-43,135-149`、`tests/test_import.py:333-351` | — |
| V-001 | 导入校验顺序（04 §5.2）：413 → 400 → 结构 422 → 409 → 调用 422 → 落盘 | `main.py` 中间件按 Content-Length 先行 413（含 details）；`dataset_service.import_dataset` 再按实际字节数 413 → `parse_json_body` 400 → `validate_structure` 422 → 锁内去重 409 → `validate_calls` 422 → 锁内复核 + 原子写入 | 符合 | `app/main.py:139-171`、`app/services/dataset_service.py:110-155` | — |
| V-002 | 结构校验（步骤 3~6）覆盖顶层/工作区/会话必填、枚举、时间、workspaceId 引用覆盖，并一次性收集错误 | `validate_structure` 收集该批全部错误；`workspaceId` 未被请求内 workspaces 覆盖时报错；允许复用已有 workspace id | 符合 | `app/services/validation_service.py:102-223`、`tests/test_import.py:116-188` | — |
| V-003 | 会话 ID 去重（步骤 7、DC-16）：与示例/已导入/请求内重复 → 409 DUPLICATE_SESSION_ID + details | `find_duplicate_session_ids` 区分三种原因，`raise_if_duplicate_sessions` 输出 409，details 最多 50 条；去重先于调用校验；落盘前锁内二次复核 | 符合 | `app/services/validation_service.py:226-274`、`app/services/dataset_service.py:129-151`、`tests/test_import.py:228-289` | — |
| V-004 | 调用校验（步骤 8~12）：calls 非空、必填字段、枚举、error 必填、时间可解析与顺序、可选字段基础类型 | `validate_calls` 收集全部错误；`status=error` 强制 error 对象及 code/message；`turn`/`durationMs`/`tokenUsage`/`timing`/`preview`/`raw`/`rounds` 等基础类型与取值校验齐全 | 符合 | `app/services/validation_service.py:277-528`、`tests/test_import.py:154-226`、`tests/test_validation.py` | — |
| V-005 | 错误明细约束（08 §3.3）：仅 `{path, message}`、不回显原文、最多 50 条且 message 注明截断 | `details` 仅含 path/message；JSON 解析错误仅返回行列号；超出 50 条时 `message` 追加「错误数量超过 50 条，仅返回前 50 条」；单测验证不泄露原始请求体片段 | 符合 | `app/services/validation_service.py:61-69,72-99`、`tests/test_import.py:78-91,216-226`、`tests/test_validation.py:139-155` | — |
| API-001 | `GET /api/v1/dataset`：200 Dataset（sessions 含派生 source），无查询参数，幂等 | 返回 `schemaVersion`/`generatedAt`/`workspaces`/`sessions`（含 `source`）；`schemaVersion` 取示例 `"1.0"`、`generatedAt` 取示例文件值 | 符合 | `app/api/v1/routes/trajectory.py:20-33`、`tests/test_dataset.py:19-44` | — |
| API-002 | `POST /api/v1/sessions/import`：201 `{importId, importedCount, importedSessionIds, importedWorkspaceIds}`；失败不落盘；忽略附加字段 | 响应字段与顺序保持请求顺序；`importedCount == len(importedSessionIds)`；`source`/未知字段被忽略且不落盘；4xx 失败不创建/修改文件 | 符合 | `app/api/v1/routes/trajectory.py:36-45`、`app/services/dataset_service.py:110-155`、`tests/test_import.py:27-62` | — |
| API-003 | `DELETE /api/v1/sessions/{session_id}`：示例 403、不存在 404、导入 200 `{deleted:true, sessionId}`、清理孤立工作区与空文件、重复删除 404 | 实现与 04 §6 一致：先判示例归属（403）→ 遍历导入文件定位（404）→ 移除会话与孤立 workspace → 空则删文件、否则原子回写；不触碰示例与其他导入文件 | 符合 | `app/services/dataset_service.py:158-194`、`tests/test_delete.py` | — |
| SEC-001 | 路径与文件名安全（08 §3.5/§4.3）：导入文件名服务端 UUID、session_id 不参与路径构造、读取限定两个目录 | 导入文件名 `uuid4()`；`delete_session` 仅按会话标识匹配；`session_id` 含 `../` 或反斜杠时不触碰示例文件（单测覆盖） | 符合 | `app/services/storage_service.py:62-85,152-158`、`tests/test_delete.py:155-181` | — |
| SEC-002 | 数据脱敏与日志安全（08 §2/§5、03 §9）：示例仅占位符、日志不输出原文、错误不泄漏堆栈 | 示例凭据仅 `sk-****` / `Bearer <REDACTED>`；日志仅输出异常类名/文件数量；`StorageError` 等错误消息不含路径/堆栈/原文 | 符合 | `data/samples/dataset.json`、`app/services/storage_service.py:91-130`、`tests/test_sample_dataset.py:218-225` | — |

## SQL / DBA 规约适用性说明

| 规约项（dba-spec.md） | 适用性 | 说明 |
|----------------------|--------|------|
| 建表规范（D1~D6） | N/A | 无关系型数据库、无 DDL；数据模型以 schema v1.0 JSON 表达，字段约束在 `validation_service` 与 Pydantic 模型中校验 |
| 索引规范（I1~I5） | N/A | 无索引；读取规模为 KB~MB 级整文件载入 |
| SQL 编写规范（Q1~Q6） | N/A | 无 SQL |
| 事务规范（T1~T3） | N/A（等价机制已实现） | 以「进程内互斥锁 + 临时文件 + `os.replace` 原子替换 + 失败清理」保证写入原子性与失败不改动现有数据（DC-17/DC-21） |
| 变更规范（C1~C4） | N/A | 无线上库与 DDL 变更；示例数据随代码评审入库 |

## 不符合项整改记录

| 编号 | 不符合描述 | 修正措施 | 修正后验证结论 |
|------|-----------|---------|--------------|
| — | 无不符合项（迭代过程中自查修正：413 响应补充 `details` 以对齐 04 §5.2/§7.2；`status` 非字符串防哈希异常；枚举改用 `StrEnum` 通过 ruff） | 已在提交前修正并回归测试 | 符合 |

## 闭环说明

- 22 项检查全部符合，设计符合性 100%；无 Blocker/Critical。
- 迭代级验证命令：`.venv\Scripts\python.exe -m pytest` → 63 passed；`.venv\Scripts\python.exe -m ruff check app tests` → All checks passed。
- 可进入下一阶段（其余研发角色继续实现前端领域层/组件与后端其余部分，最终由架构师执行阶段 4 全量审查）。
