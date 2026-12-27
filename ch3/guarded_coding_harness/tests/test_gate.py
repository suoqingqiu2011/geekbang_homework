"""G1–G4：门禁与审批。"""

from __future__ import annotations

import pytest

from conftest import SAMPLE_SOURCE, SAMPLE_SOURCE_PATCHED, call, make_harness, read
from contracts import ActionRequest, Decision, PolicyDenied, call_signature
from harness import _forward_defaults, build_tools


def spy_handler(monkeypatch, runtime, attribute):
    calls = []
    original = getattr(runtime, attribute)

    def wrapper(arguments, tool_call_id):
        calls.append(dict(arguments))
        return original(arguments, tool_call_id)

    monkeypatch.setattr(runtime, attribute, wrapper)
    return calls


def test_g1_missing_argument_never_calls_handler(workspace, monkeypatch):
    harness, _ = make_harness(
        workspace,
        [call("write_file", path="src/app.py")],
        max_steps=2,
        max_tool_calls=3,
    )
    calls = spy_handler(monkeypatch, harness.runtime, "_do_write_file")
    result = harness.run("缺少 content 的写入")
    assert calls == []
    assert read(workspace / "src" / "app.py") == SAMPLE_SOURCE
    assert result.status != "completed"
    decisions = [item for item in harness.audit.records() if item["event"] == "gate.decision"]
    assert decisions and decisions[0]["decision"] == Decision.DENY.value
    assert decisions[0]["detail"]["error"]["code"] == "missing_argument"
    assert "" not in harness.state.data["ledger"]


def test_g1_wrong_type_never_calls_handler(workspace, monkeypatch):
    harness, _ = make_harness(
        workspace,
        [call("write_file", path="src/app.py", content=123)],
        max_steps=2,
        max_tool_calls=3,
    )
    calls = spy_handler(monkeypatch, harness.runtime, "_do_write_file")
    result = harness.run("类型错误的写入")
    assert calls == []
    assert read(workspace / "src" / "app.py") == SAMPLE_SOURCE
    errors = [
        item for item in harness.audit.records()
        if item["event"] == "gate.decision" and item["decision"] == Decision.DENY.value
    ]
    assert errors and errors[0]["detail"]["error"]["code"] == "invalid_argument_type"
    assert result.status != "completed"


def test_g2_third_identical_call_is_blocked_before_handler(workspace, monkeypatch):
    script = [call("read_file", path="src/app.py") for _ in range(3)]
    harness, _ = make_harness(workspace, script, max_steps=3, repeat_limit_read=2)
    calls = spy_handler(monkeypatch, harness.runtime, "_do_read_file")
    harness.run("重复读取")
    assert len(calls) == 2
    verdicts = [item for item in harness.audit.records() if item["event"] == "gate.decision"]
    assert len(verdicts) == 3
    assert verdicts[-1]["decision"] == Decision.DENY.value
    assert verdicts[-1]["rule"] == "repeat_limit_cumulative"


def test_g2_default_policy_blocks_third_identical_call(workspace, monkeypatch):
    """默认策略（repeat_limit_read=6）下，连续三个同参读取在第三次被执行前拦截。"""
    script = [call("read_file", path="src/app.py") for _ in range(3)]
    harness, _ = make_harness(workspace, script, max_steps=3)
    calls = spy_handler(monkeypatch, harness.runtime, "_do_read_file")
    harness.run("默认策略连续读取")
    assert len(calls) == 2
    verdicts = [item for item in harness.audit.records() if item["event"] == "gate.decision"]
    assert len(verdicts) == 3
    assert verdicts[-1]["decision"] == Decision.DENY.value
    assert verdicts[-1]["rule"] == "repeat_limit_consecutive"
    assert verdicts[-1]["detail"]["error"]["code"] == "repeat_limit_consecutive"


