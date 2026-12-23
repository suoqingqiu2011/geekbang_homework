"""Pi v3 会话日志 -> schema v1.0 Session 转换。

事件映射（首行 `version: 3` + ISO `timestamp`，按 `id`/`parentId` 取当前活动分支）：
- `message`（role `user`）-> user 调用并开启新轮次；
- `message`（role `assistant`）-> llm 调用（`message.timestamp` 为请求起点，
  条目 `timestamp` 为终点），`content` 中的 `toolCall` 块 -> tool 调用（parentId 指向当前 llm）；
- `message`（role `toolResult`）-> 按 `toolCallId` 回填工具终点、结果与错误；
- `model_change` -> 模型；`session_info` -> 标题；`usage` -> tokenUsage；
- `system` 消息、`thinking` 块、`thinking_level_change`、`compaction`、`branch_summary` 等忽略。
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from app.services.converters.common import (
    _clip,
    _error_info,
    _finalize_session,
    _has_tool_call_block,
    _num,
    _one_line,
    _parse_maybe_json,
    _pick,
    _text_of,
    _to_iso,
    _to_ms,
    _tool_summary,
)

_PI_ROLES = {"system", "user", "assistant", "toolResult"}
_PI_HTTP_ERROR_RE = re.compile(r"^(\d{3})\b")


def _pi_token_usage(usage: Any) -> dict[str, Any] | None:
    """Pi usage：total = input + output + cacheRead + cacheWrite；reasoning 已含在 output。"""
    if not isinstance(usage, dict) or not usage:
        return None
    keys = ("input", "output", "cacheRead", "cacheWrite", "totalTokens", "total")
    if not any(usage.get(key) is not None for key in keys):
        return None
    input_tokens = (
        _num(usage.get("input") or 0)
        + _num(usage.get("cacheRead") or 0)
        + _num(usage.get("cacheWrite") or 0)
    )
    output_tokens = _num(usage.get("output") or 0)
    total = _pick(usage, "totalTokens", "total")
    total_value = _num(total) if total is not None else input_tokens + output_tokens
    return {"input": input_tokens, "output": output_tokens, "total": total_value}


def _pi_error_info(message: Any) -> dict[str, str]:
    """Pi assistant 的 errorMessage（如 `403 {"error":...}`）转为 error 对象。"""
    text = str(message or "").strip()
    match = _PI_HTTP_ERROR_RE.match(text)
    code = f"HTTP_{match.group(1)}" if match else "LLM_ERROR"
    return {"code": code, "message": _one_line(text or "模型调用失败", 200)}


def _pi_workspace_id(cwd: str) -> str:
    """按项目目录生成稳定的 Pi 工作区 id，避免不同项目的 Pi 会话合并到同一工作区。"""
    text = cwd.replace("\\", "/").rstrip("/").lower()
    if not text:
        return "ws-pi"
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return f"ws-pi-{digest}"


def _is_pi_log(header: Any, events: list[dict[str, Any]]) -> bool:
    """判断是否为 Pi（v3）会话日志：ISO timestamp 会话头 + message/model_change 事件。"""
    if not isinstance(header, dict) or header.get("type") != "session":
        return False
    if "createdAt" in header:
        return False
    if header.get("version") == 3 and "timestamp" in header:
        return True
    for ev in events:
        if not isinstance(ev, dict):
            continue
        et = ev.get("type")
        if et in ("model_change", "thinking_level_change"):
            return True
        if et == "message":
            message = ev.get("message")
            if isinstance(message, dict) and message.get("role") in _PI_ROLES:
                return True
    return False


def _pi_branch(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按 Pi 会话树的 id/parentId 取当前活动分支（从最后一条记录回溯到根）。"""
    entries = [ev for ev in events if isinstance(ev, dict)]
    by_id = {
        ev["id"]: ev for ev in entries if isinstance(ev.get("id"), str) and ev.get("id")
    }
    if not by_id:
        return entries
    leaf = next((ev for ev in reversed(entries) if ev.get("id") in by_id), None)
    if leaf is None:
        return entries
    chain: list[dict[str, Any]] = []
    seen: set[str] = set()
    current: dict[str, Any] | None = leaf
    while current is not None:
        entry_id = current.get("id")
        if not isinstance(entry_id, str) or entry_id in seen:
            break
        seen.add(entry_id)
        chain.append(current)
        parent_id = current.get("parentId")
        current = by_id.get(parent_id) if isinstance(parent_id, str) else None
    chain.reverse()
    return chain


