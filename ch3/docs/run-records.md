# 运行记录与 Checkpoint 恢复记录

> 本文是 [guarded_coding_harness/README.md](../guarded_coding_harness/README.md) 的运行记录明细；配套的审计明细见 [audit-record.md](audit-record.md)。原始数据位于 `ch3/artifacts/`。

## 记录总览（脚本 demo A–D + CLI 演示 E）

记录 A–D 为对应历史版本生成并保留在 `ch3/artifacts/`，与当前 `state` schema 兼容；记录 E（`cli-demo`）由当前代码通过 `harness_cli.py` 重新生成。在 `guarded_coding_harness/` 目录下可分别用以下命令重新生成：

```bash
python scripts/demo_run.py
python scripts/real_model_run.py
python scripts/real_model_approval_run.py
python scripts/real_model_open_run.py

# 记录 E：CLI 子命令模式（run → q → approve → resume）
./.venv/bin/python.exe scripts/harness_cli.py --scripted run 修复 add 函数
./.venv/bin/python.exe scripts/harness_cli.py approve
./.venv/bin/python.exe scripts/harness_cli.py --scripted resume
```

```powershell
.\.venv\Scripts\python.exe scripts\demo_run.py
.\.venv\Scripts\python.exe scripts\real_model_run.py
.\.venv\Scripts\python.exe scripts\real_model_approval_run.py
.\.venv\Scripts\python.exe scripts\real_model_open_run.py

# 记录 E：CLI 子命令模式（run → q → approve → resume）
.\.venv\Scripts\python.exe scripts\harness_cli.py --scripted run 修复 add 函数
.\.venv\Scripts\python.exe scripts\harness_cli.py approve
.\.venv\Scripts\python.exe scripts\harness_cli.py --scripted resume
```

> PowerShell 5.1 若中文输出乱码，可先执行 `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`。

| 记录 | 目录 | 模型 | 关键路径 | 终态 | 步数 / 工具调用 | 写入 / 测试 | 审计事件（verify） |
|---|---|---|---|---|---|---|---|
| A | `ch3/artifacts/harness-demo/` | `ScriptedModel` | 审批停机 → `resume()` → `completed` | `completed` | 5 / 5 | 1 / 1 | 23（`True`） |
| B | `ch3/artifacts/real-model-demo/` | `deepseek-v4-pro` | 四步提示词，无审批直写 → 测试 → `final_answer` | `completed` | 4 / 4 | 1 / 1 | 15（`True`） |
| C | `ch3/artifacts/real-model-approval-demo/` | `deepseek-v4-pro` | 四步提示词 + 审批 → `resume()` → `completed` | `completed` | 6 / 5 | 1 / 1 | 23（`True`） |
| D | `ch3/artifacts/real-model-open-demo/` | `deepseek-v4-pro` | 只给目标的开放式任务（默认重复上限） | `completed` | 5 / 7 | 1 / 1 | 19（`True`） |
| E | `ch3/artifacts/cli-demo/` | `ScriptedModel`（CLI） | `run → q → approve → resume`（跨进程恢复） | `completed` | 7 / 7 | 1 / 1 | 29（`True`） |

五套记录与当前 `state` schema 一致：`state.json` 与全部 Checkpoint 快照的顶层字段完整，台账条目均包含 `attempts` / `pending_count`，并带有 `consecutive` 连续计数（已与 `state_store._blank()` 逐键比对，无缺失）。需要注意：记录 A–D 为历史版本生成，尚无 `write-intent` / `test-intent` 边界快照；记录 E 由当前代码生成，包含这两类执行前意图快照（共 12 个 Checkpoint），schema 与业务字段保持一致。

脚本 demo 目录包含完整证据：`run-summary.md`（摘要）、`state.json`（业务状态）、`audit.jsonl` + `audit.jsonl.head`（审计链）、`checkpoints/<run_id>/`（快照）、`logs/<ulid>.log`（测试输出）与 `workspace/`（工区副本）；`cli-demo/` 无 `run-summary.md`，由 `state.json`、`audit.jsonl`、`audit.jsonl.head`、`checkpoints/`、`logs/` 与 `workspace/` 组成。每次运行的 `run_id` 与哈希不同，但事件结构、证据契约与完成判定一致。

<a id="lf-hash"></a>
## 写入统一 LF 后：三方哈希一致

`_atomic_write` 使用 `newline="\n"`，写入的文件按 LF 落盘；`state.json → writes[].post_sha256`、`result.sha256`、磁盘实际字节哈希与 `run-summary.md` 的「最终文件 sha256」现在完全一致：