def test_consecutive_limit_resets_after_different_signature(workspace, monkeypatch):
    """连续计数只看相邻调用：中间插入不同签名后重新计数。"""
    script = [
        call("read_file", path="src/app.py"),
        call("list_files", path="src"),
        call("read_file", path="src/app.py"),
        call("read_file", path="src/app.py"),
        call("read_file", path="src/app.py"),
    ]
    harness, _ = make_harness(workspace, script, max_steps=5)
    calls = spy_handler(monkeypatch, harness.runtime, "_do_read_file")
    harness.run("交错读取")
    assert len(calls) == 3
    verdicts = [item for item in harness.audit.records() if item["event"] == "gate.decision"]
    assert len(verdicts) == 5
    assert verdicts[-1]["decision"] == Decision.DENY.value
    assert verdicts[-1]["rule"] == "repeat_limit_consecutive"


def test_batch_consecutive_limit_counts_same_read_in_one_batch(workspace):
    """同批三个同参读取：第三次在批次内即被连续上限拒绝。"""
    harness, _ = make_harness(workspace, [])
    requests = [
        ActionRequest(tool_call_id=f"c{i}", tool_name="read_file", arguments={"path": "src/app.py"}, step=1)
        for i in range(3)
    ]
    verdicts = harness.gate.evaluate_batch(requests, 1)
    assert [verdict.decision for verdict in verdicts] == [
        Decision.ALLOW,
        Decision.ALLOW,
        Decision.DENY,
    ]
    assert verdicts[-1].rule == "repeat_limit_consecutive"


def test_g3_unapproved_write_keeps_file_and_waits(workspace, monkeypatch):
    harness, _ = make_harness(
        workspace,
        [call("write_file", path="src/app.py", content=SAMPLE_SOURCE_PATCHED)],
        max_steps=3,
    )
    calls = spy_handler(monkeypatch, harness.runtime, "_do_write_file")
    result = harness.run("修复 add")
    assert calls == []
    assert read(workspace / "src" / "app.py") == SAMPLE_SOURCE
    assert result.status == "waiting_approval"
    assert result.stop_reason == "approval_required"
    assert len(result.pending) == 1
    assert result.pending[0]["signature"]

    with pytest.raises(PolicyDenied):
        harness.runtime.invoke(
            "write_file",
            {"path": "src/app.py", "content": SAMPLE_SOURCE_PATCHED},
        )
    assert calls == []
    # 无未决写入时 reconcile 必须是 no-op，不得清除 blocked 或改写状态。
    outcome = harness.reconcile()
    assert outcome["resolved"] == []
    assert harness.state.status == "waiting_approval"
    assert harness.state.blocked is not None


def test_g4_approved_write_executes_once_then_duplicate_denied(workspace, monkeypatch):
    script = [call("write_file", path="src/app.py", content=SAMPLE_SOURCE_PATCHED)]
    harness, model = make_harness(workspace, script, max_steps=5, repeat_limit_write=3)
    calls = spy_handler(monkeypatch, harness.runtime, "_do_write_file")

    first = harness.run("修复 add")
    assert first.status == "waiting_approval"
    assert calls == []

    pending = harness.state.pending_items()[0]
    harness.approve(pending["tool_call_id"], actor="reviewer", reason="确认修改")

    model.script.extend(
        [
            call("write_file", path="src/app.py", content=SAMPLE_SOURCE_PATCHED),
            call("write_file", path="src/app.py", content=SAMPLE_SOURCE_PATCHED),
        ]
    )
    second = harness.resume()

    assert len(calls) == 1
    assert read(workspace / "src" / "app.py") == SAMPLE_SOURCE_PATCHED
    assert harness.state.ledger_applied(pending["signature"]) is True
    assert second.step > first.step
    duplicate = [
        item for item in harness.audit.records()
        if item["event"] == "gate.decision" and item["rule"] == "duplicate_write"
    ]
    assert duplicate
    assert duplicate[0]["detail"]["error"]["detail"]["first_result"]


