"""DeepSeek Harness 会话日志 -> schema v1.0 Session 转换。

事件映射：
- `turn/start` -> 轮次（round）；`user/message`（`data.source.kind == "user"`）-> user 调用；
- `step/start` -> llm 调用起点；`assistant/chunk` -> 首字时间；
  `assistant/message` -> llm 终点与 tokenUsage；
- `assistant/attempt` -> 失败的 llm 调用；`tool/call` -> tool 调用（parentId 指向当前 llm）；
- `tool/result` -> 回填终点、结果与错误；`session/title` -> 标题；`request/header` -> 模型；
- 其余事件（`sandbox/mode`、`permission/preset`、`approval/policy`、`session/end-seed` 等）忽略。
"""

from __future__ import annotations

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


def _token_usage(usage: Any) -> dict[str, Any] | None:
    """tokenUsage：inputTokens 已是未缓存 prompt；reasoningTokens 属于 outputTokens，不重复累加。"""
    if not isinstance(usage, dict) or not usage:
        return None
    prompt = _pick(usage, "inputTokens", "promptTokens", "input", "prompt_tokens")
    completion = _pick(usage, "outputTokens", "completionTokens", "output", "completion_tokens")
    total = _pick(usage, "totalTokens", "total", "total_tokens")
    if total is None and prompt is not None and completion is not None:
        total = float(prompt) + float(completion)
    if total is None:
        return None
    result: dict[str, Any] = {"total": _num(total)}
    if prompt is not None:
        result["input"] = _num(prompt)
    if completion is not None:
        result["output"] = _num(completion)
    return result