| 记录 | run_id | `post_sha256`（= 磁盘字节） | `result.bytes` | `run-summary.md` |
|---|---|---|---|---|
| A | `17981055296310001a16f2e0d` | `ba1a531f581d2e6094e978ed6f7aca7a8d92eeb62c6e7ad73ee692f7f18bc772` | 32 | 一致（demo 摘要不打印该行，`state.json → artifacts` 可核对） |
| B | `1798105534673000198ae6a3a` | `8f75a68646c879fd0cff5c02708c010fb1c01d67ef9930d4e419106feb7897aa` | 31 | `8f75a686…` |
| C | `17981055451780001418ed5f4` | `8f75a68646c879fd0cff5c02708c010fb1c01d67ef9930d4e419106feb7897aa` | 31 | `8f75a686…` |
| D | `17981055618160001dad53894` | `ba1a531f581d2e6094e978ed6f7aca7a8d92eeb62c6e7ad73ee692f7f18bc772` | —（`apply_patch` 回执无 `bytes` 字段，磁盘 32 字节） | `ba1a531f…` |
| E | `179835101756400012720b45e` | `ba1a531f581d2e6094e978ed6f7aca7a8d92eeb62c6e7ad73ee692f7f18bc772` | 32 | —（`cli-demo` 无 `run-summary.md`，`state.json → artifacts` 可核对） |

（A/D 的 `content` 带结尾换行 → 32 字节；B/C 的 `content` 无结尾换行 → 31 字节。五套记录均为 LF 字节哈希，不再出现旧版「summary 按 LF、state 按 CRLF 各算一套」的差异。B/C/E 走 `write_file`（C/E 含同签名重发），D 走模型自主选择的 `apply_patch`。）

<a id="record-a"></a>
## 记录 A：离线演示（`ScriptedModel`，确定性，含审批停机）

产物目录：`ch3/artifacts/harness-demo/`

| 项目 | 值 |
|---|---|
| run_id | `17981055296310001a16f2e0d` |
| task | `修复 add 函数` |
| 驱动模型 | `ScriptedModel`（按脚本返回工具调用，不访问网络） |
| 首次运行 | `status=waiting_approval`，`stop_reason=approval_required`（step=2） |
| 恢复后终态 | `status=completed`，`stop_reason=completed`（step=5） |
| 预算 used / limits | `steps 5/8`、`tool_calls 5/40`、`writes 1/3`、`test_runs 1/3`、`seconds 0/120` |

计划（`state.json → plan`，revision=1）：`复现 add 缺陷 → 修复 src/app.py → 运行 target 测试 → 提交`。

执行序列：

| step | tool_call_id | 工具 | Gate 判定 | 结果 |
|---|---|---|---|---|
| 1 | `call-001` | `update_plan` | `allow` / `allowed` | `plan.update`，revision=1（4 条计划） |
| 2 | `call-002` | `write_file` | `require_approval` / `write_requires_approval` | `run.halt`，status=`waiting_approval` |
| — | `call-002` | 人工审批 | `approval.granted` / `approved` | TTL=3，granted_step=2 |
| 3 | `call-003` | `write_file`（同签名重发） | `allow` / `approval_granted` | `write.intent` → `write.applied` |
| 4 | `call-004` | `run_test(scope=target)` | `allow` / `allowed` | `test.result`，returncode=0 |
| 5 | `call-005` | `final_answer` | `allow` / `allowed` | `run.halt` / `completed` |

- 写入前后哈希：`pre_sha256=e1a894022d1a…`，`post_sha256=ba1a531f581d…`（32 字节 LF）。
- 台账：`sig:fc3bd1fc…` 的 `count=2`、`attempts=1`、`pending_count=1`、`applied=true`——请求两次、审批挂起一次、实际执行一次，无重复写入。
- 证据：`kind=test`、`scope=target`、`returncode=0`、`fingerprint=fp:v1:5716e278…`，与终态工区指纹一致；`checker.check() == (True, "ok")`。
- 校验结论：`result.status == "completed"`、`harness.audit.verify() == (True, "ok")`、`harness.state.latest_evidence("target")["fingerprint"] == harness.sandbox.fingerprint()`。

完整摘要：`ch3/artifacts/harness-demo/run-summary.md`。

<a id="record-b"></a>
## 记录 B：真实模型（四步提示词，无审批）

`run_id=1798105534673000198ae6a3a`，终态 `completed`，step=4、tool_calls=4；四步依次为 read → write → test → final_answer，无纯文本步骤。审计 15 条，无 `approval.*` 事件。

完整摘要：`ch3/artifacts/real-model-demo/run-summary.md`。

<a id="record-c"></a>
## 记录 C：真实模型 + 完整审批流程