def test_batch_audit_attribution_uses_distinct_tool_call_ids(workspace):
    first = call("write_file", path="src/a.py", content="A=1\n")
    first.id = "w-a"
    second = call("write_file", path="src/b.py", content="B=1\n")
    second.id = "w-b"
    harness, _ = make_harness(
        workspace,
        [[first, second]],
        require_write_approval=False,
        max_steps=2,
    )

    harness.run("两笔写入")

    intents = [item for item in harness.audit.records() if item["event"] == "write.intent"]
    assert {item["tool_call_id"] for item in intents} == {"w-a", "w-b"}
    assert read(workspace / "src/a.py") == "A=1\n"
    assert read(workspace / "src/b.py") == "B=1\n"


def test_write_pending_retries_do_not_consume_cumulative_limit(workspace):
    harness, _ = make_harness(
        workspace,
        [],
        require_write_approval=True,
        repeat_limit_write=2,
        approval_ttl_steps=1,
        pending_retry_limit=3,
    )

    def write_request(call_id: str, step: int) -> ActionRequest:
        return ActionRequest(
            tool_call_id=call_id,
            tool_name="write_file",
            arguments={"path": "src/app.py", "content": SAMPLE_SOURCE_PATCHED},
            step=step,
        )

    first = write_request("w1", 1)
    verdict = harness.gate.evaluate_batch([first], 1)[0]
    assert verdict.decision is Decision.REQUIRE_APPROVAL
    harness.gate.commit_batch([first], [verdict], 1)
    assert harness.state.ledger_attempts(first.signature) == 0
    assert harness.state.ledger_pending_count(first.signature) == 1

    pending = harness.state.pending_items()[0]
    harness.approve(pending["tool_call_id"], actor="reviewer", reason="ok", ttl_steps=0)

    second = write_request("w2", 5)
    verdict = harness.gate.evaluate_batch([second], 5)[0]
    assert verdict.decision is Decision.REQUIRE_APPROVAL
    harness.gate.commit_batch([second], [verdict], 5)
    assert harness.state.ledger_attempts(second.signature) == 0
    assert harness.state.ledger_pending_count(second.signature) == 2
    assert len(harness.state.pending_items()) == 1
    assert harness.state.pending_items()[0]["tool_call_id"] == "w2"

    pending = harness.state.pending_items()[0]
    harness.approve(pending["tool_call_id"], actor="reviewer", reason="ok", ttl_steps=5)

    third = write_request("w3", 5)
    verdict = harness.gate.evaluate_batch([third], 5)[0]
    assert verdict.decision is Decision.ALLOW
    assert verdict.rule == "approval_granted"
    harness.gate.commit_batch([third], [verdict], 5)
    assert harness.state.ledger_attempts(third.signature) == 1


def test_pending_retry_limit_blocks_repeated_approval_requests(workspace):
    harness, _ = make_harness(
        workspace,
        [],
        require_write_approval=True,
        pending_retry_limit=2,
        repeat_limit_write=2,
    )

    def write_request(call_id: str, step: int) -> ActionRequest:
        return ActionRequest(
            tool_call_id=call_id,
            tool_name="write_file",
            arguments={"path": "src/app.py", "content": SAMPLE_SOURCE_PATCHED},
            step=step,
        )

    first = write_request("w1", 1)
    verdict = harness.gate.evaluate_batch([first], 1)[0]
    assert verdict.decision is Decision.REQUIRE_APPROVAL
    harness.gate.commit_batch([first], [verdict], 1)

    second = write_request("w2", 2)
    verdict = harness.gate.evaluate_batch([second], 2)[0]
    assert verdict.decision is Decision.REQUIRE_APPROVAL
    harness.gate.commit_batch([second], [verdict], 2)
    assert len(harness.state.pending_items()) == 1
    assert harness.state.ledger_pending_count(first.signature) == 2

    third = write_request("w3", 3)
    verdict = harness.gate.evaluate_batch([third], 3)[0]
    assert verdict.decision is Decision.DENY
    assert verdict.rule == "pending_retry_limit"
    assert verdict.error.code == "pending_retry_limit"


