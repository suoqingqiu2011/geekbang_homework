"""会话日志转换公共工具：时间/文本/错误归一化、ZIP/zstd 解压、日志解析与 Session 收尾。

被各日志格式转换模块（dsh / pi / qoder / codex）与 pipeline 共用。
依据：deliverables/frontend/docs/trajectory-schema.md（schema v1.0）、
deliverables/backend/app/services/validation_service.py（导入边界校验）。
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import UTC, datetime, timedelta, timezone
from pathlib import PurePosixPath
from typing import Any

from app.core.errors import ConversionFailedError

TZ = timezone(timedelta(hours=8))
DEFAULT_RAW_LIMIT = 8000
MAX_ZIP_MEMBERS = 500
MAX_ZIP_TOTAL_BYTES = 100 * 1024 * 1024

_ZIP_MAGIC = b"PK\x03\x04"
_ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
_LOG_NAME_RE = re.compile(r"^(?P<stem>.+?)\.jsonl(?:\.(?P<zst>zstd|zst))?$", re.IGNORECASE)
_SESSION_VERSION_RE = re.compile(r"^session(?:\.v(?P<ver>\d+))?$", re.IGNORECASE)


def _to_iso(ms: Any) -> str:
    """epoch 毫秒（或秒）转带时区偏移的 ISO 8601 毫秒字符串。"""
    try:
        value = float(ms)
    except (TypeError, ValueError):
        value = 0.0
    seconds = value / 1000.0 if abs(value) > 1e11 else value
    return datetime.fromtimestamp(seconds, TZ).isoformat(timespec="milliseconds")


def _to_ms(value: Any) -> float | None:
    """把 epoch 毫秒/秒数字或 ISO 8601 字符串统一为 epoch 毫秒；无法解析返回 None。"""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if abs(number) > 1e11 else number * 1000.0
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            number = float(text)
        except ValueError:
            pass
        else:
            return number if abs(number) > 1e11 else number * 1000.0
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.timestamp() * 1000.0
    return None


def _pick(source: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(source, dict):
        return default
    for key in keys:
        if key in source and source[key] is not None:
            return source[key]
    return default


def _one_line(text: Any, limit: int = 200, default: str = "无摘要") -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    if not value:
        return default
    return value if len(value) <= limit else value[: max(0, limit - 1)] + "…"


def _clip(value: Any, limit: int) -> Any:
    """截断 raw 字段；limit <= 0 表示不保留 raw（返回 None）。"""
    if value is None or limit <= 0:
        return None
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + "…(已截断)"
    try:
        text = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        text = str(value)
    return value if len(text) <= limit else text[:limit] + "…(已截断)"


def _parse_maybe_json(value: Any) -> Any:
    if isinstance(value, str):
        text = value.strip()
        if text[:1] in "{[":
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return value
    return value


def _text_of(value: Any) -> str:
    """提取可读文本：跳过 reasoning / tool-call 块，图片块记为「[图片]」。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return "\n".join(part for part in (_text_of(item) for item in value) if part)
    if isinstance(value, dict):
        block_type = value.get("type")
        if isinstance(block_type, str):
            if block_type in ("reasoning", "thinking", "redacted_thinking"):
                return ""
            if block_type in ("tool-call", "tool_use", "tool_call", "toolCall", "tool-call-delta"):
                return ""
            if block_type in ("image", "image_url", "input_image"):
                return "[图片]"
            if block_type == "text" and isinstance(value.get("text"), str):
                return value["text"]
        for key in ("text", "content", "message", "output", "stdout", "result", "command", "value"):
            if key in value:
                text = _text_of(value[key])
                if text:
                    return text
                # 消息体只有 reasoning / tool-call 块时视为无文本，不回退为原始 JSON
                if key == "content":
                    return ""
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _has_tool_call_block(message: Any) -> bool:
    """assistant/message 的 content 中是否存在工具调用块（用于无文本时的摘要兜底）。"""
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return False
    return any(
        isinstance(block, dict)
        and block.get("type") in ("tool-call", "tool_use", "tool_call", "toolCall")
        for block in content
    )


def _num(value: Any) -> int | float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0
    return int(number) if number.is_integer() else number


def _error_info(err: Any, code: str) -> dict[str, str]:
    if isinstance(err, dict):
        info = {
            "code": str(_pick(err, "code", "type") or code),
            "message": _one_line(_pick(err, "message", "msg", "error") or code, 200),
        }
        detail = _pick(err, "detail", "stack")
        if detail:
            info["detail"] = str(detail)[:2000]
        return info
    return {"code": code, "message": _one_line(err or code, 200)}


def _tool_summary(name: str, args: Any) -> str:
    if isinstance(args, dict):
        for key in (
            "command",
            "cmd",
            "file_path",
            "filePath",
            "path",
            "file",
            "pattern",
            "query",
            "key",
            "skill",
            "name",
            "url",
            "description",
        ):
            value = args.get(key)
            if isinstance(value, str) and value.strip():
                return _one_line(f"{name} {value.strip()}", 120)
        files = args.get("files")
        if isinstance(files, list) and files:
            first = files[0]
            first_path = first.get("path") if isinstance(first, dict) else None
            if isinstance(first_path, str) and first_path.strip():
                return _one_line(f"{name} {first_path.strip()}", 120)
    return _one_line(name, 120)


