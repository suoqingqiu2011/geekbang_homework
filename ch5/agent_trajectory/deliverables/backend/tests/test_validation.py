"""validation_service 单元测试：覆盖解析、结构校验、去重与调用校验的边界分支。"""

from __future__ import annotations

from typing import Any

import pytest

from app.core.errors import DuplicateSessionIdError, InvalidJsonError, ValidationFailedError
from app.services import validation_service
from tests.factories import make_call, make_dataset, make_session


def _details(exc_info: pytest.ExceptionInfo) -> list[dict[str, str]]:
    return exc_info.value.details or []


def _paths(exc_info: pytest.ExceptionInfo) -> set[str]:
    return {item["path"] for item in _details(exc_info)}


def test_parse_json_body_rejects_invalid_utf8() -> None:
    with pytest.raises(InvalidJsonError) as exc_info:
        validation_service.parse_json_body(b"\xff\xfe")

    assert exc_info.value.code == "INVALID_JSON"
    assert _details(exc_info)[0]["path"] == "$"
    assert "UTF-8" in _details(exc_info)[0]["message"]


def test_parse_json_body_handles_recursion_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_recursion(_: str) -> Any:
        raise RecursionError("too deep")

    monkeypatch.setattr(validation_service.json, "loads", raise_recursion)

    with pytest.raises(InvalidJsonError) as exc_info:
        validation_service.parse_json_body(b"{}")

    assert "嵌套层级过深" in _details(exc_info)[0]["message"]


def test_parse_iso_datetime_variants() -> None:
    assert validation_service.parse_iso_datetime("2026-12-15T09:30:00.000+08:00") is not None
    assert validation_service.parse_iso_datetime("2026-12-15T09:30:00+08:00") is not None
    assert validation_service.parse_iso_datetime("2026-12-15T09:30:00") is None
    assert validation_service.parse_iso_datetime("not-a-time") is None
    assert validation_service.parse_iso_datetime("") is None
    assert validation_service.parse_iso_datetime(123) is None


def test_validate_structure_reports_missing_and_type_errors() -> None:
    payload: dict[str, Any] = {
        "workspaces": [
            "not-an-object",
            {"id": "ws-1", "name": "A"},
            {"id": "ws-1", "name": ""},
        ],
        "sessions": [
            "not-an-object",
            {
                "id": "s1",
                "workspaceId": "ws-x",
                "title": "t",
                "agent": "a",
                "model": "m",
                "status": ["bad"],
                "startTime": "2026-12-15T09:00:00.000+08:00",
                "endTime": "2026-12-15T08:00:00.000+08:00",
                "calls": "not-a-list",
            },
        ],
    }

    with pytest.raises(ValidationFailedError) as exc_info:
        validation_service.validate_structure(payload)

    paths = _paths(exc_info)
    assert {
        "schemaVersion",
        "generatedAt",
        "workspaces[0]",
        "workspaces[2].id",
        "workspaces[2].name",
        "sessions[0]",
        "sessions[1].status",
        "sessions[1].endTime",
        "sessions[1].calls",
        "sessions[1].workspaceId",
    }.issubset(paths)


def test_validate_structure_requires_non_empty_arrays_and_lists() -> None:
    empty_payload = {
        "schemaVersion": "1.0",
        "generatedAt": "2026-12-16T10:00:00.000+08:00",
        "workspaces": [],
        "sessions": [],
    }
    with pytest.raises(ValidationFailedError) as exc_info:
        validation_service.validate_structure(empty_payload)
    assert _paths(exc_info) == {"workspaces", "sessions"}

    wrong_type_payload = {
        "schemaVersion": "1.0",
        "generatedAt": "2026-12-16T10:00:00.000+08:00",
        "workspaces": {"id": "ws"},
        "sessions": "nope",
    }
    with pytest.raises(ValidationFailedError) as exc_info:
        validation_service.validate_structure(wrong_type_payload)
    assert _paths(exc_info) == {"workspaces", "sessions"}