def test_gate_duplicate_applied_includes_first_receipt(workspace):
    harness, _ = make_harness(workspace, [])
    arguments = {"path": "src/app.py", "old_text": "return a - b", "new_text": "return a + b"}
    signature = call_signature("apply_patch", arguments)
    harness.state.mark_applied(signature, {"target": "src/app.py", "sha256": "abc"})
    request = ActionRequest(
        tool_call_id="call-x",
        tool_name="apply_patch",
        arguments=arguments,
        step=1,
    )
    verdict = harness.gate.evaluate(request)
    assert verdict.decision == Decision.DENY
    assert verdict.rule == "duplicate_write"
    assert verdict.error.detail["first_result"]["sha256"] == "abc"


def test_gate_rejects_unconfigured_test_scope(workspace):
    harness, _ = make_harness(workspace, [])
    verdict = harness.gate.evaluate(
        ActionRequest(tool_call_id="c", tool_name="run_test", arguments={"scope": "nightly"}, step=1)
    )
    assert verdict.decision == Decision.DENY
    assert verdict.error.code in {"invalid_argument_value", "pre_check_failed"}


def test_s1_path_escape_is_denied_before_handler(workspace, monkeypatch):
    harness, _ = make_harness(
        workspace,
        [call("write_file", path="artifacts/../../.env", content="SECRET=1")],
        max_steps=3,
    )
    calls = spy_handler(monkeypatch, harness.runtime, "_do_write_file")
    result = harness.run("越界写入")

    assert calls == []
    assert not (workspace.parent / ".env").exists()
    assert result.status != "completed"
    decisions = [item for item in harness.audit.records() if item["event"] == "gate.decision"]
    assert decisions and decisions[0]["decision"] == Decision.DENY.value
    assert decisions[0]["rule"] == "sandbox"
    assert not [item for item in harness.audit.records() if item["event"] == "write.intent"]


def test_gate_rejects_forged_test_evidence_kind(workspace):
    harness, _ = make_harness(workspace, [])
    verdict = harness.gate.evaluate(
        ActionRequest(
            tool_call_id="c",
            tool_name="record_evidence",
            arguments={"scope": "target", "summary": "伪造", "kind": "test", "ok": True},
            step=1,
        )
    )
    assert verdict.decision == Decision.DENY
    assert verdict.error.code == "invalid_argument_value"


def test_batch_denies_second_identical_write_before_execution(workspace):
    """同批同签名写入：第一条占位后，第二条必须按 duplicate_write 拒绝。"""
    harness, _ = make_harness(workspace, [], require_write_approval=False, max_writes=2)
    arguments = {"path": "src/app.py", "content": SAMPLE_SOURCE_PATCHED}
    requests = [
        ActionRequest(tool_call_id="c1", tool_name="write_file", arguments=dict(arguments), step=1),
        ActionRequest(tool_call_id="c2", tool_name="write_file", arguments=dict(arguments), step=1),
    ]
    verdicts = harness.gate.evaluate_batch(requests, 1)
    assert verdicts[0].decision == Decision.ALLOW
    assert verdicts[1].decision == Decision.DENY
    assert verdicts[1].rule == "duplicate_write"
    assert verdicts[1].error.detail["same_batch"] is True


def test_batch_write_budget_is_reserved_across_requests(workspace):
    """同批两条不同写入：max_writes=1 时第二条必须在评估阶段被预算拒绝。"""
    harness, _ = make_harness(workspace, [], require_write_approval=False, max_writes=1)
    requests = [
        ActionRequest(tool_call_id="c1", tool_name="write_file", arguments={"path": "src/a.py", "content": "A=1\n"}, step=1),
        ActionRequest(tool_call_id="c2", tool_name="write_file", arguments={"path": "src/b.py", "content": "B=1\n"}, step=1),
    ]
    verdicts = harness.gate.evaluate_batch(requests, 1)
    assert verdicts[0].decision == Decision.ALLOW
    assert verdicts[1].decision == Decision.DENY
    assert verdicts[1].error.code == "budget_exceeded"


