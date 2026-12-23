"""数据集服务：读取合并（含 source 派生）、导入编排与删除导入会话。

依据：design/03-database-design.md §2.3（读取合并规则）、§5.1（source 派生）、§7（生命周期与并发）、
design/04-api-design.md §4/§5/§6（接口契约）。

职责边界（TD-06）：后端不计算 SessionSummary / CallVM / 甘特比例，仅返回原始字段 + 派生 source。
"""

from __future__ import annotations

import json
import logging
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from app.core.config import get_settings
from app.core.errors import (
    ConversionFailedError,
    PayloadTooLargeError,
    ReadonlySessionError,
    SessionNotFoundError,
    StorageError,
    ValidationFailedError,
)
from app.schemas.trajectory import Dataset, Session, SessionSource, Workspace
from app.services import dsh_converter, storage_service, validation_service

logger = logging.getLogger("app.dataset")


def _dump(model: Dataset | Session | Workspace) -> dict[str, Any]:
    """序列化为 camelCase 字典，仅包含模型中已设置的字段（保留原始字段集合）。"""
    return model.model_dump(by_alias=True, exclude_unset=True)


def _collect_existing_session_ids() -> tuple[set[str], set[str]]:
    """读取当前磁盘数据，返回 (内置示例会话 id 集合, 已导入会话 id 集合)。"""
    sample = storage_service.read_sample_dataset()
    sample_ids = {session.id for session in sample.sessions}
    imported_ids: set[str] = set()
    for _, dataset in storage_service.read_imported_datasets():
        imported_ids.update(session.id for session in dataset.sessions)
    return sample_ids, imported_ids


def _merge_workspaces(
    workspaces: list[dict[str, Any]],
    seen_workspace_ids: set[str],
    items: list[Workspace],
) -> None:
    """按 workspace.id 去重合并工作区，保留先出现的定义（示例优先）。"""
    for workspace in items:
        if workspace.id in seen_workspace_ids:
            continue
        seen_workspace_ids.add(workspace.id)
        workspaces.append(_dump(workspace))


def get_dataset() -> dict[str, Any]:
    """合并读取内置示例与全部导入数据，为每个会话附加派生字段 source。

    规则：工作区按 id 去重（示例优先）；会话顺序为示例在前、导入按文件名字典序；
    generatedAt 取示例文件值；结构合法但 sessions 为空的导入文件按无贡献跳过。
    """
    with storage_service.storage_lock():
        sample = storage_service.read_sample_dataset()
        imported = storage_service.read_imported_datasets()

        workspaces: list[dict[str, Any]] = []
        seen_workspace_ids: set[str] = set()
        _merge_workspaces(workspaces, seen_workspace_ids, sample.workspaces)

        sessions: list[dict[str, Any]] = []
        for session in sample.sessions:
            payload = _dump(session)
            payload["source"] = SessionSource.sample.value
            sessions.append(payload)
        for _, dataset in imported:
            if not dataset.sessions:
                continue
            _merge_workspaces(workspaces, seen_workspace_ids, dataset.workspaces)
            for session in dataset.sessions:
                payload = _dump(session)
                payload["source"] = SessionSource.imported.value
                sessions.append(payload)

        return {
            "schemaVersion": sample.schema_version,
            "generatedAt": sample.generated_at,
            "workspaces": workspaces,
            "sessions": sessions,
        }


def _sanitize_import_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """用 Pydantic 模型清洗导入请求：忽略未知附加字段（如 source），不写入派生字段。"""
    try:
        dataset = Dataset.model_validate(payload)
    except PydanticValidationError as exc:
        details = [
            {
                "path": ".".join(str(part) for part in error.get("loc", ())) or "$",
                "message": str(error.get("msg", "字段校验失败")),
            }
            for error in exc.errors()[: validation_service.MAX_DETAILS]
        ]
        raise ValidationFailedError(details=details) from exc
    return dataset.model_dump(by_alias=True, exclude_unset=True)