def test_validate_structure_reports_missing_session_fields() -> None:
    payload = {
        "schemaVersion": "1.0",
        "generatedAt": "2026-12-16T10:00:00.000+08:00",
        "workspaces": [{"id": "ws-1", "name": "A"}],
        "sessions": [{"workspaceId": "ws-1", "calls": []}],
    }

    with pytest.raises(ValidationFailedError) as exc_info:
        validation_service.validate_structure(payload)

    paths = _paths(exc_info)
    assert {
        "sessions[0].id",
        "sessions[0].title",
        "sessions[0].agent",
        "sessions[0].model",
        "sessions[0].status",
        "sessions[0].startTime",
        "sessions[0].endTime",
    }.issubset(paths)


def test_find_duplicate_session_ids_handles_conflicts_and_truncation() -> None:
    sessions = [make_session(session_id=f"dup-{index}") for index in range(60)]
    sample_ids = {f"dup-{index}" for index in range(60)}

    details, first = validation_service.find_duplicate_session_ids(
        {"sessions": sessions}, sample_ids, set()
    )

    assert len(details) == 60
    assert first == "dup-0"
    with pytest.raises(DuplicateSessionIdError) as exc_info:
        validation_service.raise_if_duplicate_sessions(details, first)
    assert len(exc_info.value.details or []) == 50
    assert exc_info.value.message.startswith("会话 ID 已存在：dup-0")
    assert "50" in exc_info.value.message


def test_find_duplicate_session_ids_skips_invalid_payloads() -> None:
    assert validation_service.find_duplicate_session_ids({}, set(), set()) == ([], None)
    assert validation_service.find_duplicate_session_ids(
        {"sessions": ["x", {"id": ""}, {"id": 1}]}, set(), set()
    ) == ([], None)
    assert validation_service.raise_if_duplicate_sessions([], None) is None


def test_find_duplicate_session_ids_imported_conflict() -> None:
    details, first = validation_service.find_duplicate_session_ids(
        {"sessions": [make_session(session_id="sess-imported")]},
        set(),
        {"sess-imported"},
    )

    assert details == [{"path": "sessions[0].id", "message": "会话 ID 与已导入数据重复"}]
    assert first == "sess-imported"


def test_validate_calls_handles_non_dict_and_missing_fields() -> None:
    payload: dict[str, Any] = {
        "sessions": [
            "not-a-dict",
            {"calls": "not-a-list"},
            {
                "calls": [
                    "not-a-dict",
                    {
                        "id": "",
                        "parentId": 1,
                        "round": 1,
                        "seq": 1,
                        "type": "llm",
                        "name": "",
                        "status": "success",
                        "startTime": 123,
                        "summary": "ok",
                    },
                    {
                        "id": "c-missing",
                        "round": 1,
                        "seq": 2,
                        "name": "n",
                        "status": "success",
                        "summary": "ok",
                    },
                ]
            },
        ]
    }

    with pytest.raises(ValidationFailedError) as exc_info:
        validation_service.validate_calls(payload)

    paths = _paths(exc_info)
    assert {
        "sessions[2].calls[0]",
        "sessions[2].calls[1].id",
        "sessions[2].calls[1].parentId",
        "sessions[2].calls[1].name",
        "sessions[2].calls[1].startTime",
        "sessions[2].calls[2].parentId",
        "sessions[2].calls[2].type",
        "sessions[2].calls[2].startTime",
    }.issubset(paths)


