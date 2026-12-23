"""会话日志转换流水线：解压/解析 -> 识别日志格式（DSH / Pi v3 / Qoder / Codex）-> 组装数据集。

输入形态：
- `.zip`：DSH 导出的会话日志压缩包（Download session log / `/export`），自动解压并定位会话日志；
- `.jsonl`：未压缩的会话日志，跳过解压直接转换（支持 DSH、Pi v3、Qoder、Codex 四种 JSONL）；
- `.jsonl.zstd` / `.jsonl.zst`：zstd 压缩（可能为多帧拼接）的会话日志，解码后转换。

约束：转换结果为 schema v1.0 结构（camelCase），不写入 API 派生字段 `source`。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import PurePosixPath
from typing import Any

from app.core.errors import ConversionFailedError
from app.services.converters.codex import (
    _codex_cwd,
    _codex_session_id,
    _codex_workspace_id,
    _convert_codex_session,
    _is_codex_log,
)
from app.services.converters.common import (
    DEFAULT_RAW_LIMIT,
    TZ,
    _dir_name,
    _extract_zip_logs,
    _is_zip,
    _parse_log,
    _pick,
    _to_iso,
    _unique_session_id,
)
from app.services.converters.dsh import _convert_session
from app.services.converters.pi import _convert_pi_session, _is_pi_log, _pi_workspace_id
from app.services.converters.qoder import (
    _convert_qoder_session,
    _is_qoder_log,
    _qoder_cwd,
    _qoder_session_id,
    _qoder_workspace_id,
)


def convert_bytes(
    raw: bytes,
    filename: str = "",
    *,
    existing_session_ids: set[str] | frozenset[str] | None = None,
    session_id: str | None = None,
    workspace_id: str | None = None,
    workspace_name: str | None = None,
    agent: str = "deepseek-harness",
    default_model: str = "deepseek-chat",
    raw_limit: int = DEFAULT_RAW_LIMIT,
) -> dict[str, Any]:
    """把上传的会话日志（DSH zip / jsonl / jsonl.zstd，或 Pi v3 / Qoder / Codex jsonl）
    转为 schema v1.0。"""
    name = (filename or "").strip()
    entries = _extract_zip_logs(raw) if _is_zip(name, raw) else [(name or "session.jsonl", raw)]

    parsed: list[tuple[str, dict[str, Any], list[dict[str, Any]]]] = []
    for label, data in entries:
        header, events = _parse_log(data)
        if not header and not events:
            continue
        parsed.append((label, header, events))
    if not parsed:
        raise ConversionFailedError(
            message="未解析到可识别的会话事件",
            details=[
                {
                    "path": "$",
                    "message": (
                        "请确认文件为 DeepSeek Harness 导出的 session*.jsonl[.zstd] / ZIP，"
                        "或 Pi v3 / Qoder / Codex 的 .jsonl 会话日志"
                    ),
                }
            ],
        )

    used = set(existing_session_ids or ())
    first_is_pi = _is_pi_log(parsed[0][1], parsed[0][2])
    first_is_qoder = _is_qoder_log(parsed[0][1], parsed[0][2])
    first_is_codex = _is_codex_log(parsed[0][1], parsed[0][2])
    first_cwd = str(_pick(parsed[0][1], "cwd", "workdir") or "")
    if first_is_qoder:
        first_cwd = _qoder_cwd(parsed[0][2]) or first_cwd
    if first_is_codex:
        first_cwd = _codex_cwd(parsed[0][1], parsed[0][2]) or first_cwd
    if first_is_pi:
        default_ws_name = "Pi 会话"
    elif first_is_qoder:
        default_ws_name = "Qoder 会话"
    elif first_is_codex:
        default_ws_name = "Codex 会话"
    else:
        default_ws_name = "DeepSeek Harness 会话"
    ws_name = workspace_name or _dir_name(first_cwd) or default_ws_name

    workspaces: list[dict[str, Any]] = []
    sessions: list[dict[str, Any]] = []
    for index, (label, header, events) in enumerate(parsed):
        is_pi = _is_pi_log(header, events)
        is_qoder = _is_qoder_log(header, events)
        is_codex = _is_codex_log(header, events)
        session_cwd = str(_pick(header, "cwd", "workdir") or "")
        if is_qoder:
            session_cwd = _qoder_cwd(events) or session_cwd
        if is_codex:
            session_cwd = _codex_cwd(header, events) or session_cwd
        session_cwd = session_cwd or first_cwd
        if workspace_id:
            session_ws_id = workspace_id
            session_ws_name = ws_name
        elif is_pi:
            session_ws_id = _pi_workspace_id(session_cwd)
            session_ws_name = workspace_name or _dir_name(session_cwd) or "Pi 会话"
        elif is_qoder:
            session_ws_id = _qoder_workspace_id(session_cwd)
            session_ws_name = workspace_name or _dir_name(session_cwd) or "Qoder 会话"
        elif is_codex:
            session_ws_id = _codex_workspace_id(session_cwd)
            session_ws_name = workspace_name or _dir_name(session_cwd) or "Codex 会话"
        else:
            session_ws_id = "ws-dsh"
            session_ws_name = ws_name
        if not any(item["id"] == session_ws_id for item in workspaces):
            workspaces.append({"id": session_ws_id, "name": session_ws_name})

        normalized_label = label.replace("\\", "/")
        header_id = _pick(header, "id", "sessionId")
        if is_qoder and not header_id:
            header_id = _qoder_session_id(events) or None
        if is_codex and not header_id:
            header_id = _codex_session_id(header, events) or None
        label_path = PurePosixPath(normalized_label)
        fallback_id = label_path.parent.name or label_path.stem
        if session_id and len(parsed) == 1:
            base_id = session_id
        else:
            base_id = str(header_id or fallback_id or f"session-{index + 1}")
        unique_id = _unique_session_id(base_id, used)
        used.add(unique_id)
        if is_pi:
            sessions.append(
                _convert_pi_session(
                    header,
                    events,
                    session_id=unique_id,
                    workspace_id=session_ws_id,
                    agent="pi",
                    default_model=default_model,
                    raw_limit=raw_limit,
                )
            )
        elif is_qoder:
            sessions.append(
                _convert_qoder_session(
                    header,
                    events,
                    session_id=unique_id,
                    workspace_id=session_ws_id,
                    agent="qoder",
                    default_model=default_model,
                    raw_limit=raw_limit,
                )
            )
        elif is_codex:
            sessions.append(
                _convert_codex_session(
                    header,
                    events,
                    session_id=unique_id,
                    workspace_id=session_ws_id,
                    agent="codex",
                    default_model=default_model,
                    raw_limit=raw_limit,
                )
            )
        else:
            sessions.append(
                _convert_session(
                    header,
                    events,
                    session_id=unique_id,
                    workspace_id=session_ws_id,
                    agent=agent,
                    default_model=default_model,
                    raw_limit=raw_limit,
                )
            )

    return {
        "schemaVersion": "1.0",
        "generatedAt": _to_iso(datetime.now(TZ).timestamp() * 1000),
        "workspaces": workspaces,
        "sessions": sessions,
    }
