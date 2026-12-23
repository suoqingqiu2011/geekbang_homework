"""Codex rollout -> schema v1.0 Session 转换。

事件映射（`~/.codex/sessions/YYYY/MM/DD/rollout-<time>-<sid>.jsonl`，纯追加日志，
按文件顺序处理）：
- 首行 `session_meta` -> 工作区（`payload.cwd`）与会话 id（`payload.session_id` / `payload.id`）；
- `turn_context`、`thread_settings_applied` -> 模型；
- `response_item` 的 `message`（role `user`，排除 `<environment_context>` 等客户端注入）->
  user 调用并开启新轮次，正文去掉桌面版附件说明前缀与 `<image>` 路径标签；
- 同一次响应的 `reasoning` / `message`（role `assistant`）/ `custom_tool_call` / `function_call`
  归并为一次 llm 调用（起点取上一条事件的结束时间，终点取组内最后一条的时间），
  `custom_tool_call` / `function_call` -> tool 调用（parentId 指向当前 llm），
  `custom_tool_call_output` / `function_call_output` -> 按 `call_id` 回填工具终点、结果与错误；
- `token_usage_record` 或 `event_msg` 的 `token_count` -> tokenUsage
  （input = `input_tokens`，已含 `cached_input_tokens`；`reasoning_output_tokens` 属于 output）；
- `event_msg` 的 `item_completed`（对 response_item 的 UI 层重复）、`world_state`、`compacted`、
  `base_instructions` 以及 base64 图片数据忽略（raw / preview 中以「[图片]」占位）。
"""

from __future__ import annotations

import hashlib
import re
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

_CODEX_INJECTED_PREFIXES = (
    "<environment_context>",
    "<user_instructions>",
    "<instructions>",
    "<permissions",
    "<collaboration_mode>",
    "<turn_aborted>",
    "<app-context>",
    "<skills_instructions>",
    "<tools>",
)
_CODEX_REQUEST_RE = re.compile(r"##\s*My request:\s*", re.IGNORECASE)
_CODEX_IMAGE_TAG_RE = re.compile(r"</?image\b[^>]*>", re.IGNORECASE)
_CODEX_DATA_URL_RE = re.compile(r"data:image/[a-z0-9.+-]+;base64,[a-z0-9+/=]+", re.IGNORECASE)
_CODEX_FAILED_OUTPUT_RE = re.compile(r"^(?:script failed|error:|command failed)", re.IGNORECASE)
_CODEX_EXIT_CODE_RE = re.compile(r"^exit code:\s*[1-9]\d*", re.MULTILINE | re.IGNORECASE)


def _is_codex_log(header: Any, events: list[dict[str, Any]]) -> bool:
    """判断是否为 Codex rollout：首行 session_meta，或带 payload 对象的 response_item 等条目。"""
    if isinstance(header, dict) and header.get("type") == "session_meta":
        return True
    if isinstance(header, dict) and header.get("type") == "session":
        return False
    for ev in events:
        if not isinstance(ev, dict):
            continue
        et = ev.get("type")
        if et in ("session_meta", "turn_context", "compacted") and isinstance(
            ev.get("payload"), dict
        ):
            return True
        if et == "response_item" and isinstance(ev.get("payload"), dict):
            return True
    return False


def _codex_cwd(header: Any, events: list[dict[str, Any]]) -> str:
    """Codex 工作区目录：session_meta.payload.cwd 优先，其次 runtime_workspace_roots
    与 turn_context.cwd。"""
    meta_payload = header.get("payload") if isinstance(header, dict) else None
    if isinstance(meta_payload, dict):
        cwd = meta_payload.get("cwd")
        if isinstance(cwd, str) and cwd.strip():
            return cwd.strip()
        roots = meta_payload.get("runtime_workspace_roots")
        if isinstance(roots, list):
            for item in roots:
                if isinstance(item, str) and item.strip():
                    return item.strip()
    for ev in events:
        if not isinstance(ev, dict) or ev.get("type") not in ("session_meta", "turn_context"):
            continue
        payload = ev.get("payload")
        if isinstance(payload, dict):
            cwd = payload.get("cwd")
            if isinstance(cwd, str) and cwd.strip():
                return cwd.strip()
    return ""


