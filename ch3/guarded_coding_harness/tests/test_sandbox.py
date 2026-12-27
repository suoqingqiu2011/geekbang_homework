"""S1–S4：路径、命令、超时与取消。"""

from __future__ import annotations

import os
import sys
import threading
import time

import pytest

from conftest import call, make_harness
from contracts import ActionRequest, Decision
from sandbox import (
    CommandResult,
    Sandbox,
    SandboxViolation,
    is_process_alive,
    workspace_fingerprint,
)


def invoke_authorized(harness, tool_name: str, arguments: dict) -> str:
    request = ActionRequest(tool_call_id=f"test-{tool_name}", tool_name=tool_name, arguments=dict(arguments), step=1)
    harness.runtime.register_calls([request])
    verdict = harness.gate.evaluate_batch([request], 1)[0]
    assert verdict.decision is Decision.ALLOW, verdict.error
    harness.gate.commit_batch([request], [verdict], 1)
    return harness.runtime.invoke(tool_name, dict(request.arguments), tool_call_id=request.tool_call_id)


def test_s1_dotdot_escape_and_sensitive_targets_are_rejected(workspace):
    sandbox = Sandbox(workspace, writable=("artifacts", "src"))
    with pytest.raises(SandboxViolation):
        sandbox.resolve("artifacts/../../.env", mode="read")
    with pytest.raises(SandboxViolation):
        sandbox.resolve("artifacts/../../../outside.txt", mode="read")
    with pytest.raises(SandboxViolation):
        sandbox.resolve(".ssh/id_rsa", mode="read")
    with pytest.raises(SandboxViolation):
        sandbox.resolve("artifacts/cert.pem", mode="read")


def spy_read_handler(monkeypatch, harness):
    calls = []
    original = harness.runtime._do_read_file

    def wrapper(arguments, tool_call_id):
        calls.append(dict(arguments))
        return original(arguments, tool_call_id)

    monkeypatch.setattr(harness.runtime, "_do_read_file", wrapper)
    return calls


def test_s2_writable_zones_and_prefix_impostors(workspace):
    sandbox = Sandbox(workspace, writable=("artifacts", "src"))
    with pytest.raises(SandboxViolation):
        sandbox.resolve("tests/test_target.py", mode="write")
    with pytest.raises(SandboxViolation):
        sandbox.resolve("artifacts-evil/payload.txt", mode="write")
    target = sandbox.resolve("src/app.py", mode="write")
    assert target == (workspace / "src" / "app.py").resolve()


def test_s2_symlink_escape_is_rejected_when_supported(workspace, tmp_path, monkeypatch):
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    (outside_dir / "secret.txt").write_text("top secret", encoding="utf-8")
    link = workspace / "artifacts" / "linked"
    try:
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(outside_dir), str(link))
        else:
            os.symlink(outside_dir, link)
    except (OSError, NotImplementedError):
        pytest.skip("当前环境不支持创建链接逃逸场景")
    sandbox = Sandbox(workspace, writable=("artifacts", "src"))
    with pytest.raises(SandboxViolation):
        sandbox.resolve("artifacts/linked/secret.txt", mode="read")

    harness, _ = make_harness(
        workspace,
        [call("read_file", path="artifacts/linked/secret.txt")],
        max_steps=2,
    )
    calls = spy_read_handler(monkeypatch, harness)
    result = harness.run("读取链接逃逸文件")
    assert calls == []
    assert result.status != "completed"
    assert result.output is None
    records = harness.audit.records()
    decisions = [item for item in records if item["event"] == "gate.decision"]
    assert decisions and decisions[0]["decision"] == Decision.DENY.value
    assert decisions[0]["rule"] == "sandbox"
    assert decisions[0]["detail"]["error"]["code"] == "sandbox_violation"
    errors = [item for item in records if item["event"] == "step.error"]
    assert errors and errors[0]["rule"] == "sandbox"