def _decompress_zstd(raw: bytes) -> bytes:
    """解压 zstd；DSH 日志为多帧拼接，按帧解码或使用支持多帧的实现。"""
    try:
        from compression import zstd as std_zstd  # Python 3.14+
    except ImportError:
        std_zstd = None
    if std_zstd is not None:
        try:
            return std_zstd.decompress(raw)
        except Exception as exc:  # noqa: BLE001 - 底层异常类型随实现变化，统一转换
            raise ConversionFailedError(message="会话日志 zstd 解压失败（数据可能损坏）") from exc

    try:
        import zstandard
    except ImportError:
        zstandard = None
    if zstandard is not None:
        try:
            chunks: list[bytes] = []
            data = raw
            while data:
                decompressor = zstandard.ZstdDecompressor()
                obj = decompressor.decompressobj()
                chunks.append(obj.decompress(data))
                unused = obj.unused_data
                if not unused or len(unused) >= len(data):
                    break
                data = unused
            return b"".join(chunks)
        except Exception as exc:  # noqa: BLE001
            raise ConversionFailedError(message="会话日志 zstd 解压失败（数据可能损坏）") from exc

    try:
        import pyzstd
    except ImportError as exc:
        raise ConversionFailedError(
            message="当前环境缺少 zstd 解压能力，请使用 .jsonl 文件或安装 zstandard"
        ) from exc
    try:
        return pyzstd.decompress(raw)
    except Exception as exc:  # noqa: BLE001
        raise ConversionFailedError(message="会话日志 zstd 解压失败（数据可能损坏）") from exc


def _is_zip(filename: str, raw: bytes) -> bool:
    return filename.lower().endswith(".zip") or raw[:4] == _ZIP_MAGIC


def _rank_log_member(member_name: str) -> tuple[int, int, int] | None:
    """会话日志成员排序键：(代际号, 是否 session 命名, 是否未压缩)；非日志返回 None。"""
    match = _LOG_NAME_RE.match(PurePosixPath(member_name).name)
    if match is None:
        return None
    stem = match.group("stem")
    version_match = _SESSION_VERSION_RE.match(stem)
    if version_match is not None:
        version = int(version_match.group("ver") or 0)
        is_session = 1
    else:
        version = 0
        is_session = 0
    uncompressed = 0 if match.group("zst") else 1
    return (version, is_session, uncompressed)


def _extract_zip_logs(raw: bytes) -> list[tuple[str, bytes]]:
    """从 ZIP 中定位每个会话目录下最高代际的会话日志；无匹配时抛 ConversionFailedError。"""
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except (zipfile.BadZipFile, OSError) as exc:
        raise ConversionFailedError(
            message="压缩包无法解析，请确认是 DeepSeek Harness 导出的 ZIP 文件"
        ) from exc

    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_ZIP_MEMBERS:
            raise ConversionFailedError(message="压缩包内文件数量过多，已拒绝转换")
        chosen: dict[str, tuple[tuple[int, int, int], zipfile.ZipInfo]] = {}
        for info in infos:
            if info.is_dir():
                continue
            member_name = info.filename.replace("\\", "/")
            rank = _rank_log_member(member_name)
            if rank is None:
                continue
            if info.flag_bits & 0x1:
                raise ConversionFailedError(message="压缩包包含加密文件，无法转换")
            parent = str(PurePosixPath(member_name).parent)
            current = chosen.get(parent)
            if current is None or rank > current[0]:
                chosen[parent] = (rank, info)
        if not chosen:
            raise ConversionFailedError(
                message="压缩包中未找到会话日志",
                details=[
                    {"path": "$", "message": "未找到 session*.jsonl / session*.jsonl.zstd 文件"}
                ],
            )

        entries: list[tuple[str, bytes]] = []
        total = 0
        for _, (_, info) in sorted(chosen.items(), key=lambda item: item[1][1].filename):
            if info.file_size > MAX_ZIP_TOTAL_BYTES:
                raise ConversionFailedError(message="会话日志解压后体积超过上限")
            total += info.file_size
            if total > MAX_ZIP_TOTAL_BYTES:
                raise ConversionFailedError(message="压缩包解压后总体积超过上限")
            try:
                data = archive.read(info)
            except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
                raise ConversionFailedError(message="压缩包内的会话日志读取失败") from exc
            entries.append((info.filename, data))
        return entries


def _parse_log(raw: bytes) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """解析单份会话日志：首行会话头（DSH/Pi 的 `session` 或 Codex 的 `session_meta`）+
    事件行（按 seq 排序），损坏行跳过。"""
    if raw[:4] == _ZSTD_MAGIC:
        raw = _decompress_zstd(raw)
    header: dict[str, Any] = {}
    events: list[dict[str, Any]] = []
    for line in raw.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict) or "type" not in obj:
            continue
        if not header and not events and obj.get("type") in ("session", "session_meta"):
            header = obj
            continue
        events.append(obj)
    def seq_key(item: dict[str, Any]) -> int | float:
        seq = item.get("seq")
        return seq if isinstance(seq, (int, float)) else 0

    events.sort(key=seq_key)
    return header, events


