# CLI 与 REPL 使用说明（`harness_cli.py`）

> 本文是 [guarded_coding_harness/README.md](../guarded_coding_harness/README.md) §3.5 的独立展开文档，记录 `harness_cli.py` 的子命令、交互式 REPL、退出码与两套离线演示步骤。README 负责环境、安装、编程 API、运行时产物、测试与安全边界的总览；脚本位于 [scripts/harness_cli.py](../guarded_coding_harness/scripts/harness_cli.py)，演示产物位于 [artifacts/cli-demo/](../artifacts/cli-demo/)，运行与恢复记录见 [run-records.md](run-records.md)，审计明细见 [audit-record.md](audit-record.md)。

`harness_cli.py` 是 `GuardedHarness` 公共 API 之上的终端适配层：不修改 smolagents 内核，也不绕过 Gate / `ToolRuntime.invoke`，只调用 `run / resume / approve / reject / reconcile / abandon_tests / pause / cancel`。支持两种用法：

- **子命令模式**：`run` / `resume` / `status` / `audit` / `approve` / `reject` / `reconcile` / `abandon-tests`（操作顺序与解释见下文“子命令模式”）
- **交互式 REPL 模式**：`repl`，在 `harness> ` 提示符下用 `/task`、`/resume` 等命令操作；写入停批时直接展示 Diff 预览并询问 `y/n/d/q`（演示步骤见下文“REPL 演示”）

默认工作区为 `ch3/artifacts/cli-demo/workspace`（缺样例文件时自动生成 demo 的 `src/app.py` 与 `tests/test_target.py`），产物写到 `ch3/artifacts/cli-demo/`；传 `--workspace` 时产物目录默认改为 `<workspace>/artifacts/.harness`。审批交互由 `--approval ask|auto|deny` 控制（默认 `ask`，`--yes` 等价 `auto`）。加 `--scripted` 使用离线 `ScriptedModel`，不需要 API Key；去掉 `--scripted` 则走真实模型（读取 `.env` 与 `HARNESS_REAL_MODEL` / `HARNESS_REAL_BASE`）。

Git Bash 启动（下方每个命令块均同时给出 PowerShell 版本：PowerShell 用 `.\.venv\Scripts\python.exe` 替换 `./.venv/bin/python.exe`，用 `Remove-Item -Recurse -Force ... -ErrorAction SilentlyContinue` 替换 `rm -rf`；若 PowerShell 5.1 下中文输出乱码，可先执行 `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`）：

```bash
cd /c/projet/homework/ch3/guarded_coding_harness
rm -rf /c/projet/homework/ch3/artifacts/cli-demo   # 可选：从干净样例工区开始

# 交互式 REPL（离线确定性演示；演示步骤见下文）
./.venv/bin/python.exe scripts/harness_cli.py --scripted repl

# 子命令模式的完整命令顺序与每步解释见下文
```

```powershell
cd C:\projet\homework\ch3\guarded_coding_harness
Remove-Item -Recurse -Force C:\projet\homework\ch3\artifacts\cli-demo -ErrorAction SilentlyContinue

# 交互式 REPL（离线确定性演示；演示步骤见下文）
.\.venv\Scripts\python.exe scripts\harness_cli.py --scripted repl

# 子命令模式的完整命令顺序与每步解释见下文
```

## REPL 输入速查

| 在 `harness> ` 输入 | 作用 |
|---|---|
| `/help` | 列出全部命令 |
| `/task <描述>` | 开始新任务（重置当前 run 会话；停在审批时直接进入 y/n/d/q 提示） |
| `/resume` | 从最新 Checkpoint 恢复（审批/暂停/对账后，或新进程续跑） |
| `/status` | 查看 run_id、状态、预算、计划、证据、待审批、未决写入/测试、blocked |
| `/audit [N]` | 打印审计时间线（N 为只看最后 N 条） |
| `/approve [id\|all]` | 批准待审批项（不自动 resume，需再 `/resume`） |
| `/reject [id\|all] [原因]` | 拒绝待审批项 |
| `/reconcile [auto]` | 对未决写入做三态对账（auto 直接采用自动判定） |
| `/abandon-tests` | 将未销记的测试意图标记为 uncertain |
| `/diff` | 查看工区相对 REPL 启动时的文本变更 |
| `/cancel` | 取消当前任务（进入 cancelled 终态） |
| `/quit` | 退出 |