def test_validate_calls_reports_optional_field_errors() -> None:
    bad_call = make_call(
        "c-bad",
        turn=0,
        endTime="2026-12-16T08:00:00.000+08:00",
        durationMs=100.5,
        preview=123,
        raw=[1, 2],
        tokenUsage={"input": -1, "output": "x", "total": -5},
        timing={"timeToFirstTokenMs": -1, "generationMs": "x", "throughputTokPerSec": -2},
        error={"code": "", "message": "", "detail": 5},
    )
    session = make_session(
        calls=[bad_call],
        totalDurationMs=-1,
        rounds=[
            "not-a-dict",
            {
                "round": 0,
                "title": 123,
                "startTime": "bad",
                "endTime": "also-bad",
                "callIds": "not-a-list",
            },
            {
                "round": 1,
                "title": "ok",
                "startTime": "2026-12-16T09:00:03.000+08:00",
                "endTime": "2026-12-16T09:00:01.000+08:00",
                "callIds": [1, 2],
            },
        ],
    )

    with pytest.raises(ValidationFailedError) as exc_info:
        validation_service.validate_calls(make_dataset(sessions=[session]))

    paths = _paths(exc_info)
    prefix = "sessions[0].calls[0]"
    assert {
        f"{prefix}.turn",
        f"{prefix}.endTime",
        f"{prefix}.durationMs",
        f"{prefix}.preview",
        f"{prefix}.raw",
        f"{prefix}.tokenUsage.input",
        f"{prefix}.tokenUsage.output",
        f"{prefix}.tokenUsage.total",
        f"{prefix}.timing.timeToFirstTokenMs",
        f"{prefix}.timing.generationMs",
        f"{prefix}.timing.throughputTokPerSec",
        f"{prefix}.error.code",
        f"{prefix}.error.message",
        f"{prefix}.error.detail",
        "sessions[0].totalDurationMs",
        "sessions[0].rounds[0]",
        "sessions[0].rounds[1].round",
        "sessions[0].rounds[1].title",
        "sessions[0].rounds[1].startTime",
        "sessions[0].rounds[1].endTime",
        "sessions[0].rounds[1].callIds",
        "sessions[0].rounds[2].endTime",
        "sessions[0].rounds[2].callIds",
    }.issubset(paths)


def test_validate_calls_requires_error_object_fields() -> None:
    payload = make_dataset(
        sessions=[
            make_session(
                calls=[
                    make_call("c-err", status="error", error={"code": "E", "message": "m"}),
                    make_call("c-err-2", status="error", error="not-an-object"),
                    make_call("c-err-3", status="error", error={"code": "", "message": ""}),
                ]
            )
        ]
    )

    with pytest.raises(ValidationFailedError) as exc_info:
        validation_service.validate_calls(payload)

    paths = _paths(exc_info)
    assert "sessions[0].calls[1].error" in paths
    assert "sessions[0].calls[2].error.code" in paths
    assert "sessions[0].calls[2].error.message" in paths


def test_validate_calls_optional_containers_must_be_objects() -> None:
    payload = make_dataset(
        sessions=[
            make_session(
                calls=[
                    make_call(
                        "c-bad-containers",
                        tokenUsage="not-an-object",
                        timing=["not", "an", "object"],
                    )
                ]
            )
        ]
    )

    with pytest.raises(ValidationFailedError) as exc_info:
        validation_service.validate_calls(payload)

    paths = _paths(exc_info)
    assert {
        "sessions[0].calls[0].tokenUsage",
        "sessions[0].calls[0].timing",
    }.issubset(paths)


def test_validate_session_rounds_must_be_list() -> None:
    payload = make_dataset(sessions=[make_session(rounds={"round": 1})])

    with pytest.raises(ValidationFailedError) as exc_info:
        validation_service.validate_calls(payload)

    assert _paths(exc_info) == {"sessions[0].rounds"}


def test_valid_payload_passes_all_validation_stages() -> None:
    payload = make_dataset(
        sessions=[
            make_session(
                rounds=[
                    {
                        "round": 1,
                        "title": "第一轮",
                        "startTime": "2026-12-16T09:00:00.000+08:00",
                        "endTime": "2026-12-16T09:00:02.500+08:00",
                        "callIds": ["import-call-1"],
                    }
                ],
                calls=[
                    make_call(
                        "import-call-1",
                        tokenUsage={"input": 10, "output": 20, "total": 30},
                        timing={
                            "timeToFirstTokenMs": 100,
                            "generationMs": 900,
                            "throughputTokPerSec": 22.2,
                        },
                        preview="preview",
                        raw={"key": "value"},
                    )
                ],
            )
        ]
    )

    validation_service.validate_structure(payload)
    validation_service.validate_calls(payload)
    details, first = validation_service.find_duplicate_session_ids(payload, set(), set())
    assert details == [] and first is None