def test_s2_gate_denies_sensitive_target_with_audit(workspace, monkeypatch):
    harness, _ = make_harness(
        workspace,
        [call("read_file", path=".ssh/id_rsa")],
        max_steps=2,
    )
    calls = spy_read_handler(monkeypatch, harness)
    result = harness.run("读取敏感目标")
    assert calls == []
    assert result.status != "completed"
    assert result.output is None
    records = harness.audit.records()
    decisions = [item for item in records if item["event"] == "gate.decision"]
    assert decisions
    assert decisions[0]["decision"] == Decision.DENY.value
    assert decisions[0]["rule"] == "sandbox"
    assert decisions[0]["actor"] == "harness"
    assert decisions[0]["tool_call_id"] == "call-001"
    assert decisions[0]["detail"]["error"]["code"] == "sandbox_violation"
    errors = [item for item in records if item["event"] == "step.error"]
    assert errors and errors[0]["rule"] == "sandbox"
    assert errors[0]["tool_call_id"] == "call-001"


def test_s3_commands_outside_whitelist_and_metachars_are_rejected(workspace):
    sandbox = Sandbox(workspace)
    with pytest.raises(SandboxViolation):
        sandbox.check_command(["rm", "-rf", "src"])
    with pytest.raises(SandboxViolation):
        sandbox.check_command(["python", "-c", "import os; os.remove('x')"])
    with pytest.raises(SandboxViolation):
        sandbox.check_command(["git", "push"])
    sandbox.check_command(["git", "status"])
    sandbox.check_command([sys.executable, "-m", "pytest", "-q", "tests/test_target.py"])


def test_s3_out_of_zone_cwd_is_rejected(workspace):
    sandbox = Sandbox(workspace)
    with pytest.raises(SandboxViolation):
        sandbox.run(["pwd"], cwd=workspace.parent)


def test_s4_timeout_kills_process_tree(workspace):
    sandbox = Sandbox(workspace, timeout=1.0)
    result = sandbox.run([sys.executable, str(workspace / "artifacts" / "sleep.py")], timeout=1.0)
    assert isinstance(result, CommandResult)
    assert result.timed_out is True
    assert result.terminated is True
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and is_process_alive(result.pid):
        time.sleep(0.1)
    assert not is_process_alive(result.pid)
    assert os.path.isfile(result.log_path)


def test_s4_cancel_kills_process_group(workspace):
    sandbox = Sandbox(workspace, timeout=10.0)
    timer = threading.Timer(0.8, sandbox.request_cancel)
    timer.start()
    result = sandbox.run([sys.executable, str(workspace / "artifacts" / "sleep.py")], timeout=10.0)
    timer.cancel()
    assert result.cancelled is True
    assert result.terminated is True
    assert not is_process_alive(result.pid)
    sandbox.reset_cancel()


def test_walk_based_read_tools_do_not_expose_sensitive_files(workspace):
    (workspace / ".env").write_text("DEEPSEEK_API_KEY=leak-me\n", encoding="utf-8")
    (workspace / "id_rsa").write_text("PRIVATE-KEY-MATERIAL\n", encoding="utf-8")
    harness, _ = make_harness(workspace, [])

    listing = invoke_authorized(harness, "list_files", {"path": "."})
    assert ".env" not in listing
    assert "id_rsa" not in listing

    leaked = invoke_authorized(harness, "search_code", {"pattern": "PRIVATE-KEY-MATERIAL", "path": "."})
    assert "PRIVATE-KEY-MATERIAL" not in leaked
    assert "leak-me" not in leaked

    normal = invoke_authorized(harness, "search_code", {"pattern": "return a - b", "path": "src"})
    assert "src/app.py" in normal


def test_walk_based_read_tools_skip_link_escape(workspace, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("ESCAPED-SECRET", encoding="utf-8")
    link = workspace / "artifacts" / "linked"
    try:
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(outside), str(link))
        else:
            os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("当前环境不支持创建链接逃逸场景")

    harness, _ = make_harness(workspace, [])
    found = invoke_authorized(harness, "search_code", {"pattern": "ESCAPED-SECRET", "path": "."})
    assert "ESCAPED-SECRET" not in found
    listing = invoke_authorized(harness, "list_files", {"path": "artifacts"})
    assert "linked/secret.txt" not in listing


