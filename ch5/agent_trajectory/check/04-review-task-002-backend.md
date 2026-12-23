# 代码与设计符合性审查报告（后端开发迭代级 - TASK-002）

- 审查时间：2026-12-17
- 审查角色：后端开发
- 审查对象：TASK-002 后端实现（`deliverables/backend/`）——`POST /api/v1/sessions/import`、`DELETE /api/v1/sessions/{session_id}`、导入校验与原子持久化、删除清理及对应测试
- 审查依据：`plans/DES-002-轨迹导入增强验收测试与交付材料.md`、`design/03-database-design.md §6/§7`、`design/04-api-design.md §5/§6/§7`、`design/08-security-design.md §3`、`plans/WP-007`、`check/02-design.md`
- 审查轮次：第 1 轮

> 说明：TASK-002 后端写接口与数据层由 DBA 完成实现，后端开发角色按 DES-002 完成接口验收、补充并发/多会话/可选字段/共享工作区等验收用例并做整体符合性核对；本项目无 SQL/数据库，SQL 相关项 N/A。

## 总体结论

- 检查项总数：12
- 符合：12 ｜ 不符合：0
- 质量门禁：☑ 通过（设计符合性 100%，无不符合项）

## 逐条核对

| 编号 | 检查项 | 实际实现情况 | 结论 | 证据(文件:行号) | 整改建议 |
|------|--------|------------|------|----------------|---------|
| I-001 | `POST /api/v1/sessions/import` 契约（`04 §5`、`DES-002 §3`）：请求体 Dataset JSON；201 返回 `{importId, importedCount, importedSessionIds, importedWorkspaceIds}`；附加字段（如 `source`）忽略且不落盘 | 响应字段齐全且顺序与请求一致；`importedCount == len(importedSessionIds)`；`source`/`unknownField` 不落盘；`importId` 为服务端 uuid4 | 符合 | `app/api/v1/routes/trajectory.py:36-45`、`app/services/dataset_service.py:110-155`、`tests/test_import.py:27-62` | — |
| I-002 | 校验顺序（`04 §5.2`）：请求体大小 413 → JSON 400 → 结构/引用 422 → 会话 ID 去重 409 → 调用 422 → 原子落盘 | `main.py` 中间件按 Content-Length 413 + `import_dataset` 实际字节数 413 → `parse_json_body` 400 → `validate_structure` 422 → 锁内去重 409 → `validate_calls` 422 → 锁内复核 + 写入；去重先于调用校验（有测试） | 符合 | `app/main.py:151-180`、`app/services/dataset_service.py:110-155`、`tests/test_import.py:273-289` | — |
| I-003 | 错误码与 details 约束（`04 §7`、`08 §3.3`）：`INVALID_JSON` 400、`DUPLICATE_SESSION_ID` 409、`PAYLOAD_TOO_LARGE` 413、`VALIDATION_ERROR` 422、`STORAGE_ERROR` 500；details 仅 `{path, message}`、最多 50 条、不回显原文 | 错误码与状态码逐一对应；JSON 解析错误仅返回行列号；`details` 截断至 50 并在 `message` 注明；测试验证不泄露请求体原文片段 | 符合 | `app/services/validation_service.py:72-99,226-274`、`tests/test_import.py:78-113,216-226`、`tests/test_validation.py` | — |
| I-004 | 会话 ID 去重规则（`03 §6.1 DC-16`、`04 §5.2` 步骤 7）：与示例、已导入、请求内重复分别给出明细；409 不落盘 | `find_duplicate_session_ids` 区分三种原因；`raise_if_duplicate_sessions` 输出 409 与 details；失败后导入目录为空、现有数据不变 | 符合 | `app/services/validation_service.py:226-274`、`tests/test_import.py:228-289` | — |
| I-005 | 导入持久化（`03 §2/§7`、`DES-002 §4`）：写入 `data/imported/<importId>.json`；不含 `source` 与视图模型；原子写入；失败不产生半成品且不改动现有数据 | 文件内容为清洗后的 Dataset JSON；`_atomic_write_json` 先写 `.tmp-<name>` + `fsync` + `os.replace`；`os.replace` 失败返回 500 `STORAGE_ERROR` 且清理临时文件、目录无残留；失败导入（422）后 GET 数据集与导入目录不变 | 符合 | `app/services/storage_service.py:135-158`、`tests/test_import.py:27-62,308-350` | — |
| I-006 | 并发控制（`03 §7.3 DC-21`）：进程内 `threading.Lock` 串行化读取合并/导入/删除；并发导入同一会话仅 1 次成功，不产生重复文件或损坏 | `storage_lock()` 单锁；落盘前锁内二次复核去重；新增并发测试（4 线程同时导入同一会话）：1 成功、其余 409/500，导入目录仅 1 个完整文件 | 符合 | `app/services/storage_service.py:40-43`、`app/services/dataset_service.py:129-151`、`tests/test_import.py:437-466` | — |
| I-007 | 删除接口契约（`04 §6`、`DES-002 §3`）：`DELETE /api/v1/sessions/{session_id}`：示例 403 `READONLY_SESSION`；不存在/重复删除 404 `SESSION_NOT_FOUND`；导入会话 200 `{deleted: true, sessionId}`；清理孤立工作区；空文件删除；仅影响匹配文件 | 实现与契约一致；示例文件字节级不变；删除后无剩余会话则删除导入文件、否则原子回写；其他导入文件字节级不变；重复删除返回 404 | 符合 | `app/services/dataset_service.py:158-194`、`tests/test_delete.py:19-142` | — |
| I-008 | 孤立工作区清理边界（`04 §6.2`）：仅移除该导入文件内不再被任何剩余会话引用的 workspace；仍被引用的工作区保留 | 删除后按剩余会话引用的 `workspaceId` 过滤；新增测试：两会话共享 `ws-shared` 时删除其一，工作区保留、另一会话保留 | 符合 | `app/services/dataset_service.py:168-188`、`tests/test_delete.py:183-210` | — |
| I-009 | 路径与文件名安全（`08 §3.5/§4.3`）：导入文件名服务端 UUID；`session_id` 不映射为文件路径；读取限定 `DATA_DIR/samples` 与 `DATA_DIR/imported` | 导入文件名 `uuid4()`；删除仅按会话标识匹配；`session_id` 含 `../`、反斜杠时返回 404/405 且不触碰示例文件（测试覆盖） | 符合 | `app/services/storage_service.py:62-85,152-158`、`tests/test_delete.py:155-180` | — |
| I-010 | 多会话/多工作区与可选字段保真（`03 §3`、`WP-007`）：导入多个会话/工作区时保持请求顺序；`rounds`/`turn`/`preview`/`raw`/`tokenUsage`/`timing`/`error` 完整保留并可经 `GET /dataset` 读回 | 新增测试：多会话多工作区 `importedCount=2`、ID 顺序保持、GET 后顺序与 `source` 正确；可选字段导入后逐项与源数据一致 | 符合 | `tests/test_import.py:352-435` | — |
| I-011 | 测试覆盖（`DES-002 §5/§8`、`WP-009` 后端部分）：导入成功与 400/409/413/422/500 分支、删除 403/404/200 与异常分支、校验服务分支 | `test_import.py`、`test_delete.py`、`test_validation.py` 覆盖全部错误分支与成功路径；新增 4 个验收用例；`tests/` 共 72 用例通过 | 符合 | `tests/test_import.py`、`tests/test_delete.py`、`tests/test_validation.py` | — |
| I-012 | 未偏离设计：未新增依赖、未改变接口契约/错误码/消息口径、未修改示例数据文件 | 接口路径/响应字段/错误码与 `04-api-design.md` 一致；`requirements*.txt` 无新增；`data/samples/dataset.json` 未被写入（只读保护） | 符合 | `backend/requirements*.txt`、`app/api/v1/routes/trajectory.py`、`tests/test_delete.py:19-29` | — |

## 不符合项整改记录

| 编号 | 不符合描述 | 修正措施 | 修正后验证结论 |
|------|-----------|---------|--------------|
| — | 无不符合项（本轮迭代补充 4 个验收用例：多会话/工作区顺序、可选字段保真、并发导入、共享工作区保留） | 已补充并通过 | 符合 |

## 闭环说明

- 12 项检查全部符合，设计符合性 100%；无 Blocker/Critical。
- 验证命令：`.venv\Scripts\python.exe -m pytest` → `72 passed`；`.venv\Scripts\python.exe -m ruff check app tests` → `All checks passed`。
- TASK-002 后端部分可交付；前端导入交互与文档/截图由前端开发角色完成，最终由架构师执行阶段 4 全量审查。