审批提示处输入单个字母：`y` 批准、`n` 拒绝、`d` 查看完整 Diff、`q` 退出审批回到 `harness> `。

## REPL 演示 1：审批 → 完成 / 跨进程恢复

以下流程已实测（离线 `--scripted`，Git Bash）。两套演示共用产物目录 `ch3/artifacts/cli-demo/`，当前磁盘保留的是“子命令模式”流程生成的记录（`run_id=179835101756400012720b45e`）。

**走法 A：审批后同进程跑完（G3 → C1 → 审批放行 → 测试 → 完成）**

1. 启动 REPL：

   ```bash
   rm -rf /c/projet/homework/ch3/artifacts/cli-demo
   ./.venv/bin/python.exe scripts/harness_cli.py --scripted repl
   ```

   ```powershell
   Remove-Item -Recurse -Force C:\projet\homework\ch3\artifacts\cli-demo -ErrorAction SilentlyContinue
   .\.venv\Scripts\python.exe scripts\harness_cli.py --scripted repl
   ```

2. 在 `harness> ` 输入 `/task 修复 add 函数`。事件走到 step 2 的 `write_file -> REQUIRE_APPROVAL (write_requires_approval)` 后停在待审批提示，展示签名、请求指纹与 Diff 预览（`-    return a - b` / `+    return a + b`）。
3. 在 `批准该写入? [y]批准 / [n]拒绝 / [d]查看完整 Diff / [q]退出:` 输入 `y`。随后自动 `approve → resume`，依次打印 `approval.granted`、`resume.plan`、step 3 `write_file -> ALLOW (approval_granted)`、`write.intent` / `write.applied`、step 4 `run_test ... PASS`、step 5 `final_answer`、`run.halt: completed`，最终 `status=completed stop_reason=completed step=5 tool_calls=5 writes=1 test_runs=1`。
4. 依次输入 `/diff`、`/status`、`/audit`、`/quit` 退出：
   - `/status` 显示 `status: completed`、`evidence: scope=target kind=test returncode=0`、`checkpoints (10)`（含 `write-intent` / `test-intent` 快照）；
   - `/audit` 打印完整时间线，末尾 `共 23 条事件。`（`run.start → gate.decision → approval.requested/granted → write.intent/applied → test.intent/result → final.answer → run.halt`）。
   - 注：`/diff` 的基线是 REPL 启动瞬间抓取的工区快照；若默认工区尚不存在，基线为空，`/task` 自动生成的样例文件会显示为新增文件（其中 `src/app.py` 为 `+    return a + b`）。行级 diff（`- return a - b` / `+ return a + b`）可在审批预览或下面的走法 B 中看到。
5. 退出后在 bash 校验审计链：

   ```bash
   ./.venv/bin/python.exe scripts/harness_cli.py audit --verify
   ```

   ```powershell
   .\.venv\Scripts\python.exe scripts\harness_cli.py audit --verify
   ```

   输出 `共 23 条事件` 与 `审计链校验：通过（ok）`。

**走法 B：退出审批，跨进程 `approve → resume`（C3 + G4 + A1/A2）**

1. 重新准备干净工区并启动 REPL：

   ```bash
   rm -rf /c/projet/homework/ch3/artifacts/cli-demo
   ./.venv/bin/python.exe scripts/harness_cli.py --scripted repl
   ```

   ```powershell
   Remove-Item -Recurse -Force C:\projet\homework\ch3\artifacts\cli-demo -ErrorAction SilentlyContinue
   .\.venv\Scripts\python.exe scripts\harness_cli.py --scripted repl
   ```

