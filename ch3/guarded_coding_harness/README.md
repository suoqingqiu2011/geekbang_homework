# Guarded Coding Harness

基于 [smolagents](https://github.com/huggingface/smolagents) `ToolCallingAgent` 的受控编码执行框架。它不改写内核，在 `process_tool_calls` 拦截缝完成参数校验、权限与路径约束、风险分级、写审批、重复调用拦截、预算控制；`ToolRuntime.invoke` 作为唯一受支持的工具执行入口，会复核 Gate 在本批次签发的 `ALLOW` 决策，绕过 `agent.run` 直接调用工具会被拒绝。每一步的决策、写入、测试证据、Checkpoint 和审计链都会落盘。

完成契约只认真实测试证据（`kind` 为 `test` / `test_run`，且 `returncode == 0`、指纹与当前工区一致），且要求不存在未决写入/测试意图（需先 `reconcile` / `abandon_tests`）；`note`、`finding`、`check` 等自报记录不能作为交付物。

**核心保证**

- **唯一受支持入口**：`ToolRuntime.invoke` 只执行 Gate 在本批次签发 `ALLOW` 的工具调用；绕过 `agent.run` 直接调用会被拒绝。
- **审批**：批准票绑定「签名 + 工区指纹 + 步骤」；审批挂起不消耗重复计数（`repeat_limit_*`），重复挂起由 `pending_retry_limit` 约束。
- **重复上限**：两个维度——按风险分级的 run 累计上限（`repeat_limit_write=2` / `repeat_limit_read=6` / `repeat_limit_control=8`），以及连续同签名上限（`repeat_limit_consecutive=2`，默认第 3 次在执行前拦截）。
- **沙箱与预算**：路径/命令约束、超时与进程树清理；`max_*` 预算在批次内预占。
- **完成与审计**：完成只认当前指纹的真实测试证据；审计链 append-only 且可用 `audit.verify()` 校验。

**验收对照（G1–T2）**

表内测试函数位于 `tests/` 下；运行记录明细见 [run-records.md](../docs/run-records.md)，审计明细见 [audit-record.md](../docs/audit-record.md)。

| 编号 | 测试函数 | 相关运行记录（示意） | 结论 |
|---|---|---|---|
| G1 | `test_gate.py::test_g1_missing_argument_never_calls_handler`、`test_g1_wrong_type_never_calls_handler` | —（单测） | ✅ 明确错误，handler 0 次 |
| G2 | `test_gate.py::test_g2_default_policy_blocks_third_identical_call`、`test_g2_third_identical_call_is_blocked_before_handler`、`test_consecutive_limit_resets_after_different_signature`、`test_batch_consecutive_limit_counts_same_read_in_one_batch` | [记录 D](../docs/run-records.md#record-d) | ✅ 默认配置第 3 次拦截，handler 2 次 |
| G3 | `test_gate.py::test_g3_unapproved_write_keeps_file_and_waits` | [记录 A](../docs/run-records.md#record-a) · [记录 C](../docs/run-records.md#record-c) | ✅ WAITING_APPROVAL，目标文件不变 |
| G4 | `test_gate.py::test_g4_approved_write_executes_once_then_duplicate_denied` | [记录 A](../docs/run-records.md#record-a) | ✅ 第一次只执行一次，第二次 `duplicate_write` |
| S1 | `test_sandbox.py::test_s1_dotdot_escape_and_sensitive_targets_are_rejected`、`test_gate.py::test_s1_path_escape_is_denied_before_handler` | —（单测） | ✅ 越界拒绝，handler 不执行 |
| S2 | `test_sandbox.py::test_s2_writable_zones_and_prefix_impostors`、`test_s2_symlink_escape_is_rejected_when_supported`、`test_s2_gate_denies_sensitive_target_with_audit`、`test_walk_based_read_tools_skip_link_escape`、`test_walk_based_read_tools_do_not_expose_sensitive_files` | —（单测，Windows 用 junction） | ✅ 真实落点校验 + Gate 拒绝审计留痕 |
| S3 | `test_sandbox.py::test_s3_commands_outside_whitelist_and_metachars_are_rejected`、`test_s3_out_of_zone_cwd_is_rejected`、`test_gate.py::test_gate_rejects_unconfigured_test_scope` | —（单测） | ✅ 配置外命令不执行 |
| S4 | `test_sandbox.py::test_s4_timeout_kills_process_tree`、`test_s4_cancel_kills_process_group`、`test_harness_loop.py::test_s4_cancel_through_harness_kills_process` | —（单测） | ✅ 进程组真实终止 |
| C1 | `test_harness_loop.py::test_c1_checkpoint_after_every_safe_step`、`test_state_checkpoint.py::test_c1_checkpoint_carries_plan_evidence_budget_and_pending` | [Checkpoint 恢复记录](../docs/run-records.md#checkpoint-recovery) | ✅ 含 run/step/plan/证据/预算/待审批 |
| C2 | `test_harness_loop.py::test_c2_unknown_write_requires_reconcile_then_release`、`test_c2_real_crash_after_write_then_reconcile_and_resume`、`test_state_checkpoint.py::test_plan_resume_open_write_requires_reconcile`、`test_plan_resume_write_caused_workspace_change_requires_reconcile` | —（单测） | ✅ `UNKNOWN_RESULT`，不自动重放 |
| C3 | `test_harness_loop.py::test_c3_fresh_instance_resume_keeps_counts_and_skips_duplicates`、`test_state_checkpoint.py::test_c3_resume_in_new_process_skips_completed_writes`、`test_consecutive_count_persists_in_snapshot_and_resume` | [记录 A](../docs/run-records.md#record-a) · [Checkpoint 恢复记录](../docs/run-records.md#checkpoint-recovery) | ✅ 新进程恢复，不重复写入，计数不清零 |
| C4 | `test_harness_loop.py::test_c4_workspace_change_invalidates_old_state_and_stays_blocked`、`test_state_checkpoint.py::test_plan_resume_priority_and_workspace_change` | —（单测） | ✅ 旧证据/审批失效并保持 blocked |
| A1 | `test_audit.py::test_a1_denied_call_is_traceable_with_rule_and_actor` | [审计记录](../docs/audit-record.md) | ✅ 含 rule/decision/actor/toolCallId |
| A2 | `test_audit.py::test_a2_run_reconstruction_and_hash_chain`、`test_step_error_is_audited_when_gate_denies`、`test_tampering_breaks_verification`、`test_truncated_or_emptied_audit_is_detected` | [记录 A 审计时间线](../docs/audit-record.md#record-a-timeline) | ✅ Gate/Sandbox/State/Approval/结果可关联 |
| H1 | `test_completion.py::test_h1_final_answer_without_evidence_is_rejected`、`test_self_reported_note_never_satisfies_completion`、`test_harness_loop.py::test_h1_self_reported_evidence_cannot_complete`、`test_unaccepted_run_moves_model_text_to_raw_output`、`test_halt_path_preserves_last_model_text_in_raw_output` | [五套记录](../docs/run-records.md)（均只认真实测试证据） | ✅ 未验收 `output=None`，`raw_output` 仅留档 |
| H2 | `test_harness_loop.py::test_h2_stale_evidence_blocks_completion`、`test_completion.py::test_completion_requires_current_evidence`、`test_completion_rejects_stale_evidence`、`test_completion_uses_latest_evidence_not_history`、`test_cancelled_or_timed_out_evidence_never_passes`、`test_terminated_evidence_never_passes` | [记录 A](../docs/run-records.md#record-a)（证据指纹 = 终态指纹） | ✅ 旧测试证据失效，必须重跑 |
| H3 | `test_harness_loop.py::test_h3_budget_stop_has_explicit_reason` | [记录 D](../docs/run-records.md#record-d)（预算 used/limits） | ✅ 明确 `stop_reason`，不伪装成功 |
| T1 | 全部 102 个用例：`python -m pytest -q` | [pytest-q.txt](../artifacts/pytest-q.txt) | ✅ `102 passed` |
| T2 | `scripts/real_model_run.py`、`scripts/real_model_approval_run.py`、`scripts/real_model_open_run.py` | [记录 B/C/D](../docs/run-records.md) | ✅ 产物、Diff、测试记录、审计互证 |

> G2 / H3 等拒绝或停机行为的直接证据是对应测试函数；「相关运行记录（示意）」列只用于定位可对照的运行链路。

## 文档关系

本文（`guarded_coding_harness/README.md`）是项目唯一总入口；其余独立文档均从本文链接进入，并各自回链本文：

| 文档 | 角色 | 与本文的参考关系 |
|---|---|---|
| [README.md](README.md) | 总入口 | 环境、安装、快速开始、编程 API、运行时产物、测试、目录与安全边界 |
| [docs/cli-guide.md](../docs/cli-guide.md) | CLI / REPL 独立说明 | 展开本文 §3.5 的完整命令、REPL 交互与演示步骤；引用本文的公共 API、产物目录与验收编号 |
| [docs/run-records.md](../docs/run-records.md) | 运行与恢复记录 | 存放记录 A–D 明细、LF 哈希一致性与 Checkpoint 恢复证据；本文 §5.2 仅保留摘要并链接到该文档 |
| [docs/audit-record.md](../docs/audit-record.md) | 审计记录 | 存放 `audit.jsonl` 结构、哈希链/头锚点校验与记录 A 时间线；本文 A1/A2 验收项链接到该文档 |
| [docs/SPEC.md](../docs/SPEC.md) | 规格设计书 | 需求与设计依据；本文与实现按其实施并在差异处同步修正 |
| [docs/q3.md](../docs/q3.md) | 作业原始要求 | 本文文首 G1–T2 验收对照表与交付清单的来源 |

**文档导航**

- [文档关系](#文档关系)
- [1. 环境要求](#1-环境要求)
- [2. 安装依赖](#2-安装依赖)
- [3. 快速开始](#3-快速开始)
- [4. 以编程方式使用](#4-以编程方式使用)
- [5. 运行时产物](#5-运行时产物)
- [6. 测试使用指南](#6-测试使用指南)
- [7. 项目目录结构（代码文件）](#7-项目目录结构代码文件)
- [8. 安全边界与已知限制](#8-安全边界与已知限制)
- [CLI 与 REPL 使用说明](../docs/cli-guide.md)
- [运行记录与 Checkpoint 恢复记录](../docs/run-records.md)
- [审计记录](../docs/audit-record.md)
- [规格设计书 SPEC](../docs/SPEC.md)
- [作业原始要求 q3.md](../docs/q3.md)

---

## 1. 环境要求

| 项目 | 要求 | 本项目验证环境 |
|---|---|---|
| 操作系统 | Windows / Linux / macOS | Windows（PowerShell 5.1、Git Bash） |
| Python | >= 3.10 | 3.14.7 |
| pytest | >= 8 | 9.2.0 |
| smolagents | 本地源码或 PyPI 包 | 同级目录 `../smolagents`（1.27.0.dev0） |
| 虚拟环境 | **必须使用独立的 venv / conda / uv 环境** | 项目根目录 `.venv/`（已被 `.gitignore` 忽略）；若本项目被当作 Harness workspace，则建在 `ch3/.venvs/guarded/` |

目录约定：`pyproject.toml` 中 `pythonpath = ["src", "../smolagents/src"]` 要求 smolagents 源码位于与本项目同级的 `../smolagents`。本项目的完整目录结构见第 7 节。

**为什么必须隔离**：

1. `pip install -e ../smolagents` 会带入 `transformers`、`huggingface-hub`、`requests` 等传递依赖，装进全局环境容易与其他项目冲突。
2. `HarnessPolicy.suite_command()` 用 `sys.executable` 启动子进程执行 pytest；隔离环境保证主进程、pytest 与被测仓库用同一解释器和同一套依赖。
3. 避免 PyPI 版 smolagents 与 `../smolagents/src` 本地源码混用，排查「到底加载了哪一份」非常费时。
4. 项目要求 `>=3.10`，用 venv 固定解释器版本，不受机器上其他 Python 影响。

> 注意：如果本项目本身就是 `GuardedHarness` 的 workspace，虚拟环境不要放进被指纹覆盖的位置。`workspace_fingerprint()` 只跳过**根目录**的 `artifacts`，以及任意层级的 `.harness`、`.git`、`__pycache__`、`.pytest_cache`；`src/artifacts` 之类的深层同名目录仍计入指纹，`.venv` 会被整体计入指纹，导致指纹计算变慢、测试证据频繁「过期」。稳妥做法是把环境建在项目外，例如 `c:\projet\homework\ch3\.venvs\guarded`。

---

## 2. 安装依赖

所有命令都在 `guarded_coding_harness` 目录下执行。PowerShell 与 Git Bash 的差异仅在路径分隔符（`\` 与 `/`）以及激活脚本的位置，命令本身等效。

### 2.1 创建并激活虚拟环境

Git Bash 进入项目目录（`C:\` 在 Git Bash 中写作 `/c/`）：

```bash
cd /c/projet/homework/ch3/guarded_coding_harness
```

PowerShell：

```powershell
# PowerShell
cd C:\projet\homework\ch3\guarded_coding_harness
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Git Bash（Windows 上激活脚本在 `Scripts/` 下，不是 Linux 的 `bin/`）：

```bash
# Git Bash
python -m venv .venv
source ./.venv/bin/activate
```

如果 PowerShell 报「禁止运行脚本」：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

也可以**不激活**，直接调用环境内的解释器，效果相同且不受 shell 状态影响：

```bash
# Git Bash
./.venv/bin/python.exe -m pip install --upgrade pip
```

```powershell
# PowerShell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
```

### 2.2 安装依赖

后续所有 `pip` 与 `pytest` 都通过 `python -m ...` 调用，避免解析到全局环境的可执行文件。

#### 方式 A：使用本地 smolagents 源码（推荐，与测试配置一致）

pytest 会通过 `pyproject.toml` 的 `pythonpath` 直接引用 `../smolagents/src`，无需 `pip install smolagents`，但需要保证 smolagents 的运行依赖已安装：

```powershell
# PowerShell
python -m pip install --upgrade pip
python -m pip install -e ..\smolagents
python -m pip install "pytest>=8"
```

```bash
# Git Bash
python -m pip install --upgrade pip
python -m pip install -e ../smolagents
python -m pip install "pytest>=8"
```

#### 方式 B：把本项目安装为可编辑包

```powershell
# PowerShell
python -m pip install -e .
python -m pip install "pytest>=8"
```

```bash
# Git Bash
python -m pip install -e .
python -m pip install "pytest>=8"
```

`pyproject.toml` 中 `dependencies = ["smolagents"]` 会从 PyPI 安装；运行测试时仍优先使用 `../smolagents/src`。也可以只装测试依赖：

```bash
python -m pip install -e ".[test]"
```

```powershell
python -m pip install -e ".[test]"
```

### 2.3 验证安装

```powershell
# PowerShell
python --version
python -c "import sys; print(sys.executable)"
python -c "import pytest, smolagents; print(pytest.__version__); print(smolagents.__file__)"
python -m pytest --version
python -m pytest --collect-only
```

```bash
# Git Bash（命令与 PowerShell 完全相同）
python --version
python -c "import sys; print(sys.executable)"
python -c "import pytest, smolagents; print(pytest.__version__); print(smolagents.__file__)"
python -m pytest --version
python -m pytest --collect-only
```

期望结果：

- `sys.executable` 指向 `.../guarded_coding_harness/.venv/Scripts/python.exe`；
- `smolagents.__file__` 指向 `.../ch3/smolagents/src/smolagents/__init__.py`（本地 editable 源码，而非 `site-packages`）；
- `pytest --collect-only` 显示 `102 tests collected`。

---

## 3. 快速开始

### 3.1 离线演示（无需 API Key）

```powershell
# PowerShell
python scripts\demo_run.py
```

```bash
# Git Bash
python scripts/demo_run.py
```

预期输出类似：

```text
run_id=... status=completed step=...
```

该脚本会在 `ch3/artifacts/harness-demo/` 生成一份完整运行记录：

- `state.json`：计划、预算、台账、证据、待审批项
- `audit.jsonl`：`run.start` → `gate.decision` → `approval.requested` → `approval.granted` → `write.intent` → `write.applied` → `test.intent` → `test.result` → `run.halt`
- `checkpoints/<run_id>/step-XXXXXX-<boundary>.json`：每步快照（含 `halt-approval_required`、`run_end`）
- `logs/*.log`：测试进程输出
- `run-summary.md`：计划、快照清单、审计时间线

### 3.2 真实模型演示（可选，需要在.env 中填写 DeepSeek API Key）

```powershell
# PowerShell：$env: 前缀设置当前会话的环境变量
$env:DEEPSEEK_API_KEY = "sk-..."
python scripts\real_model_run.py
```

```bash
# Git Bash：export 把变量导出给子进程
export DEEPSEEK_API_KEY="sk-..."
python scripts/real_model_run.py
```

也可以基于仓库内模板创建本地 `.env`（`.env` 已被 `.gitignore` 忽略，不会进入版本库）：

```powershell
# PowerShell
Copy-Item .env.example .env
```

```bash
# Git Bash
cp .env.example .env
```

`real_model_run.py`、3.3 的 `real_model_approval_run.py` 与 3.4 的 `real_model_open_run.py` 都会自动加载 `guarded_coding_harness/.env`（若不存在则回退到 `ch3/.env`），且**已存在的进程环境变量优先**。因此把 Key 写入 `.env` 后即可直接运行，无需再 `export` 或 `source`；上面手动设置变量的方式仍然有效，可用来临时覆盖 `.env` 中的值。

可选环境变量：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `HARNESS_REAL_MODEL` | `deepseek-v4-pro` | 模型 id |
| `HARNESS_REAL_BASE` | `https://api.deepseek.com/v1` | OpenAI 兼容 API base |

产物写入 `ch3/artifacts/real-model-demo/`。脚本会驱动真实的 read → write → test → final_answer 流程，并在 `run-summary.md` 中给出 Diff、测试日志尾部、证据指纹与审计时间线。

> 注意：脚本启动时会清理上一轮的 `audit.jsonl`、`audit.jsonl.head`、`state.json`、`checkpoints`、`logs`、`run-summary.md` 与 `workspace`，只保留最新一次运行。

### 3.3 真实模型 + 完整审批流程（可选，需要在.env 中填写 DeepSeek API Key）

`real_model_approval_run.py` 与 3.2 的演示相反，保持 `require_write_approval=True`，因此会真实经历
`run → waiting_approval → approve → resume → completed` 的完整停机链路（含暂停、对账等中间态）。

```bash
# Git Bash：脚本内部用 pathlib 拼接路径，不受分隔符影响
python scripts/real_model_approval_run.py
```

```powershell
# PowerShell
.\.venv\Scripts\python.exe scripts\real_model_approval_run.py
```

该脚本会自动加载 `guarded_coding_harness/.env`（若不存在则回退到 `ch3/.env`），**已存在的进程环境变量优先**。
因此只要 `.env` 中已写入 `DEEPSEEK_API_KEY`，就不必再执行 `export` 或 `source`。

预期输出：

```text
已加载环境变量文件: C:\projet\homework\ch3\guarded_coding_harness\.env
run_id=17981055451780001418ed5f4 status=completed stop_reason=completed
approvals=1 rounds=2
summary=C:\projet\homework\ch3\artifacts\real-model-approval-demo\run-summary.md
```

可选环境变量：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `HARNESS_REAL_MODEL` | `deepseek-v4-pro` | 模型 id |
| `HARNESS_REAL_BASE` | `https://api.deepseek.com/v1` | OpenAI 兼容 API base |
| `HARNESS_MAX_ROUNDS` | `12` | run / approve / resume 循环上限 |

行为说明：

- 审批由脚本自动完成（`harness.approve(..., actor="human")`），不会阻塞等待终端输入。
- 驱动循环按终态分流：`waiting_approval` → 只批准**尚未批准过**的待审批项，然后 `resume()`（跳过已批准但还没被 resume 消耗的项，避免重复批准刷新 `granted_step` / TTL）；`paused` → `resume()`；`waiting_reconcile` → `reconcile()` 后 `resume()`；其他终态则退出循环。
- 策略中 `approval_ttl_steps=8`，允许模型在恢复后先做少量只读步骤，再原样重发同一 `write_file` 取得放行。
- 退出码：`completed` 为 `0`，其他终态为 `1`，缺少 API Key 为 `2`。

产物写入 `ch3/artifacts/real-model-approval-demo/`，`run-summary.md` 包含审批记录表（`tool_call_id`、`target`、`granted_step`、`ttl_steps`、`signature`）、阶段链路、证据、Diff、测试日志与审计时间线。脚本启动时会清理上一轮的 `audit.jsonl`、`audit.jsonl.head`、`state.json`、`checkpoints`、`logs`、`run-summary.md` 与 `workspace`，只保留最新一次运行。

> 若 `.env` 缺失或其中 `DEEPSEEK_API_KEY` 为空，脚本会打印缺失提示并以 `2` 退出；此时可按 3.2 的方式临时 `export DEEPSEEK_API_KEY=...`，环境变量会优先生效。

#### 3.3.1 与 3.2（`real_model_run.py`）的差异

两个脚本共用同一套骨架：相同的 `.env` 自动加载、`OpenAIModel` 构造、`drive()` 停机驱动循环与 `run-summary.md` 渲染方式。差异集中在一个策略开关及其连带设计上。

核心差异：写操作是否需要审批

| 维度 | `real_model_run.py`（T2） | `real_model_approval_run.py`（T3） |
|---|---|---|
| `require_write_approval` | `False` | `True` |
| 写操作路径 | Gate 直接 `allow` → `write.intent` → `write.applied` | Gate 判 `require_approval` → 挂起 → `waiting_approval` 停机 |
| 是否经历审批停机 | 否，模型连续执行 | 是，真实走 `run → waiting_approval → approve → resume → completed` |
| `approval_ttl_steps` | 未设置 | `8`（放宽，允许恢复后先做只读步骤再重发写入） |

T2 关闭审批是有意为之：审批→resume 的中断恢复已由离线演示（`artifacts/harness-demo`）覆盖，真实模型场景下让模型连续执行，可避免它在审批停顿后改变动作顺序（例如先测后写）导致证据指纹失效。

连带的实现差异：

| 维度 | T2 | T3 |
|---|---|---|
| 产物目录 | `ch3/artifacts/real-model-demo/` | `ch3/artifacts/real-model-approval-demo/` |
| 启动清理范围 | 7 项（含 `workspace`，完全重建） | 7 项（含 `workspace`，完全重建） |
| TASK 提示词 | 4 步指令 | 额外附加「审批提示」：恢复后必须**原样重发**同一 `write_file`（`path` 与 `content` 完全一致）才能放行 |
| `drive()` 循环上限 | 固定 20 轮 | 参数化，默认 12，可用 `HARNESS_MAX_ROUNDS` 调整 |
| 审批记录 | `approve()` 返回值直接丢弃 | 收集到 `approvals` 列表（`signature`、`target`、`granted_step`、`ttl_steps`、`fingerprint`） |
| 阶段记录字段 | `status` / `stop_reason` / `step` / `pending` | 额外记录 `tool_calls` / `writes` / `test_runs` / `message`，`reconcile` 结果单独入列 |
| `run-summary.md` 章节 | 无审批章节 | 多出「审批记录」表格与「阻断」字段 |
| 终端输出 | `run_id` / `status` / `summary` | 额外打印 `approvals=N rounds=N` |

实测终态差异：

| 项目 | T2 | T3 |
|---|---|---|
| 终态 | `completed` | `completed` |
| 步数 / 工具调用 | `4 / 4` | `6 / 5` |
| 写入 / 测试次数 | `writes=1`、`test_runs=1` | `writes=1`、`test_runs=1` |
| 审批次数 | `0` | `1` |
| 驱动轮次 | `1`（无停机） | `2`（停机 1 次 + 恢复 1 次） |
| 审计事件数 | `15` | `23`（多出 `approval.requested`、`approval.granted`、`resume.plan`、`run.start(resume)` 等） |

两者的职责因此可以概括为：**T2 验证「真实模型 + 自动防护」**（Gate 参数校验与风险分级、Sandbox 路径约束、预算、审计哈希链、完成契约），**T3 在此之上验证「真实模型 + 人工审批闭环」**——审批绑定写入签名与工作区指纹，停机后必须重发同一写入才放行，其余防护同样生效。

### 3.4 真实模型 + 开放式任务（可选，需要在.env 中填写 DeepSeek API Key）

与 3.2 / 3.3 的四步提示词不同，`real_model_open_run.py` 只给出目标：

> 修复本仓库中行为不正确的 add 函数，并验证修复结果。请自行决定探索、修改与验证的步骤。

提示词不指定工具顺序、不禁止 `inspect_workspace`、也不提示「不要重复调用」，模型需要自己决定如何探索仓库、用 `read_file` 还是 `search_code`、用 `write_file` 还是 `apply_patch`、何时运行测试与提交 `final_answer`。脚本不覆盖 `repeat_limit_*` 默认值（`repeat_limit_write=2` / `repeat_limit_read=6` / `repeat_limit_control=8` / `repeat_limit_consecutive=2`），因此也是真实模型下对默认门禁的回归检验。

```bash
# Git Bash
python scripts/real_model_open_run.py
```

```powershell
# PowerShell
.\.venv\Scripts\python.exe scripts\real_model_open_run.py
```

产物写入 `ch3/artifacts/real-model-open-demo/`；`run-summary.md` 额外包含「自主探索轨迹」表——从 `gate.decision` 提取每次调用的工具、参数、判定规则，可直接核对模型是否自主完成了 `list_files → read_file → read_file → read_file → apply_patch → run_test → final_answer`，以及是否有调用被 Gate 拒绝。

> 该脚本只作为脚本 + 运行记录提供，不放入 pytest：真实模型输出具有非确定性。一次实测记录（run_id `17981055618160001dad53894`，status=completed，step=5，tool_calls=7）见 `ch3/artifacts/real-model-open-demo/run-summary.md`。

### 3.5 交互式 CLI 与 REPL（`harness_cli.py`）

`harness_cli.py` 在 `GuardedHarness` 公共 API 之上提供两类终端用法：子命令模式（`run` / `resume` / `status` / `audit` / `approve` / `reject` / `reconcile` / `abandon-tests`）与交互式 REPL（`repl`）。默认工作区为 `ch3/artifacts/cli-demo/workspace`，产物写入 `ch3/artifacts/cli-demo/`；`--scripted` 使用离线 `ScriptedModel`，去掉后走真实模型。

```bash
cd /c/projet/homework/ch3/guarded_coding_harness
./.venv/bin/python.exe scripts/harness_cli.py --scripted repl
```

```powershell
cd C:\projet\homework\ch3\guarded_coding_harness
.\.venv\Scripts\python.exe scripts\harness_cli.py --scripted repl
```

- 完整命令顺序、REPL 输入速查、审批/对账交互、退出码与两套演示步骤已拆分到 [CLI 与 REPL 使用说明](../docs/cli-guide.md)。
- 产物目录与五套运行记录对照见本文 §5.2；运行/恢复记录见 [run-records.md](../docs/run-records.md)，审计明细见 [audit-record.md](../docs/audit-record.md)。

---

## 4. 以编程方式使用

### 4.1 装配 Harness

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path("src").resolve()))
sys.path.insert(0, str(Path("../smolagents/src").resolve()))

from harness import GuardedHarness, HarnessPolicy
from smolagents.models import OpenAIModel

policy = HarnessPolicy(
    required_scopes=("target",),
    suites={"target": ["tests/test_target.py"]},
    writable_zones=("artifacts", "src"),
    require_write_approval=True,
    max_steps=12,
)

model = OpenAIModel(
    model_id="deepseek-v4-pro",
    api_base="https://api.deepseek.com/v1",
    api_key="sk-...",
    temperature=0.0,
)

harness = GuardedHarness("./workspace", model, policy=policy)
```

`GuardedHarness` 的构造参数：

| 参数 | 说明 |
|---|---|
| `workspace` | 被操作的工区根目录（会解析为绝对路径） |
| `model` | 任意 smolagents `Model` 实例 |
| `policy` | `HarnessPolicy`，缺省为默认策略 |
| `sandbox` | 可选，自定义 `Sandbox`；缺省按 `policy` 自动创建 |
| `harness_dir` | 运行时产物目录；缺省为 `<workspace>/artifacts/.harness` |

### 4.2 运行任务

```python
result = harness.run("修复 src/app.py 中的 add 函数")
print(result.status, result.stop_reason, result.step)
print(result.to_dict())
```

`result.output` 只承载**已通过完成契约验收**的最终答案；未验收（如达到 `max_steps`、预算耗尽、模型自报完成但无测试证据）时 `output` 恒为 `None`，模型的收尾文本移到 `result.raw_output`，避免调用方把模型自述当作交付物。`raw_output` 也会保留 `_pre_step` 停机（步数/预算/取消等 `HarnessHalt`）、模型异常路径中模型最后一条非空文本；如果停机前模型没有产生任何非空文本，则为 `None`。`to_dict()` 同时包含 `output` 与 `raw_output` 两个字段。

`result.status` 取值与处理方式：

| status | 含义 | 下一步 |
|---|---|---|
| `completed` | 完成契约已满足 | 结束 |
| `waiting_approval` | 写操作等待人工审批 | `approve()` / `reject()` 后 `resume()` |
| `paused` | 被 `pause()` 暂停 | `resume()` |
| `waiting_reconcile` | 存在结果未知的写入 | `reconcile()` 后 `resume()` |
| `failed` | 预算耗尽 / 步骤耗尽 / 模型错误（终态，`resume()` 会拒绝并保持原状态） | 检查 `stop_reason`，需新建 `run()` |
| `cancelled` | 被 `cancel()` 取消 | 需新建实例重新 `run()` |

`stop_reason` 取值：`completed`、`paused`、`cancelled`、`max_steps`、`budget_exceeded`、`approval_required`、`workspace_changed`、`unknown_result`、`policy_denied`、`model_error`。

`run()` 与 `resume()` 共用同一套 `stop_reason → status` 映射（`GuardedHarness._status_for_stop`）：恢复时如果再次因预算或审批失败，得到的状态与首次运行完全一致（`budget_exceeded` → `failed`、`approval_required` → `waiting_approval`），不会出现「首次失败、恢复后卡在 reconcile」的分叉。

预算与重复规则在**批次内**也会提前预占：同一批次里第二个同签名写入会被 `duplicate_write` 拒绝，`max_writes` / `max_test_runs` / `max_tool_calls` / `repeat_limit_write` / `repeat_limit_read` / `repeat_limit_control` / `repeat_limit_consecutive` / `pending_retry_limit` 都把同批已评估请求计入（包括未知工具/参数早退的请求）；任一请求被拒时整批中止，不做部分执行（详见 4.7 末尾）。

重复上限分两个维度，且只统计终态执行尝试（`ALLOW` 实际执行 / `DENY`）；`REQUIRE_APPROVAL` 不计入，审批挂起重试由 `pending_retry_limit` 单独约束：

| 字段 | 默认 | 说明 |
|---|---|---|
| `repeat_limit_write` | 2 | 写操作按 run 累计的终态尝试上限 |
| `repeat_limit_read` | 6 | 读操作按 run 累计的终态尝试上限 |
| `repeat_limit_control` | 8 | 控制类按 run 累计的终态尝试上限 |
| `repeat_limit_consecutive` | 2 | 同一签名**连续**出现上限：第 `limit + 1` 次在执行前拒绝 |
| `pending_retry_limit` | 3 | 同一写入累计审批挂起上限 |

> `repeat_limit_write` / `repeat_limit_read` / `repeat_limit_control` 按 **run 累计**，不是滑动窗口；命中时审计规则为 `repeat_limit_cumulative`（`detail.risk` 标明风险类），被拒绝的尝试继续计入；`pending_count` 在写入成功或 reconcile-release 后不会自动复位，需要重新计数时请新建 run 或更换参数签名。
>
> `repeat_limit_consecutive` 按**相邻调用**判定：中间插入不同签名即重新计数，命中时审计规则为 `repeat_limit_consecutive`。所以默认策略下连续三次相同 `read_file` 会在第三次被执行前拦截（G2），而 `run_test → 写 → run_test` 这类交替循环不受影响。连续状态保存在 `state.json → consecutive`，随 Checkpoint 快照进入恢复，resume 不会清零。

### 4.3 审批与恢复

```python
first = harness.run("修复 add")
if first.status == "waiting_approval":
    pending = harness.state.pending_items()[0]
    harness.approve(pending["tool_call_id"], actor="reviewer", reason="确认修改")
    second = harness.resume()
```

- `approve()` 会把审批绑定到「调用签名 + 当前工区指纹 + 步骤」，工区变化后旧审批自动失效（`WorkspaceChanged`）。
- 已批准且尚未消费/拒绝的待审批项**禁止重复 `approve()`**：再次调用会抛 `HarnessError` 并写 `approval.refused`（`rule=already_approved`），防止刷新 `granted_step` / TTL；直接 `resume()` 即可。
- `reject()` 直接拒绝待审批项，并在所有待审批项都处理完后解除 `blocked`；随后可 `resume()` 让模型换方案继续（重复提交同一动作仍受 `repeat_limit_*` 与 `pending_retry_limit` 约束，审批挂起本身不计入重复计数）。
- 同一写入反复提交会按签名 upsert `pending`，只保留最新一条；`pending_retry_limit` 限制累计挂起次数，超过后 Gate 返回 `DENY / pending_retry_limit`。
- 写入与测试在执行副作用前会先持久化意图（`state.json` + `write-intent` / `test-intent` Checkpoint），进程中途崩溃后可按未决写入对账或由测试意图触发 `unknown_result`，不会被当成「没发生过」重放。
- `resume()` 先取当前 run 的最新 Checkpoint 并把快照恢复进 `StateStore`；`load()` 失败（checksum 缺失/不符或文件半截）等同于「没有可恢复快照」。随后按固定优先级执行 `plan_resume()`：终态（`completed` / `cancelled` / `failed`）→ 未确认进程 → 未销记测试意图 → 指纹变化 → `blocked`（仅 `approval_required` 可凭有效批准票放行）→ 未决写入（转 `reconcile`）→ 预算耗尽。命中即停，不会跳过前序检查。
- 指纹变化的归因：若存在 `intent` / `uncertain` 未决写入，且其目标文件当前 sha 不等于写入前 `pre_sha256`，说明指纹变化可由“写入已落盘但结果未保存”解释，此时不判 `WORKSPACE_CHANGED`，而是进入 `reconcile` 并标记 `UNKNOWN_RESULT`；只有指纹变化无法由未决写入解释时才拒绝为 `WORKSPACE_CHANGED`。旧快照上已有的 `workspace_changed` 阻断若满足该归因，也会先进入对账。
- 对账结论为 `EXECUTED` 且无未决项时，`reconcile()` 以当前工区刷新存档指纹基线并清除 `blocked`；旧 `evidence` / `approval` 的指纹仍为旧值，因此自动失效，模型必须重跑测试/重新审批，且已执行写入因台账 `applied=true` 不会被重放。
- 判定为 `refuse` 时：终态保持原状态不变；`workspace_changed` / `unknown_result` 落到 `waiting_reconcile`，其余落到 `paused`；同时落一份 `*-resume-refused.json` 快照并抛出对应异常（`WorkspaceChanged` / `UnknownResult` / `BudgetExceeded` / `HarnessCancelled` / `PolicyDenied`）。`workspace_changed` 还会写回 `blocked`，防止二次 `resume()` 洗白。

### 4.4 对账未知写入

```python
if result.status == "waiting_reconcile":
    # decisions: {signature（优先）或 tool_call_id: "executed" | "not_executed" | "uncertain"}
    harness.reconcile()
    result = harness.resume()
```

`classify_write()` 依据写入前 sha256、写入后 sha256 与当前文件内容判定 `executed` / `not_executed` / `uncertain`；人工结论与现场不一致时会降级为 `uncertain`。

若 `resume()` 因「存在未销记的测试意图」返回 `unknown_result`（例如进程在 `run_test` 中途崩溃），可人工销记后再恢复：

```python
outcome = harness.abandon_tests(actor="ops", note="进程崩溃，测试结果不可判定")
# outcome["abandoned"] -> 被标记为 uncertain 的测试签名
result = harness.resume()
```

`abandon_tests()` 只把测试意图的 `intent` 改为 `uncertain` 并写 `test.abandoned` 审计事件，不会伪造测试结果；是否使用由人决定。未对账直接调用 `harness.run(...)` 会抛 `UnknownResult`，不会静默清空未决写入或测试意图。写入与测试意图在执行前均已落盘（`write-intent` / `test-intent`），因此真实崩溃窗口也会进入同一对账/销记流程。

### 4.5 暂停与取消

```python
harness.pause()    # 当前步结束后停在 paused，可 resume()
harness.cancel()   # 终止当前测试进程树，进入 cancelled
harness.reset_cancel()  # 仅在任务未进入终态时解除取消信号；已取消任务会抛 PolicyDenied，请开全新 run
```

取消只作用于**活跃命令**：`Sandbox.run()` 在子进程结束后立即清空 `last_pid`；仅在进程仍存活时保留 `recent_pid` 供 `_on_halt` 确认 termination，确认退出后即清空。因此非运行态调用 `harness.cancel()` 不会拿一个已结束的旧 PID 去杀进程（避免 PID 复用误伤无关进程）。

任务进入 `completed` / `cancelled` / `failed` 终态后，`pause()` 与 `cancel()` 均抛出 `PolicyDenied` 且不再改写状态，避免终态被覆盖或复活；重新开始请新建 `run()`。

### 4.6 查看状态、审计与快照

```python
harness.state.data          # 完整状态：plan / budget / evidence / writes / tests / pending
harness.state.latest_evidence("target")
harness.audit.by_run(harness.run_id)
harness.audit.verify()      # -> (True, "ok")；哈希链 + audit.jsonl.head 锚点一起校验
harness.checkpoints.latest()         # 当前 run 最新快照（按 step, mtime）
harness.checkpoints.list_snapshots() # 当前 run 全部快照
harness.checker.check()     # -> (bool, message)
```

### 4.7 工具一览

| 工具 | 风险 | 参数 | 说明 |
|---|---|---|---|
| `list_files` | READ | `path="."`, `max_entries=50` | 列目录（`max_entries` 上限 500） |
| `search_code` | READ | `pattern`, `path="."` | 文本检索：pattern ≤ 200 字符、单行截断到 2000 字符、最多扫描 2000 个文件、总时长 5s；用 `re` 解析器拒绝嵌套量词、量词内分支/反向引用、量词过多与分组嵌套过深 |
| `read_file` | READ | `path`, `start_line=1`, `max_lines=200` | 读文件（单文件上限 1 MB） |
| `inspect_workspace` | READ | 无 | 工区摘要 |
| `write_file` | WRITE | `path`, `content` | 原子写，需审批（可配置） |
| `apply_patch` | WRITE | `path`, `old_text`, `new_text` | 精确替换，需审批；Gate 前置校验文件存在且 `old_text` 唯一匹配 |
| `run_test` | CONTROL | `scope` | 运行 `policy.suites` 中配置的套件 |
| `record_evidence` | READ | `scope`, `summary`, `kind="note"`, `ok=True` | 只能记录辅助证据，不能完成交付 |
| `update_plan` | CONTROL | `items: list[str]` | 更新计划（1–12 条） |
| `final_answer` | CONTROL | `answer` | 完成契约校验不通过会被拒绝 |

所有 READ/WRITE 路径都经过 `Sandbox.resolve()`：拒绝 `..` 逃逸、软链接逃逸、敏感目录（`.ssh`、`.aws`、`.gnupg`、`.docker`、`.kube`）、敏感文件名与后缀（`id_rsa`、`.pem`、`.key`、`.env*` 等）。`search_code` 与 `list_files` 对遍历发现的每个文件也逐个复检，敏感文件与链接逃逸不会进入模型上下文。

同一批次的请求在 `commit` 前先做**批次内预占**：重复签名、写入次数、测试次数、工具调用预算与审批挂起次数都会把同批已评估的请求计入。因此「一张审批票 + 同批两条相同写入」不会执行两次，`max_writes=1` 也不会被同批两条写入突破——任一请求被拒即整批中止，不做部分执行。批次中只有实际触发停机的那条 `REQUIRE_APPROVAL` 会登记 `pending` / `blocked`；若更早的请求已 `DENY`，不会留下未展示给审批人的挂起项。

所有受支持的工具执行都会经过 `ToolRuntime.invoke`：它用 `call_signature(tool, arguments)` 查询 Gate 在本批次登记的决策，只有 `ALLOW` 才执行；决策缺失、`DENY`、`REQUIRE_APPROVAL` 或旧批次残留都会抛 `PolicyDenied`，并写 `tool.invoke_denied` 审计。因此 `agent.run` 是唯一受支持的入口，绕过它直接调用工具实例也无法跳过参数校验、沙箱与审批；私有 `_do_*` 方法不属于受支持入口。

已知边界：同一批次内参数完全相同的重复调用共享一个签名，审计只能稳定归属到该签名的调用集合；如需逐调用严格区分，需要把 `_calls` 升级为按签名队列（当前 `max_tool_threads=1`，工具按顺序执行）。

---

## 5. 运行时产物

默认目录：`<workspace>/artifacts/.harness/`。演示脚本通过 `harness_dir` 重定向到 `ch3/artifacts/<demo>/`。

| 文件/目录 | 说明 |
|---|---|
| `state.json` | 计划、预算、台账、证据、待审批、未决写入/测试 |
| `audit.jsonl` | append-only 审计链，每条含 `seq`、`prev_hash`、`hash` |
| `audit.jsonl.head` | 审计头锚点（`seq` + 末条 `hash`），用于发现尾部截断或清空 |
| `checkpoints/<run_id>/step-XXXXXX-<boundary>.json` | 按 run 隔离的原子快照 |
| `logs/<ulid>.log` | 命令/测试进程输出 |

校验审计链：

```python
ok, message = harness.audit.verify()
assert ok, message
```

`verify()` 同时校验哈希链与 `audit.jsonl.head` 锚点：删除尾部记录、清空日志、或日志与锚点长度不一致都会失败；截断后继续 `append()` 会抛 `AuditAnchorError`，不会静默重写锚点。重置运行产物时必须同时删除 `audit.jsonl` 与 `audit.jsonl.head`。

> §5.2 列出的五套记录（记录 A–D 与 `cli-demo`）均已与当前 schema 及磁盘产物核对：`state.json` 与全部 Checkpoint 快照的顶层字段与当前 schema 一致，台账条目包含 `attempts` / `pending_count`，并带有 `consecutive` 连续计数；`audit.jsonl.head` 随每次 `append()` 同步更新，五套目录的 `verify()` 均为 `(True, "ok")`，全部快照 `checksum` 重算一致；删除尾部记录、清空日志或锚点不一致都会使校验失败。记录 A–D 为历史版本生成，尚未包含 `write-intent` / `test-intent` 边界快照；`cli-demo` 已由当前代码重新生成（`run_id=179835101756400012720b45e`），共 12 个快照，其中 `step-000004-write-intent.json` 与 `step-000006-test-intent.json` 为执行前意图快照，schema 与当前一致。

### 5.1 为什么 `ch3/artifacts` 不放在本项目内

`ch3/artifacts` 存放的是**作业交付证据**：`pytest-q.txt`，以及五套运行记录——四套脚本 demo（`harness-demo`、`real-model-demo`、`real-model-approval-demo`、`real-model-open-demo`，均含 `state.json` / `audit.jsonl` / `audit.jsonl.head` / `checkpoints` / `logs` / `run-summary.md` / `workspace`）与交互式 CLI 演示 `cli-demo`（由 `harness_cli.py` 生成，用法见 [CLI 与 REPL 使用说明](../docs/cli-guide.md)，含 `state.json` / `audit.jsonl` / `audit.jsonl.head` / `checkpoints` / `logs` / `workspace`，无 `run-summary.md`）。它不是 `guarded_coding_harness` 的源码或运行时依赖。保持与项目同级的原因：

| 维度 | 放在 `ch3/artifacts`（现状） | 放到 `guarded_coding_harness/artifacts` |
|---|---|---|
| 证据与实现分离 | 源码树只含 12 个模块、6 个测试与 5 个可执行脚本（4 个 demo 脚本 + `harness_cli.py`，另含共享辅助 `_shared.py`） | 审计日志、工区副本与源码混在同一棵树 |
| 打包边界 | 安装/打 sdist 时天然不包含证据 | 需额外配置排除，否则有把审计记录与工区副本带入发行包的风险 |
| pytest 收集 | `testpaths = ["tests"]` 只指向项目测试 | 显式运行 `python -m pytest .` 或 IDE 自动发现时，工区内的 `workspace/tests/test_target.py` 可能被误收集 |
| 生命周期 | demo 可整目录清理重建，不影响源码 | `clean_old_run()` 删除的是项目内目录，误删风险更高 |
| 可重复生成 | 每次运行生成新 `run_id`，旧证据可整体归档 | 需在 `.gitignore` 与提交物之间反复权衡 |

四个 demo 脚本中的 `ROOT = Path(__file__).resolve().parents[2]` 与 `DEMO_DIR = ROOT / "artifacts" / ...`，以及 `harness_cli.py` 中的 `DEFAULT_BASE = ROOT / "artifacts" / "cli-demo"`，正是按此约定实现的。Harness 自身的默认运行时目录仍是工区内的 `<workspace>/artifacts/.harness/`，与交付证据目录互不影响。

### 5.2 完整运行记录 + 审计记录 + checkpoint恢复记录

`ch3/artifacts` 当前目录与记录、文档引用的一一对应关系（run_id、事件数、Checkpoint 数均以磁盘实际文件为准）：

| 目录 / 文件 | 记录 | run_id | 终态 / step / tool_calls | 审计事件 | Checkpoint | 文档引用 |
|---|---|---|---|---|---|---|
| `ch3/artifacts/harness-demo/` | 记录 A：离线演示（`ScriptedModel`，审批停机 → `resume`） | `17981055296310001a16f2e0d` | `completed` / 5 / 5 | 23 | 8 | [run-records.md#record-a](../docs/run-records.md#record-a)、[audit-record.md#record-a-timeline](../docs/audit-record.md#record-a-timeline) |
| `ch3/artifacts/real-model-demo/` | 记录 B：真实模型（四步提示词，无审批） | `1798105534673000198ae6a3a` | `completed` / 4 / 4 | 15 | 5 | [run-records.md#record-b](../docs/run-records.md#record-b) |
| `ch3/artifacts/real-model-approval-demo/` | 记录 C：真实模型 + 完整审批闭环 | `17981055451780001418ed5f4` | `completed` / 6 / 5 | 23 | 9 | [run-records.md#record-c](../docs/run-records.md#record-c) |
| `ch3/artifacts/real-model-open-demo/` | 记录 D：真实模型 + 开放式任务 | `17981055618160001dad53894` | `completed` / 5 / 7 | 19 | 6 | [run-records.md#record-d](../docs/run-records.md#record-d) |
| `ch3/artifacts/cli-demo/` | 记录 E：交互式 CLI 演示（子命令模式，`run → q → approve → resume` 跨进程恢复） | `179835101756400012720b45e` | `completed` / 7 / 7 | 29 | 12 | [run-records.md#record-e](../docs/run-records.md#record-e)、[audit-record.md#cli-demo-timeline](../docs/audit-record.md#cli-demo-timeline)、[cli-guide.md](../docs/cli-guide.md) |
| `ch3/artifacts/pytest-q.txt` | T1 全量测试输出 | — | `102 passed` | — | — | 本文第 6 节 |

> 上表即当前交付证据的完整清单。若重跑任一 demo 脚本或 CLI 流程，`run_id`、事件数、Checkpoint 与哈希都会变化，需要同步刷新本表、`docs/cli-guide.md` 中的实测值，以及 `docs/run-records.md` / `docs/audit-record.md` 中的 run_id、哈希与时间线，避免出现引用旧记录的说明。

运行记录与审计明细已拆分到 `ch3/docs/`（覆盖记录 A–D 与 CLI 演示记录 E）：

- [运行记录与 Checkpoint 恢复记录](../docs/run-records.md)：脚本 demo 记录（A 离线 / B 真实模型 / C 审批 / D 开放式任务）与 CLI 演示记录 E（`run → q → approve → resume` 跨进程恢复）、LF 三方哈希一致性、记录 A 与 CLI 演示的 Checkpoint 恢复证据。
- [审计记录](../docs/audit-record.md)：`audit.jsonl` 结构、哈希链与头锚点校验结果、记录 A 23 条事件时间线与 CLI 演示 29 条事件时间线。
- [CLI 与 REPL 使用说明](../docs/cli-guide.md)：§3.5 的命令顺序、REPL 输入速查、审批/对账交互与两套离线演示步骤（含本次重新生成的 `cli-demo` 实测值）。

复现命令（在 `guarded_coding_harness/` 目录下执行）：

```bash
python scripts/demo_run.py
python scripts/real_model_run.py
python scripts/real_model_approval_run.py
python scripts/real_model_open_run.py

# 交互式 CLI 演示（对应 artifacts/cli-demo/，完整顺序见 docs/cli-guide.md）
# run 在审批提示处输入 q 退出审批；随后跨进程执行 approve → resume（输入 y 则当场跑完，无需后两条）
./.venv/bin/python.exe scripts/harness_cli.py --scripted run 修复 add 函数
./.venv/bin/python.exe scripts/harness_cli.py approve
./.venv/bin/python.exe scripts/harness_cli.py --scripted resume
```

```powershell
.\.venv\Scripts\python.exe scripts\demo_run.py
.\.venv\Scripts\python.exe scripts\real_model_run.py
.\.venv\Scripts\python.exe scripts\real_model_approval_run.py
.\.venv\Scripts\python.exe scripts\real_model_open_run.py

# 交互式 CLI 演示（对应 artifacts\cli-demo\，完整顺序见 docs\cli-guide.md）
# run 在审批提示处输入 q 退出审批；随后跨进程执行 approve → resume（输入 y 则当场跑完，无需后两条）
.\.venv\Scripts\python.exe scripts\harness_cli.py --scripted run 修复 add 函数
.\.venv\Scripts\python.exe scripts\harness_cli.py approve
.\.venv\Scripts\python.exe scripts\harness_cli.py --scripted resume
```

> PowerShell 5.1 若中文输出乱码，可先执行 `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`。

原始数据保留在 `ch3/artifacts/<demo>/`：四个脚本 demo 目录还包含 `run-summary.md`；`cli-demo/` 无 `run-summary.md`，由 `state.json`、`audit.jsonl`、`audit.jsonl.head`、`checkpoints/`、`logs/` 与 `workspace/` 组成。

---

## 6. 测试使用指南

### 6.1 测试文件与覆盖范围

共 102 个用例（102 passed）。

| 文件 | 用例数 | 覆盖内容 |
|---|---|---|
| `tests/test_gate.py` | 27 | G1 参数校验、G2 重复调用（默认策略连续上限 + 显式累计上限）、连续计数重置与批次内连续、G3 未审批写入、G4 审批后只执行一次、S1 Gate 级越界、伪造 `test` 证据、批次内同签名写入/预算预占/整批中止/累计上限、审批挂起不消耗累计上限、pending_retry_limit 批次预占、批次 DENY 不留 pending、重复批准禁止、`apply_patch` 前置唯一匹配、早退请求 tool_calls 预占、批次审计归属、全工具签名往返 |
| `tests/test_sandbox.py` | 14 | S1 路径逃逸/敏感目标、S2 写区与前缀仿冒/链接逃逸（Windows 用 junction，免管理员）/Gate 拒绝敏感目标与链接逃逸的 `gate.decision`、`step.error` 审计断言、S3 命令白名单/元字符/CWD、S4 超时与取消杀进程树、指纹排除运行时产物、遍历型读取的敏感文件与链接逃逸过滤、仅跳过根级 `artifacts`、`search_code` 遍历裁剪/文件数上限/截止时间 |
| `tests/test_state_checkpoint.py` | 18 | 三态分类、快照原子往返与篡改/缺失 checksum 拒绝、`plan_resume` 优先级、未决写入导致的指纹变化走对账、failed 终态拒绝恢复、恢复拒绝保持终态、台账释放、`begin_session` 拒绝未决意图、`abandon_tests` 销记后恢复、按 run 隔离、新进程 resume、连续计数随快照恢复 |
| `tests/test_audit.py` | 5 | A1 被拒调用可追溯、A2 事件序列与哈希链、`step.error`、篡改检测、尾部截断/清空检测 |
| `tests/test_harness_loop.py` | 29 | 端到端完成、H2 过期证据、H3 预算停机、未验收时 `output=None` 且模型文本进入 `raw_output`（含 `_pre_step` 停机路径）、C1–C4、真实写入后崩溃→`UNKNOWN_RESULT`→对账恢复、S4 取消、暂停恢复、取消不可复活、终态 pause/cancel 保护、seconds 预算跨 resume 累计、意图执行前持久化、纯文本容忍、批次中止不扣费、未决意图阻止新 run、`apply_patch` 产物登记、写入统一 LF 且 `post_sha256`/`bytes` 与磁盘一致、模型异常返回 `failed`、ReDoS 防护、大文件读取上限、`reject` 后恢复、状态映射一致性 |
| `tests/test_completion.py` | 9 | H1/H2 完成契约：必须是最新、当前指纹、非自报证据；取消/超时/强杀一律不通过 |

### 6.2 运行命令

所有命令都在 `guarded_coding_harness` 目录下执行。

```powershell
# PowerShell
# 全量（pyproject 已配置 addopts = "-v -ra"）：逐函数显示 + 末尾 passed/failed 统计
python -m pytest

# 精简圆点模式（临时切换，无需改配置）
python -m pytest -q     # 按文件分组显示圆点，仍保留末尾统计与汇总
python -m pytest -qq    # 最简：圆点进度 + 单行汇总

# 显式指定逐函数模式（与默认等价）
python -m pytest -v

# 单个文件
python -m pytest tests\test_gate.py -v

# 单个用例
python -m pytest "tests\test_gate.py::test_g4_approved_write_executes_once_then_duplicate_denied" -v

# 按关键字筛选（-k 支持子串、and、or、not）
python -m pytest -k "g4 or c3" -v
python -m pytest -k "not slow"

# 首个失败即停止 / 只重跑上次失败 / 显示失败详情
python -m pytest -x
python -m pytest --lf
python -m pytest -vv --tb=long

# 把完整输出归档（Tee-Object 同时写控制台与文件）
python -m pytest | Tee-Object -FilePath ..\artifacts\pytest-q.txt
```

```bash
# Git Bash：pytest 参数与 PowerShell 完全一致，只有路径分隔符不同
# 默认（addopts = "-v -ra"）：逐函数显示 + 末尾统计
python -m pytest

# 精简圆点模式
python -m pytest -q     # 按文件分组圆点，仍保留末尾统计
python -m pytest -qq    # 最简：圆点进度 + 单行汇总

# 显式指定逐函数模式（与默认等价）
python -m pytest -v
python -m pytest tests/test_gate.py -v
python -m pytest "tests/test_gate.py::test_g4_approved_write_executes_once_then_duplicate_denied" -v
python -m pytest -k "g4 or c3" -v
python -m pytest -k "not slow"
python -m pytest -x
python -m pytest --lf
python -m pytest -vv --tb=long

# Git Bash 用 tee 实现同样的“控制台 + 文件”双写
python -m pytest | tee ../artifacts/pytest-q.txt
```

两种环境的差异对照：

| 差异点 | PowerShell | Git Bash |
|---|---|---|
| 项目内路径 | `tests\test_gate.py` | `tests/test_gate.py` |
| 激活虚拟环境 | `.\.venv\Scripts\Activate.ps1` | `source ./.venv/bin/activate` |
| 输出双写 | `Tee-Object -FilePath <文件>` | `tee <文件>` |
| 用例节点语法 | `"文件::用例名"` | `"文件::用例名"`（相同） |
| 参数 `-k` / `-v` / `-x` / `--lf` / `--tb` | 相同 | 相同 |

`pyproject.toml` 中的关键配置：

```toml
[tool.pytest.ini_options]
pythonpath = ["src", "../smolagents/src"]
testpaths = ["tests"]
addopts = "-v -ra"
filterwarnings = ["ignore::DeprecationWarning"]
```

因此无需手动设置 `PYTHONPATH`，也无需 `pip install` 本项目即可运行测试。

### 6.3 结果解读

默认 `addopts` 为 `-v -ra`，输出为逐函数模式（每个用例单独一行 `PASSED`/`FAILED`），末尾给汇总：

```text
tests/test_gate.py::test_g1_unknown_argument_is_denied PASSED          [  1%]
...
tests/test_completion.py::test_h2_... PASSED                          [100%]

============================= 102 passed in ~20s =============================
```

圆点模式（用 `python -m pytest -q`，`-q` 会抵消 `addopts` 里的 `-v`）：

```text
...................................................................      [100%]
102 passed in 22.25s
```

| 符号 | 含义 |
|---|---|
| `.` | 通过 |
| `s` | 跳过 |
| `F` | 断言失败 |
| `E` | 用例内部异常 |

> 再追加一次 `-q`（即 `-qq`）会隐藏 `====` 装饰与 warnings 摘要，仅保留进度点和单行 `N passed`。

- 链接逃逸用例 `test_s2_symlink_escape_is_rejected_when_supported` 在 Windows 上改用 junction（`_winapi.CreateJunction`，无需管理员），会实际执行而非 `skip`，并额外断言通过 Gate 触发 `gate.decision(rule=sandbox)` 与 `step.error` 审计；当前 102 个用例全部通过。
- 失败时先看 `-vv --tb=short` 的断言差异；涉及子进程的用例（`test_c3_resume_in_new_process_skips_completed_writes`、`test_s4_*`）失败时，检查 `conftest.child_env()` 拼出的 `PYTHONPATH` 是否包含 `src`、`../smolagents/src`、工区与 `tests`。
- 时间敏感用例（超时/取消）偶发失败可单独重跑确认：

```powershell
# PowerShell
python -m pytest tests\test_sandbox.py -k "s4" -v
```

```bash
# Git Bash
python -m pytest tests/test_sandbox.py -k "s4" -v
```

### 6.4 测试夹具与可复用组件

`tests/conftest.py` 提供：

| 名称 | 用途 |
|---|---|
| `workspace` fixture | 在 `tmp_path/repo` 下创建 `src/app.py`、`tests/test_*.py`、`artifacts/sleep.py` 等样例工区 |
| `make_harness(workspace, script=None, **policy_kwargs)` | 用 `ScriptedModel` + 指定策略装配 `GuardedHarness`，返回 `(harness, model)` |
| `ScriptedModel` | 按脚本逐轮返回工具调用的假模型；脚本耗尽后返回纯文本 |
| `call(name, **arguments)` | 构造一条脚本化工具调用 |
| `read(path)` | 读取 UTF-8 文本 |
| `child_env(workspace)` | 构造子进程环境变量（含正确 `PYTHONPATH`） |
| `SAMPLE_SOURCE` / `SAMPLE_SOURCE_PATCHED` / `SAMPLE_SOURCE_BROKEN` | 错误版 / 正确版 / 恒定错误版 `add` 实现 |
| `SAMPLE_TEST` / `SLOW_TEST` | 目标测试与超时测试样例 |

### 6.5 编写新测试

命名约定：

- 文件名：`test_<领域>.py`，放在 `tests/` 下
- 函数名：`test_<验收编号>_<被测行为>`，例如 `test_g4_approved_write_executes_once_then_duplicate_denied`
- 只通过公共 API 或 `conftest` 夹具准备环境，不要改全局状态

#### 示例 1：Gate 单元级用例（不跑完整循环）

```python
"""新增：Gate 拒绝未知参数。"""

from __future__ import annotations

from conftest import make_harness
from contracts import ActionRequest, Decision


def test_g1_unknown_argument_is_denied(workspace):
    harness, _ = make_harness(workspace, [])
    verdict = harness.gate.evaluate(
        ActionRequest(
            tool_call_id="call-x",
            tool_name="read_file",
            arguments={"path": "src/app.py", "bogus": 1},
            step=1,
        )
    )
    assert verdict.decision == Decision.DENY
    assert verdict.error.code == "unknown_argument"
```

#### 示例 2：端到端用例（审批 → resume → completed）

```python
"""新增：写入必须审批，审批后重发才执行。"""

from __future__ import annotations

from conftest import SAMPLE_SOURCE, SAMPLE_SOURCE_PATCHED, call, make_harness, read


def test_write_requires_approval_then_completes(workspace):
    harness, model = make_harness(
        workspace,
        [call("write_file", path="src/app.py", content=SAMPLE_SOURCE_PATCHED)],
        required_scopes=("target",),
        require_write_approval=True,
        max_steps=6,
    )

    first = harness.run("修复 add")
    assert first.status == "waiting_approval"
    assert read(workspace / "src" / "app.py") == SAMPLE_SOURCE

    pending = harness.state.pending_items()[0]
    harness.approve(pending["tool_call_id"], actor="reviewer", reason="确认修改")

    # 审批后模型需重新发起同一写入，随后运行测试并提交。
    model.script.extend(
        [
            call("write_file", path="src/app.py", content=SAMPLE_SOURCE_PATCHED),
            call("run_test", scope="target"),
            call("final_answer", answer="已修复"),
        ]
    )
    second = harness.resume()

    assert second.status == "completed", second.message
    assert read(workspace / "src" / "app.py") == SAMPLE_SOURCE_PATCHED
```

#### 编写要点

1. **断言要看结果，不要只看状态**：除 `result.status` 外，同时断言文件内容、`state.latest_evidence()`、`audit.records()` 或 `checker.check()`。
2. **写操作用 `require_write_approval=False`** 可跳过审批专注测试其他行为；要测审批链路时保持默认 `True`。
3. **预算相关用例**显式设置 `max_steps` / `max_tool_calls` / `max_test_runs`，避免默认值掩盖问题。
4. **重复调用**分两个维度：按风险分级的 run 累计上限 `repeat_limit_write`（写）、`repeat_limit_read`（读）、`repeat_limit_control`（控制类），以及连续上限 `repeat_limit_consecutive`（默认 2，第 3 次相邻同参调用在执行前拒绝，G2 用默认策略即可复现）；另有 `pending_retry_limit` 约束审批挂起重试。累计维度命中规则为 `repeat_limit_cumulative`，连续维度命中规则为 `repeat_limit_consecutive`。这些上限只统计终态执行尝试（ALLOW 实际执行 / DENY），审批挂起不计入；要单独验证累计上限时可显式设置对应字段。
5. **需要子进程的用例**用 `conftest.child_env(workspace)` 提供环境，避免路径解析失败。
6. **需要真实重启验证**（如 C3）参照 `test_state_checkpoint.py` 中的 `CHILD_RESUME_SCRIPT` 模式。

---

## 7. 项目目录结构（代码文件）

```text
guarded_coding_harness/
├── .env.example                    # 环境变量模板（真实 .env 不提交）
├── .gitignore                      # 忽略密钥、虚拟环境与缓存
├── README.md                       # 本文件
├── pyproject.toml                  # 打包、依赖与 pytest 配置
├── scripts/
│   ├── _shared.py                  # 脚本共享辅助（.env 加载、驱动循环、工作区准备、摘要分段）
│   ├── demo_run.py                 # 离线演示：审批 → resume → completed
│   ├── real_model_run.py           # 真实模型演示（DeepSeek）
│   ├── real_model_approval_run.py  # 真实模型 + 完整审批链路（自动加载 .env）
│   ├── real_model_open_run.py      # 真实模型 + 开放式任务（只给目标，记录自主轨迹）
│   └── harness_cli.py              # 交互式 CLI：子命令模式 + REPL（见 docs/cli-guide.md）
├── src/
│   ├── contracts.py                # 枚举、异常、数据类、纯函数
│   ├── policy.py                   # HarnessPolicy、HarnessResult 与默认配置
│   ├── runtime.py                  # ToolRuntime：工具分发、意图与证据登记
│   ├── tools.py                    # 10 个工具定义、ToolSpec 与前置检查
│   ├── completion.py               # CompletionChecker 完成契约
│   ├── agent.py                    # GuardedToolCallingAgent 与纯文本容忍
│   ├── gate.py                     # 参数/权限/风险/审批/重复/预算判定
│   ├── sandbox.py                  # 路径与命令约束、超时、进程树清理
│   ├── state_store.py              # 状态、预算、台账、三态写入与证据
│   ├── checkpoint.py               # 原子快照与恢复计划
│   ├── audit.py                    # append-only 哈希链审计
│   └── harness.py                  # GuardedHarness 装配层与对外 API
└── tests/
    ├── conftest.py                 # 共享 fixture 与 ScriptedModel
    ├── test_gate.py                # G1–G4、S1、批次审计归属、重复上限、全工具签名往返
    ├── test_sandbox.py             # S1–S4、工作区指纹
    ├── test_state_checkpoint.py    # 三态、快照、恢复计划、C1/C3
    ├── test_audit.py               # A1/A2、篡改检测
    ├── test_harness_loop.py        # 端到端 H2/H3、C1–C4、S4、暂停/取消
    └── test_completion.py          # H1/H2 完成契约
```

运行时生成（非源码，默认位于 `<workspace>/artifacts/.harness/`）：

```text
artifacts/.harness/
├── state.json
├── audit.jsonl
├── audit.jsonl.head
├── checkpoints/<run_id>/step-XXXXXX-<boundary>.json
└── logs/<ulid>.log
```

---

## 8. 安全边界与已知限制

- **入口边界**：`ToolRuntime.invoke` 是唯一受支持的工具执行入口；私有 `_do_*` 方法不属于受支持入口。同进程代码若直接调用私有方法，仍可绕过 `invoke`，这类场景已超出当前威胁模型。
- **审计归属**：同一批次内参数完全相同的重复调用共享一个签名，审计只能稳定归属到该签名的调用集合；需要逐调用严格区分时，可把 `_calls` 升级为按签名队列（当前 `max_tool_threads=1`，工具按顺序执行）。
- **计数口径**：`repeat_limit_write` / `repeat_limit_read` / `repeat_limit_control` / `pending_count` 按 run 累计，不是滑动窗口；`pending_count` 在写入成功或 reconcile-release 后不会自动复位。`repeat_limit_consecutive` 只统计相邻调用，审批挂起与整批中止时未执行的 ALLOW 均不计入。
- **旧状态迁移**：旧台账缺少 `attempts` / `pending_count` 时按 0 读取，旧快照缺少 `consecutive` 时按空序列处理；当前 `ch3/artifacts` 下记录 A–D 为历史版本生成，`cli-demo` 已由当前代码重新生成（含 `write-intent` / `test-intent` 快照），五套记录的 schema 均与当前兼容（不含旧 schema 字段缺失，无需迁移）。只有在复用更早的历史 `state.json` 时才需要先归一化。
- **行尾口径**：`_atomic_write` 统一以 LF 写入（`newline="\n"`），Harness 写出的源码/产物不再随平台变成 CRLF；`post_sha256`、`workspace_fingerprint`、`run-summary.md` 的最终文件 sha256 与磁盘字节同口径。副作用是修改一个原本为 CRLF 的旧文件时，整个文件会被归一为 LF。`ch3/.gitattributes` 对 `artifacts/**` 标记 `-text`，避免 Git 检入/检出时转换行尾再次造成哈希不一致。
- **停机原因**：`PolicyDenied` 若发生在 smolagents 工具执行内部，可能被包装为 `AgentToolExecutionError`；工具不会执行，但 `stop_reason` 可能不是 `policy_denied`。