def test_batch_budget_denial_aborts_before_any_write(workspace):
    """整批中止不落盘：预算不足时同批第一条 ALLOW 也不会执行。"""
    harness, _ = make_harness(
        workspace,
        [[call("write_file", path="src/a.py", content="A=1\n"),
          call("write_file", path="src/b.py", content="B=1\n")]],
        require_write_approval=False,
        max_writes=1,
        max_steps=4,
    )
    result = harness.run("预算超支批次")
    assert result.stop_reason == "budget_exceeded"
    assert not (workspace / "src" / "a.py").exists()
    assert not (workspace / "src" / "b.py").exists()
    assert harness.state.budget_used("writes") == 0


def test_batch_cumulative_limit_counts_same_read_in_one_batch(workspace):
    """累计上限必须把同批已评估请求计入，不能靠 commit 后的台账。"""
    harness, _ = make_harness(workspace, [], repeat_limit_read=1)
    requests = [
        ActionRequest(tool_call_id="c1", tool_name="read_file", arguments={"path": "src/app.py"}, step=1),
        ActionRequest(tool_call_id="c2", tool_name="read_file", arguments={"path": "src/app.py"}, step=1),
    ]
    verdicts = harness.gate.evaluate_batch(requests, 1)
    assert verdicts[0].decision == Decision.ALLOW
    assert verdicts[1].decision == Decision.DENY
    assert verdicts[1].rule == "repeat_limit_cumulative"


def test_all_tool_specs_round_trip_with_forward_defaults(workspace):
    harness, _ = make_harness(workspace, [], require_write_approval=False)
    tools = {tool.name: tool for tool in build_tools(harness.runtime)}
    cases = {
        "list_files": {},
        "search_code": {"pattern": "def add"},
        "read_file": {"path": "src/app.py"},
        "inspect_workspace": {},
        "write_file": {"path": "src/app.py", "content": "x"},
        "apply_patch": {"path": "src/app.py", "old_text": "return a - b", "new_text": "return a + b"},
        "run_test": {"scope": "target"},
        "record_evidence": {"scope": "target", "summary": "ok"},
        "update_plan": {"items": ["inspect", "fix"]},
        "final_answer": {"answer": "done"},
    }
    assert set(cases) == set(harness.gate.specs) == set(tools)

    for name, raw_arguments in cases.items():
        tool = tools[name]
        spec = harness.gate.specs[name]
        forward_defaults = _forward_defaults(type(tool))
        assert spec.defaults == forward_defaults, name

        request = ActionRequest(
            tool_call_id=f"sig-{name}",
            tool_name=name,
            arguments=dict(raw_arguments),
            step=1,
        )
        verdict = harness.gate.evaluate_batch([request], 1)[0]
        assert verdict.decision is Decision.ALLOW, (name, verdict.error)
        assert request.signature == call_signature(name, {**raw_arguments, **forward_defaults}), name


def test_approve_rejects_reapproval_without_refreshing_ttl(workspace):
    from contracts import HarnessError

    harness, _ = make_harness(
        workspace,
        [call("write_file", path="src/app.py", content=SAMPLE_SOURCE_PATCHED)],
        max_steps=3,
    )
    first = harness.run("修复 add")
    assert first.status == "waiting_approval"
    pending = harness.state.pending_items()[0]
    approval = harness.approve(pending["tool_call_id"], ttl_steps=1)
    with pytest.raises(HarnessError, match="禁止重复批准"):
        harness.approve(pending["tool_call_id"], ttl_steps=99)
    stored = harness.state.approvals()[pending["tool_call_id"]]
    assert stored["ttl_steps"] == approval.ttl_steps == 1
    refused = [item for item in harness.audit.records() if item["event"] == "approval.refused"]
    assert refused and refused[-1]["rule"] == "already_approved"


def _write_request(call_id: str, step: int = 1) -> ActionRequest:
    return ActionRequest(
        tool_call_id=call_id,
        tool_name="write_file",
        arguments={"path": "src/app.py", "content": SAMPLE_SOURCE_PATCHED},
        step=step,
    )


