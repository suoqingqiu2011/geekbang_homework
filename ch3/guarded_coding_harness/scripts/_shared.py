"""运行脚本共享辅助：.env 加载、驱动循环、工作区准备与摘要分段。"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any


def load_env_file(paths: tuple[Path, ...]) -> Path | None:
    """加载第一个存在的 .env 文件；已存在的环境变量优先，不会被覆盖。

    支持 `KEY=VALUE`、`export KEY=VALUE`、单/双引号包裹的值与 # 注释行。
    """
    for path in paths:
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export ") :].lstrip()
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            if key and key not in os.environ:
                os.environ[key] = value
        return path
    return None


def build_workspace(workspace: Path, sample_source: str, sample_test: str) -> None:
    (workspace / "src").mkdir(parents=True, exist_ok=True)
    (workspace / "tests").mkdir(parents=True, exist_ok=True)
    (workspace / "artifacts").mkdir(parents=True, exist_ok=True)
    (workspace / "src" / "__init__.py").write_text("", encoding="utf-8", newline="\n")
    (workspace / "src" / "app.py").write_text(sample_source, encoding="utf-8", newline="\n")
    (workspace / "tests" / "test_target.py").write_text(sample_test, encoding="utf-8", newline="\n")


def clean_old_run(demo_dir: Path, artifacts: tuple[str, ...]) -> None:
    for name in artifacts:
        target = demo_dir / name
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _pack(result: Any, phases: list[dict], approvals: list[dict], *, track_approvals: bool, error: str | None = None) -> dict:
    info: dict[str, Any] = {"result": result}
    if error is not None:
        info["error"] = error
    info["phases"] = phases
    if track_approvals:
        info["approvals"] = approvals
    return info


def drive(
    harness: Any,
    task: str,
    *,
    approve_reason: str,
    max_rounds: int = 20,
    track_approvals: bool = False,
    detail_phases: bool = False,
    record_reconcile: bool = False,
) -> dict:
    """跑一步、按终态人工介入（审批/对账/恢复），直到终态或轮次耗尽。"""
    phases: list[dict] = []
    approvals: list[dict] = []
    approved_ids: set[str] = set()
    try:
        result = harness.run(task)
    except Exception as exc:  # 生成失败也要留下阶段记录
        return _pack(None, phases, approvals, track_approvals=track_approvals, error=f"{type(exc).__name__}: {exc}")

    for _ in range(max_rounds):
        pending = harness.state.pending_items()
        phase: dict[str, Any] = {
            "status": result.status,
            "stop_reason": result.stop_reason,
            "step": result.step,
        }
        if detail_phases:
            phase.update(
                {
                    "tool_calls": result.tool_calls,
                    "writes": result.writes,
                    "test_runs": result.test_runs,
                }
            )
        phase["pending"] = [item.get("tool_call_id") for item in pending]
        if detail_phases:
            phase["message"] = result.message
        phases.append(phase)
        try:
            if result.status == "waiting_approval":
                for item in pending:
                    # 已批准但尚未被 resume 消耗的项不要重复批准，否则会刷新 granted_step/TTL。
                    if item["tool_call_id"] in approved_ids:
                        continue
                    approval = harness.approve(item["tool_call_id"], actor="human", reason=approve_reason)
                    approved_ids.add(approval.tool_call_id)
                    if track_approvals:
                        approvals.append(
                            {
                                "tool_call_id": approval.tool_call_id,
                                "signature": approval.signature,
                                "target": item.get("target", ""),
                                "granted_step": approval.granted_step,
                                "ttl_steps": approval.ttl_steps,
                                "fingerprint": approval.fingerprint,
                            }
                        )
                result = harness.resume()
            elif result.status == "paused":
                result = harness.resume()
            elif result.status == "waiting_reconcile":
                outcome = harness.reconcile()
                if record_reconcile:
                    phases.append({"reconcile": outcome})
                result = harness.resume()
            else:
                break
        except Exception as exc:
            phases.append({"status": "exception", "error": f"{type(exc).__name__}: {exc}"})
            return _pack(result, phases, approvals, track_approvals=track_approvals, error=f"{type(exc).__name__}: {exc}")
    return _pack(result, phases, approvals, track_approvals=track_approvals)


def last_log(demo_dir: Path) -> tuple[str, list[str]]:
    logs = sorted((demo_dir / "logs").glob("*.log"), key=lambda p: p.stat().st_mtime)
    if not logs:
        return "", []
    text = logs[-1].read_text(encoding="utf-8", errors="replace")
    return logs[-1].name, text.splitlines()[-30:]


def plan_lines(state: dict[str, Any]) -> list[str]:
    return [f"{i}. {item}" for i, item in enumerate(state.get("plan", {}).get("items", []), start=1)]


def evidence_lines(evidence: list[dict[str, Any]]) -> list[str]:
    return [
        f"- kind={item.get('kind')}, scope={item.get('scope')}, "
        f"returncode={item.get('payload', {}).get('returncode')}, "
        f"fingerprint={item.get('fingerprint')}, payload={json.dumps(item.get('payload'), ensure_ascii=False)}"
        for item in evidence
    ]


def diff_lines(initial_text: str, final_text: str) -> list[str]:
    return list(
        difflib.unified_diff(
            initial_text.splitlines(),
            final_text.splitlines(),
            fromfile="a/src/app.py",
            tofile="b/src/app.py",
            lineterm="",
        )
    )


def test_log_lines(log_name: str, log_tail: list[str]) -> list[str]:
    return [f"- 日志文件: `{log_name}`", "```text", *log_tail, "```"]


def audit_timeline_lines(audit: list[dict[str, Any]]) -> list[str]:
    return [
        "| seq | event | decision | rule | tool_call_id |",
        "|---|---|---|---|---|",
        *[
            f"| {item['seq']} | {item['event']} | {item.get('decision')} | {item.get('rule')} | {item.get('tool_call_id')} |"
            for item in audit
        ],
    ]
