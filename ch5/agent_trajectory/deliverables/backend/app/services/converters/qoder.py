"""Qoder transcript -> schema v1.0 Session 转换。

事件映射（`~/.qoder-cn/projects/<slug>/<session-id>.jsonl`，按 `active-leaf` 与
`parentUuid` 取当前活动分支，并补回并行工具的兄弟结果）：
- `workspace-directories` -> 工作区目录（cwd）；`runtime-config` -> 模型；
- `user`（`origin.kind == "human"`）-> user 调用并开启新轮次；
- 连续的 `assistant` 条目按 `message.id` 归并为一次模型响应 -> llm 调用（条目 `timestamp` 为终点，
  起点取上一条事件的结束时间），`content` 中的 `thinking`/`text`/`tool_use` 块分别取推理、
  文本与工具调用（tool 的 parentId 指向当前 llm）；
- `user`（`content` 含 `tool_result` 块）-> 按 `tool_use_id` 回填工具终点、结果与错误；
- `message.usage` -> tokenUsage（input = input_tokens + cache_creation + cache_read）；
- `attachment`（skill 清单 / 环境快照 / hook 输出）、`active-leaf`、`file-history-snapshot`、
  `last-prompt` 以及非人类输入的 `user` 注入内容（如 skill 正文）忽略。
"""

from __future__ import annotations

import hashlib
from typing import Any

from app.services.converters.common import (
    _clip,
    _error_info,
    _finalize_session,
    _num,
    _one_line,
    _parse_maybe_json,
    _pick,
    _text_of,
    _to_iso,
    _to_ms,
    _tool_summary,
)


def _qoder_workspace_id(cwd: str) -> str:
    """按项目目录生成稳定的 Qoder 工作区 id，避免不同项目的 Qoder 会话合并到同一工作区。"""
    text = cwd.replace("\\", "/").rstrip("/").lower()
    if not text:
        return "ws-qoder"
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return f"ws-qoder-{digest}"


def _is_qoder_log(header: Any, events: list[dict[str, Any]]) -> bool:
    """判断是否为 Qoder transcript：无 DSH 会话头，条目为 workspace-directories
    等 Qoder 标记，或带 uuid/parentUuid/sessionId 树字段的 user/assistant/attachment。"""
    if isinstance(header, dict) and header.get("type") == "session":
        return False
    tree_entry = False
    for ev in events:
        if not isinstance(ev, dict):
            continue
        et = ev.get("type")
        if et in ("workspace-directories", "runtime-config", "active-leaf"):
            return True
        if (
            et in ("user", "assistant", "attachment")
            and isinstance(ev.get("uuid"), str)
            and "parentUuid" in ev
            and isinstance(ev.get("sessionId"), str)
        ):
            tree_entry = True
    return tree_entry


def _qoder_session_id(events: list[dict[str, Any]]) -> str:
    """从 Qoder 条目里取 sessionId（文件名被改掉时仍能保住会话 id）。"""
    for ev in events:
        if not isinstance(ev, dict):
            continue
        sid = ev.get("sessionId")
        if isinstance(sid, str) and sid.strip():
            return sid.strip()
    return ""


def _qoder_cwd(events: list[dict[str, Any]]) -> str:
    """Qoder 工作区目录：优先 workspace-directories，其次条目上的 cwd 字段。"""
    for ev in events:
        if isinstance(ev, dict) and ev.get("type") == "workspace-directories":
            dirs = ev.get("directories")
            if isinstance(dirs, list):
                for item in dirs:
                    if isinstance(item, str) and item.strip():
                        return item.strip()
    for ev in events:
        if isinstance(ev, dict):
            cwd = ev.get("cwd")
            if isinstance(cwd, str) and cwd.strip():
                return cwd.strip()
    return ""


def _qoder_token_usage(usage: Any) -> dict[str, Any] | None:
    """Qoder usage：input = input_tokens + cache_creation + cache_read；四项全为 0 时视为无用量。"""
    if not isinstance(usage, dict):
        return None
    keys = (
        "input_tokens",
        "output_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
    )
    if not any(usage.get(key) for key in keys):
        return None
    input_tokens = (
        _num(usage.get("input_tokens") or 0)
        + _num(usage.get("cache_creation_input_tokens") or 0)
        + _num(usage.get("cache_read_input_tokens") or 0)
    )
    output_tokens = _num(usage.get("output_tokens") or 0)
    return {"input": input_tokens, "output": output_tokens, "total": input_tokens + output_tokens}