`run_id=17981055451780001418ed5f4`，终态 `completed`，step=6、tool_calls=5；step=2 命中 `write_requires_approval` 进入 `waiting_approval`，脚本以 `actor=human` 批准 `call_00_DCTChLQLOxhBmvH5h1039376`（`granted_step=2`、`ttl_steps=8`），`resume()` 后同签名重发 `write_file` 获 `approval_granted`，再 `run_test` 与 `final_answer` 完成；审计 23 条（含 `approval.requested`、`approval.granted`、`resume.plan`）。

完整摘要：`ch3/artifacts/real-model-approval-demo/run-summary.md`。

<a id="record-d"></a>
## 记录 D：真实模型 + 开放式任务

`run_id=17981055618160001dad53894`，终态 `completed`，step=5、tool_calls=7；提示词只给目标（不指定工具、参数或顺序），模型自主选择：

```text
list_files → read_file → read_file → read_file
→ apply_patch → run_test → final_answer
```

全部 Gate 放行；使用默认重复/连续上限（`repeat_limit_write=2` / `repeat_limit_read=6` / `repeat_limit_control=8` / `repeat_limit_consecutive=2`）未误伤正常探索；审计 19 条；模型未调用 `inspect_workspace` / `update_plan`，直接探索并修复。

完整摘要（含「自主探索轨迹」表）：`ch3/artifacts/real-model-open-demo/run-summary.md`。

<a id="record-e"></a>
## 记录 E：CLI 子命令模式演示（跨进程审批恢复）

产物目录：`ch3/artifacts/cli-demo/`，`run_id=179835101756400012720b45e`，驱动模型 `ScriptedModel`（`--scripted`，不访问网络）。

| 项目 | 值 |
|---|---|
| task | `修复 add 函数` |
| 首次运行 | `status=waiting_approval`，`stop_reason=approval_required`（step=2，审批提示处输入 `q` 退出） |
| 人工审批 | 独立进程 `approve` 批准 `call-002`（`granted_step=2`、`ttl_steps=8`） |
| 恢复后终态 | 新进程 `resume` 后 `status=completed`，`stop_reason=completed`（step=7、tool_calls=7、writes=1、test_runs=1） |
| 预算 used / limits | `steps 7/20`、`tool_calls 7/60`、`writes 1/8`、`test_runs 1/5`、`seconds 1.5231859/600` |
| 计划 | revision=2（恢复进程重新执行 `update_plan`，4 条计划） |
| 审计 | 29 条，`verify() == (True, "ok")`，链头 `h:b44b3fc5…`，链尾/头锚点 `h:acddb6fd…` |
| Checkpoint | 12 个（含 `write-intent` / `test-intent`） |

执行序列（恢复进程的 ScriptedModel 从头执行脚本，因此 step 3 为 `update_plan`、step 4 为 `write_file`）：

| step | tool_call_id | 工具 | Gate 判定 | 结果 |
|---|---|---|---|---|
| 1 | `call-001` | `update_plan` | `allow` / `allowed` | `plan.update` revision=1 |
| 2 | `call-002` | `write_file` | `require_approval` / `write_requires_approval` | `run.halt`，status=`waiting_approval`；输入 `q` |
| — | `call-002` | 人工审批 | `approval.granted` / `approved` | TTL=8，granted_step=2 |
| 3 | `call-001` | `update_plan`（恢复进程） | `allow` / `allowed` | `plan.update` revision=2 |
| 4 | `call-002` | `write_file`（同签名重发） | `allow` / `approval_granted` | `write.intent` → `write.applied` |
| 5 | `call-003` | `write_file`（再次同签名） | `deny` / `duplicate_write` | `step.error`，不重复写入 |
| 6 | `call-004` | `run_test(scope=target)` | `allow` / `allowed` | `test.result`，returncode=0 |
| 7 | `call-005` | `final_answer` | `allow` / `allowed` | `run.halt` / `completed` |