2. 在 `harness> ` 依次输入：

   ```text
   /task 修复 add 函数
   q
   /status
   /diff
   /audit
   /approve
   /quit
   ```

   关键输出：

   - `q` 后回到 `harness> `，打印 `── 运行结束 ── status=waiting_approval stop_reason=approval_required step=2 tool_calls=2 writes=0 ...`；
   - `/status` 显示 `status: waiting_approval stop_reason: approval_required step: 2`、`pending approvals (1): call-002 write_file -> src/app.py`、`blocked: {...}`、`checkpoints (3)`（含 `step-000002-halt-approval_required.json`，C1）；
   - `/diff` 中 `src/app.py` 仍是初始内容 `+    return a - b`（未审批前目标文件未变，G3）；
   - `/audit` 显示 8 条事件（停在 `run.halt: approval_required`）；
   - `/approve` 打印 `已批准 call-002 -> src/app.py（granted_step=2, ttl_steps=8）`（并追加 `approval.granted`），提示执行 `/resume`。

3. 新开进程再次启动 REPL 并恢复：

   ```bash
   ./.venv/bin/python.exe scripts/harness_cli.py --scripted repl
   ```

   ```powershell
   .\.venv\Scripts\python.exe scripts\harness_cli.py --scripted repl
   ```

   在 `harness> ` 依次输入：

   ```text
   /resume
   /status
   /diff
   /audit
   /quit
   ```

   关键输出：

   - `从 Checkpoint 恢复：step=2 boundary=approval ...`（C3 跨进程恢复）；
   - step 4 `write_file -> ALLOW (approval_granted)` → `write.applied: src/app.py`（审批票按签名+指纹+Ttl 命中）；
   - step 5 同签名重发 `write_file -> DENY (duplicate_write) | 该写入已经执行过，拒绝重复执行...`（G4：已执行写入不重复；A1：被拒调用在审计里含 `decision`/`rule`/`actor`/`tool_call_id`）；
   - step 6 `run_test ... PASS`；step 7 `final_answer -> ALLOW` → `run.halt: completed`，最终 `status=completed stop_reason=completed step=7 tool_calls=7 writes=1 test_runs=1`；
   - `/diff` 显示 `-    return a - b` / `+    return a + b`；
   - `/audit` 共 29 条事件，完整链路 `approval.granted → resume.plan → run.start(resume) → gate.decision → write.* → test.result → final.answer → run.halt` 可逐条追溯（A2）。

4. 退出后校验：`audit --verify` 输出 `共 29 条事件` 与 `审计链校验：通过（ok）`。

该流程的产物保存在 `ch3/artifacts/cli-demo/`：

```text
cli-demo/
├── state.json
├── audit.jsonl
├── audit.jsonl.head
├── checkpoints/<run_id>/step-XXXXXX-<boundary>.json
├── logs/<ulid>.log
└── workspace/
```

> `--scripted` 的模型脚本是固定的（`update_plan → write_file → 同签名重发 → run_test → final_answer`）；同一 REPL 进程内再次 `/task` 会因脚本耗尽而失败，重演示请 `/quit` 后重启 REPL。真实模型模式（去掉 `--scripted`）无此限制，审批预览会展示真实 Diff，适合 T2 演示。

其他可用 REPL 演示的场景：工作区被外部修改后新进程 `/resume` 触发 `WorkspaceChanged` 并保持 `blocked`（C4，需先 `/task` → `q` → `/approve` → `/quit`，修改工区文件后重启 REPL `/resume`）；`--max-steps 1` 启动后 `/task` 得到 `status=failed stop_reason=max_steps`（H3）；存在 `intent` 未决写入时 `/resume` 进入三态对账提示（C2 的交互形态，确定性边界仍以 pytest 为准）。

## 子命令模式：按顺序执行与说明

子命令模式与 REPL 操作同一份会话状态，只是每条命令都是一次独立进程调用，适合脚本化、CI 和跨进程恢复。下面是与上文走法 B 等价的完整命令顺序（离线 `--scripted`，Git Bash，已实测）。

**按顺序执行：**

