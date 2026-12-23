"""导入校验服务：按 04-api-design.md §5.2 顺序执行后端边界校验并输出字段级明细。

依据：design/04-api-design.md §5.2（后端边界校验）、§7（错误码与错误响应）、
design/03-database-design.md §6.1（DC-01~DC-22）、design/08-security-design.md §3.2/§3.3。

职责边界（TD-06）：
- 后端仅做边界校验：JSON 可解析、顶层结构、必填字段与类型、枚举、workspaceId 引用覆盖、
  session.id 去重、status=error 时 error 必填、时间可解析与起止顺序、可选字段基础类型；
- 不执行前端业务校验（call.id 会话内唯一、seq 唯一递增、round 连续、parentId 语义与成环、
  summary 长度/换行、durationMs 与时间戳一致性等），这些由前端 validateTrajectory 负责；
- details 仅含 {path, message}，不回显用户输入原文，最多返回 50 条并在超出时于 message 注明。
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from typing import Any

from app.core.errors import DuplicateSessionIdError, InvalidJsonError, ValidationFailedError
from app.schemas.trajectory import CallStatus, CallType, SessionStatus

MAX_DETAILS = 50
_TRUNCATED_SUFFIX = f"（错误数量超过 {MAX_DETAILS} 条，仅返回前 {MAX_DETAILS} 条）"

_CALL_TYPES = {item.value for item in CallType}
_CALL_STATUSES = {item.value for item in CallStatus}
_SESSION_STATUSES = {item.value for item in SessionStatus}


def _is_number(value: Any) -> bool:
    """有限数值（排除 bool / NaN / Infinity）。"""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _is_int(value: Any) -> bool:
    """整数（排除 bool）。"""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def parse_iso_datetime(value: Any) -> datetime | None:
    """解析带时区偏移的 ISO 8601 时间；不可解析或无时区偏移返回 None。"""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def _raise_validation_error(errors: list[dict[str, str]]) -> None:
    if not errors:
        return
    message = "轨迹数据校验失败"
    if len(errors) > MAX_DETAILS:
        message = f"轨迹数据校验失败{_TRUNCATED_SUFFIX}"
    raise ValidationFailedError(message=message, details=errors[:MAX_DETAILS])


def parse_json_body(raw_body: bytes) -> dict[str, Any]:
    """步骤 2：UTF-8 解码并解析 JSON，要求顶层为对象；失败抛出 400 INVALID_JSON。"""
    if not raw_body or not raw_body.strip():
        raise InvalidJsonError(details=[{"path": "$", "message": "请求体为空，无法解析为 JSON"}])
    try:
        text = raw_body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidJsonError(
            details=[{"path": "$", "message": "请求体不是合法的 UTF-8 文本"}]
        ) from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise InvalidJsonError(
            details=[
                {
                    "path": "$",
                    "message": f"JSON 解析失败（第 {exc.lineno} 行第 {exc.colno} 列）",
                }
            ]
        ) from exc
    except RecursionError as exc:
        raise InvalidJsonError(
            details=[{"path": "$", "message": "JSON 解析失败（嵌套层级过深）"}]
        ) from exc
    if not isinstance(data, dict):
        raise InvalidJsonError(details=[{"path": "$", "message": "顶层结构必须为 JSON 对象"}])
    return data


def validate_structure(payload: dict[str, Any]) -> None:
    """步骤 3~6：顶层结构、工作区必填与唯一、会话必填字段、workspaceId 引用覆盖。

    收集该批全部字段级错误并一次性返回 422 VALIDATION_ERROR。
    """
    errors: list[dict[str, str]] = []

    if "schemaVersion" not in payload:
        errors.append({"path": "schemaVersion", "message": "缺少必填字段 schemaVersion"})
    elif not isinstance(payload.get("schemaVersion"), str) or payload["schemaVersion"] != "1.0":
        errors.append({"path": "schemaVersion", "message": 'schemaVersion 必须为 "1.0"'})

    if "generatedAt" not in payload:
        errors.append({"path": "generatedAt", "message": "缺少必填字段 generatedAt"})
    elif parse_iso_datetime(payload.get("generatedAt")) is None:
        errors.append(
            {
                "path": "generatedAt",
                "message": "generatedAt 必须为带时区偏移的 ISO 8601 时间",
            }
        )

    workspace_ids: set[str] = set()
    workspaces = payload.get("workspaces")
    if "workspaces" not in payload:
        errors.append({"path": "workspaces", "message": "缺少必填字段 workspaces"})
    elif not isinstance(workspaces, list):
        errors.append({"path": "workspaces", "message": "workspaces 必须为数组"})
    elif not workspaces:
        errors.append({"path": "workspaces", "message": "workspaces 不能为空数组"})
    else:
        for index, item in enumerate(workspaces):
            prefix = f"workspaces[{index}]"
            if not isinstance(item, dict):
                errors.append({"path": prefix, "message": "工作区必须为对象"})
                continue
            workspace_id = item.get("id")
            if not _is_non_empty_str(workspace_id):
                errors.append({"path": f"{prefix}.id", "message": "id 必须为非空字符串"})
            elif workspace_id in workspace_ids:
                errors.append({"path": f"{prefix}.id", "message": "workspace id 在请求内重复"})
            else:
                workspace_ids.add(workspace_id)
            if not _is_non_empty_str(item.get("name")):
                errors.append({"path": f"{prefix}.name", "message": "name 必须为非空字符串"})

    session_entries: list[tuple[int, dict[str, Any]]] = []
    sessions = payload.get("sessions")
    if "sessions" not in payload:
        errors.append({"path": "sessions", "message": "缺少必填字段 sessions"})
    elif not isinstance(sessions, list):
        errors.append({"path": "sessions", "message": "sessions 必须为数组"})
    elif not sessions:
        errors.append({"path": "sessions", "message": "sessions 不能为空数组"})
    else:
        for index, item in enumerate(sessions):
            prefix = f"sessions[{index}]"
            if not isinstance(item, dict):
                errors.append({"path": prefix, "message": "会话必须为对象"})
                continue
            session_entries.append((index, item))
            for field in ("id", "workspaceId", "title", "agent", "model"):
                if not _is_non_empty_str(item.get(field)):
                    errors.append(
                        {"path": f"{prefix}.{field}", "message": f"{field} 必须为非空字符串"}
                    )
            if "status" not in item:
                errors.append({"path": f"{prefix}.status", "message": "缺少必填字段 status"})
            elif not isinstance(item.get("status"), str) or item["status"] not in _SESSION_STATUSES:
                errors.append(
                    {
                        "path": f"{prefix}.status",
                        "message": "status 必须为 success/failed/cancelled/running 之一",
                    }
                )
            start_dt = None
            if "startTime" not in item:
                errors.append(
                    {"path": f"{prefix}.startTime", "message": "缺少必填字段 startTime"}
                )
            else:
                start_dt = parse_iso_datetime(item.get("startTime"))
                if start_dt is None:
                    errors.append(
                        {
                            "path": f"{prefix}.startTime",
                            "message": "startTime 必须为带时区偏移的 ISO 8601 时间",
                        }
                    )
            end_dt = None
            if "endTime" not in item:
                errors.append({"path": f"{prefix}.endTime", "message": "缺少必填字段 endTime"})
            else:
                end_dt = parse_iso_datetime(item.get("endTime"))
                if end_dt is None:
                    errors.append(
                        {
                            "path": f"{prefix}.endTime",
                            "message": "endTime 必须为带时区偏移的 ISO 8601 时间",
                        }
                    )
            if start_dt is not None and end_dt is not None and end_dt < start_dt:
                errors.append(
                    {"path": f"{prefix}.endTime", "message": "endTime 不能早于 startTime"}
                )
            if "calls" not in item:
                errors.append({"path": f"{prefix}.calls", "message": "缺少必填字段 calls"})
            elif not isinstance(item.get("calls"), list):
                errors.append({"path": f"{prefix}.calls", "message": "calls 必须为数组"})

    # 步骤 6：workspaceId 引用覆盖（允许复用已有 workspace id，但必须在本请求的 workspaces 中定义）
    for index, item in session_entries:
        workspace_id = item.get("workspaceId")
        if _is_non_empty_str(workspace_id) and workspace_id not in workspace_ids:
            errors.append(
                {
                    "path": f"sessions[{index}].workspaceId",
                    "message": "workspaceId 未在请求的 workspaces 中定义",
                }
            )

    _raise_validation_error(errors)


def find_duplicate_session_ids(
    payload: dict[str, Any],
    sample_ids: set[str],
    imported_ids: set[str],
) -> tuple[list[dict[str, str]], str | None]:
    """步骤 7：检查 session.id 与示例、已导入数据及本次请求内其他会话的重复情况。

    返回 (details, 首个冲突会话 id)。details 消息不回显请求中的其他原文内容。
    """
    details: list[dict[str, str]] = []
    seen: set[str] = set()
    first_conflict_id: str | None = None
    sessions = payload.get("sessions")
    if not isinstance(sessions, list):
        return details, first_conflict_id
    for index, item in enumerate(sessions):
        if not isinstance(item, dict):
            continue
        session_id = item.get("id")
        if not _is_non_empty_str(session_id):
            continue
        path = f"sessions[{index}].id"
        if session_id in sample_ids:
            details.append({"path": path, "message": "会话 ID 与内置示例数据重复"})
        elif session_id in imported_ids:
            details.append({"path": path, "message": "会话 ID 与已导入数据重复"})
        elif session_id in seen:
            details.append({"path": path, "message": "会话 ID 在本次请求内重复"})
        else:
            seen.add(session_id)
            continue
        if first_conflict_id is None:
            first_conflict_id = session_id
    return details, first_conflict_id


def raise_if_duplicate_sessions(
    details: list[dict[str, str]], first_conflict_id: str | None
) -> None:
    """步骤 7：存在冲突时抛出 409 DUPLICATE_SESSION_ID。"""
    if not details:
        return
    message = "会话 ID 已存在"
    if first_conflict_id:
        message = f"会话 ID 已存在：{first_conflict_id}"
    if len(details) > MAX_DETAILS:
        message = f"{message}（冲突数量超过 {MAX_DETAILS} 条，仅返回前 {MAX_DETAILS} 条）"
    raise DuplicateSessionIdError(message=message, details=details[:MAX_DETAILS])


def _validate_error_info(error: dict[str, Any], prefix: str, errors: list[dict[str, str]]) -> None:
    if not _is_non_empty_str(error.get("code")):
        errors.append({"path": f"{prefix}.code", "message": "error.code 必须为非空字符串"})
    if not _is_non_empty_str(error.get("message")):
        errors.append({"path": f"{prefix}.message", "message": "error.message 必须为非空字符串"})
    detail = error.get("detail")
    if detail is not None and not isinstance(detail, str):
        errors.append({"path": f"{prefix}.detail", "message": "error.detail 必须为字符串"})


def _validate_optional_call_fields(
    call: dict[str, Any], prefix: str, errors: list[dict[str, str]]
) -> None:
    turn_value = call.get("turn")
    if turn_value is not None and (not _is_int(turn_value) or turn_value < 1):
        errors.append({"path": f"{prefix}.turn", "message": "turn 必须为大于等于 1 的整数"})
    duration_value = call.get("durationMs")
    if duration_value is not None and (not _is_int(duration_value) or duration_value < 0):
        errors.append(
            {"path": f"{prefix}.durationMs", "message": "durationMs 必须为大于等于 0 的整数"}
        )
    preview_value = call.get("preview")
    if preview_value is not None and not isinstance(preview_value, str):
        errors.append({"path": f"{prefix}.preview", "message": "preview 必须为字符串"})
    raw_value = call.get("raw")
    if raw_value is not None and not isinstance(raw_value, (dict, str)):
        errors.append({"path": f"{prefix}.raw", "message": "raw 必须为对象或字符串"})

    token_usage = call.get("tokenUsage")
    if token_usage is not None:
        if not isinstance(token_usage, dict):
            errors.append({"path": f"{prefix}.tokenUsage", "message": "tokenUsage 必须为对象"})
        else:
            total = token_usage.get("total")
            if not _is_number(total) or total < 0:
                errors.append(
                    {
                        "path": f"{prefix}.tokenUsage.total",
                        "message": "tokenUsage.total 必须为大于等于 0 的数字",
                    }
                )
            for key in ("input", "output"):
                value = token_usage.get(key)
                if value is not None and (not _is_number(value) or value < 0):
                    errors.append(
                        {
                            "path": f"{prefix}.tokenUsage.{key}",
                            "message": f"tokenUsage.{key} 必须为大于等于 0 的数字",
                        }
                    )

    timing = call.get("timing")
    if timing is not None:
        if not isinstance(timing, dict):
            errors.append({"path": f"{prefix}.timing", "message": "timing 必须为对象"})
        else:
            for key in ("timeToFirstTokenMs", "generationMs", "throughputTokPerSec"):
                value = timing.get(key)
                if value is not None and (not _is_number(value) or value < 0):
                    errors.append(
                        {
                            "path": f"{prefix}.timing.{key}",
                            "message": f"timing.{key} 必须为大于等于 0 的数字",
                        }
                    )


def _validate_call(call: dict[str, Any], prefix: str, errors: list[dict[str, str]]) -> None:
    if not _is_non_empty_str(call.get("id")):
        errors.append({"path": f"{prefix}.id", "message": "id 必须为非空字符串"})
    if "parentId" not in call:
        errors.append({"path": f"{prefix}.parentId", "message": "缺少必填字段 parentId"})
    else:
        parent_id = call.get("parentId")
        if parent_id is not None and not isinstance(parent_id, str):
            errors.append(
                {"path": f"{prefix}.parentId", "message": "parentId 必须为字符串或 null"}
            )
    round_value = call.get("round")
    if not _is_int(round_value) or round_value < 1:
        errors.append({"path": f"{prefix}.round", "message": "round 必须为大于等于 1 的整数"})
    seq_value = call.get("seq")
    if not _is_int(seq_value) or seq_value < 1:
        errors.append({"path": f"{prefix}.seq", "message": "seq 必须为正整数"})
    if not _is_non_empty_str(call.get("name")):
        errors.append({"path": f"{prefix}.name", "message": "name 必须为非空字符串"})
    if not _is_non_empty_str(call.get("summary")):
        errors.append({"path": f"{prefix}.summary", "message": "summary 必须为非空字符串"})

    if "type" not in call:
        errors.append({"path": f"{prefix}.type", "message": "缺少必填字段 type"})
    else:
        type_value = call.get("type")
        if not isinstance(type_value, str) or type_value not in _CALL_TYPES:
            errors.append(
                {"path": f"{prefix}.type", "message": "type 必须为 user/llm/tool/system 之一"}
            )
    if "status" not in call:
        errors.append({"path": f"{prefix}.status", "message": "缺少必填字段 status"})
    else:
        status_value = call.get("status")
        if not isinstance(status_value, str) or status_value not in _CALL_STATUSES:
            errors.append(
                {
                    "path": f"{prefix}.status",
                    "message": "status 必须为 success/error/cancelled/running 之一",
                }
            )

    if "startTime" not in call:
        errors.append({"path": f"{prefix}.startTime", "message": "缺少必填字段 startTime"})
    elif not isinstance(call.get("startTime"), str):
        errors.append({"path": f"{prefix}.startTime", "message": "startTime 必须为字符串"})

    # 错误信息：status=error 时必填；非 error 状态若提供则校验基础结构
    error_value = call.get("error")
    if call.get("status") == "error":
        if not isinstance(error_value, dict):
            errors.append(
                {
                    "path": f"{prefix}.error",
                    "message": "status 为 error 时必须提供 error 对象",
                }
            )
        else:
            _validate_error_info(error_value, f"{prefix}.error", errors)
    elif error_value is not None:
        if not isinstance(error_value, dict):
            errors.append({"path": f"{prefix}.error", "message": "error 必须为对象"})
        else:
            _validate_error_info(error_value, f"{prefix}.error", errors)

    # 时间可解析与起止顺序
    start_raw = call.get("startTime")
    start_dt = parse_iso_datetime(start_raw) if isinstance(start_raw, str) else None
    if isinstance(start_raw, str) and start_dt is None:
        errors.append(
            {
                "path": f"{prefix}.startTime",
                "message": "startTime 必须为带时区偏移的 ISO 8601 时间",
            }
        )
    end_dt = None
    end_raw = call.get("endTime")
    if end_raw is not None:
        end_dt = parse_iso_datetime(end_raw)
        if end_dt is None:
            errors.append(
                {
                    "path": f"{prefix}.endTime",
                    "message": "endTime 必须为带时区偏移的 ISO 8601 时间",
                }
            )
    if start_dt is not None and end_dt is not None and end_dt < start_dt:
        errors.append({"path": f"{prefix}.endTime", "message": "endTime 不能早于 startTime"})

    _validate_optional_call_fields(call, prefix, errors)


def _validate_session_optional_fields(
    session: dict[str, Any], prefix: str, errors: list[dict[str, str]]
) -> None:
    total_duration = session.get("totalDurationMs")
    if total_duration is not None and (not _is_int(total_duration) or total_duration < 0):
        errors.append(
            {
                "path": f"{prefix}.totalDurationMs",
                "message": "totalDurationMs 必须为大于等于 0 的整数",
            }
        )
    rounds = session.get("rounds")
    if rounds is None:
        return
    if not isinstance(rounds, list):
        errors.append({"path": f"{prefix}.rounds", "message": "rounds 必须为数组"})
        return
    for index, item in enumerate(rounds):
        round_prefix = f"{prefix}.rounds[{index}]"
        if not isinstance(item, dict):
            errors.append({"path": round_prefix, "message": "轮次必须为对象"})
            continue
        round_value = item.get("round")
        if not _is_int(round_value) or round_value < 1:
            errors.append(
                {
                    "path": f"{round_prefix}.round",
                    "message": "round 必须为大于等于 1 的整数",
                }
            )
        title = item.get("title")
        if title is not None and not isinstance(title, str):
            errors.append({"path": f"{round_prefix}.title", "message": "title 必须为字符串"})
        start_dt = None
        if item.get("startTime") is not None:
            start_dt = parse_iso_datetime(item.get("startTime"))
            if start_dt is None:
                errors.append(
                    {
                        "path": f"{round_prefix}.startTime",
                        "message": "startTime 必须为带时区偏移的 ISO 8601 时间",
                    }
                )
        end_dt = None
        if item.get("endTime") is not None:
            end_dt = parse_iso_datetime(item.get("endTime"))
            if end_dt is None:
                errors.append(
                    {
                        "path": f"{round_prefix}.endTime",
                        "message": "endTime 必须为带时区偏移的 ISO 8601 时间",
                    }
                )
        if start_dt is not None and end_dt is not None and end_dt < start_dt:
            errors.append(
                {"path": f"{round_prefix}.endTime", "message": "endTime 不能早于 startTime"}
            )
        call_ids = item.get("callIds")
        if call_ids is not None and (
            not isinstance(call_ids, list)
            or not all(isinstance(call_id, str) for call_id in call_ids)
        ):
            errors.append(
                {"path": f"{round_prefix}.callIds", "message": "callIds 必须为字符串数组"}
            )


def validate_calls(payload: dict[str, Any]) -> None:
    """步骤 8~12：调用列表非空与必填字段、枚举、error 必填、时间、可选字段基础类型。

    收集该批全部字段级错误并一次性返回 422 VALIDATION_ERROR。
    """
    errors: list[dict[str, str]] = []
    sessions = payload.get("sessions")
    if not isinstance(sessions, list):
        return
    for session_index, session in enumerate(sessions):
        if not isinstance(session, dict):
            continue
        session_prefix = f"sessions[{session_index}]"
        _validate_session_optional_fields(session, session_prefix, errors)
        calls = session.get("calls")
        if not isinstance(calls, list):
            continue
        if not calls:
            errors.append({"path": f"{session_prefix}.calls", "message": "calls 不能为空数组"})
            continue
        for call_index, call in enumerate(calls):
            call_prefix = f"{session_prefix}.calls[{call_index}]"
            if not isinstance(call, dict):
                errors.append({"path": call_prefix, "message": "调用必须为对象"})
                continue
            _validate_call(call, call_prefix, errors)
    _raise_validation_error(errors)
