"""测试夹具构造器：生成符合 schema v1.0 的最小合法 Dataset / Session / Call。"""

from __future__ import annotations

from typing import Any


def make_call(call_id: str = "import-call-1", **overrides: Any) -> dict[str, Any]:
    """构造一次合法调用（默认 llm / success）。"""
    call: dict[str, Any] = {
        "id": call_id,
        "parentId": None,
        "round": 1,
        "seq": 1,
        "type": "llm",
        "name": "deepseek-chat",
        "status": "success",
        "startTime": "2026-12-16T09:00:00.100+08:00",
        "endTime": "2026-12-16T09:00:02.400+08:00",
        "durationMs": 2300,
        "summary": "用示例解释快速排序的基本思路",
    }
    call.update(overrides)
    return call


def make_session(
    session_id: str = "sess-import-1",
    workspace_id: str = "ws-import-1",
    **overrides: Any,
) -> dict[str, Any]:
    """构造一个合法会话（默认单轮单调用）。"""
    session: dict[str, Any] = {
        "id": session_id,
        "workspaceId": workspace_id,
        "title": "导入示例：解释快速排序",
        "agent": "custom-agent",
        "model": "deepseek-chat",
        "status": "success",
        "startTime": "2026-12-16T09:00:00.000+08:00",
        "endTime": "2026-12-16T09:00:02.500+08:00",
        "totalDurationMs": 2500,
        "calls": [make_call()],
    }
    session.update(overrides)
    return session


def make_dataset(
    *,
    workspaces: list[dict[str, Any]] | None = None,
    sessions: list[dict[str, Any]] | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    """构造一个合法 Dataset（默认 1 工作区 + 1 会话 + 1 调用）。"""
    dataset: dict[str, Any] = {
        "schemaVersion": "1.0",
        "generatedAt": "2026-12-16T10:00:00.000+08:00",
        "workspaces": workspaces
        if workspaces is not None
        else [{"id": "ws-import-1", "name": "导入工作区"}],
        "sessions": sessions if sessions is not None else [make_session()],
    }
    dataset.update(overrides)
    return dataset