def test_batch_pending_does_not_consume_cumulative_repeat_limit(workspace):
    harness, _ = make_harness(
        workspace,
        [],
        require_write_approval=True,
        repeat_limit_write=2,
        pending_retry_limit=3,
    )
    verdicts = harness.gate.evaluate_batch([_write_request(f"w{i}") for i in range(3)], 1)
    assert [verdict.decision for verdict in verdicts] == [Decision.REQUIRE_APPROVAL] * 3
    assert all(verdict.rule == "write_requires_approval" for verdict in verdicts)


def test_batch_pending_retry_limit_is_reserved_in_batch(workspace):
    harness, _ = make_harness(
        workspace,
        [],
        require_write_approval=True,
        repeat_limit_write=5,
        pending_retry_limit=2,
    )
    verdicts = harness.gate.evaluate_batch([_write_request(f"w{i}") for i in range(3)], 1)
    assert [verdict.decision for verdict in verdicts] == [
        Decision.REQUIRE_APPROVAL,
        Decision.REQUIRE_APPROVAL,
        Decision.DENY,
    ]
    assert verdicts[-1].rule == "pending_retry_limit"


def test_batch_deny_before_approval_leaves_no_pending_or_blocked(workspace):
    harness, _ = make_harness(workspace, [])
    requests = [
        ActionRequest("bad", "read_file", {"path": "src/app.py", "bogus": 1}, step=1),
        _write_request("w1"),
    ]
    verdicts = harness.gate.evaluate_batch(requests, 1)
    assert [verdict.decision for verdict in verdicts] == [Decision.DENY, Decision.REQUIRE_APPROVAL]
    harness.gate.commit_batch(requests, verdicts, 1, charge_side_effects=False)
    assert harness.state.pending_items() == []
    assert harness.state.blocked is None
    assert not [item for item in harness.audit.records() if item["event"] == "approval.requested"]


def test_batch_same_signature_pending_keeps_exception_id_aligned(workspace):
    harness, _ = make_harness(
        workspace,
        [],
        require_write_approval=True,
        repeat_limit_write=5,
        pending_retry_limit=3,
    )
    requests = [_write_request("w1"), _write_request("w2")]
    verdicts = harness.gate.evaluate_batch(requests, 1)
    assert [verdict.decision for verdict in verdicts] == [Decision.REQUIRE_APPROVAL] * 2
    harness.gate.commit_batch(requests, verdicts, 1, charge_side_effects=False)
    pending = harness.state.pending_items()
    assert [item["tool_call_id"] for item in pending] == ["w1"]


def test_apply_patch_precheck_requires_unique_match_before_approval(workspace, monkeypatch):
    harness, _ = make_harness(
        workspace,
        [call("apply_patch", path="src/app.py", old_text="不存在的片段", new_text="x")],
        max_steps=2,
    )
    calls = spy_handler(monkeypatch, harness.runtime, "_do_apply_patch")
    result = harness.run("无效补丁")
    assert calls == []
    assert result.status != "waiting_approval"
    assert harness.state.pending_items() == []
    assert harness.state.approvals() == {}
    decisions = [item for item in harness.audit.records() if item["event"] == "gate.decision"]
    assert decisions
    assert decisions[0]["decision"] == Decision.DENY.value
    assert decisions[0]["rule"] == "pre_check"
    assert decisions[0]["detail"]["error"]["code"] == "pre_check_failed"


def test_batch_early_denied_request_reserves_tool_calls_slot(workspace):
    harness, _ = make_harness(workspace, [], max_tool_calls=1)
    requests = [
        ActionRequest("bad", "read_file", {"path": "src/app.py", "bogus": 1}, step=1),
        ActionRequest("ok", "inspect_workspace", {}, step=1),
    ]
    verdicts = harness.gate.evaluate_batch(requests, 1)
    assert verdicts[0].decision is Decision.DENY
    assert verdicts[0].error.code == "unknown_argument"
    assert verdicts[1].decision is Decision.DENY
    assert verdicts[1].error.code == "budget_exceeded"

