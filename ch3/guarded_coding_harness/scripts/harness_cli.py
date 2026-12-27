"""Guarded Coding Harness CLI：子命令模式 + 交互式 REPL。

在 GuardedHarness 之上加一层薄终端适配：不修改 smolagents 内核，也不绕过
Gate / ToolRuntime，只调用 GuardedHarness 的公共 API（run / resume / approve /
reject / reconcile / abandon_tests / pause / cancel）。

用法示例（都在 guarded_coding_harness 目录下执行）：

    # 子命令模式
    python scripts/harness_cli.py run "修复 src/app.py 中的 add 函数"
    python scripts/harness_cli.py --scripted run "修复 add"     # 离线 ScriptedModel，不需要 API Key
    python scripts/harness_cli.py status
    python scripts/harness_cli.py audit --verify
    python scripts/harness_cli.py approve call-002
    python scripts/harness_cli.py reject call-002 --reason "改动过大"
    python scripts/harness_cli.py resume
    python scripts/harness_cli.py reconcile --decision sig:xxxx=not_executed
    python scripts/harness_cli.py abandon-tests

    # 交互式 REPL
    python scripts/harness_cli.py repl
    python scripts/harness_cli.py --scripted repl

默认工作区是 ch3/artifacts/cli-demo/workspace（缺样例时自动生成），默认产物目录是
ch3/artifacts/cli-demo；传 --workspace 时产物目录默认改为
<workspace>/artifacts/.harness（也可用 --harness-dir 显式指定）。

审批交互由 --approval 控制：ask（默认，终端提示）/ auto（自动批准，等价 --yes）/
deny（自动拒绝）。真实模型需要 DEEPSEEK_API_KEY（可写入 guarded_coding_harness/.env）。
"""

from __future__ import annotations

