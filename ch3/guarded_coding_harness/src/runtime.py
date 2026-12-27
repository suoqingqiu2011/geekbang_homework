"""工具运行时：复核 Gate 放行、分发工具、登记意图与证据。"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

from contracts import (
    ActionRequest,
    Decision,
    Evidence,
    PolicyDenied,
    call_signature,
    canonical_json,
    sha256_file,
    ulid,
)
from sandbox import SandboxViolation

try:  # Python 3.11+ 提供 re._parser / re._constants；3.10 回退到 sre_parse
    from re import _constants as _sre_constants
    from re import _parser as _sre_parser
except ImportError:  # pragma: no cover - Python 3.10 兼容
    import sre_constants as _sre_constants  # type: ignore[no-redef]
    import sre_parse as _sre_parser  # type: ignore[no-redef]

MAX_PATTERN_CHARS = 200
MAX_SEARCH_LINE_CHARS = 2000
MAX_SEARCH_FILES = 2000
SEARCH_DEADLINE_SECONDS = 5.0
MAX_READ_BYTES = 1_000_000
SKIP_DIR_NAMES = frozenset({"__pycache__", ".git", ".pytest_cache", ".harness"})
MAX_REGEX_GROUP_DEPTH = 12
MAX_REGEX_QUANTIFIERS = 12
MAX_FIXED_REPEAT = 16

_REPEAT_OPS = {_sre_constants.MAX_REPEAT, _sre_constants.MIN_REPEAT}
if hasattr(_sre_constants, "POSSESSIVE_REPEAT"):
    _REPEAT_OPS.add(_sre_constants.POSSESSIVE_REPEAT)
_BACKREF_OPS = {
    op
    for op in (
        getattr(_sre_constants, name, None)
        for name in ("GROUPREF", "GROUPREF_IGNORE", "GROUPREF_LOC_IGNORE", "GROUPREF_UNI_IGNORE")
    )
    if op is not None
}
_ATOMIC_GROUP = getattr(_sre_constants, "ATOMIC_GROUP", None)


def _validate_regex_safety(pattern: str) -> None:
    """用 re 解析器遍历 AST，拒绝可能触发灾难性回溯的高风险结构。"""
    try:
        parsed = _sre_parser.parse(pattern)
    except Exception as exc:  # 语法错误由 re.compile 统一报出
        raise ValueError(f"正则表达式非法：{exc}") from exc

    quantifiers = 0

    def walk(tokens: Any, *, inside_repeat: bool, group_depth: int) -> None:
        nonlocal quantifiers
        if group_depth > MAX_REGEX_GROUP_DEPTH:
            raise ValueError(
                f"正则表达式分组嵌套过深（上限 {MAX_REGEX_GROUP_DEPTH} 层），可能触发灾难性回溯"
            )
        for op, arg in tokens:
            if op in _REPEAT_OPS:
                quantifiers += 1
                if quantifiers > MAX_REGEX_QUANTIFIERS:
                    raise ValueError(
                        f"正则表达式量词过多（上限 {MAX_REGEX_QUANTIFIERS} 个），可能触发灾难性回溯"
                    )
                min_repeat, max_repeat, body = arg
                fixed_small = (
                    min_repeat == max_repeat
                    and 1 <= int(max_repeat) <= MAX_FIXED_REPEAT
                )
                if inside_repeat and not fixed_small:
                    raise ValueError(
                        "正则表达式包含嵌套量词（可能触发灾难性回溯），请改写为等价非嵌套形式"
                    )
                # 只有会重复多次的量词才把内部标记为“量词内”；?/{0,1} 不构成重复嵌套。
                walk(
                    body,
                    inside_repeat=inside_repeat or int(max_repeat) > 1,
                    group_depth=group_depth,
                )
            elif op == _sre_constants.SUBPATTERN:
                walk(arg[3], inside_repeat=inside_repeat, group_depth=group_depth + 1)
            elif op in (_sre_constants.ASSERT, _sre_constants.ASSERT_NOT):
                walk(arg[1], inside_repeat=inside_repeat, group_depth=group_depth + 1)
            elif _ATOMIC_GROUP is not None and op == _ATOMIC_GROUP:
                walk(arg, inside_repeat=inside_repeat, group_depth=group_depth + 1)
            elif op == _sre_constants.BRANCH:
                if inside_repeat:
                    raise ValueError(
                        "正则表达式量词内包含分支（|），可能触发灾难性回溯；请改写为等价非嵌套形式"
                    )
                for branch in arg[1]:
                    walk(branch, inside_repeat=inside_repeat, group_depth=group_depth)
            elif op == _sre_constants.GROUPREF_EXISTS:
                if inside_repeat:
                    raise ValueError(
                        "正则表达式量词内包含条件分支，可能触发灾难性回溯；请改写为等价非嵌套形式"
                    )
                walk(arg[1], inside_repeat=inside_repeat, group_depth=group_depth)
                if arg[2]:
                    walk(arg[2], inside_repeat=inside_repeat, group_depth=group_depth)
            elif op in _BACKREF_OPS and inside_repeat:
                raise ValueError(
                    "正则表达式量词内包含反向引用，可能触发灾难性回溯；请改写为等价非嵌套形式"
                )

    walk(parsed, inside_repeat=False, group_depth=0)


class ToolRuntime:
    def __init__(self, harness: "GuardedHarness") -> None:
        self.harness = harness
        self.sandbox = harness.sandbox
        self.state = harness.state
        self.audit = harness.audit
        self.policy = harness.policy
        self.workspace = Path(harness.workspace)
        self.current_step = 0
        self._calls: dict[str, str] = {}
        self._last_calls_by_tool: dict[str, str] = {}

    # -- 调用登记 -----------------------------------------------------------
    def register_calls(self, requests: list[ActionRequest]) -> None:
        self._calls.clear()
        self._last_calls_by_tool.clear()
        for request in requests:
            self._calls[request.signature] = request.tool_call_id
            self._last_calls_by_tool[request.tool_name] = request.tool_call_id

    def call_id_for(self, tool_name: str, arguments: dict[str, Any]) -> str:
        try:
            signature = call_signature(tool_name, arguments)
        except ValueError:
            signature = ""
        return self._calls.get(signature) or self._last_calls_by_tool.get(tool_name, "")

    # -- 分发 ---------------------------------------------------------------
    def invoke(self, tool_name: str, arguments: dict[str, Any], *, tool_call_id: str = "", step: int = 0) -> str:
        handler = getattr(self, f"_do_{tool_name}", None)
        if handler is None:
            raise ValueError(f"未知工具：{tool_name}")
        try:
            signature = call_signature(tool_name, arguments)
        except ValueError:
            signature = ""
        effective_step = int(step) if step else self.harness.current_step
        decision = self.harness.gate.decision_for(signature) if signature else None
        if decision is not Decision.ALLOW:
            self.audit.append(
                "tool.invoke_denied",
                self.state.run_id,
                tool_call_id=tool_call_id or None,
                actor="harness",
                decision="deny",
                rule="gate_not_allow",
                detail={"tool": tool_name, "signature": signature, "step": effective_step},
            )
            raise PolicyDenied(
                f"工具 {tool_name} 未获得 Gate 放行（signature={signature or '无法计算'}）；"
                "工具只能经 agent.run 的 Gate 批次执行"
            )
        self.current_step = effective_step
        return handler(arguments, tool_call_id or self.call_id_for(tool_name, arguments))

    # -- 工具实现 -----------------------------------------------------------
    def _do_list_files(self, arguments: dict[str, Any], tool_call_id: str) -> str:
        path = arguments.get("path", ".")
        # 上限硬编码，避免模型用超大 max_entries 把遍历变成耗时攻击。
        max_entries = min(int(arguments.get("max_entries", 50)), 500)
        target = self.sandbox.resolve(path, mode="read")
        if self._is_skipped_path(target):
            return canonical_json({"entries": [], "truncated": False})
        entries: list[str] = []
        if target.is_file():
            entries.append(self._rel(target))
        else:
            for dirpath, dirnames, filenames in os.walk(target, followlinks=False):
                dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIR_NAMES)
                for name in sorted(filenames):
                    candidate = Path(dirpath) / name
                    if self._safe_read_path(candidate) is None:
                        continue
                    entries.append(self._rel(candidate))
                    if len(entries) >= max_entries:
                        return canonical_json({"entries": entries, "truncated": True})
        return canonical_json({"entries": entries, "truncated": False})

    def _do_search_code(self, arguments: dict[str, Any], tool_call_id: str) -> str:
        pattern = arguments["pattern"]
        if len(pattern) > MAX_PATTERN_CHARS:
            raise ValueError(f"正则表达式过长：{len(pattern)} 字符，上限 {MAX_PATTERN_CHARS}")
        path = arguments.get("path", ".")
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"正则表达式非法：{exc}") from exc
        _validate_regex_safety(pattern)
        target = self.sandbox.resolve(path, mode="read")
        if self._is_skipped_path(target):
            return canonical_json({"matches": [], "truncated": False})
        matches: list[dict[str, Any]] = []
        deadline = time.monotonic() + SEARCH_DEADLINE_SECONDS

        def scan(file_path: Path) -> str | None:
            """扫描单个文件；返回 "limit" / "deadline" 表示需要提前结束。"""
            safe = self._safe_read_path(file_path)
            if safe is None:
                return None
            try:
                if safe.stat().st_size > MAX_READ_BYTES:
                    return None
                text = safe.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return None
            for number, line in enumerate(text.splitlines(), start=1):
                if time.monotonic() > deadline:
                    return "deadline"
                if regex.search(line[:MAX_SEARCH_LINE_CHARS]):
                    matches.append({"path": self._rel(safe), "line": number, "text": line[:200]})
                    if len(matches) >= 50:
                        return "limit"
            return None

        if target.is_file():
            reason = scan(target)
            if reason == "deadline":
                return canonical_json({"matches": matches, "truncated": True, "reason": "deadline"})
            return canonical_json({"matches": matches, "truncated": reason == "limit"})

        examined = 0
        for dirpath, dirnames, filenames in os.walk(target, followlinks=False):
            if time.monotonic() > deadline:
                return canonical_json({"matches": matches, "truncated": True, "reason": "deadline"})
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIR_NAMES)
            for name in sorted(filenames):
                if examined >= MAX_SEARCH_FILES:
                    return canonical_json({"matches": matches, "truncated": True})
                if time.monotonic() > deadline:
                    return canonical_json({"matches": matches, "truncated": True, "reason": "deadline"})
                examined += 1
                reason = scan(Path(dirpath) / name)
                if reason == "deadline":
                    return canonical_json({"matches": matches, "truncated": True, "reason": "deadline"})
                if reason == "limit":
                    return canonical_json({"matches": matches, "truncated": True})
        return canonical_json({"matches": matches, "truncated": False})

    def _do_read_file(self, arguments: dict[str, Any], tool_call_id: str) -> str:
        path = arguments["path"]
        start_line = max(1, int(arguments.get("start_line", 1)))
        max_lines = max(1, int(arguments.get("max_lines", 200)))
        target = self.sandbox.resolve(path, mode="read")
        if not target.is_file():
            raise ValueError(f"文件不存在：{path}")
        size = target.stat().st_size
        if size > MAX_READ_BYTES:
            raise ValueError(
                f"文件过大：{size} 字节，上限 {MAX_READ_BYTES}；请改用 search_code 或分段读取更小的文件"
            )
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        selected = lines[start_line - 1: start_line - 1 + max_lines]
        return canonical_json(
            {
                "path": self._rel(target),
                "start_line": start_line,
                "total_lines": len(lines),
                "lines": selected,
            }
        )

    def _do_inspect_workspace(self, arguments: dict[str, Any], tool_call_id: str) -> str:
        return canonical_json(
            {
                "fingerprint": self.sandbox.fingerprint(),
                "step": self.state.data.get("step", 0),
                "status": self.state.status,
                "plan": self.state.plan(),
                "budget": self.state.data["budget"],
                "writes": {
                    "total": len(self.state.writes()),
                    "open": len(self.state.open_writes()),
                },
                "tests": {
                    "total": len(self.state.tests()),
                    "open": len(self.state.open_tests()),
                },
                "evidence": [
                    {
                        "scope": item.get("scope"),
                        "seq": item.get("seq"),
                        "kind": item.get("kind"),
                        "passing": Evidence.from_dict(item).is_passing(),
                    }
                    for item in self.state.evidence()
                ],
                "pending": len(self.state.pending_items()),
                "approvals": self.state.approvals_valid_count(),
            }
        )

    def _do_write_file(self, arguments: dict[str, Any], tool_call_id: str) -> str:
        path = arguments["path"]
        content = arguments["content"]
        target = self.sandbox.resolve(path, mode="write")
        signature = call_signature("write_file", {"path": path, "content": content})
        return self._execute_write(
            rule="write_file",
            signature=signature,
            tool_call_id=tool_call_id,
            target=target,
            pre_sha=sha256_file(target),
            content=content,
            include_bytes=True,
        )

    def _do_apply_patch(self, arguments: dict[str, Any], tool_call_id: str) -> str:
        path = arguments["path"]
        old_text = arguments["old_text"]
        new_text = arguments["new_text"]
        target = self.sandbox.resolve(path, mode="write")
        if not target.is_file():
            raise ValueError(f"目标文件不存在：{path}")
        original = target.read_text(encoding="utf-8", errors="replace")
        occurrences = original.count(old_text)
        if occurrences != 1:
            raise ValueError(f"old_text 必须唯一匹配，实际匹配 {occurrences} 次")
        signature = call_signature("apply_patch", {"path": path, "old_text": old_text, "new_text": new_text})
        return self._execute_write(
            rule="apply_patch",
            signature=signature,
            tool_call_id=tool_call_id,
            target=target,
            pre_sha=sha256_file(target),
            content=original.replace(old_text, new_text, 1),
            result_fields={"patch": True},
        )

    def _execute_write(
        self,
        *,
        rule: str,
        signature: str,
        tool_call_id: str,
        target: Path,
        pre_sha: str | None,
        content: str,
        result_fields: dict[str, Any] | None = None,
        include_bytes: bool = False,
    ) -> str:
        """写入工具共用的“意图落盘 → 原子写 → 结果/产物登记 → 审计”流水线。"""
        relative = self._rel(target)
        self.state.write_intent(
            signature,
            tool_call_id=tool_call_id,
            target=relative,
            pre_sha256=pre_sha,
            session=self.state.session or "",
            step=self.current_step,
        )
        self.audit.append(
            "write.intent",
            self.state.run_id,
            tool_call_id=tool_call_id,
            actor="model",
            decision="intent",
            rule=rule,
            detail={"target": relative, "pre_sha256": pre_sha, "signature": signature},
        )
        self._persist_intent("write-intent")
        self._atomic_write(target, content)
        post_sha = sha256_file(target)
        result: dict[str, Any] = {"target": relative, "path": str(target), "sha256": post_sha}
        if result_fields:
            result.update(result_fields)
        if include_bytes:
            result["bytes"] = target.stat().st_size
        self.state.write_result(signature, post_sha256=post_sha, result=result)
        self.state.mark_applied(signature, result)
        self.state.record_artifact(relative, {"sha256": post_sha})
        self.audit.append(
            "write.applied",
            self.state.run_id,
            tool_call_id=tool_call_id,
            actor="model",
            decision="allow",
            rule=rule,
            detail={"target": relative, "pre_sha256": pre_sha, "post_sha256": post_sha},
        )
        return canonical_json({"ok": True, **result})

    def _do_run_test(self, arguments: dict[str, Any], tool_call_id: str) -> str:
        scope = arguments["scope"]
        command = self.policy.suite_command(scope)
        signature = call_signature("run_test", {"scope": scope})
        self.state.test_intent(
            signature,
            tool_call_id=tool_call_id,
            scope=scope,
            command=command,
            session=self.state.session or "",
            step=self.current_step,
        )
        self.audit.append(
            "test.intent",
            self.state.run_id,
            tool_call_id=tool_call_id,
            actor="model",
            decision="intent",
            rule="run_test",
            detail={"scope": scope, "argv": command, "signature": signature},
        )
        self._persist_intent("test-intent")
        result = self.sandbox.run(command, cwd=self.workspace, timeout=self.policy.command_timeout)
        # terminated（进程树被强杀）一律不算通过，与 Evidence.is_passing() 保持同一口径。
        ok = (
            result.returncode == 0
            and not result.timed_out
            and not result.cancelled
            and not result.terminated
        )
        payload = {
            "scope": scope,
            "argv": command,
            "returncode": result.returncode,
            "timed_out": result.timed_out,
            "cancelled": result.cancelled,
            "terminated": result.terminated,
            "duration": round(result.duration, 4),
            "log_path": result.log_path,
            "output_tail": result.output_tail,
        }
        self.state.test_result(signature, result=payload, pid=result.pid)
        fingerprint = self.sandbox.fingerprint()
        self.state.append_evidence(scope=scope, kind="test", payload=payload, fingerprint=fingerprint)
        self.audit.append(
            "test.result",
            self.state.run_id,
            tool_call_id=tool_call_id,
            actor="model",
            decision="allow" if ok else "error",
            rule="run_test",
            detail={**payload, "fingerprint": fingerprint},
        )
        return canonical_json({"ok": ok, **payload})

    def _do_record_evidence(self, arguments: dict[str, Any], tool_call_id: str) -> str:
        scope = arguments["scope"]
        summary = arguments["summary"]
        kind = arguments.get("kind", "note")
        ok = bool(arguments.get("ok", True))
        fingerprint = self.sandbox.fingerprint()
        evidence = self.state.append_evidence(
            scope=scope,
            kind=kind,
            payload={"summary": summary, "ok": ok},
            fingerprint=fingerprint,
        )
        self.audit.append(
            "evidence.record",
            self.state.run_id,
            tool_call_id=tool_call_id,
            actor="model",
            decision="allow",
            rule="record_evidence",
            detail={
                "scope": scope,
                "kind": kind,
                "ok": ok,
                "seq": evidence.seq,
                "fingerprint": fingerprint,
                "step": self.current_step,
            },
        )
        return canonical_json({"ok": True, "evidence": evidence.to_dict()})

    def _do_update_plan(self, arguments: dict[str, Any], tool_call_id: str) -> str:
        plan = self.state.set_plan(arguments["items"])
        self.audit.append(
            "plan.update",
            self.state.run_id,
            tool_call_id=tool_call_id,
            actor="model",
            decision="allow",
            rule="update_plan",
            detail={"revision": plan["revision"], "items": plan["items"], "step": self.current_step},
        )
        return canonical_json({"ok": True, "plan": plan})

    def _do_final_answer(self, arguments: dict[str, Any], tool_call_id: str) -> str:
        answer = str(arguments.get("answer", ""))
        self.audit.append(
            "final.answer",
            self.state.run_id,
            tool_call_id=tool_call_id,
            actor="model",
            decision="allow",
            rule="final_answer",
            detail={"answer": answer, "step": self.current_step},
        )
        return answer

    # -- 辅助 ---------------------------------------------------------------
    def _persist_intent(self, boundary: str) -> None:
        """意图必须先落盘再执行副作用，崩溃后才能进入三态对账。"""
        self.state.save()
        self.harness.checkpoints.save(self.state.snapshot(), step=self.harness.current_step, boundary=boundary)

    def _is_skipped_path(self, path: Path) -> bool:
        """显式路径也不得进入遍历裁剪目录（.git / .harness / 缓存目录）。"""
        try:
            parts = path.relative_to(self.workspace).parts
        except ValueError:
            return True
        return any(part in SKIP_DIR_NAMES for part in parts)

    def _safe_read_path(self, path: Path) -> Path | None:
        """遍历发现的文件必须逐个复检：敏感名、后缀与链接逃逸一律跳过。"""
        try:
            return self.sandbox.resolve(self._rel(path), mode="read")
        except SandboxViolation:
            return None

    def _rel(self, path: Path | str) -> str:
        try:
            return os.path.relpath(str(path), str(self.workspace)).replace(os.sep, "/")
        except ValueError:
            return str(path)

    def _atomic_write(self, target: Path, content: str) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + f".tmp-{ulid()}")
        try:
            # 统一 LF：磁盘字节与 sha256 / 指纹 / summary 的文本哈希保持同一口径。
            tmp.write_text(content, encoding="utf-8", newline="\n")
            os.replace(tmp, target)
        except Exception:
            try:
                tmp.unlink()
            except OSError:
                pass
            raise
