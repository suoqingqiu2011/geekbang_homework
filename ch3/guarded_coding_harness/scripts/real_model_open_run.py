"""T2-open：真实模型 + 开放式任务（只给目标，不写步骤）。

与 real_model_run.py 的区别：TASK 不再指定工具顺序，也不禁止 inspect_workspace
或重复调用，模型必须自己决定如何探索、修改与验证。运行记录额外给出
「自主探索轨迹」（从 gate.decision 提取工具与参数），便于核对模型是否自主
完成了 read → write → test → final_answer，以及是否触发了门禁拒绝。

用法：
    python scripts/real_model_open_run.py    # 产物写入 artifacts/real-model-open-demo

脚本会自动加载同目录上一级的 .env（已存在的进程环境变量优先，不会被覆盖），
因此只要 .env 里写了 DEEPSEEK_API_KEY 即可直接运行，无需在终端里 export。

可选环境变量：
    HARNESS_REAL_MODEL   模型 id（默认 deepseek-v4-pro）
    HARNESS_REAL_BASE    API base（默认 https://api.deepseek.com/v1）
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
sys.path.insert(0, str(ROOT / "smolagents" / "src"))
sys.path.insert(0, str(PROJECT / "tests"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from smolagents.models import REMOVE_PARAMETER, OpenAIModel  # noqa: E402

from _shared import (  # noqa: E402
    audit_timeline_lines,
    build_workspace,
    clean_old_run,
    diff_lines,
    digest,
    drive,
    evidence_lines,
    last_log,
    load_env_file,
    plan_lines,
    test_log_lines,
)
from conftest import SAMPLE_SOURCE, SAMPLE_TEST  # noqa: E402
from harness import GuardedHarness, HarnessPolicy  # noqa: E402

DEMO_DIR = ROOT / "artifacts" / "real-model-open-demo"
WORKSPACE = DEMO_DIR / "workspace"
RUN_ARTIFACTS = (
    "audit.jsonl",
    "audit.jsonl.head",
    "state.json",
    "checkpoints",
    "logs",
    "run-summary.md",
    "workspace",
)

ENV_CANDIDATES = (PROJECT / ".env", ROOT / ".env")


# 开放式任务：只给目标，不列步骤、不限制探索顺序，也不提任何工具名。
TASK = (
    "任务：修复本仓库中行为不正确的 add 函数，并验证修复结果。"
    "请自行决定探索、修改与验证的步骤。"
)


def decision_trace(audit: list[dict]) -> list[dict]:
    """从 gate.decision 事件提取模型每次工具调用的工具名、参数与判定结果。"""
    rows: list[dict] = []
    for item in audit:
        if item.get("event") != "gate.decision":
            continue
        detail = item.get("detail") or {}
        rows.append(
            {
                "seq": item.get("seq"),
                "step": detail.get("step"),
                "tool": detail.get("tool", ""),
                "arguments": detail.get("arguments") or {},
                "decision": item.get("decision", ""),
                "rule": item.get("rule", ""),
                "tool_call_id": item.get("tool_call_id") or "",
            }
        )
    return rows


def compact_arguments(arguments: dict) -> str:
    text = json.dumps(arguments, ensure_ascii=False, sort_keys=True)
    text = text.replace("|", "\\|").replace("\n", "\\n")
    return text if len(text) <= 160 else text[:157] + "..."


def render_summary(harness: GuardedHarness, info: dict, final_text: str, initial_text: str) -> str:
    state = json.loads((DEMO_DIR / "state.json").read_text(encoding="utf-8"))
    result = info.get("result")
    status = result.status if result else state.get("status")
    stop_reason = result.stop_reason if result else state.get("stop_reason")
    step = result.step if result else state.get("step")
    tool_calls = result.tool_calls if result else (state.get("budget") or {}).get("used", {}).get("tool_calls")
    audit = harness.audit.by_run(harness.run_id)
    trace = decision_trace(audit)
    evidence = state.get("evidence") or []
    budget = state.get("budget") or {}
    log_name, log_tail = last_log(DEMO_DIR)
    diff = diff_lines(initial_text, final_text)
    blocked = [row for row in trace if row["decision"] != "allow"]
    tool_sequence = " → ".join(row["tool"] for row in trace)
    lines = [
        "# 真实模型开放式任务运行记录（T2-open）",
        "",
        f"- run_id: `{state.get('run_id')}`",
        f"- model: `{os.environ.get('HARNESS_REAL_MODEL', 'deepseek-v4-pro')}`",
        f"- 任务提示词: {state.get('task')}",
        "- 提示词约束: 仅给出目标，未指定工具、参数或执行顺序",
        f"- 终态: status={status}, stop_reason={stop_reason}, step={step}, tool_calls={tool_calls}",
        *([f"- 异常: {info['error']}"] if info.get("error") else []),
        f"- 预算 used/limits: {budget.get('used')} / {budget.get('limits')}",
        f"- 最终文件 sha256: `{digest(final_text)}`",
        "",
        "## 自主探索轨迹",
        "",
        f"- 模型实际选择的工具序列: `{tool_sequence or '（无工具调用）'}`",
        *(
            [f"- 未放行的调用: {len(blocked)} 条（见下表 decision != allow）"]
            if blocked
            else ["- 全部工具调用均获 Gate 放行，未触发拒绝或审批挂起"]
        ),
        "",
        "| seq | step | tool | arguments | decision | rule | tool_call_id |",
        "|---|---|---|---|---|---|---|",
        *[
            f"| {row['seq']} | {row['step']} | {row['tool']} | `{compact_arguments(row['arguments'])}` | "
            f"{row['decision']} | {row['rule']} | {row['tool_call_id']} |"
            for row in trace
        ],
        "",
        "## 阶段",
        "",
        *[f"- {item}" for item in info["phases"]],
        "",
        "## 计划",
        "",
        *plan_lines(state),
        "",
        "## 证据",
        "",
        *evidence_lines(evidence),
        "",
        "## Diff",
        "",
        "```diff",
        *(diff or ["（模型未修改 src/app.py）"]),
        "```",
        "",
        "## 测试记录",
        "",
        *test_log_lines(log_name, log_tail),
        "",
        "## 审计时间线",
        "",
        *audit_timeline_lines(audit),
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    loaded = load_env_file(ENV_CANDIDATES)
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        print("缺少 DEEPSEEK_API_KEY，无法执行真实模型开放式任务验证。")
        print(f"请在 {PROJECT / '.env'} 中写入 DEEPSEEK_API_KEY=sk-xxxx，或通过环境变量提供。")
        return 2
    if loaded:
        print(f"已加载环境变量文件: {loaded}")
    model_id = os.environ.get("HARNESS_REAL_MODEL", "deepseek-v4-pro")
    api_base = os.environ.get("HARNESS_REAL_BASE", "https://api.deepseek.com/v1")

    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    clean_old_run(DEMO_DIR, RUN_ARTIFACTS)
    build_workspace(WORKSPACE, SAMPLE_SOURCE, SAMPLE_TEST)
    initial_text = (WORKSPACE / "src" / "app.py").read_text(encoding="utf-8")

    # DeepSeek 思考模式不接受 tool_choice，移除该参数（工具仍可正常调用）。
    model = OpenAIModel(
        model_id=model_id,
        api_base=api_base,
        api_key=api_key,
        temperature=0.0,
        tool_choice=REMOVE_PARAMETER,
    )
    # 不覆盖重复/连续上限，沿用默认策略（write=2 / read=6 / control=8 / consecutive=2），
    # 这样真实模型行为也能验证默认门禁是否误伤。
    policy = HarnessPolicy(
        required_scopes=("target",),
        max_steps=20,
        max_tool_calls=60,
        max_writes=8,
        max_test_runs=5,
        max_seconds=600,
        require_write_approval=False,
        suites={"target": ["tests/test_target.py"]},
    )
    harness = GuardedHarness(WORKSPACE, model, policy=policy, harness_dir=str(DEMO_DIR))

    info = drive(harness, TASK, approve_reason="开放式任务 demo 自动审批")
    result = info["result"]
    final_text = (WORKSPACE / "src" / "app.py").read_text(encoding="utf-8")
    summary = render_summary(harness, info, final_text, initial_text)
    (DEMO_DIR / "run-summary.md").write_text(summary, encoding="utf-8", newline="\n")

    status = result.status if result else "failed"
    print(f"run_id={harness.run_id} status={status} stop_reason={result.stop_reason if result else ''}")
    print(f"summary={DEMO_DIR / 'run-summary.md'}")
    return 0 if status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
