# 审计记录

> 本文是 [guarded_coding_harness/README.md](../guarded_coding_harness/README.md) 的审计明细；配套的运行记录见 [run-records.md](run-records.md)。原始数据位于 `ch3/artifacts/<demo>/audit.jsonl` 与 `audit.jsonl.head`。

## 结构

`audit.jsonl` 每行一条事件，含 `seq`、`event`、`decision`、`rule`、`actor`、`tool_call_id`、`detail`、`prev_hash`、`hash`；相邻记录由哈希链串联，`audit.jsonl.head` 保存 `{seq, hash}` 头锚点。删除尾部记录、清空日志或锚点不一致都会使 `verify()` 失败（用例见 `tests/test_audit.py`）。

## 五套记录的校验结果（记录 A–D + CLI 演示）

| 记录 | 目录 | 事件数 | 链头 `h:…` | 链尾 `h:…` | `verify()` |
|---|---|---|---|---|---|
| A | `ch3/artifacts/harness-demo/` | 23 | `443999f8…` | `647e6cdd…` | `(True, "ok")` |
| B | `ch3/artifacts/real-model-demo/` | 15 | `0919daac…` | `80e39e16…` | `(True, "ok")` |
| C | `ch3/artifacts/real-model-approval-demo/` | 23 | `f7834e3e…` | `18b26039…` | `(True, "ok")` |
| D | `ch3/artifacts/real-model-open-demo/` | 19 | `c70145ba…` | `938cd077…` | `(True, "ok")` |
| E（CLI 演示） | `ch3/artifacts/cli-demo/` | 29 | `b44b3fc5…` | `acddb6fd…` | `(True, "ok")` |

校验方式（在 `ch3/` 目录下执行）：

```python
import sys
sys.path.insert(0, "guarded_coding_harness/src")
from audit import AuditLog

ok, message = AuditLog("artifacts/harness-demo/audit.jsonl").verify()
print(ok, message)   # True ok

ok, message = AuditLog("artifacts/cli-demo/audit.jsonl").verify()
print(ok, message)   # True ok
```

CLI 演示记录也可在 `guarded_coding_harness/` 下直接校验：

```bash
./.venv/bin/python.exe scripts/harness_cli.py audit --verify
# 共 29 条事件。
# 审计链校验：通过（ok）
```

```powershell
cd C:\projet\homework\ch3\guarded_coding_harness
.\.venv\Scripts\python.exe scripts\harness_cli.py audit --verify
# 共 29 条事件。
# 审计链校验：通过（ok）
```

> PowerShell 5.1 若中文输出乱码，可先执行 `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`。

记录 A–D 的完整时间线可在各自 `run-summary.md` 中直接查看；`cli-demo` 无 `run-summary.md`，可用上面的 `harness_cli.py audit` 打印，或查看 `ch3/artifacts/cli-demo/audit.jsonl`。

<a id="record-a-timeline"></a>
## 记录 A 的审计时间线（23 条，`seq` 1–23 连续）

| seq | event | decision | rule | tool_call_id |
|---|---|---|---|---|
| 1 | `run.start` | `start` | `run` | — |
| 2 | `gate.decision` | `allow` | `allowed` | `call-001` |
| 3 | `gate.batch` | `batch` | `commit` | — |
| 4 | `plan.update` | `allow` | `update_plan` | `call-001` |
| 5 | `gate.decision` | `require_approval` | `write_requires_approval` | `call-002` |
| 6 | `approval.requested` | `require_approval` | `write_requires_approval` | `call-002` |
| 7 | `gate.batch` | `batch` | `commit` | — |
| 8 | `run.halt` | `approval_required` | `ApprovalRequired` | — |
| 9 | `approval.granted` | `allow` | `approved` | `call-002` |
| 10 | `resume.plan` | `resume` | `可恢复` | — |
| 11 | `run.start` | `resume` | `resume` | — |
| 12 | `gate.decision` | `allow` | `approval_granted` | `call-003` |
| 13 | `gate.batch` | `batch` | `commit` | — |
| 14 | `write.intent` | `intent` | `write_file` | `call-003` |
| 15 | `write.applied` | `allow` | `write_file` | `call-003` |
| 16 | `gate.decision` | `allow` | `allowed` | `call-004` |
| 17 | `gate.batch` | `batch` | `commit` | — |
| 18 | `test.intent` | `intent` | `run_test` | `call-004` |
| 19 | `test.result` | `allow` | `run_test` | `call-004` |
| 20 | `gate.decision` | `allow` | `allowed` | `call-005` |
| 21 | `gate.batch` | `batch` | `commit` | — |
| 22 | `final.answer` | `allow` | `final_answer` | `call-005` |
| 23 | `run.halt` | `completed` | `run_end` | — |