def _convert_pi_session(
    header: dict[str, Any],
    events: list[dict[str, Any]],
    *,
    session_id: str,
    workspace_id: str,
    agent: str,
    default_model: str,
    raw_limit: int,
) -> dict[str, Any]:
    """把单份 Pi v3 会话日志转换为一个 Session（schema v1.0）。"""
    keep_raw = raw_limit > 0
    model = default_model
    title = ""
    created = header.get("timestamp")
    last_time: Any = None
    round_no = 0
    step_no = 0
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

    for ev in _pi_branch(events):
        et = ev.get("type")
        ev_ts = _to_ms(ev.get("timestamp"))
        if ev_ts is not None:
            last_time = ev_ts
        if et == "model_change":
            model_id = _pick(ev, "modelId", "model")
            if model_id:
                model = str(model_id)
            continue
        if et == "session_info":
            name = _pick(ev, "name", "title")
            if isinstance(name, str) and name.strip():
                title = name.strip()
            continue
        if et != "message":
            continue
        message = ev.get("message")
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        msg_ts = _to_ms(message.get("timestamp"))
        if role == "user":
            round_no += 1
            step_no = 0
            text = _text_of(message.get("content"))
            start = msg_ts if msg_ts is not None else (ev_ts if ev_ts is not None else 0.0)
            end = ev_ts if ev_ts is not None and ev_ts >= start else start
            extra: dict[str, Any] = {}
            if text:
                extra["preview"] = _clip(text, 500)
            if keep_raw:
                clipped = _clip(message, raw_limit)
                if clipped is not None:
                    extra["raw"] = clipped
            call = add("user", "用户输入", start, text or "用户输入", **extra)
            call["_end"] = end
        elif role == "assistant":
            step_no += 1
            msg_model = _pick(message, "model", "responseModel")
            if msg_model:
                model = str(msg_model)
            start = msg_ts if msg_ts is not None else (ev_ts if ev_ts is not None else 0.0)
            duration_ms = float(_num(message.get("durationMs") or 0))
            if ev_ts is not None and ev_ts > start:
                end = ev_ts
            elif duration_ms > 0:
                end = start + duration_ms
            else:
                end = start
            content = message.get("content")
            text = _text_of(content)
            usage = message.get("usage")
            stop_reason = str(_pick(message, "stopReason", "rawStopReason") or "").lower()
            error_message = str(message.get("errorMessage") or "").strip()
            extra = {}
            if text:
                extra["preview"] = _clip(text, 500)
            if keep_raw:
                clipped = _clip({"model": model, "usage": usage, "message": message}, raw_limit)
                if clipped is not None:
                    extra["raw"] = clipped
            token_usage = _pi_token_usage(usage)
            if token_usage:
                extra["tokenUsage"] = token_usage
            if stop_reason == "error":
                status = "error"
                summary_text = text or error_message or "模型响应失败"
                extra["error"] = _pi_error_info(error_message or "模型调用失败")
            elif stop_reason == "aborted":
                status = "cancelled"
                summary_text = text or error_message or "模型调用已取消"
            else:
                status = "success"
                summary_text = text
                if not summary_text and _has_tool_call_block(message):
                    summary_text = "模型发起工具调用"
                summary_text = summary_text or "模型响应"
            llm = add("llm", model, start, summary_text, status=status, **extra)
            llm["_end"] = end
            blocks = content if isinstance(content, list) else []
            for block in blocks:
                if not (isinstance(block, dict) and block.get("type") == "toolCall"):
                    continue
                tool_name = str(_pick(block, "name", "toolName", "tool") or "tool")
                args = _parse_maybe_json(block.get("arguments"))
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
                    end,
                    _tool_summary(tool_name, args),
                    status="running",
                    **tool_extra,
                )
                tool_call["parentId"] = llm["id"]
                pending_tools[call_key] = tool_call
        elif role == "toolResult":
            call_key = str(_pick(message, "toolCallId", "callId") or "")
            tool_call = pending_tools.pop(call_key, None)
            if tool_call is None:
                continue
            end = ev_ts if ev_ts is not None else msg_ts
            if end is None or end < tool_call["_start"]:
                end = tool_call["_start"]
            result = message.get("content")
            result_text = _text_of(result)
            failed = bool(_pick(message, "isError", "is_error", "failed") or False)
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
                raw["result"] = _clip(result, raw_limit)
                tool_call["raw"] = raw
            if result_text:
                tool_call["preview"] = _clip(result_text, 500)
            tool_call["_end"] = end

    end_ts = last_time
    if end_ts is None:
        end_ts = max(
            (_to_ms(call["_end"]) or _to_ms(call["_start"]) or 0.0 for call in calls),
            default=0.0,
        )
    for pending in pending_tools.values():
        pending["_end"] = end_ts
        pending["status"] = "cancelled"
    pending_tools.clear()

    return _finalize_session(
        calls,
        session_id=session_id,
        workspace_id=workspace_id,
        title=title,
        agent=agent,
        model=model,
        created=created,
        last_time=last_time,
        default_title="Pi 会话",
    )