def _dir_name(path_text: str) -> str:
    normalized = path_text.replace("\\", "/").rstrip("/")
    return normalized.rsplit("/", 1)[-1] if normalized else ""


def _unique_session_id(base: str, used: set[str]) -> str:
    candidate = base.strip() or "dsh-session"
    if candidate not in used:
        return candidate
    suffix = 2
    while f"{candidate}-{suffix}" in used:
        suffix += 1
    return f"{candidate}-{suffix}"


def _finalize_session(
    calls: list[dict[str, Any]],
    *,
    session_id: str,
    workspace_id: str,
    title: str,
    agent: str,
    model: str,
    created: Any = None,
    last_time: Any = None,
    fallback_start: Any = None,
    default_title: str = "会话",
) -> dict[str, Any]:
    """对内部调用列表做统一归一化（round/seq/parentId/时间）并输出 schema v1.0 Session。"""
    calls.sort(key=lambda item: (_to_ms(item["_start"]) or 0.0, item["_order"]))
    used_rounds = sorted({item["round"] for item in calls}) or [1]
    remap = {old: index + 1 for index, old in enumerate(used_rounds)}
    for call in calls:
        call["round"] = remap.get(call["round"], 1)

    by_id = {call["id"]: call for call in calls}
    for call in calls:
        parent_id = call.get("parentId")
        parent = by_id.get(parent_id) if parent_id else None
        if parent is None or parent is call:
            call["parentId"] = None
            continue
        parent_start = _to_ms(parent["_start"])
        call_start = _to_ms(call["_start"])
        if parent_start is None or call_start is None or parent_start >= call_start:
            call["parentId"] = None

    for index, call in enumerate(calls, 1):
        call["seq"] = index

    out_calls: list[dict[str, Any]] = []
    for call in calls:
        start = _to_ms(call["_start"]) or 0.0
        end = _to_ms(call["_end"]) if call["_end"] is not None else None
        if end is not None and end < start:
            end = start
        item = {key: value for key, value in call.items() if not key.startswith("_")}
        item["startTime"] = _to_iso(start)
        if end is not None:
            item["endTime"] = _to_iso(end)
            item["durationMs"] = max(0, int(round(end - start)))
        if item.get("turn") is None:
            item.pop("turn", None)
        item["summary"] = _one_line(item.get("summary"))
        out_calls.append(item)

    if not out_calls:
        start0 = _to_ms(created)
        if start0 is None:
            start0 = _to_ms(last_time)
        if start0 is None:
            start0 = _to_ms(fallback_start)
        if start0 is None:
            start0 = 0.0
        out_calls.append(
            {
                "id": f"{session_id}-c01",
                "parentId": None,
                "round": 1,
                "seq": 1,
                "type": "system",
                "name": "session",
                "status": "success",
                "startTime": _to_iso(start0),
                "endTime": _to_iso(start0),
                "durationMs": 0,
                "summary": "会话无可用事件",
            }
        )

    rounds: list[dict[str, Any]] = []
    for round_no in sorted({call["round"] for call in out_calls}):
        items = [call for call in out_calls if call["round"] == round_no]
        round_start = min(_to_ms(call["startTime"]) or 0.0 for call in items)
        round_end = max(
            _to_ms(call.get("endTime") or call["startTime"]) or 0.0 for call in items
        )
        rounds.append(
            {
                "round": round_no,
                "startTime": _to_iso(round_start),
                "endTime": _to_iso(round_end),
                "callIds": [call["id"] for call in items],
            }
        )

    # 会话起止仅由调用起止推导（会话头的 createdAt 可能远早于首轮输入，避免引入大段空闲）
    start_all = min(_to_ms(call["startTime"]) or 0.0 for call in out_calls)
    end_all = max(
        _to_ms(call.get("endTime") or call["startTime"]) or 0.0 for call in out_calls
    )
    if end_all < start_all:
        end_all = start_all

    # 会话状态反映「最终结果」而非历史调用：agent 中途调用失败后通常会重试或改用其它工具，
    # 只有最后一个调用的状态才代表会话的收尾结果（error -> failed、cancelled -> cancelled、
    # running -> running、其余 -> success）；中途失败调用本身仍保留 error 状态。
    last_status = out_calls[-1]["status"]
    if last_status == "error":
        status = "failed"
    elif last_status == "cancelled":
        status = "cancelled"
    elif last_status == "running":
        status = "running"
    else:
        status = "success"

    derived_title = next((call["summary"] for call in out_calls if call["type"] == "user"), "")
    return {
        "id": session_id,
        "workspaceId": workspace_id,
        "title": _one_line(title or derived_title or default_title, 80, default_title),
        "agent": agent,
        "model": model,
        "status": status,
        "startTime": _to_iso(start_all),
        "endTime": _to_iso(end_all),
        "totalDurationMs": max(0, int(round(end_all - start_all))),
        "rounds": rounds,
        "calls": out_calls,
    }