import argparse
import difflib
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
sys.path.insert(0, str(ROOT / "smolagents" / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import build_workspace, load_env_file  # noqa: E402
from audit import AuditLog  # noqa: E402
from checkpoint import classify_write  # noqa: E402
from contracts import HarnessError, HarnessHalt, sha256_file  # noqa: E402
from harness import GuardedHarness, HarnessPolicy, HarnessResult  # noqa: E402
from sandbox import is_process_alive, kill_tree  # noqa: E402
from state_store import StateStore  # noqa: E402

DEFAULT_BASE = ROOT / "artifacts" / "cli-demo"
ENV_CANDIDATES = (PROJECT / ".env", ROOT / ".env")

SAMPLE_SOURCE = "def add(a, b):\n    return a - b\n"
SAMPLE_SOURCE_PATCHED = "def add(a, b):\n    return a + b\n"
SAMPLE_TEST = """import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app import add


def test_add():
    assert add(2, 3) == 5
"""

TERMINAL_STATUSES = ("completed", "failed", "cancelled")

DEFAULT_ARGS: dict[str, Any] = {
    "workspace": None,
    "harness_dir": None,
    "model": None,
    "base": None,
    "scripted": False,
    "no_approval": False,
    "max_steps": 20,
    "test_file": "tests/test_target.py",
    "approval": "ask",
    "max_rounds": 20,
    "actor": "human",
}

REPL_HELP = """可用命令：
  /task <描述>       开始新任务（重置当前 run 的会话状态）
  /resume            恢复当前会话（审批 / 暂停 / 对账后继续，或新进程续跑）
  /status            查看当前状态
  /audit [N]         查看最近 N 条审计事件（不传 N 显示全部）
  /approve [id|all]  批准待审批写入（不自动恢复，需再 /resume）
  /reject [id|all] [原因]  拒绝待审批写入
  /reconcile [auto]  对未决写入做三态对账（auto 表示直接采用自动判定）
  /abandon-tests     将未销记的测试意图标记为 uncertain
  /diff              查看工区相对 REPL 启动时的文本变更
  /cancel            取消当前任务（进入 cancelled 终态，需 /task 开新任务）
  /help              显示本帮助
  /quit              退出
任务停在审批时直接进入 [y/n/d/q] 交互；运行中按 Ctrl+C 会安全暂停。"""


class CliError(RuntimeError):
    """CLI 配置或环境错误（缺 API Key 等），退出码 2。"""


# ---------------------------------------------------------------------------
# 通用格式化 / 读取辅助
# ---------------------------------------------------------------------------


def short(value: Any, limit: int = 12) -> str:
    text = str(value or "")
    if not text:
        return "-"
    return text if len(text) <= limit else text[:limit] + "..."


def describe_args(tool: str, args: Any) -> str:
    if not isinstance(args, dict):
        return ""
    if tool == "write_file":
        return f"path={args.get('path')} ({len(str(args.get('content', '')))} chars)"
    if tool == "apply_patch":
        return f"path={args.get('path')}"
    if tool == "read_file":
        return f"path={args.get('path')}"
    if tool == "list_files":
        return f"path={args.get('path', '.')}"
    if tool == "search_code":
        return f"pattern={args.get('pattern')!r} path={args.get('path', '.')}"
    if tool == "run_test":
        return f"scope={args.get('scope')}"
    if tool == "update_plan":
        return f"items={len(args.get('items') or [])}"
    if tool == "final_answer":
        return f"answer={str(args.get('answer', ''))[:40]!r}"
    if tool == "record_evidence":
        return f"scope={args.get('scope')} kind={args.get('kind', 'note')}"
    if tool == "inspect_workspace":
        return ""
    return ", ".join(f"{key}={short(value, 24)}" for key, value in list(args.items())[:3])


def format_event(record: dict[str, Any]) -> str:
    seq = record.get("seq", "?")
    event = str(record.get("event", ""))
    detail = record.get("detail") or {}
    decision = str(record.get("decision") or "")
    rule = str(record.get("rule") or "")
    tool_call_id = record.get("tool_call_id") or ""
    prefix = f"{str(seq):>3}  "

    if event == "gate.decision":
        tool = str(detail.get("tool", ""))
        line = (
            f"[step {detail.get('step', '?')}] {tool} {describe_args(tool, detail.get('arguments'))}"
            f" -> {decision.upper()} ({rule})"
        )
        error = detail.get("error") or {}
        if isinstance(error, dict) and error.get("message"):
            line += f" | {error.get('message')}"
        return prefix + line
    if event == "gate.batch":
        return prefix + f"batch commit: {len(detail.get('signatures') or [])} call(s) step={detail.get('step')}"
    if event in ("write.intent", "write.applied"):
        return prefix + f"{event}: {detail.get('target')} ({tool_call_id})"
    if event in ("test.intent", "test.result"):
        extra = ""
        if event == "test.result":
            verdict = "PASS" if decision == "allow" else "FAIL"
            extra = f" returncode={detail.get('returncode')} duration={detail.get('duration')}s {verdict}"
        return prefix + f"{event}: scope={detail.get('scope')}{extra} ({tool_call_id})"
    if event == "evidence.record":
        return prefix + f"evidence.record: scope={detail.get('scope')} kind={detail.get('kind')} ok={detail.get('ok')}"
    if event == "plan.update":
        items = detail.get("items") or []
        return prefix + f"plan.update rev={detail.get('revision')}: " + " | ".join(str(item) for item in items)
    if event == "final.answer":
        return prefix + f"final.answer: {str(detail.get('answer', ''))[:80]}"
    if event == "approval.requested":
        return prefix + f"approval.requested: {detail.get('tool')} -> {detail.get('target')} ({tool_call_id})"
    if event == "approval.granted":
        return prefix + f"approval.granted: {tool_call_id} ttl_steps={detail.get('ttl_steps')} actor={record.get('actor')}"
    if event == "approval.rejected":
        return prefix + f"approval.rejected: {tool_call_id} reason={detail.get('reason')}"
    if event == "approval.refused":
        return prefix + f"approval.refused: {tool_call_id} ({rule})"
    if event == "run.start":
        return prefix + f"run.start ({decision}): task={str(detail.get('task', ''))[:60]}"
    if event == "run.halt":
        message = detail.get("message") or detail.get("stop_reason") or ""
        return prefix + f"run.halt: {decision} ({rule}) {message}".rstrip()
    if event == "resume.plan":
        return prefix + f"resume.plan: {decision} ({rule})"
    if event == "write.reconciled":
        return prefix + f"write.reconciled: {decision} sig={short(detail.get('signature'))} ({tool_call_id})"
    if event == "test.abandoned":
        return prefix + f"test.abandoned: {tool_call_id} sig={short(detail.get('signature'))}"
    if event == "model.text_only":
        return prefix + f"model.text_only: {str(detail.get('content', ''))[:60]}"
    if event in ("tool.invoke_denied", "step.error"):
        return prefix + f"{event}: {decision} ({rule}) {detail.get('message', '')}".rstrip()
    if event == "run.cancel_requested":
        return prefix + f"run.cancel_requested step={detail.get('step')}"
    return prefix + f"{event}: {decision} ({rule}) {tool_call_id}".rstrip()


def status_lines(data: dict[str, Any]) -> list[str]:
    budget = data.get("budget") or {}
    used = budget.get("used") or {}
    limits = budget.get("limits") or {}
    lines = [
        f"run_id: {data.get('run_id')}  session: {data.get('session')}",
        f"status: {data.get('status')}  stop_reason: {data.get('stop_reason')}  step: {data.get('step', 0)}",
        f"task: {data.get('task', '')}",
        f"fingerprint: {data.get('fingerprint')}",
        "budget: "
        + ", ".join(
            f"{key} {float(used.get(key, 0)):g}/{float(limits.get(limit_key, 0)):g}"
            for key, limit_key in (
                ("steps", "max_steps"),
                ("tool_calls", "max_tool_calls"),
                ("writes", "max_writes"),
                ("test_runs", "max_test_runs"),
                ("seconds", "max_seconds"),
            )
        ),
    ]
    plan = (data.get("plan") or {}).get("items") or []
    if plan:
        lines.append("plan:")
        lines.extend(f"  {index}. {item}" for index, item in enumerate(plan, start=1))
    evidence = data.get("evidence") or []
    if evidence:
        lines.append("evidence:")
        for item in evidence:
            payload = item.get("payload") or {}
            lines.append(
                f"  - scope={item.get('scope')} kind={item.get('kind')} "
                f"returncode={payload.get('returncode')} fingerprint={short(item.get('fingerprint'))}"
            )
    pending = list((data.get("pending") or {}).values())
    if pending:
        lines.append(f"pending approvals ({len(pending)}):")
        for item in pending:
            lines.append(
                f"  - {item.get('tool_call_id')} {item.get('tool_name')} -> "
                f"{item.get('target')} sig={short(item.get('signature'))}"
            )
    open_writes = [
        record for record in (data.get("writes") or {}).values() if record.get("state") in ("intent", "uncertain")
    ]
    if open_writes:
        lines.append(f"open writes ({len(open_writes)}):")
        for record in open_writes:
            lines.append(
                f"  - {record.get('target')} state={record.get('state')} "
                f"sig={short(record.get('signature'))} tool_call_id={record.get('tool_call_id')}"
            )
    open_tests = [record for record in (data.get("tests") or {}).values() if record.get("state") == "intent"]
    if open_tests:
        lines.append(f"open tests ({len(open_tests)}):")
        for record in open_tests:
            lines.append(
                f"  - scope={record.get('scope')} sig={short(record.get('signature'))} "
                f"tool_call_id={record.get('tool_call_id')}"
            )
    blocked = data.get("blocked")
    if blocked:
        lines.append(f"blocked: {blocked}")
    consecutive = data.get("consecutive") or {}
    if consecutive.get("signature"):
        lines.append(f"consecutive: sig={short(consecutive.get('signature'))} x{consecutive.get('count')}")
    return lines


def result_lines(result: HarnessResult, harness_dir: Path) -> list[str]:
    lines = [
        f"status={result.status} stop_reason={result.stop_reason} step={result.step} "
        f"tool_calls={result.tool_calls} writes={result.writes} test_runs={result.test_runs}"
    ]
    if result.message:
        lines.append(f"message: {result.message}")
    if result.blocked:
        lines.append(f"blocked: {result.blocked}")
    if result.output:
        lines.append(f"answer: {result.output}")
    lines.append(f"artifacts: {harness_dir}")
    lines.append("提示：audit 查看审计时间线，status 查看完整状态；未完成时可用 resume 继续。")
    return lines


def write_preview(workspace: Path, item: dict[str, Any], *, full: bool = False) -> list[str]:
    tool = str(item.get("tool_name", ""))
    arguments = item.get("arguments") or {}
    target = str(item.get("target") or arguments.get("path") or "")
    if not target:
        return []
    path = workspace / target
    try:
        old_text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    except OSError:
        old_text = ""
    if tool == "write_file":
        new_text = str(arguments.get("content", ""))
    elif tool == "apply_patch":
        old_fragment = str(arguments.get("old_text", ""))
        new_fragment = str(arguments.get("new_text", ""))
        if old_fragment and old_text.count(old_fragment) == 1:
            new_text = old_text.replace(old_fragment, new_fragment, 1)
        else:
            return [f"（old_text 未唯一匹配当前 {target}，无法生成预览）"]
    else:
        return []
    if old_text == new_text:
        return ["（内容与当前文件一致，无变更）"]
    diff = list(
        difflib.unified_diff(
            old_text.splitlines(),
            new_text.splitlines(),
            fromfile=f"a/{target}",
            tofile=f"b/{target}",
            lineterm="",
        )
    )
    cap = 400 if full else 24
    if len(diff) > cap:
        diff = diff[:cap] + [f"...（共 {len(diff)} 行，按 d 查看完整 Diff）"]
    return diff


def snapshot_workspace(workspace: Path) -> dict[str, str]:
    skip_dirs = {"artifacts", "__pycache__", ".pytest_cache", ".git", ".harness"}
    result: dict[str, str] = {}
    if not workspace.is_dir():
        return result
    for path in sorted(workspace.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(workspace)
        if any(part in skip_dirs for part in rel.parts):
            continue
        try:
            result[rel.as_posix()] = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
    return result


def make_null_model() -> Any:
    """不访问网络的占位模型：仅用于 status/approve/reject/reconcile 等离线命令。"""
    from smolagents.models import ChatMessage, MessageRole, Model

    class _NullModel(Model):
        def __init__(self) -> None:
            super().__init__(model_id="null")

        def generate(self, messages, stop_sequences=None, response_format=None, tools_to_call_from=None, **kwargs):
            return ChatMessage(role=MessageRole.ASSISTANT, content="")

    return _NullModel()


def state_result(harness: GuardedHarness, message: str = "") -> HarnessResult:
    state = harness.state
    return HarnessResult(
        run_id=harness.run_id,
        status=state.status,
        stop_reason=state.data.get("stop_reason"),
        step=harness.current_step,
        tool_calls=int(state.budget_used("tool_calls")),
        writes=int(state.budget_used("writes")),
        test_runs=int(state.budget_used("test_runs")),
        fingerprint=state.data.get("fingerprint"),
        pending=state.pending_items(),
        blocked=state.blocked,
        message=message,
    )


def select_pending(
    pending: list[dict[str, Any]],
    ids: list[str],
    all_flag: bool,
    log: Any,
) -> list[dict[str, Any]] | None:
    if all_flag:
        return pending
    if ids:
        chosen: dict[str, dict[str, Any]] = {}
        unknown: list[str] = []
        for raw in ids:
            matched = [
                item
                for item in pending
                if item.get("tool_call_id") == raw or str(item.get("tool_call_id", "")).startswith(raw)
            ]
            if len(matched) == 1:
                chosen[matched[0]["tool_call_id"]] = matched[0]
            elif len(matched) > 1:
                unknown.append(f"{raw}（前缀不唯一）")
            else:
                unknown.append(raw)
        if unknown:
            log("无法匹配待审批项：" + ", ".join(unknown))
            log("可用项：" + ", ".join(str(item.get("tool_call_id")) for item in pending))
            return None
        return list(chosen.values())
    if len(pending) == 1:
        return pending
    log("存在多个待审批项，请指定 tool_call_id 或使用 --all：")
    for item in pending:
        log(f"  - {item.get('tool_call_id')} {item.get('tool_name')} -> {item.get('target')}")
    return None


def resolve_write_key(harness: GuardedHarness, key: str) -> str | None:
    """把用户输入（完整签名 / tool_call_id / 唯一前缀）解析为 reconcile 接受的键。"""
    open_writes = harness.state.open_writes()
    for record in open_writes:
        if key in (record.get("signature"), record.get("tool_call_id")):
            return key
    for field in ("signature", "tool_call_id"):
        matched = [str(record.get(field) or "") for record in open_writes if str(record.get(field) or "").startswith(key)]
        matched = [item for item in matched if item]
        if len(matched) == 1:
            return matched[0]
        if len(matched) > 1:
            return None
    return None


class EventPrinter:
    """增量打印 audit.jsonl 中尚未展示过的事件。"""

    def __init__(self, audit_path: Path) -> None:
        self.audit_path = audit_path
        self.offset = 0

    def _records(self) -> list[dict[str, Any]]:
        if not self.audit_path.is_file():
            return []
        return AuditLog(self.audit_path).records()

    def seek_end(self) -> None:
        self.offset = len(self._records())

    def flush(self) -> None:
        records = self._records()
        if self.offset > len(records):
            self.offset = 0
        new_records = records[self.offset :]
        self.offset = len(records)
        for record in new_records:
            print(format_event(record), flush=True)


# ---------------------------------------------------------------------------
# 会话：把公共 API 包装成子命令与 REPL 共用的操作
# ---------------------------------------------------------------------------


class Session:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        if args.workspace:
            self.workspace = Path(args.workspace).expanduser().resolve()
            harness_dir = args.harness_dir or (self.workspace / "artifacts" / ".harness")
        else:
            self.workspace = DEFAULT_BASE / "workspace"
            harness_dir = args.harness_dir or DEFAULT_BASE
        self.harness_dir = Path(harness_dir).expanduser().resolve()
        self.state_path = self.harness_dir / "state.json"
        self.audit_path = self.harness_dir / "audit.jsonl"
        self.printer = EventPrinter(self.audit_path)
        self._model: Any = None
        self._model_label = ""

    # -- 基础设施 -----------------------------------------------------------
    def log(self, message: str = "") -> None:
        print(message, flush=True)

    def read_state(self) -> dict[str, Any] | None:
        if not self.state_path.is_file():
            return None
        return StateStore(self.state_path).data

    def seed_if_default(self) -> None:
        """默认演示工作区缺样例文件时自动生成；用户显式 --workspace 时不动其文件。"""
        if self.args.workspace:
            return
        if (self.workspace / "src" / "app.py").is_file():
            return
        build_workspace(self.workspace, SAMPLE_SOURCE, SAMPLE_TEST)

    def build_harness(self, model: Any) -> GuardedHarness:
        policy = HarnessPolicy(
            required_scopes=("target",),
            max_steps=self.args.max_steps,
            max_tool_calls=60,
            max_writes=8,
            max_test_runs=5,
            max_seconds=600.0,
            approval_ttl_steps=8,
            require_write_approval=not self.args.no_approval,
            suites={"target": [self.args.test_file]},
        )
        return GuardedHarness(self.workspace, model, policy=policy, harness_dir=str(self.harness_dir))

    def open_offline_harness(self) -> GuardedHarness:
        return self.build_harness(make_null_model())

    def model_label(self) -> str:
        if self._model_label:
            return self._model_label
        if self.args.scripted:
            return "scripted（离线演示，不访问网络）"
        model_id = self.args.model or os.environ.get("HARNESS_REAL_MODEL") or "deepseek-v4-pro"
        return f"{model_id}（首次调用时校验 DEEPSEEK_API_KEY / .env）"

    def get_model(self) -> Any:
        if self._model is not None:
            return self._model
        if self.args.scripted:
            sys.path.insert(0, str(PROJECT / "tests"))
            from conftest import ScriptedModel, call

            script = [
                call("update_plan", items=["复现 add 缺陷", "修复 src/app.py", "运行 target 测试", "提交"]),
                call("write_file", path="src/app.py", content=SAMPLE_SOURCE_PATCHED),
            ]
            if not self.args.no_approval:
                # 恢复后模型必须原样重发同一写入，才能命中审批票。
                script.append(call("write_file", path="src/app.py", content=SAMPLE_SOURCE_PATCHED))
            script.extend(
                [
                    call("run_test", scope="target"),
                    call("final_answer", answer="已修复 add，并完成 target 测试"),
                ]
            )
            self._model = ScriptedModel(script)
            self._model_label = "scripted（离线演示，不访问网络）"
            return self._model
        load_env_file(ENV_CANDIDATES)
        api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if not api_key:
            raise CliError(
                f"缺少 DEEPSEEK_API_KEY。请在 {PROJECT / '.env'} 中写入 DEEPSEEK_API_KEY=sk-xxxx，"
                "或通过环境变量提供；离线体验可加 --scripted。"
            )
        from smolagents.models import REMOVE_PARAMETER, OpenAIModel

        model_id = self.args.model or os.environ.get("HARNESS_REAL_MODEL", "deepseek-v4-pro")
        api_base = self.args.base or os.environ.get("HARNESS_REAL_BASE", "https://api.deepseek.com/v1")
        # DeepSeek 思考模式不接受 tool_choice，移除该参数（工具仍可正常调用）。
        self._model = OpenAIModel(
            model_id=model_id,
            api_base=api_base,
            api_key=api_key,
            temperature=0.0,
            tool_choice=REMOVE_PARAMETER,
        )
        self._model_label = model_id
        return self._model

    # -- 交互提示 -----------------------------------------------------------
    def ask_yes_no(self, prompt: str) -> bool:
        try:
            answer = input(prompt).strip().lower()
        except EOFError:
            self.log("")
            return False
        return answer in ("y", "yes", "是")

    def prompt_pending_action(self, item: dict[str, Any]) -> str:
        while True:
            try:
                answer = input("批准该写入? [y]批准 / [n]拒绝 / [d]查看完整 Diff / [q]退出: ").strip().lower()
            except EOFError:
                self.log("")
                self.log("stdin 已关闭，默认拒绝该写入。")
                return "reject"
            if answer in ("y", "yes", "是"):
                return "approve"
            if answer in ("n", "no", "否", ""):
                return "reject"
            if answer in ("d", "diff"):
                for line in write_preview(self.workspace, item, full=True):
                    self.log("    " + line)
                continue
            if answer in ("q", "quit"):
                return "quit"
            self.log("请输入 y / n / d / q。")

    def prompt_reconcile_verdict(self, predicted: str) -> str | None:
        while True:
            try:
                answer = input(
                    f"  判定 [e]已执行 / [n]未执行 / [u]不确定 / [a]采用自动判定({predicted}) / [q]退出: "
                ).strip().lower()
            except EOFError:
                self.log("")
                return None
            if answer in ("e", "executed"):
                return "executed"
            if answer in ("n", "not_executed"):
                return "not_executed"
            if answer in ("u", "uncertain"):
                return "uncertain"
            if answer in ("a", "auto", ""):
                return predicted
            if answer in ("q", "quit"):
                return None
            self.log("请输入 e / n / u / a / q。")

    def handle_pending(self, harness: GuardedHarness, item: dict[str, Any]) -> str:
        tool_call_id = str(item.get("tool_call_id", ""))
        tool = str(item.get("tool_name", ""))
        target = str(item.get("target", ""))
        self.log("")
        self.log(f"待审批：{tool} -> {target}（tool_call_id={tool_call_id}, step={item.get('step')}）")
        self.log(
            f"  签名={short(item.get('signature'), 20)}  请求指纹={short(item.get('fingerprint_at_request'), 20)}"
        )
        preview = write_preview(self.workspace, item)
        if preview:
            self.log("  变更预览：")
            for line in preview:
                self.log("    " + line)
        mode = self.args.approval
        if mode == "auto":
            action = "approve"
        elif mode == "deny":
            action = "reject"
        else:
            action = self.prompt_pending_action(item)
        if action == "approve":
            try:
                approval = harness.approve(tool_call_id, actor=self.args.actor, reason="CLI 交互审批")
            except HarnessError as exc:
                self.log(f"  批准失败：{exc}")
                return "quit"
            self.log(f"  已批准（granted_step={approval.granted_step}, ttl_steps={approval.ttl_steps}）")
        elif action == "reject":
            try:
                harness.reject(tool_call_id, actor=self.args.actor, reason="CLI 交互拒绝")
            except HarnessError as exc:
                self.log(f"  拒绝失败：{exc}")
                return "quit"
            self.log("  已拒绝该写入")
        return action

    # -- 对账 / 销记 --------------------------------------------------------
    def reconcile_flow(self, harness: GuardedHarness) -> bool:
        open_writes = harness.state.open_writes()
        if not open_writes:
            return True
        self.log("")
        self.log("存在结果不明的写入，需要三态对账：")
        decisions: dict[str, str] = {}
        for record in open_writes:
            signature = str(record.get("signature", ""))
            target = str(record.get("target", ""))
            current_sha: str | None = None
            if target:
                try:
                    current_sha = sha256_file(harness.sandbox.resolve(target, mode="read"))
                except Exception:
                    current_sha = None
            predicted = classify_write(record, current_sha)
            self.log(f"  目标 {target}  tool_call_id={record.get('tool_call_id')}")
            self.log(f"    签名={signature}")
            self.log(
                f"    pre_sha256={short(record.get('pre_sha256'), 16)}  "
                f"post_sha256={short(record.get('post_sha256'), 16)}  当前={short(current_sha, 16)}"
            )
            self.log(f"    自动判定：{predicted.value}")
            if self.args.approval == "auto":
                verdict = predicted.value
            else:
                chosen = self.prompt_reconcile_verdict(predicted.value)
                if chosen is None:
                    self.log("已退出对账；可用 reconcile 子命令或 /reconcile 继续。")
                    return False
                verdict = chosen
            decisions[signature] = verdict
        outcome = harness.reconcile(decisions, actor=self.args.actor, note="CLI 三态对账")
        self.log(f"对账结果：{outcome['verdicts']}")
        if outcome["unresolved"]:
            self.log(f"仍有未决写入：{outcome['unresolved']}；请人工确认后重试。")
            return False
        return True

    def abandon_tests_with(self, harness: GuardedHarness) -> bool:
        open_tests = harness.state.open_tests()
        if not open_tests:
            return True
        self.log("存在未销记的测试意图（进程可能在测试中途退出），结果不可判定：")
        for record in open_tests:
            self.log(
                f"  - scope={record.get('scope')} sig={short(record.get('signature'))} "
                f"tool_call_id={record.get('tool_call_id')} step={record.get('step')}"
            )
        mode = self.args.approval
        if mode == "auto":
            confirmed = True
        elif mode == "deny":
            confirmed = False
        else:
            confirmed = self.ask_yes_no("是否将这些测试意图标记为 uncertain 并继续? [y/N]: ")
        if not confirmed:
            self.log("未销记测试意图；可用 abandon-tests 子命令（或 /abandon-tests）手动处理。")
            return False
        outcome = harness.abandon_tests(actor=self.args.actor, note="CLI 人工销记")
        self.log(f"已销记：{outcome['abandoned']}")
        return True

    # -- 主驱动循环 ---------------------------------------------------------
    def drive(self, harness: GuardedHarness, result: HarnessResult) -> HarnessResult:
        approved_ids: set[str] = set()
        rounds = 0
        while True:
            self.printer.flush()
            status = result.status
            if status in TERMINAL_STATUSES:
                break
            if rounds >= self.args.max_rounds:
                self.log(f"达到最大驱动轮次 {self.args.max_rounds}，停止。")
                break
            rounds += 1
            self.log(self.phase_line(harness, result))
            before_count = len(harness.audit.records())
            before_step = harness.current_step
            try:
                if status == "waiting_approval":
                    pending = harness.state.pending_items()
                    if not pending:
                        self.log(f"停在 waiting_approval 但无待审批项；blocked={harness.state.blocked}")
                        break
                    quit_requested = False
                    for item in pending:
                        tool_call_id = str(item.get("tool_call_id", ""))
                        if tool_call_id in approved_ids:
                            continue
                        action = self.handle_pending(harness, item)
                        if action == "quit":
                            quit_requested = True
                            break
                        if action == "approve":
                            approved_ids.add(tool_call_id)
                    if quit_requested:
                        self.log("已退出审批流程；可用 approve / resume 继续。")
                        break
                    result = harness.resume()
                elif status == "paused":
                    if result.stop_reason not in (None, "", "paused"):
                        self.log(
                            f"会话处于 paused 但无法自动恢复（stop_reason={result.stop_reason}）："
                            f"{result.message or harness.state.blocked}"
                        )
                        break
                    result = harness.resume()
                elif status == "waiting_reconcile":
                    stop = result.stop_reason or (harness.state.data.get("stop_reason") or "")
                    if stop == "workspace_changed":
                        self.log("工作区指纹与存档不一致：旧证据与旧审批已失效，resume 无法继续；请核对工区后重新 run。")
                        break
                    open_writes = harness.state.open_writes()
                    open_tests = harness.state.open_tests()
                    if open_writes and not self.reconcile_flow(harness):
                        break
                    if open_tests and not self.abandon_tests_with(harness):
                        break
                    result = harness.resume()
                else:
                    break
            except HarnessHalt as exc:
                self.printer.flush()
                self.log(f"恢复被拒绝 [{type(exc).__name__}]：{exc}")
                result = state_result(harness, str(exc))
            except HarnessError as exc:
                self.printer.flush()
                self.log(f"错误 [{type(exc).__name__}]：{exc}")
                result = state_result(harness, str(exc))
                break
            if (
                len(harness.audit.records()) == before_count
                and harness.current_step == before_step
                and result.status == status
            ):
                self.log("状态未发生变化，停止自动推进。")
                break
        self.printer.flush()
        return result

    def phase_line(self, harness: GuardedHarness, result: HarnessResult) -> str:
        parts = [f"状态: {result.status}", f"stop_reason={result.stop_reason}", f"step={result.step}"]
        pending = harness.state.pending_items()
        if pending:
            parts.append(f"pending={len(pending)}")
        if result.blocked:
            blocked = result.blocked
            reason = blocked.get("reason") if isinstance(blocked, dict) else blocked
            parts.append(f"blocked={reason}")
        return "── " + "  ".join(str(part) for part in parts)

    def print_result(self, result: HarnessResult) -> None:
        self.log("")
        self.log("── 运行结束 ──")
        for line in result_lines(result, self.harness_dir):
            self.log(line)

    def on_interrupt(self, harness: GuardedHarness) -> int:
        self.printer.flush()
        self.log("")
        self.log("收到中断（Ctrl+C）：尝试安全暂停…")
        pid = getattr(harness.sandbox, "recent_pid", None)
        if pid and is_process_alive(pid):
            kill_tree(pid)
            if not is_process_alive(pid):
                harness.sandbox.recent_pid = None
            self.log(f"已终止活跃子进程 pid={pid}")
        if not harness.run_id:
            self.log("任务尚未开始。")
            return 130
        try:
            harness.pause()
            self.log(f"已暂停：status={harness.state.status} step={harness.current_step}；可用 resume / /resume 继续。")
        except Exception as exc:
            self.log(f"暂停失败 [{type(exc).__name__}]：{exc}")
        return 130

    # -- 子命令实现 ---------------------------------------------------------
    def do_run(self, task: str) -> int:
        self.seed_if_default()
        try:
            model = self.get_model()
        except CliError as exc:
            self.log(str(exc))
            return 2
        harness = self.build_harness(model)
        self.printer.seek_end()
        self.log(f"开始任务：{task}")
        self.log(f"workspace={self.workspace}")
        self.log(f"harness_dir={self.harness_dir}")
        try:
            result = harness.run(task)
            result = self.drive(harness, result)
        except KeyboardInterrupt:
            return self.on_interrupt(harness)
        except HarnessError as exc:
            self.printer.flush()
            self.log(f"无法开始新任务 [{type(exc).__name__}]：{exc}")
            self.log("提示：若上次会话遗留未决写入/测试意图，请先 reconcile 或 abandon-tests，或用 resume 恢复。")
            return 1
        self.print_result(result)
        return 0 if result.status == "completed" else 1

    def do_resume(self) -> int:
        try:
            model = self.get_model()
        except CliError as exc:
            self.log(str(exc))
            return 2
        harness = self.build_harness(model)
        checkpoint = harness.checkpoints.latest()
        if checkpoint is None:
            self.log(f"没有可恢复的 Checkpoint（{self.harness_dir / 'checkpoints'}）；请先执行 run。")
            return 1
        self.printer.seek_end()
        self.log(
            f"从 Checkpoint 恢复：step={checkpoint.get('step')} "
            f"boundary={checkpoint.get('boundary')} saved_at={checkpoint.get('saved_at')}"
        )
        try:
            try:
                result = harness.resume()
            except HarnessHalt as exc:
                self.printer.flush()
                self.log(f"恢复被拒绝 [{type(exc).__name__}]：{exc}")
                result = state_result(harness, str(exc))
            result = self.drive(harness, result)
        except KeyboardInterrupt:
            return self.on_interrupt(harness)
        except HarnessError as exc:
            self.printer.flush()
            self.log(f"无法恢复 [{type(exc).__name__}]：{exc}")
            return 1
        self.print_result(result)
        return 0 if result.status == "completed" else 1

    def do_status(self) -> int:
        data = self.read_state()
        if data is None:
            self.log(f"尚无会话状态：{self.state_path}")
            return 1
        for line in status_lines(data):
            self.log(line)
        run_id = data.get("run_id")
        if run_id:
            snapshot_dir = self.harness_dir / "checkpoints" / str(run_id)
            if snapshot_dir.is_dir():
                snapshots = sorted(path.name for path in snapshot_dir.glob("step-*.json"))
                tail = ", ".join(snapshots[-3:])
                more = " ..." if len(snapshots) > 3 else ""
                self.log(f"checkpoints ({len(snapshots)}): {tail}{more}")
        return 0

    def do_audit(self, tail: int = 0, verify: bool = False) -> int:
        if not self.audit_path.is_file():
            self.log(f"尚无审计日志：{self.audit_path}")
            return 1
        audit = AuditLog(self.audit_path)
        records = audit.records()
        shown = records[-tail:] if tail and tail > 0 else records
        for record in shown:
            self.log(format_event(record))
        self.log(f"共 {len(records)} 条事件。")
        if verify:
            ok, message = audit.verify()
            self.log(f"审计链校验：{'通过' if ok else '失败'}（{message}）")
            return 0 if ok else 1
        return 0

    def do_approve(self, ids: list[str], all_flag: bool, reason: str = "") -> int:
        harness = self.open_offline_harness()
        pending = harness.state.pending_items()
        if not pending:
            self.log("当前没有待审批项。")
            return 1
        targets = select_pending(pending, ids, all_flag, self.log)
        if targets is None:
            return 2
        self.printer.seek_end()
        ok = True
        for item in targets:
            tool_call_id = str(item.get("tool_call_id", ""))
            try:
                approval = harness.approve(tool_call_id, actor=self.args.actor, reason=reason or "CLI approve")
            except HarnessError as exc:
                self.log(f"批准失败 {tool_call_id}：{exc}")
                ok = False
                continue
            self.log(
                f"已批准 {tool_call_id} -> {item.get('target')}"
                f"（granted_step={approval.granted_step}, ttl_steps={approval.ttl_steps}）"
            )
        self.printer.flush()
        if ok:
            self.log("提示：执行 resume（或在 REPL 输入 /resume）继续。")
        return 0 if ok else 1

    def do_reject(self, ids: list[str], all_flag: bool, reason: str = "") -> int:
        harness = self.open_offline_harness()
        pending = harness.state.pending_items()
        if not pending:
            self.log("当前没有待审批项。")
            return 1
        targets = select_pending(pending, ids, all_flag, self.log)
        if targets is None:
            return 2
        self.printer.seek_end()
        ok = True
        for item in targets:
            tool_call_id = str(item.get("tool_call_id", ""))
            try:
                harness.reject(tool_call_id, actor=self.args.actor, reason=reason or "CLI reject")
            except HarnessError as exc:
                self.log(f"拒绝失败 {tool_call_id}：{exc}")
                ok = False
                continue
            self.log(f"已拒绝 {tool_call_id} -> {item.get('target')}")
        self.printer.flush()
        if ok:
            self.log("提示：执行 resume 继续（模型会收到拒绝并尝试其他方案，仍受重复上限约束）。")
        return 0 if ok else 1

    def do_reconcile(self, decisions_arg: list[str], auto: bool = False, note: str = "") -> int:
        harness = self.open_offline_harness()
        if not harness.state.open_writes():
            self.log("当前没有未决写入，无需对账。")
            return 0
        decisions: dict[str, str] = {}
        for raw in decisions_arg or []:
            key, sep, verdict = raw.partition("=")
            key, verdict = key.strip(), verdict.strip()
            if not sep or not key or verdict not in ("executed", "not_executed", "uncertain"):
                self.log(f"无效的 --decision：{raw}（格式：<签名或tool_call_id>=executed|not_executed|uncertain）")
                return 2
            resolved = resolve_write_key(harness, key)
            if resolved is None:
                self.log(f"无法唯一匹配未决写入：{key}（可用 status 查看签名与 tool_call_id）")
                return 2
            decisions[resolved] = verdict
        self.printer.seek_end()
        if decisions:
            outcome = harness.reconcile(decisions, actor=self.args.actor, note=note or "CLI 人工对账")
            self.printer.flush()
            self.log(f"对账结果：{outcome['verdicts']}")
            if outcome["unresolved"]:
                self.log(f"仍有未决写入：{outcome['unresolved']}")
                return 1
        elif auto:
            outcome = harness.reconcile({}, actor=self.args.actor, note=note or "CLI 自动对账")
            self.printer.flush()
            self.log(f"对账结果：{outcome['verdicts']}")
            if outcome["unresolved"]:
                self.log(f"仍有未决写入：{outcome['unresolved']}；请人工指定 --decision 后重试。")
                return 1
        else:
            done = self.reconcile_flow(harness)
            self.printer.flush()
            if not done:
                return 1
        self.log("提示：执行 resume 继续。")
        return 0

    def do_abandon_tests(self) -> int:
        harness = self.open_offline_harness()
        if not harness.state.open_tests():
            self.log("当前没有未销记的测试意图，无需操作。")
            return 0
        self.printer.seek_end()
        done = self.abandon_tests_with(harness)
        self.printer.flush()
        if done:
            self.log("提示：执行 resume 继续。")
            return 0
        return 1

    def do_cancel(self) -> int:
        harness = self.open_offline_harness()
        if not harness.run_id:
            self.log("当前没有会话。")
            return 1
        if harness.state.status in TERMINAL_STATUSES:
            self.log(f"任务已处于终态：{harness.state.status}，无需取消。")
            return 1
        self.printer.seek_end()
        harness.cancel()
        self.printer.flush()
        self.log(f"已取消：status={harness.state.status}；已取消的会话不可复活，请用 run / /task 开始新任务。")
        return 0

    # -- REPL ---------------------------------------------------------------
    def show_diff(self, baseline: dict[str, str]) -> None:
        current = snapshot_workspace(self.workspace)
        printed = 0
        for rel in sorted(set(baseline) | set(current)):
            old = baseline.get(rel, "")
            new = current.get(rel, "")
            if old == new:
                continue
            diff = list(
                difflib.unified_diff(
                    old.splitlines(),
                    new.splitlines(),
                    fromfile=f"a/{rel}",
                    tofile=f"b/{rel}",
                    lineterm="",
                )
            )
            for line in diff:
                self.log(line)
                printed += 1
        if not printed:
            self.log("（与 REPL 启动时相比，工区无文本变更）")

    def do_repl(self) -> int:
        self.printer.seek_end()
        baseline = snapshot_workspace(self.workspace)
        self.log("Guarded Coding Harness REPL")
        self.log(f"workspace   : {self.workspace}")
        self.log(f"harness_dir : {self.harness_dir}")
        self.log(f"model       : {self.model_label()}")
        self.log("输入 /help 查看命令；/task <描述> 开始任务；/quit 退出。")
        while True:
            try:
                line = input("harness> ").strip()
            except EOFError:
                self.log("")
                break
            except KeyboardInterrupt:
                self.log("")
                continue
            if not line:
                continue
            if not line.startswith("/"):
                self.log("命令需以 / 开头（/help 查看帮助）。")
                continue
            command, _, rest = line.partition(" ")
            command = command.lower()
            rest = rest.strip()
            if command in ("/quit", "/exit"):
                break
            try:
                if command == "/help":
                    self.log(REPL_HELP)
                elif command in ("/task", "/run"):
                    if not rest:
                        self.log("用法：/task <任务描述>")
                        continue
                    self.do_run(rest)
                elif command == "/resume":
                    self.do_resume()
                elif command == "/status":
                    self.do_status()
                elif command == "/audit":
                    self.do_audit(tail=int(rest) if rest.isdigit() else 0)
                elif command in ("/approve", "/reject"):
                    parts = rest.split()
                    all_flag = bool(parts) and parts[0].lower() == "all"
                    ids = [] if (not parts or all_flag) else [parts[0]]
                    reason = " ".join(parts[1:]) if len(parts) > 1 else ""
                    if command == "/approve":
                        self.do_approve(ids, all_flag, reason)
                    else:
                        self.do_reject(ids, all_flag, reason)
                elif command == "/reconcile":
                    self.do_reconcile([], auto=(rest.lower() == "auto"))
                elif command == "/abandon-tests":
                    self.do_abandon_tests()
                elif command == "/diff":
                    self.show_diff(baseline)
                elif command == "/cancel":
                    self.do_cancel()
                else:
                    self.log(f"未知命令：{command}（/help 查看帮助）")
            except CliError as exc:
                self.log(str(exc))
            except HarnessError as exc:
                self.log(f"错误 [{type(exc).__name__}]：{exc}")
        return 0


# ---------------------------------------------------------------------------
# 参数解析与入口
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    suppressed = argparse.SUPPRESS
    common.add_argument("--workspace", default=suppressed, help="被操作工区目录（默认 artifacts/cli-demo/workspace）")
    common.add_argument("--harness-dir", default=suppressed, help="运行产物目录（默认见模块说明）")
    common.add_argument("--model", default=suppressed, help="模型 id（默认取 HARNESS_REAL_MODEL 或 deepseek-v4-pro）")
    common.add_argument("--base", default=suppressed, help="OpenAI 兼容 API base（默认取 HARNESS_REAL_BASE）")
    common.add_argument("--scripted", action="store_true", default=suppressed, help="离线 ScriptedModel 演示，不需要 API Key")
    common.add_argument("--no-approval", action="store_true", default=suppressed, help="关闭写审批（require_write_approval=False）")
    common.add_argument("--max-steps", type=int, default=suppressed, help="最大步数（默认 20）")
    common.add_argument("--test-file", default=suppressed, help="scope=target 对应的测试文件（默认 tests/test_target.py）")
    common.add_argument(
        "--approval",
        choices=("ask", "auto", "deny"),
        default=suppressed,
        help="审批交互模式：ask 终端提示（默认）/ auto 自动批准 / deny 自动拒绝",
    )
    common.add_argument("--yes", dest="approval", action="store_const", const="auto", default=suppressed, help="等价 --approval auto")
    common.add_argument("--max-rounds", type=int, default=suppressed, help="停机驱动循环上限（默认 20）")
    common.add_argument("--actor", default=suppressed, help="审计中记录的操作者（默认 human）")

    parser = argparse.ArgumentParser(
        prog="harness_cli.py",
        description="Guarded Coding Harness 的命令行入口：子命令模式 + 交互式 REPL。",
        epilog=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", parents=[common], help="开始新任务并驱动到终态")
    run_parser.add_argument("task", nargs="+", help="任务描述")

    sub.add_parser("resume", parents=[common], help="从最新 Checkpoint 恢复当前会话")
    sub.add_parser("repl", parents=[common], help="进入交互式 REPL")
    sub.add_parser("status", parents=[common], help="查看当前会话状态")

    audit_parser = sub.add_parser("audit", parents=[common], help="打印审计时间线")
    audit_parser.add_argument("--tail", type=int, default=0, help="只显示最后 N 条（默认全部）")
    audit_parser.add_argument("--verify", action="store_true", help="同时校验哈希链与头锚点")

    approve_parser = sub.add_parser("approve", parents=[common], help="批准待审批写入")
    approve_parser.add_argument("ids", nargs="*", help="tool_call_id 或其唯一前缀（省略且仅有一项时自动选择）")
    approve_parser.add_argument("--all", action="store_true", help="批准全部待审批项")
    approve_parser.add_argument("--reason", default="", help="审批理由（写入审计）")

    reject_parser = sub.add_parser("reject", parents=[common], help="拒绝待审批写入")
    reject_parser.add_argument("ids", nargs="*", help="tool_call_id 或其唯一前缀")
    reject_parser.add_argument("--all", action="store_true", help="拒绝全部待审批项")
    reject_parser.add_argument("--reason", default="", help="拒绝理由（写入审计）")

    reconcile_parser = sub.add_parser("reconcile", parents=[common], help="对未决写入做三态对账")
    reconcile_parser.add_argument(
        "--decision",
        action="append",
        default=[],
        help="签名或 tool_call_id=executed|not_executed|uncertain（可重复）",
    )
    reconcile_parser.add_argument("--auto", action="store_true", help="直接采用现场自动判定")
    reconcile_parser.add_argument("--note", default="", help="对账备注")

    sub.add_parser("abandon-tests", parents=[common], help="将未销记的测试意图标记为 uncertain")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    for key, value in DEFAULT_ARGS.items():
        if not hasattr(args, key):
            setattr(args, key, value)

    session = Session(args)
    command = args.command
    try:
        if command == "run":
            task = " ".join(args.task).strip()
            if not task:
                parser.error("任务描述不能为空")
            return session.do_run(task)
        if command == "resume":
            return session.do_resume()
        if command == "repl":
            return session.do_repl()
        if command == "status":
            return session.do_status()
        if command == "audit":
            return session.do_audit(tail=args.tail, verify=args.verify)
        if command == "approve":
            return session.do_approve(args.ids, args.all, args.reason)
        if command == "reject":
            return session.do_reject(args.ids, args.all, args.reason)
        if command == "reconcile":
            return session.do_reconcile(args.decision, auto=args.auto, note=args.note)
        if command == "abandon-tests":
            return session.do_abandon_tests()
    except CliError as exc:
        print(str(exc))
        return 2
    except HarnessError as exc:
        print(f"错误 [{type(exc).__name__}]：{exc}")
        return 1
    except KeyboardInterrupt:
        print("\n已中断。")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