```bash
cd /c/projet/homework/ch3/guarded_coding_harness

# 1) 清理旧产物，从干净样例工区开始
rm -rf /c/projet/homework/ch3/artifacts/cli-demo

# 2) 开始任务（默认 --approval ask，会停在审批提示；在提示处输入 q 退出审批）
./.venv/bin/python.exe scripts/harness_cli.py --scripted run 修复 add 函数

# 3) 查看会话状态（只读 state.json，无需 API Key）
./.venv/bin/python.exe scripts/harness_cli.py status

# 4) 查看审计时间线（--tail N 只看最后 N 条）
./.venv/bin/python.exe scripts/harness_cli.py audit --tail 8

# 5) 批准待审批项（仅一项 pending 时可省略 id；也可写 approve call-002）
./.venv/bin/python.exe scripts/harness_cli.py approve

# 6) 换进程从最新 Checkpoint 恢复并驱动到终态
./.venv/bin/python.exe scripts/harness_cli.py --scripted resume

# 7) 查看最终状态并校验审计链（哈希链 + audit.jsonl.head 锚点）
./.venv/bin/python.exe scripts/harness_cli.py status
./.venv/bin/python.exe scripts/harness_cli.py audit --verify
```

PowerShell 等价版本：

```powershell
cd C:\projet\homework\ch3\guarded_coding_harness

# 1) 清理旧产物，从干净样例工区开始
Remove-Item -Recurse -Force C:\projet\homework\ch3\artifacts\cli-demo -ErrorAction SilentlyContinue

# 2) 开始任务（默认 --approval ask，会停在审批提示；在提示处输入 q 退出审批）
.\.venv\Scripts\python.exe scripts\harness_cli.py --scripted run 修复 add 函数

# 3) 查看会话状态（只读 state.json，无需 API Key）
.\.venv\Scripts\python.exe scripts\harness_cli.py status

# 4) 查看审计时间线（--tail N 只看最后 N 条）
.\.venv\Scripts\python.exe scripts\harness_cli.py audit --tail 8

# 5) 批准待审批项（仅一项 pending 时可省略 id；也可写 approve call-002）
.\.venv\Scripts\python.exe scripts\harness_cli.py approve

# 6) 换进程从最新 Checkpoint 恢复并驱动到终态
.\.venv\Scripts\python.exe scripts\harness_cli.py --scripted resume

# 7) 查看最终状态并校验审计链（哈希链 + audit.jsonl.head 锚点）
.\.venv\Scripts\python.exe scripts\harness_cli.py status
.\.venv\Scripts\python.exe scripts\harness_cli.py audit --verify
```

**每一步的预期输出与解释：**