def import_dataset(raw_body: bytes) -> dict[str, Any]:
    """按 04-api-design.md §5.2 顺序执行导入：大小 → JSON → 结构 → 去重 → 调用 → 原子写入。"""
    settings = get_settings()
    if len(raw_body) > settings.max_import_bytes:
        raise PayloadTooLargeError(
            details=[
                {
                    "path": "$",
                    "message": f"请求体大小超过 {settings.max_import_bytes} 字节上限",
                }
            ]
        )

    payload = validation_service.parse_json_body(raw_body)
    validation_service.validate_structure(payload)

    with storage_service.storage_lock():
        sample_ids, imported_ids = _collect_existing_session_ids()
        details, first_conflict_id = validation_service.find_duplicate_session_ids(
            payload, sample_ids, imported_ids
        )
        validation_service.raise_if_duplicate_sessions(details, first_conflict_id)

    validation_service.validate_calls(payload)
    sanitized = _sanitize_import_payload(payload)

    session_ids = [session["id"] for session in sanitized["sessions"]]
    workspace_ids = list(dict.fromkeys(item["id"] for item in sanitized["workspaces"]))

    with storage_service.storage_lock():
        # 落盘前在锁内再次复核去重，避免并发导入抢占；复核或写入失败按 500 STORAGE_ERROR 处理
        sample_ids, imported_ids = _collect_existing_session_ids()
        details, _ = validation_service.find_duplicate_session_ids(
            sanitized, sample_ids, imported_ids
        )
        if details:
            logger.error("落盘前复核发现会话 ID 冲突（并发导入）")
            raise StorageError("轨迹数据存储写入失败")
        import_id = storage_service.write_imported_dataset(sanitized)

    return {
        "importId": import_id,
        "importedCount": len(session_ids),
        "importedSessionIds": session_ids,
        "importedWorkspaceIds": workspace_ids,
    }


_CONVERT_RAW_LIMITS = (dsh_converter.DEFAULT_RAW_LIMIT, 2000, 500, 0)


def convert_and_import_log(raw_body: bytes, filename: str = "") -> dict[str, Any]:
    """一键转换：DSH 日志（zip / jsonl / jsonl.zstd）或 Pi v3 / Qoder / Codex 日志（jsonl）
    -> schema v1.0。

    1. 体积校验（MAX_CONVERT_BYTES）后解析日志（zip 自动解压并定位会话日志，jsonl 直接解析）；
    2. 生成数据集 JSON，若超过导入上限（MAX_IMPORT_BYTES）依次收紧 raw 截断长度重试；
    3. 复用 import_dataset 完成边界校验、ID 去重与原子落盘，返回导入结果 + 生成的数据集。
    """
    settings = get_settings()
    if len(raw_body) > settings.max_convert_bytes:
        raise PayloadTooLargeError(
            message=f"请求体大小超过 {settings.max_convert_bytes // (1024 * 1024)}MB 限制",
            details=[
                {
                    "path": "$",
                    "message": f"请求体大小超过 {settings.max_convert_bytes} 字节上限",
                }
            ],
        )
    if not raw_body or not raw_body.strip():
        raise ConversionFailedError(
            message="上传文件为空",
            details=[{"path": "$", "message": "请求体为空，无法转换"}],
        )

    with storage_service.storage_lock():
        sample_ids, imported_ids = _collect_existing_session_ids()
    existing_ids = sample_ids | imported_ids

    dataset: dict[str, Any] | None = None
    payload_bytes = b""
    for raw_limit in _CONVERT_RAW_LIMITS:
        candidate = dsh_converter.convert_bytes(
            raw_body,
            filename,
            existing_session_ids=existing_ids,
            raw_limit=raw_limit,
        )
        data = json.dumps(candidate, ensure_ascii=False).encode("utf-8")
        if len(data) <= settings.max_import_bytes:
            dataset, payload_bytes = candidate, data
            break
    if dataset is None:
        raise PayloadTooLargeError(
            message="转换后的数据集超过 5MB 限制",
            details=[
                {"path": "$", "message": f"转换后的数据集超过 {settings.max_import_bytes} 字节上限"}
            ],
        )

    result = import_dataset(payload_bytes)
    result["dataset"] = dataset
    return result


def delete_session(session_id: str) -> dict[str, Any]:
    """删除导入会话：示例只读 403；不存在 404；导入会话移除并清理孤立工作区与空文件。"""
    with storage_service.storage_lock():
        sample = storage_service.read_sample_dataset()
        if any(session.id == session_id for session in sample.sessions):
            raise ReadonlySessionError()

        for path in storage_service.list_imported_files():
            dataset = storage_service.read_imported_dataset(path)
            if not any(session.id == session_id for session in dataset.sessions):
                continue

            remaining_sessions = [
                session for session in dataset.sessions if session.id != session_id
            ]
            referenced_workspace_ids = {
                session.workspace_id for session in remaining_sessions
            }
            remaining_workspaces = [
                workspace
                for workspace in dataset.workspaces
                if workspace.id in referenced_workspace_ids
            ]

            if not remaining_sessions:
                storage_service.delete_imported_file(path)
            else:
                updated = {
                    "schemaVersion": dataset.schema_version,
                    "generatedAt": dataset.generated_at,
                    "workspaces": [_dump(workspace) for workspace in remaining_workspaces],
                    "sessions": [_dump(session) for session in remaining_sessions],
                }
                storage_service.rewrite_imported_dataset(path, updated)
            return {"deleted": True, "sessionId": session_id}

        raise SessionNotFoundError()