def _codex_session_id(header: Any, events: list[dict[str, Any]]) -> str:
    """从 Codex rollout 的 session_meta 取会话 id（payload.session_id 优先，其次 payload.id）。"""
    candidates: list[Any] = []
    if isinstance(header, dict):
        candidates.append(header.get("payload"))
    for ev in events:
        if isinstance(ev, dict) and ev.get("type") == "session_meta":
            candidates.append(ev.get("payload"))
    for payload in candidates:
        sid = _pick(payload, "session_id", "id")
        if isinstance(sid, str) and sid.strip():
            return sid.strip()
    return ""


def _codex_workspace_id(cwd: str) -> str:
    """按工作目录生成稳定的 Codex 工作区 id，避免不同项目的 Codex 会话合并到同一工作区。"""
    text = cwd.replace("\\", "/").rstrip("/").lower()
    if not text:
        return "ws-codex"
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return f"ws-codex-{digest}"


def _codex_token_usage(usage: Any) -> dict[str, Any] | None:
    """Codex usage：input_tokens 已含 cached_input_tokens，reasoning 属于 output_tokens，
    不重复累加。"""
    if not isinstance(usage, dict):
        return None
    prompt = _pick(usage, "input_tokens", "input")
    completion = _pick(usage, "output_tokens", "output")
    total = _pick(usage, "total_tokens", "total")
    if prompt is None and completion is None and total is None:
        return None
    input_tokens = _num(prompt or 0)
    output_tokens = _num(completion or 0)
    total_value = _num(total) if total is not None else input_tokens + output_tokens
    return {"input": input_tokens, "output": output_tokens, "total": total_value}


def _codex_is_injected_user(text: str) -> bool:
    """判断 user 消息是否为客户端注入（环境上下文、权限、skill 清单等），而非人类输入。"""
    stripped = text.strip().lower()
    return not stripped or stripped.startswith(_CODEX_INJECTED_PREFIXES)


def _codex_user_text(content: Any) -> str:
    """提取 Codex 用户消息正文：去掉桌面版附件说明前缀与 <image> 路径标签，保留 [图片] 占位。"""
    text = _text_of(content)
    match = _CODEX_REQUEST_RE.search(text)
    if match is not None:
        text = text[match.end() :]
    text = _CODEX_IMAGE_TAG_RE.sub("", text)
    return text.strip()


def _codex_redact_content(content: Any) -> Any:
    """用户消息 raw 里的图片块只保留占位，不写入 base64 数据。"""
    if not isinstance(content, list):
        return content
    blocks: list[Any] = []
    for block in content:
        if isinstance(block, dict) and block.get("type") in (
            "input_image",
            "image",
            "image_url",
        ):
            blocks.append({"type": "input_image", "image_url": "[图片]"})
        else:
            blocks.append(block)
    return blocks


def _codex_mask_images(text: str) -> str:
    """把工具输出里的 base64 图片 data URL 折叠为「[图片]」，避免 raw / preview 被编码占满。"""
    if "base64," not in text:
        return text
    return _CODEX_DATA_URL_RE.sub("[图片]", text)


def _codex_tool_summary(name: str, args: Any) -> str:
    """Codex 工具的 input 可能是自由文本代码（exec freeform）或 JSON 参数，取首行做摘要。"""
    if isinstance(args, dict):
        return _tool_summary(name, args)
    text = str(args or "").strip()
    if not text:
        return _one_line(name, 120)
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return _one_line(f"{name} {first_line}", 120)