| 顺序 | 命令 | 预期关键输出 | 说明 / 退出码 |
|---|---|---|---|
| 1 | `rm -rf .../cli-demo` | — | 清掉上一轮 `state.json`、`audit.jsonl`、`checkpoints/`、`logs/` 与 `workspace/`，保证演示可重复；默认工作区缺样例时会在 `run` 时自动生成 `src/app.py` 与 `tests/test_target.py` |
| 2 | `--scripted run 修复 add 函数` | `[step 2] write_file ... -> REQUIRE_APPROVAL (write_requires_approval)`、Diff 预览（`- return a - b` / `+ return a + b`）、`批准该写入? [y]批准 / [n]拒绝 / [d]查看完整 Diff / [q]退出:`；输入 `q` 后打印 `status=waiting_approval stop_reason=approval_required step=2 tool_calls=2 writes=0` | 新建 run 并进入驱动循环；默认 `--approval ask` 在审批处等待终端输入。输入 `q` 退出审批但保留 pending，退出码 `1`（非 completed）。若在提示处输入 `y` 则当场批准并跑完；若加 `--yes`（等价 `--approval auto`）则全自动批准，一条命令即可 `completed`（`step=5`、23 条事件） |
| 3 | `status` | `status: waiting_approval stop_reason: approval_required step: 2`、`budget: steps 2/20 ... writes 0/8`、`pending approvals (1): call-002 write_file -> src/app.py`、`blocked: {...}`、`checkpoints (3): ... step-000002-halt-approval_required.json` | 只读 `state.json`，不构造模型、不消耗 API；可确认目标文件尚未被写（`writes 0/8`）且审批挂起记录存在；退出码 `0`（无会话时 `1`） |
| 4 | `audit --tail 8` | 8 条事件：`run.start → gate.decision → gate.batch → plan.update → gate.decision (REQUIRE_APPROVAL) → approval.requested → gate.batch → run.halt: approval_required`；末行 `共 8 条事件。` | 按 `seq` 读出当前决策链，核对被挂起调用的原 `tool_call_id=call-002`（G3/A1）；不传 `--tail` 显示全部 |
| 5 | `approve` | `已批准 call-002 -> src/app.py（granted_step=2, ttl_steps=8）`、`approval.granted: call-002 ttl_steps=8 actor=human`、`提示：执行 resume（或在 REPL 输入 /resume）继续。` | 记录审批票（绑定签名 + 当前工区指纹 + 步骤），**不自动 resume**；只读写状态与审计，无需 API Key；退出码 `0`。存在多个 pending 时需指定 tool_call_id（可写唯一前缀）或 `--all`，`--reason` 写入审批理由 |
| 6 | `--scripted resume` | `从 Checkpoint 恢复：step=2 boundary=approval ...`；step 4 `write_file -> ALLOW (approval_granted)` → `write.applied`；step 5 同签名重发 `DENY (duplicate_write)`；step 6 `run_test ... PASS`；step 7 `final_answer -> ALLOW` → `status=completed stop_reason=completed step=7 tool_calls=7 writes=1 test_runs=1` | 新进程读取当前 run 的最新 Checkpoint，按 `plan_resume` 优先级校验审批票有效性后继续执行；已完成写入不重复（G4），计数不清零（C3）；退出码 `0`（`completed` 为 0，其他终态为 1） |
| 7 | `status` / `audit --verify` | `status: completed`、`evidence: scope=target kind=test returncode=0`、`checkpoints (12)`；`共 29 条事件。`、`审计链校验：通过（ok）` | 核对最终状态与证据指纹；`--verify` 同时校验哈希链与 `audit.jsonl.head` 尾锚点，发现截断/篡改时退出码 `1` |

> 本次实测对应 `ch3/artifacts/cli-demo/` 的 `run_id=179835101756400012720b45e`（`completed`，step=7、tool_calls=7，审计 29 条，12 个 Checkpoint，含 `write-intent` / `test-intent` 快照；见 [README](../guarded_coding_harness/README.md) §5.2 对照表）。
>
> 命令顺序不可颠倒：`approve` / `reject` 必须在 `run` 挂起之后（没有 pending 时返回退出码 `1`）；`resume` 必须在 pending 全部处理完之后（否则被 `blocked` 拒绝）；`reconcile` / `abandon-tests` 只在 `status` 显示 `waiting_reconcile` 且存在未决写入/测试意图时使用。子命令与 REPL 共享同一份 `state.json` / `audit.jsonl`，两种模式可以交替使用（例如 REPL 里 `/task` 后退出审批，再用子命令 `approve` + `resume` 继续）。

**其他子命令与分支：**

- `reject [id...] [--reason "..."]`：拒绝待审批写入（写 `approval.rejected` 并解除 pending）；之后 `resume` 让模型收到拒绝并尝试其他方案，仍受 `repeat_limit_*` / `pending_retry_limit` 约束。
- `reconcile --auto` 或 `reconcile --decision <签名或 tool_call_id>=executed|not_executed|uncertain`：`waiting_reconcile` 时对未决写入做三态对账；`--auto` 采用 `classify_write` 的现场判定，`--decision` 为人工结论（与现场不一致会降级为 `uncertain`）；对账完成后再 `resume`。
- `abandon-tests`：存在未销记测试意图（`intent`）时标记为 `uncertain`，解除 `resume` 的 `unknown_result` 阻断；不伪造测试结果。
- `--approval auto` / `--approval deny`：非交互场景下自动批准 / 自动拒绝（`--yes` 等价 `auto`）；非 TTY 管道里 `ask` 遇到 EOF 时默认拒绝。
- 真实模型：去掉 `--scripted` 即可（自动加载 `.env` / `DEEPSEEK_API_KEY`，可用 `--model`、`--base`、`--max-steps`、`--no-approval` 调整），适合 T2 演示。