<a id="cli-demo-timeline"></a>
## CLI 演示审计时间线（记录 E，29 条，`seq` 1–29 连续）

对应目录 `ch3/artifacts/cli-demo/`，`run_id=179835101756400012720b45e`，流程为子命令模式 `run → q → approve → resume`（跨进程恢复）。

| seq | event | decision | rule | tool_call_id |
|---|---|---|---|---|
| 1 | `run.start` | `start` | `run` | — |
| 2 | `gate.decision` | `allow` | `allowed` | `call-001` |
| 3 | `gate.batch` | `batch` | `commit` | — |
| 4 | `plan.update` | `allow` | `update_plan` | `call-001` |
| 5 | `gate.decision` | `require_approval` | `write_requires_approval` | `call-002` |
| 6 | `approval.requested` | `require_approval` | `write_requires_approval` | `call-002` |
| 7 | `gate.batch` | `batch` | `commit` | — |
| 8 | `run.halt` | `approval_required` | `ApprovalRequired` | — |
| 9 | `approval.granted` | `allow` | `approved` | `call-002` |
| 10 | `resume.plan` | `resume` | `可恢复` | — |
| 11 | `run.start` | `resume` | `resume` | — |
| 12 | `gate.decision` | `allow` | `allowed` | `call-001` |
| 13 | `gate.batch` | `batch` | `commit` | — |
| 14 | `plan.update` | `allow` | `update_plan` | `call-001` |
| 15 | `gate.decision` | `allow` | `approval_granted` | `call-002` |
| 16 | `gate.batch` | `batch` | `commit` | — |
| 17 | `write.intent` | `intent` | `write_file` | `call-002` |
| 18 | `write.applied` | `allow` | `write_file` | `call-002` |
| 19 | `gate.decision` | `deny` | `duplicate_write` | `call-003` |
| 20 | `gate.batch` | `batch` | `commit` | — |
| 21 | `step.error` | `deny` | `duplicate_write` | `call-003` |
| 22 | `gate.decision` | `allow` | `allowed` | `call-004` |
| 23 | `gate.batch` | `batch` | `commit` | — |
| 24 | `test.intent` | `intent` | `run_test` | `call-004` |
| 25 | `test.result` | `allow` | `run_test` | `call-004` |
| 26 | `gate.decision` | `allow` | `allowed` | `call-005` |
| 27 | `gate.batch` | `batch` | `commit` | — |
| 28 | `final.answer` | `allow` | `final_answer` | `call-005` |
| 29 | `run.halt` | `completed` | `run_end` | — |

其中 `seq 19/21` 是跨进程恢复后同签名重发 `write_file` 被 `duplicate_write` 拒绝的审计留痕（G4/A1）；`seq 9/10/11` 与 `seq 15/17/18` 分别对应审批票、恢复计划与写入执行。

## 按 tool_call_id 还原决策链

`audit.trace(tool_call_id)` 返回该调用相关的全部事件（`gate.decision`、`approval.requested` / `approval.granted`、`write.intent`、`write.applied`、`test.intent`、`test.result`、`step.error` 等）；`audit.by_run(run_id)` 可按 run 取出完整事件序列。对应验收点：

- **A1**：`tests/test_audit.py::test_a1_denied_call_is_traceable_with_rule_and_actor` —— 被拒调用含 `rule`、`decision`、`actor`、`tool_call_id`。
- **A2**：`tests/test_audit.py::test_a2_run_reconstruction_and_hash_chain` 与 `test_step_error_is_audited_when_gate_denies` —— 一次完整任务可关联 Gate、Sandbox、State、Approval 与执行结果；另有篡改/截断检测用例。
