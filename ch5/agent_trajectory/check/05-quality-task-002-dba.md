# 代码质量审查报告（DBA 迭代级 - 数据层）

- 审查时间：2026-12-17
- 审查角色：数据库工程师（DBA）
- 审查对象：`deliverables/backend/` 数据层代码与测试（`app/core/errors.py`、`app/schemas/trajectory.py`、`app/services/*.py`、`app/api/v1/routes/trajectory.py`、`app/main.py` 413 分支、`tests/*.py`、`data/samples/dataset.json`）
- 审查依据：`specification/dba-spec.md`（SQL/数据库规约，本项目 N/A）、`design/08-security-design.md`、`design/03-database-design.md §7`、`design/01-tech-stack.md §6`（ruff、覆盖率目标）、`plans/WP-001`/`WP-007`
- 审查轮次：第 1 轮

## 总体结论

- 后端违反项：Blocker 0 ｜ Critical 0 ｜ Major 0 ｜ Minor 0
- 前端违反项：N/A（本次仅数据层后端；前端由前端开发角色负责）
- 移动端违反项：N/A
- 质量门禁：☑ 通过（无 Blocker/Critical）
- 自动化检查：`ruff check app tests` → All checks passed（0 error / 0 warning）
- 测试：`pytest` → 63 passed（1 条依赖库 DeprecationWarning，非本项目代码问题）
- 覆盖率（`pytest --cov=app`）：总体 **93%**；数据层核心模块：`schemas/trajectory.py` 100%、`core/errors.py` 100%、`api/v1/routes/trajectory.py` 100%、`services/dataset_service.py` 95%、`services/validation_service.py` 97%、`services/storage_service.py` 90%（`app/main.py` 67%，未覆盖部分为静态托管/SPA 回退等架构脚手架分支，不在本次数据层范围）

## 违反项明细

| 编号 | 端 | 规约条目 | 维度 | 等级 | 问题描述 | 证据(文件:行号) | 整改方案 |
|------|----|---------|------|------|---------|----------------|---------|
| — | 后端 | — | — | — | 无违反项 | — | — |

> 迭代中自查发现并已修正的问题（均无遗留）：
> 1. `validate_structure` 对非字符串 `status` 直接做集合成员判断可能抛 `TypeError` → 增加 `isinstance(status, str)` 守卫（`app/services/validation_service.py:169-176`）；
> 2. 413 响应缺少 `details`，与 `04-api-design.md §5.2/§7.2` 不一致 → 中间件补充 `{path:"$", message:"请求体大小超过 N 字节上限"}`（`app/main.py:151-170`）；
> 3. ruff `UP042`：`str, Enum` 改为 `StrEnum`（`app/schemas/trajectory.py:13-53`）；
> 4. 行宽超限（E501）若干 → 已折行（ruff 0 违规）。

## 维度覆盖核对

### 数据层质量维度（DBA 审查）