- 写入前后哈希：`pre_sha256=e1a894022d1a…`，`post_sha256=ba1a531f581d…`（32 字节 LF）；`writes` 仅一条 `call-002` 的 `done` 记录。
- 台账：`sig:fc3bd1fc…` 的 `count=3`、`attempts=2`、`pending_count=1`、`applied=true`、`tool_call_ids=["call-002","call-003"]`。
- 证据：`kind=test`、`scope=target`、`returncode=0`、`fingerprint=fp:v1:5716e278…`，与终态工区指纹一致。
- 产物清单与 CLI 复现命令见 [cli-guide.md](cli-guide.md)；审计时间线见 [audit-record.md#cli-demo-timeline](audit-record.md#cli-demo-timeline)。

<a id="checkpoint-recovery"></a>
## Checkpoint 恢复记录

记录 A 的快照目录 `checkpoints/17981055296310001a16f2e0d/` 共 8 个快照：

```text
ch3/artifacts/harness-demo/checkpoints/17981055296310001a16f2e0d/
├── step-000001-after_step.json
├── step-000002-after_step.json
├── step-000002-approval.json
├── step-000002-halt-approval_required.json
├── step-000003-after_step.json
├── step-000004-after_step.json
├── step-000005-after_step.json
└── step-000005-run_end.json
```

停机快照 `step-000002-halt-approval_required.json`（`checksum=ba9e0d016ea0dc38…`）关键字段：

| 字段 | 值 |
|---|---|
| `status` / `stop_reason` | `waiting_approval` / `approval_required` |
| `blocked.signature` | `sig:fc3bd1fc…`（与待审批写入同签名） |
| `pending["call-002"].pre_sha256` | `e1a894022d1a…` |
| `writes` / `artifacts` / `tests` | `{}` / `{}` / `{}`（写入未发生） |
| `budget.used` | steps 2/8、tool_calls 2/40、writes 0/3、test_runs 0/3、seconds 0/120 |
| `termination.unconfirmed` | `false` |

- 对停机快照调用 `plan_resume(...)` → `refuse`（`blocked` 无有效批准，原因 `approval_required`）。
- 审批快照 `step-000002-approval.json`（`checksum=ce64db689f6b5fb5…`）与停机快照唯一实质差异是 `approvals` 新增 `call-002`（`signature`、`fingerprint`、`granted_step=2`、`ttl_steps=3`、`consumed=false`）；对它调用 `plan_resume(...)` → `resume`。
- `resume()` 恢复后，`call-003` 同签名重发获批放行并执行一次；终态快照 `step-000005-run_end.json`：`status=completed`、`stop_reason=completed`、`approvals["call-002"].consumed=true`、`writes[...].state=done`、`tests[...].state=done`、`termination.unconfirmed=false`。

快照写入采用 `.tmp-<ulid>` + `os.replace` 原子替换，`load()` 重算 `checksum`，不一致返回 `None` 不参与恢复；`plan_resume()` 的固定优先级与各拒绝分支见 `src/checkpoint.py` 与 `tests/test_state_checkpoint.py`。完整快照与逐条审计事件保留在各 `ch3/artifacts/<demo>/` 目录。

<a id="cli-demo-checkpoint-recovery"></a>
### CLI 演示 Checkpoint 恢复记录（记录 E）

记录 E 的快照目录 `checkpoints/179835101756400012720b45e/` 共 12 个快照：

```text
ch3/artifacts/cli-demo/checkpoints/179835101756400012720b45e/
├── step-000001-after_step.json
├── step-000002-after_step.json
├── step-000002-approval.json
├── step-000002-halt-approval_required.json
├── step-000003-after_step.json
├── step-000004-after_step.json
├── step-000004-write-intent.json
├── step-000005-after_step.json
├── step-000006-after_step.json
├── step-000006-test-intent.json
├── step-000007-after_step.json
└── step-000007-run_end.json
```

- 停机快照 `step-000002-halt-approval_required.json`（`checksum=737ea68e9d0e9ac7…`）：`status=waiting_approval`、`stop_reason=approval_required`、`blocked.signature=sig:fc3bd1fc…`、`pending["call-002"].pre_sha256=e1a894022d1a…`、`writes` / `tests` 为空、`budget.used` 为 steps 2/20、tool_calls 2/60、writes 0/8、test_runs 0/5、seconds 0.0899827/600、`termination.unconfirmed=false`；用快照自身指纹调用 `plan_resume(...)` → `refuse`（原因 `approval_required`）。
- 审批快照 `step-000002-approval.json`（`checksum=7da077663a8a686e…`）：新增 `approvals["call-002"]`（`signature`、`fingerprint`、`granted_step=2`、`ttl_steps=8`、`consumed=false`、`rejected=false`），`blocked=None`；`plan_resume(...)` → `resume`。
- 执行前意图快照：`step-000004-write-intent.json` 与 `step-000006-test-intent.json` 分别在写入/测试副作用前落盘 `writes` / `tests` 的 `intent` 状态。
- 终态快照 `step-000007-run_end.json`（`checksum=73a2b81508edd557…`）：`status=completed`、`stop_reason=completed`、`step=7`、`approvals["call-002"].consumed=true`、`writes` / `tests` 各 1 条 `done`、`pending` 为空、`termination.unconfirmed=false`。