def _convert_session(
    header: dict[str, Any],
    events: list[dict[str, Any]],
    *,
    session_id: str,
    workspace_id: str,
    agent: str,
    default_model: str,
    raw_limit: int,
) -> dict[str, Any]:
    """把单份日志的会话头与事件流转换为一个 Session（schema v1.0）。"""
    keep_raw = raw_limit > 0
    title = ""
    model = default_model
    created = _pick(header, "createdAt", "time", "at")
    last_time: Any = created
    fallback_start: Any = created
    turn_no = 0
    step_no = 0
    turn_start_at: Any = None
    current_llm: dict[str, Any] | None = None
    pending_tools: dict[str, dict[str, Any]] = {}
    chunk_text: list[str] = []
    chunk_usage: dict[str, Any] = {}
    first_chunk: Any = None
    calls: list[dict[str, Any]] = []
    counter = 0

    def touch(ts: Any) -> None:
        nonlocal last_time, fallback_start
        if ts is None:
            return
        if fallback_start is None:
            fallback_start = ts
        last_time = ts

    def add(
        kind: str,
        name: str,
        start: Any,
        summary: Any,
        status: str = "success",
        **extra: Any,
    ) -> dict[str, Any]:
        nonlocal counter
        counter += 1
        if start is None:
            start = fallback_start if fallback_start is not None else 0
        call: dict[str, Any] = {
            "_start": start,
            "_end": None,
            "_order": counter,
            "id": f"{session_id}-c{counter:02d}",
            "parentId": None,
            "round": max(turn_no, 1),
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

    def close(call: dict[str, Any], at: Any, status: str | None = None) -> None:
        if at is None:
            at = last_time if last_time is not None else call.get("_start")
        call["_end"] = at
        if status:
            call["status"] = status

    for ev in events:
        et = ev.get("type")
        at = _pick(ev, "time", "at", "timestamp")
        data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        # session/end-seed 是会话重新打开/恢复时写入的标记，时间可能远晚于真实活动，不参与计时
        if et == "session/end-seed":
            continue
        touch(at)

        if et == "session/title":
            value = _pick(data, "title", "text")
            if value:
                title = str(value)
        elif et == "request/header":
            hdr = data.get("header") if isinstance(data.get("header"), dict) else data
            cfg = hdr.get("config") if isinstance(hdr.get("config"), dict) else {}
            found_model = _pick(cfg, "model") or _pick(hdr, "model") or _pick(data, "model")
            if found_model:
                model = str(found_model)
        elif et == "turn/start":
            turn_no += 1
            step_no = 0
            turn_start_at = at
            current_llm = None
            first_chunk = None
            chunk_text.clear()
            chunk_usage = {}
        elif et == "user/message":
            source = data.get("source") if isinstance(data.get("source"), dict) else {}
            kind = _pick(source, "kind", "type")
            if kind in (None, "user", "human"):
                text = _text_of(_pick(data, "message", "content", "text") or data)
                extra: dict[str, Any] = {}
                if text:
                    extra["preview"] = _clip(text, 500)
                if source and keep_raw:
                    extra["raw"] = {"source": source}
                # 每轮第一条用户输入以 turn/start 作为起点，保证「用户输入」排在模型调用之前
                start_at = at
                is_first_user = turn_no > 0 and not any(
                    call["round"] == turn_no and call["type"] == "user" for call in calls
                )
                if is_first_user and turn_start_at is not None:
                    try:
                        if at is None or float(turn_start_at) <= float(at):
                            start_at = turn_start_at
                    except (TypeError, ValueError):
                        start_at = at
                call = add("user", "用户输入", start_at, text, **extra)
                call["_end"] = at if at is not None else start_at
        elif et == "step/start":
            step_no += 1
            first_chunk = None
            chunk_text.clear()
            chunk_usage = {}
            current_llm = add("llm", model, at, "模型响应中", status="running")
        elif et == "assistant/chunk":
            if first_chunk is None:
                first_chunk = at
            chunk = data.get("chunk") if isinstance(data.get("chunk"), dict) else data
            chunk_type = str(_pick(chunk, "type") or "")
            if chunk_type == "usage":
                chunk_usage = chunk.get("usage") if isinstance(chunk.get("usage"), dict) else chunk
            elif chunk_type in ("text", "text-delta", "content", "output_text"):
                chunk_text.append(_text_of(chunk))
        elif et == "assistant/message":
            message = _pick(data, "message", "content", "text")
            text = _text_of(message)
            if not text and chunk_text:
                text = "".join(chunk_text)
            if isinstance(message, dict):
                source = message.get("source") if isinstance(message.get("source"), dict) else {}
                source_model = _pick(source, "model")
                if source_model:
                    model = str(source_model)
            usage = (
                data.get("usage")
                or (message.get("usage") if isinstance(message, dict) else None)
                or chunk_usage
            )
            llm = current_llm
            if llm is None or llm.get("status") != "running":
                llm = add("llm", model, at, "模型响应", status="running")
                current_llm = llm
            llm["name"] = model
            summary_text = text
            if not summary_text and _has_tool_call_block(message):
                summary_text = "模型发起工具调用"
            llm["summary"] = _one_line(summary_text or "模型响应")
            if text:
                llm["preview"] = _clip(text, 500)
            if keep_raw:
                clipped = _clip({"model": model, "usage": usage, "message": message}, raw_limit)
                if clipped is not None:
                    llm["raw"] = clipped
            token_usage = _token_usage(usage)
            if token_usage:
                llm["tokenUsage"] = token_usage
            if first_chunk is not None and llm.get("_start") is not None:
                ttft = max(0, int(round(float(first_chunk) - float(llm["_start"]))))
                llm["timing"] = {"timeToFirstTokenMs": ttft}
            close(llm, at, "success")
        elif et == "assistant/attempt":
            err = _pick(data, "error", "message", "reason") or "模型尝试失败"
            message_text = _pick(err, "message") if isinstance(err, dict) else err
            call = add(
                "llm",
                model,
                at,
                message_text,
                status="error",
                error=_error_info(err, "LLM_ATTEMPT_FAILED"),
            )
            call["_end"] = at
        elif et == "tool/call":
            tool_name = str(_pick(data, "toolName", "name", "tool") or "tool")
            args = _parse_maybe_json(_pick(data, "arguments", "args", "input", "params"))
            call_id = str(_pick(data, "callId", "toolCallId", "id") or f"t{counter + 1}")
            extra = {}
            if keep_raw:
                extra["raw"] = (
                    {"tool": tool_name, "arguments": _clip(args, raw_limit)}
                    if args is not None
                    else {"tool": tool_name}
                )
            call = add(
                "tool",
                tool_name,
                at,
                _tool_summary(tool_name, args),
                status="running",
                **extra,
            )
            call["parentId"] = current_llm["id"] if current_llm else None
            pending_tools[call_id] = call
        elif et == "tool/result":
            message = data.get("message") if isinstance(data.get("message"), dict) else {}
            message_source = (
                message.get("source") if isinstance(message.get("source"), dict) else {}
            )
            call_id = str(
                _pick(data, "callId", "toolCallId")
                or _pick(message, "toolCallId", "callId")
                or _pick(message_source, "callId")
                or ""
            )
            call = pending_tools.pop(call_id, None)
            if call is None:
                continue
            result = (
                _pick(data, "result", "output")
                or _pick(message, "content", "output", "text")
                or _pick(data, "content")
            )
            err = _pick(data, "error") or _pick(message, "error")
            failed = bool(
                _pick(data, "isError", "is_error", "failed")
                or _pick(message, "isError", "is_error")
                or False
            )
            if err or failed:
                call["status"] = "error"
                call["error"] = _error_info(err or result, "TOOL_CALL_FAILED")
            else:
                call["status"] = "success"
            if keep_raw:
                existing_raw = call.get("raw")
                raw = existing_raw if isinstance(existing_raw, dict) else {"tool": call["name"]}
                raw["result"] = _clip(_parse_maybe_json(result), raw_limit)
                call["raw"] = raw
            result_text = _text_of(result)
            if result_text:
                call["preview"] = _clip(result_text, 500)
            close(call, at)
        elif et == "step/end":
            if current_llm is not None and current_llm.get("status") == "running":
                if current_llm.get("summary") == "模型响应中":
                    current_llm["summary"] = _one_line("".join(chunk_text) or "模型响应结束")
                close(current_llm, at, "success")
        elif et == "turn/end":
            if current_llm is not None and current_llm.get("status") == "running":
                close(current_llm, at, "success")

    end_ts = _to_ms(last_time)
    if end_ts is None:
        end_ts = _to_ms(fallback_start)
    if end_ts is None:
        end_ts = 0.0
    for pending in pending_tools.values():
        close(pending, end_ts, "cancelled")
    pending_tools.clear()
    if current_llm is not None and current_llm.get("status") == "running":
        close(current_llm, end_ts, "success")

    return _finalize_session(
        calls,
        session_id=session_id,
        workspace_id=workspace_id,
        title=title,
        agent=agent,
        model=model,
        created=created,
        last_time=last_time,
        fallback_start=fallback_start,
        default_title="DeepSeek Harness 会话",
    )