| 维度 | 已审查 | 发现违反 | 复核通过 | 审查要点与结论 |
|------|--------|---------|---------|---------------|
| 命名规约（TD-11） | ☑ | 0 | ☑ | Python 模块/函数/变量 snake_case、类 PascalCase、常量 UPPER_SNAKE_CASE；JSON 字段 camelCase 通过 alias 映射（`schemas/trajectory.py`）；路径参数 `session_id` snake_case |
| 分层与职责 | ☑ | 0 | ☑ | 路由（`routes/trajectory.py`）→ 服务（`dataset_service` / `validation_service` / `storage_service`）→ 存储（`data/`）；路由不拼装错误 JSON，统一抛领域异常由 `main.py` 处理器转换 |
| 数据模型与序列化 | ☑ | 0 | ☑ | `extra="ignore"` 忽略未知字段；`exclude_unset=True` 保留原始字段集合、不注入 null；`source` 仅响应派生不落盘 |
| 校验完整性 | ☑ | 0 | ☑ | 步骤 1~12 与 04 §5.2 一致；两批 422 一次性收集错误；details 仅 path/message、上限 50、message 注明截断；不因 durationMs 不一致拒绝（前端业务校验） |
| 并发与原子性 | ☑ | 0 | ☑ | 单把 `threading.Lock`（`storage_lock`）串行化读取合并/导入/删除；导入在锁内复核去重 + 写临时文件 `.tmp-<name>` + `fsync` + `os.replace`；异常清理临时文件并抛 `StorageError`；删除后空文件移除 |
| 异常处理 | ☑ | 0 | ☑ | 7 类领域异常（400/403/404/409/413/422/500）集中定义于 `core/errors.py`；读取/解析/结构非法统一转 `StorageError`；错误响应不泄漏堆栈/路径/原文；`INTERNAL_ERROR` 兜底由 main 处理器负责 |
| 日志规约 | ☑ | 0 | ☑ | 仅记录异常类名、错误项数量等元信息；不打印请求体、轨迹 `raw`/`preview` 原文、Token、Authorization |
| 路径与文件安全 | ☑ | 0 | ☑ | 导入文件名服务端 `uuid4()`；读取仅 `samples/dataset.json` 与 `imported/*.json`（排除隐藏文件与 `.tmp-*`）；`session_id` 仅匹配内部标识，不映射路径；单测覆盖 `../` 与反斜杠输入 |
| 只读保护 | ☑ | 0 | ☑ | 示例文件无写接口；删除示例会话 403 `READONLY_SESSION` 且示例文件字节级不变（单测断言） |
| 数据脱敏 | ☑ | 0 | ☑ | 示例数据仅 `sk-****`、`Bearer <REDACTED>` 占位；正则检索无真实 Key/Token |
| 复杂度与可读性 | ☑ | 0 | ☑ | 单函数职责单一；`validation_service` 拆分为 `_validate_call` / `_validate_optional_call_fields` / `_validate_session_optional_fields` / `_validate_error_info`；无深层嵌套递归遍历（固定层级字段访问，符合 08 §3.6） |
| 测试充分性 | ☑ | 0 | ☑ | 63 用例覆盖：示例数据自检（结构/覆盖/自洽/脱敏）、GET 合并与异常、POST 成功/400/409/413/422/500、DELETE 403/404/200/孤立工作区/空文件/重复删除/路径穿越、校验服务各分支；数据层核心模块行覆盖 90%~100% |
| 依赖与规范 | ☑ | 0 | ☑ | 未引入新依赖；`ruff check` 通过；`pyproject.toml` 配置沿用脚手架 |

### SQL / 数据库规约（依据 dba-spec.md）

| 维度 | 已审查 | 发现违反 | 复核通过 | 说明 |
|------|--------|---------|---------|------|
| 建表规范（D1~D6） | N/A | — | — | 无数据库/DDL（TD-04） |
| 索引规范（I1~I5） | N/A | — | — | 无索引 |
| SQL 编写规范（Q1~Q6） | N/A | — | — | 无 SQL；`deliverables/sql/README.md` 已说明 |
| 事务规范（T1~T3） | N/A | — | — | 以进程内锁 + 原子替换实现等价一致性保证 |
| 变更规范（C1~C4） | N/A | — | — | 无线上库变更 |

### 前端 / 移动端 / 运维配置

> 本次数据层任务不涉及前端组件、移动端与运维配置变更，相关维度 N/A（由对应角色在各自任务中审查）。

## 整改闭环记录

| 编号 | 违反等级 | 修正措施 | 修正后复核结论 |
|------|---------|---------|--------------|
| — | — | 无遗留违反项 | — |

## 闭环说明

- Blocker/Critical 为 0，质量门禁通过；Major/Minor 为 0。
- 验证命令与结果：
  - `.venv\Scripts\python.exe -m pytest` → `63 passed, 1 warning`
  - `.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term` → `TOTAL 793 57 93%`（数据层核心模块 90%~100%）
  - `.venv\Scripts\python.exe -m ruff check app tests` → `All checks passed!`
  - 冒烟：`GET /api/v1/dataset` → 200（3 个示例会话，source=sample）；`DELETE /api/v1/sessions/sess-main` → 403 `READONLY_SESSION`；`GET /api/v1/health` → 200
- 可进入下一阶段；最终全量代码质量审查由架构师在阶段 5 执行。