def _codex_output_failed(text: str, payload: dict[str, Any]) -> bool:
    """判断工具输出是否失败：payload.status、退出码元数据或输出首行标记。"""
    status = str(payload.get("status") or "").lower()
    if status in ("failed", "error"):
        return True
    metadata = payload.get("metadata")
    if isinstance(metadata, dict):
        exit_code = _pick(metadata, "exit_code", "exitCode")
        if (
            isinstance(exit_code, (int, float))
            and not isinstance(exit_code, bool)
            and exit_code != 0
        ):
            return True
    stripped = (text or "").lstrip()
    return bool(
        _CODEX_FAILED_OUTPUT_RE.match(stripped) or _CODEX_EXIT_CODE_RE.search(stripped)
    )


def _convert_codex_session(
    header: dict[str, Any],
    events: list[dict[str, Any]],
    *,
    session_id: str,
    workspace_id: str,
    agent: str,
    default_model: str,
    raw_limit: int,
) -> dict[str, Any]:
    """把单份 Codex rollout 日志转换为一个 Session（schema v1.0）。"""
    keep_raw = raw_limit > 0
    model = default_model
    meta_payload = header.get("payload") if isinstance(header.get("payload"), dict) else {}
    created = _pick(meta_payload, "timestamp") or header.get("timestamp")
    last_time: Any = None
    round_no = 0
    step_no = 0
    prev_end: float | None = None
    calls: list[dict[str, Any]] = []
    pending_tools: dict[str, dict[str, Any]] = {}
    counter = 0
    current_llm: dict[str, Any] | None = None
    current_llm_closed = False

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

    def touch_llm(llm: dict[str, Any], at: float | None) -> None:
        if at is None:
            return
        last = llm.get("_last")
        if last is None or at > last:
            llm["_last"] = at

    def ensure_llm(at: float | None) -> dict[str, Any]:
        nonlocal current_llm, current_llm_closed, step_no
        if current_llm is not None and not current_llm_closed:
            return current_llm
        step_no += 1
        start = prev_end if prev_end is not None else at
        if start is None:
            start = 0.0
        if at is not None and at < start:
            start = at
        llm = add("llm", model, start, "模型响应")
        llm["_last"] = None
        llm["_has_message"] = False
        llm["_tools"] = []
        llm["_message_raw"] = None
        current_llm = llm
        current_llm_closed = False
        return llm

    def close_llm(at: float | None = None) -> None:
        nonlocal current_llm_closed
        if current_llm is None or current_llm_closed:
            return
        llm = current_llm
        end = llm.get("_last")
        if end is None:
            end = at
        if end is None:
            end = llm["_start"]
        end = max(llm["_start"], end)
        llm["_end"] = end
        if not llm["_has_message"] and llm["_tools"]:
            llm["summary"] = "模型发起工具调用"
        if keep_raw:
            llm_raw: dict[str, Any] = {"model": llm["name"]}
            if llm["_message_raw"] is not None:
                llm_raw["message"] = llm["_message_raw"]
            if llm.get("tokenUsage"):
                llm_raw["usage"] = llm["tokenUsage"]
            clipped = _clip(llm_raw, raw_limit)
            if clipped is not None:
                llm["raw"] = clipped
        for key in ("_last", "_has_message", "_tools", "_message_raw"):
            llm.pop(key, None)
        current_llm_closed = True
        mark_end(end)

    for ev in events:
        if not isinstance(ev, dict):
            continue
        et = ev.get("type")
        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
        ev_ts = _to_ms(ev.get("timestamp"))
        if ev_ts is not None:
            last_time = ev_ts

        if et == "turn_context":
            ctx_model = _pick(payload, "model")
            if ctx_model:
                model = str(ctx_model)
            continue

        if et == "token_usage_record":
            usage = _codex_token_usage(payload.get("usage"))
            record_model = _pick(payload, "model")
            if record_model:
                model = str(record_model)
                if current_llm is not None and not current_llm_closed:
                    current_llm["name"] = model
            if current_llm is not None and usage and "tokenUsage" not in current_llm:
                current_llm["tokenUsage"] = usage
            close_llm(ev_ts)
            continue

        if et == "event_msg":
            sub_type = payload.get("type")
            if sub_type == "thread_settings_applied":
                setting_model = _pick(payload.get("thread_settings"), "model")
                if setting_model:
                    model = str(setting_model)
            elif sub_type == "token_count":
                info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
                usage = _codex_token_usage(info.get("last_token_usage"))
                if usage and current_llm is not None and "tokenUsage" not in current_llm:
                    current_llm["tokenUsage"] = usage
                    close_llm(ev_ts)
            continue

        if et != "response_item":
            continue
        item_type = payload.get("type")

        if item_type == "message":
            role = payload.get("role")
            content = payload.get("content")
            if role == "user":
                if _codex_is_injected_user(_text_of(content)):
                    continue
                close_llm(ev_ts)
                round_no += 1
                step_no = 0
                cleaned = _codex_user_text(content)
                start = ev_ts if ev_ts is not None else 0.0
                extra: dict[str, Any] = {}
                if cleaned:
                    extra["preview"] = _clip(cleaned, 500)
                if keep_raw:
                    user_raw = {"role": "user", "content": _codex_redact_content(content)}
                    clipped = _clip(user_raw, raw_limit)
                    if clipped is not None:
                        extra["raw"] = clipped
                call = add("user", "用户输入", start, cleaned or "用户输入", **extra)
                call["_end"] = start
                mark_end(start)
                continue
            if role != "assistant":
                continue
            llm = ensure_llm(ev_ts)
            touch_llm(llm, ev_ts)
            text = _text_of(content).strip()
            if text:
                llm["summary"] = _one_line(text)
                llm["preview"] = _clip(text, 500)
                llm["_has_message"] = True
            if llm["_message_raw"] is None:
                llm["_message_raw"] = payload
            continue

        if item_type == "reasoning":
            touch_llm(ensure_llm(ev_ts), ev_ts)
            continue

        if item_type in ("custom_tool_call", "function_call"):
            llm = ensure_llm(ev_ts)
            touch_llm(llm, ev_ts)
            tool_name = str(_pick(payload, "name", "tool") or "tool")
            raw_args = (
                payload.get("arguments") if item_type == "function_call" else payload.get("input")
            )
            args = _parse_maybe_json(raw_args)
            call_key = str(_pick(payload, "call_id", "id") or f"t{counter + 1}")
            tool_extra: dict[str, Any] = {}
            if keep_raw:
                tool_raw: dict[str, Any] = {"tool": tool_name}
                if raw_args is not None:
                    tool_raw["arguments"] = _clip(args, raw_limit)
                tool_extra["raw"] = tool_raw
            tool_start = ev_ts if ev_ts is not None else llm["_start"]
            tool_call = add(
                "tool",
                tool_name,
                tool_start,
                _codex_tool_summary(tool_name, args),
                status="running",
                **tool_extra,
            )
            tool_call["parentId"] = llm["id"]
            llm["_tools"].append(tool_call)
            pending_tools[call_key] = tool_call
            continue

        if item_type in ("custom_tool_call_output", "function_call_output"):
            call_key = str(_pick(payload, "call_id") or "")
            tool_call = pending_tools.pop(call_key, None)
            if tool_call is None:
                continue
            end = ev_ts if ev_ts is not None else tool_call["_start"]
            if end < tool_call["_start"]:
                end = tool_call["_start"]
            result = payload.get("output")
            result_text = _codex_mask_images(_text_of(result))
            if _codex_output_failed(result_text, payload):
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
                raw["result"] = _clip(result_text or result, raw_limit)
                tool_call["raw"] = raw
            if result_text:
                tool_call["preview"] = _clip(result_text, 500)
            tool_call["_end"] = end
            mark_end(end)
            continue

    close_llm(last_time)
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
        created=created,
        last_time=last_time,
        default_title="Codex 会话",
    )