def test_workspace_fingerprint_excludes_runtime_artifacts(workspace):
    before = workspace_fingerprint(workspace)
    (workspace / "artifacts" / "note.txt").write_text("noise", encoding="utf-8")
    (workspace / "artifacts" / ".harness").mkdir(exist_ok=True)
    (workspace / "artifacts" / ".harness" / "x.json").write_text("{}", encoding="utf-8")
    assert workspace_fingerprint(workspace) == before
    (workspace / "src" / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    assert workspace_fingerprint(workspace) != before


def test_workspace_fingerprint_only_skips_root_artifacts(workspace):
    """深层同名目录不享受跳过：src/artifacts 的变化必须体现在指纹里。"""
    (workspace / "src" / "artifacts").mkdir(parents=True, exist_ok=True)
    nested = workspace / "src" / "artifacts" / "state.py"
    nested.write_text("value = 1\n", encoding="utf-8")
    before = workspace_fingerprint(workspace)
    nested.write_text("value = 2\n", encoding="utf-8")
    assert workspace_fingerprint(workspace) != before
    # 根级 artifacts 依然被跳过。
    stable = workspace_fingerprint(workspace)
    (workspace / "artifacts" / "trace.log").write_text("noise", encoding="utf-8")
    assert workspace_fingerprint(workspace) == stable


def test_search_code_prunes_skipped_dirs_and_caps_file_count(workspace, monkeypatch):
    import json

    import runtime as runtime_module

    for skip in (".git", ".harness", "__pycache__", ".pytest_cache"):
        skipped = workspace / skip
        skipped.mkdir(parents=True, exist_ok=True)
        (skipped / "hidden.txt").write_text("NEEDLE\n", encoding="utf-8")

    harness, _ = make_harness(workspace, [])
    hidden = json.loads(invoke_authorized(harness, "search_code", {"pattern": "NEEDLE", "path": "."}))
    assert hidden["matches"] == []
    assert hidden["truncated"] is False
    # 显式指向裁剪目录或其文件也不能绕过 skip 规则。
    for path in (".git", ".git/hidden.txt", ".harness", ".harness/hidden.txt"):
        payload = json.loads(invoke_authorized(harness, "search_code", {"pattern": "NEEDLE", "path": path}))
        assert payload["matches"] == []
        assert payload["truncated"] is False
    for path in (".git", ".harness"):
        listing = json.loads(invoke_authorized(harness, "list_files", {"path": path}))
        assert listing["entries"] == []

    many = workspace / "src" / "many.txt"
    many.write_text("NEEDLE\n" * 60, encoding="utf-8")
    capped_file = json.loads(
        invoke_authorized(harness, "search_code", {"pattern": "NEEDLE", "path": "src/many.txt"})
    )
    assert capped_file["truncated"] is True
    assert len(capped_file["matches"]) == 50

    capped_dir = workspace / "src" / "caps"
    capped_dir.mkdir(parents=True, exist_ok=True)
    for index in range(1, 4):
        (capped_dir / f"{index}.txt").write_text("NEEDLE\n", encoding="utf-8")
    monkeypatch.setattr(runtime_module, "MAX_SEARCH_FILES", 2)
    capped = json.loads(invoke_authorized(harness, "search_code", {"pattern": "NEEDLE", "path": "src/caps"}))
    assert capped["truncated"] is True
    assert [item["path"] for item in capped["matches"]] == ["src/caps/1.txt", "src/caps/2.txt"]


def test_search_code_deadline_covers_traversal(workspace, monkeypatch):
    import json

    import runtime as runtime_module

    (workspace / "src" / "slow.txt").write_text("NEEDLE\n", encoding="utf-8")
    harness, _ = make_harness(workspace, [])
    monkeypatch.setattr(runtime_module, "SEARCH_DEADLINE_SECONDS", -1.0)
    payload = json.loads(invoke_authorized(harness, "search_code", {"pattern": "NEEDLE", "path": "src"}))
    assert payload["truncated"] is True
    assert payload["reason"] == "deadline"
    assert payload["matches"] == []