def _qoder_branch(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按 Qoder 的 active-leaf + parentUuid 取当前活动分支。

    并行工具调用时多个 tool_result 的 parentUuid 都指向发起它们的 assistant 条目，
    只有最后一个落在 active-leaf 链上；因此按 tool_use_id 把链上工具的兄弟结果补回。
    """
    numbered = [
        (index, ev)
        for index, ev in enumerate(events)
        if isinstance(ev, dict) and isinstance(ev.get("uuid"), str) and ev.get("uuid")
    ]
    if not numbered:
        return [ev for ev in events if isinstance(ev, dict)]
    by_uuid = {ev["uuid"]: ev for _, ev in numbered}
    order = {ev["uuid"]: index for index, ev in numbered}

    leaf_uuid = ""
    for ev in reversed(events):
        if isinstance(ev, dict) and ev.get("type") == "active-leaf":
            candidate = ev.get("leafUuid")
            if isinstance(candidate, str) and candidate in by_uuid:
                leaf_uuid = candidate
                break
    current = by_uuid.get(leaf_uuid) or numbered[-1][1]
    chain: list[dict[str, Any]] = []
    seen: set[str] = set()
    while current is not None:
        uid = current.get("uuid")
        if not isinstance(uid, str) or uid in seen:
            break
        seen.add(uid)
        chain.append(current)
        parent = current.get("parentUuid")
        current = by_uuid.get(parent) if isinstance(parent, str) else None

    tool_use_ids: set[str] = set()
    for ev in chain:
        message = ev.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                block_id = block.get("id")
                if isinstance(block_id, str) and block_id:
                    tool_use_ids.add(block_id)

    branch = list(chain)
    for _, ev in numbered:
        if ev["uuid"] in seen:
            continue
        message = ev.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        answered = {
            block.get("tool_use_id")
            for block in content
            if isinstance(block, dict) and block.get("type") == "tool_result"
        }
        if answered & tool_use_ids:
            branch.append(ev)

    branch.sort(key=lambda ev: (_to_ms(ev.get("timestamp")) or 0.0, order[ev["uuid"]]))
    return branch


def _convert_qoder_session(
    header: dict[str, Any],
    events: list[dict[str, Any]],
    *,
    session_id: str,
    workspace_id: str,
    agent: str,
    default_model: str,
    raw_limit: int,
) -> dict[str, Any]:
    """把单份 Qoder transcript 转换为一个 Session（schema v1.0）。"""
    keep_raw = raw_limit > 0
    model = default_model
    last_time: Any = None
    round_no = 0
    step_no = 0
    prev_end: float | None = None
    calls: list[dict[str, Any]] = []
    pending_tools: dict[str, dict[str, Any]] = {}
    counter = 0

    def add(
        kind: str,
        name: str,
        start: float,
        summary: Any,
        status: str = "success",
        **extra: Any,
    ) -> dict[str, Any]:
        nonlocal counter
        counter += 1
        call: dict[str, Any] = {
            "_start": start,
            "_end": None,
            "_order": counter,
            "id": f"{session_id}-c{counter:02d}",
            "parentId": None,
            "round": max(round_no, 1),
            "turn": step_no or None,
            "seq": counter,
            "type": kind,
            "name": name,
            "status": status,
            "startTime": _to_iso(start),
            "summary": _one_line(summary),
        }
        for key, value in extra.items():
            if value is not None:
                call[key] = value
        calls.append(call)
        return call

    def mark_end(at: float | None) -> None:
        nonlocal prev_end
        if at is not None and (prev_end is None or at > prev_end):
            prev_end = at

    branch = _qoder_branch(events)
    index = 0
    while index < len(branch):
        ev = branch[index]
        et = ev.get("type")
        ev_ts = _to_ms(ev.get("timestamp"))
        if ev_ts is not None:
            last_time = ev_ts

        if et == "runtime-config":
            found_model = ev.get("model")
            if found_model:
                model = str(found_model)
            index += 1
            continue

        if et not in ("user", "assistant"):
            index += 1
            continue

        message = ev.get("message")
        if not isinstance(message, dict):
            index += 1
            continue
        content = message.get("content")

        if et == "user":
            index += 1
            blocks = content if isinstance(content, list) else []
            tool_results = [
                block
                for block in blocks
                if isinstance(block, dict) and block.get("type") == "tool_result"
            ]
            if tool_results:
                for block in tool_results:
                    tool_call = pending_tools.pop(str(block.get("tool_use_id") or ""), None)
                    if tool_call is None:
                        continue
                    end = ev_ts if ev_ts is not None else tool_call["_start"]
                    if end < tool_call["_start"]:
                        end = tool_call["_start"]
                    result = block.get("content")
                    result_text = _text_of(result)
                    failed = bool(_pick(block, "is_error", "isError") or False)
                    outcome = ev.get("toolUseResult")
                    if isinstance(outcome, dict):
                        exit_code = outcome.get("exitCode")
                        if (
                            isinstance(exit_code, (int, float))
                            and not isinstance(exit_code, bool)
                            and exit_code != 0
                        ):
                            failed = True
                        if outcome.get("success") is False:
                            failed = True
                    if failed:
                        tool_call["status"] = "error"
                        tool_call["error"] = _error_info(
                            result_text or "工具调用失败", "TOOL_CALL_FAILED"
                        )
                    else:
                        tool_call["status"] = "success"
                    if keep_raw:
                        existing_raw = tool_call.get("raw")
                        raw = (
                            existing_raw
                            if isinstance(existing_raw, dict)
                            else {"tool": tool_call["name"]}
                        )
                        raw["result"] = _clip(result_text if result_text else result, raw_limit)
                        tool_call["raw"] = raw
                    if result_text:
                        tool_call["preview"] = _clip(result_text, 500)
                    tool_call["_end"] = end
                    mark_end(end)
                continue
            # 只有人类真实输入开启新轮次；skill 正文等注入用的 user 条目忽略
            origin = ev.get("origin") if isinstance(ev.get("origin"), dict) else {}
            if origin.get("kind") != "human" and not ev.get("humanInput"):
                continue
            round_no += 1
            step_no = 0
            text = _text_of(content)
            start = ev_ts if ev_ts is not None else 0.0
            extra: dict[str, Any] = {}
            if text:
                extra["preview"] = _clip(text, 500)
            if keep_raw:
                clipped = _clip(message, raw_limit)
                if clipped is not None:
                    extra["raw"] = clipped
            call = add("user", "用户输入", start, text or "用户输入", **extra)
            call["_end"] = start
            mark_end(start)
            continue

        # assistant：同一 message.id 的连续条目属于同一次模型响应
        #（thinking / text / tool_use 分条写入）
        message_id = message.get("id")
        group = [ev]
        cursor = index + 1
        while cursor < len(branch):
            nxt = branch[cursor]
            if nxt.get("type") != "assistant":
                break
            nxt_message = nxt.get("message")
            if not isinstance(nxt_message, dict):
                break
            if message_id is not None and nxt_message.get("id") != message_id:
                break
            group.append(nxt)
            cursor += 1
        index = cursor

        step_no += 1
        group_model = _pick(message, "model")
        if group_model:
            model = str(group_model)
        end_ts = _to_ms(group[0].get("timestamp"))
        texts: list[str] = []
        tool_blocks: list[dict[str, Any]] = []
        usage: Any = None
        stop_reason = ""
        for item in group:
            item_message = item.get("message") if isinstance(item.get("message"), dict) else {}
            item_ts = _to_ms(item.get("timestamp"))
            if item_ts is not None:
                last_time = item_ts
                end_ts = item_ts if end_ts is None else max(end_ts, item_ts)
            item_content = item_message.get("content")
            if isinstance(item_content, list):
                for block in item_content:
                    if not isinstance(block, dict):
                        continue
                    block_type = block.get("type")
                    if block_type == "text":
                        text_piece = str(block.get("text") or "")
                        if text_piece.strip():
                            texts.append(text_piece)
                    elif block_type == "tool_use":
                        tool_blocks.append(block)
            item_usage = item_message.get("usage")
            if isinstance(item_usage, dict) and item_usage and not usage:
                usage = item_usage
            reason = item_message.get("stop_reason")
            if isinstance(reason, str) and reason:
                stop_reason = reason

        if end_ts is None:
            end_ts = prev_end if prev_end is not None else 0.0
        start = prev_end if prev_end is not None and prev_end <= end_ts else end_ts
        text = "\n".join(texts).strip()
        status = "success"
        extra = {}
        if text:
            extra["preview"] = _clip(text, 500)
        if stop_reason == "error":
            status = "error"
            extra["error"] = {
                "code": "LLM_ERROR",
                "message": _one_line(text or "模型调用失败", 200),
            }
        elif stop_reason in ("aborted", "cancelled", "interrupted"):
            status = "cancelled"
        summary_text = text
        if not summary_text:
            summary_text = "模型发起工具调用" if tool_blocks else "模型响应"
        if keep_raw:
            clipped = _clip({"model": model, "usage": usage, "message": message}, raw_limit)
            if clipped is not None:
                extra["raw"] = clipped
        token_usage = _qoder_token_usage(usage)
        if token_usage:
            extra["tokenUsage"] = token_usage
        llm = add("llm", model, start, summary_text, status=status, **extra)
        llm["_end"] = end_ts
        mark_end(end_ts)

        for block in tool_blocks:
            tool_name = str(_pick(block, "name", "toolName", "tool") or "tool")
            args = _parse_maybe_json(block.get("input"))
            call_key = str(_pick(block, "id", "callId", "toolCallId") or f"t{counter + 1}")
            tool_extra: dict[str, Any] = {}
            if keep_raw:
                tool_raw: dict[str, Any] = {"tool": tool_name}
                if args is not None:
                    tool_raw["arguments"] = _clip(args, raw_limit)
                tool_extra["raw"] = tool_raw
            tool_call = add(
                "tool",
                tool_name,
                end_ts,
                _tool_summary(tool_name, args),
                status="running",
                **tool_extra,
            )
            tool_call["parentId"] = llm["id"]
            pending_tools[call_key] = tool_call

    end_ts = last_time
    if end_ts is None:
        end_ts = max(
            (_to_ms(call["_end"]) or _to_ms(call["_start"]) or 0.0 for call in calls),
            default=0.0,
        )
    for pending in pending_tools.values():
        pending["_end"] = max(pending["_start"], end_ts)
        pending["status"] = "cancelled"
    pending_tools.clear()

    return _finalize_session(
        calls,
        session_id=session_id,
        workspace_id=workspace_id,
        title="",
        agent=agent,
        model=model,
        created=None,
        last_time=last_time,
        default_title="Qoder 会话",
    )
