"""POST /api/v1/sessions/import 测试：成功、400/409/413/422/500 分支与失败不改动数据。"""

from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.errors import AppError, PayloadTooLargeError
from app.services import dataset_service, storage_service
from tests.factories import make_call, make_dataset, make_session


def _imported_files(data_dir: Path) -> list[Path]:
    return sorted((data_dir / "imported").glob("*.json"))


def _post(client: TestClient, payload: object) -> httpx2.Response:
    return client.post("/api/v1/sessions/import", json=payload)


def test_import_success_persists_file_and_returns_201(
    client: TestClient, data_dir: Path
) -> None:
    payload = make_dataset()
    payload["sessions"][0]["source"] = "imported"  # 附加字段应被忽略且不落盘
    payload["sessions"][0]["unknownField"] = "ignored"

    response = _post(client, payload)

    assert response.status_code == 201
    body = response.json()
    assert set(body.keys()) == {
        "importId",
        "importedCount",
        "importedSessionIds",
        "importedWorkspaceIds",
    }
    assert str(uuid.UUID(body["importId"])) == body["importId"]
    assert body["importedCount"] == 1
    assert body["importedSessionIds"] == ["sess-import-1"]
    assert body["importedWorkspaceIds"] == ["ws-import-1"]

    files = _imported_files(data_dir)
    assert [path.name for path in files] == [f"{body['importId']}.json"]
    persisted = json.loads(files[0].read_text(encoding="utf-8"))
    assert persisted["sessions"][0]["id"] == "sess-import-1"
    assert "source" not in persisted["sessions"][0]
    assert "unknownField" not in persisted["sessions"][0]
    assert persisted["schemaVersion"] == "1.0"

    merged = client.get("/api/v1/dataset").json()
    imported = [s for s in merged["sessions"] if s["id"] == "sess-import-1"]
    assert len(imported) == 1
    assert imported[0]["source"] == "imported"
    assert "ws-import-1" in [ws["id"] for ws in merged["workspaces"]]


def test_import_accepts_reused_workspace_id(client: TestClient) -> None:
    payload = make_dataset(
        workspaces=[{"id": "ws-1", "name": "复用已有工作区"}],
        sessions=[make_session(session_id="sess-reuse-ws", workspace_id="ws-1")],
    )

    response = _post(client, payload)

    assert response.status_code == 201
    merged = client.get("/api/v1/dataset").json()
    ws1 = next(ws for ws in merged["workspaces"] if ws["id"] == "ws-1")
    assert ws1["name"] == "agent-core 研发工作区"


def test_import_invalid_json_returns_400(client: TestClient, data_dir: Path) -> None:
    response = client.post(
        "/api/v1/sessions/import",
        content=b"{not-valid-json-secret-content",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "INVALID_JSON"
    assert body["error"]["details"][0]["path"] == "$"
    assert "secret-content" not in json.dumps(body, ensure_ascii=False)
    assert _imported_files(data_dir) == []


def test_import_empty_body_returns_400(client: TestClient) -> None:
    response = client.post(
        "/api/v1/sessions/import",
        content=b"",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_JSON"


def test_import_non_object_top_level_returns_400(client: TestClient) -> None:
    response = client.post(
        "/api/v1/sessions/import",
        content=b"[1, 2, 3]",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_JSON"
    assert response.json()["error"]["details"][0]["message"] == "顶层结构必须为 JSON 对象"


def test_import_structure_validation_collects_details(client: TestClient) -> None:
    payload = make_dataset(
        workspaces=[],
        sessions=[
            {
                "id": "",
                "workspaceId": "ws-missing",
                "title": "",
                "agent": "agent",
                "model": "model",
                "status": "unknown",
                "startTime": "2026-12-16T09:00:00.000+08:00",
                "endTime": "2026-12-16T08:00:00.000+08:00",
                "calls": [],
            }
        ],
        schemaVersion="2.0",
        generatedAt="not-a-time",
    )

    response = _post(client, payload)

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    paths = {item["path"] for item in body["error"]["details"]}
    assert {
        "schemaVersion",
        "generatedAt",
        "workspaces",
        "sessions[0].id",
        "sessions[0].title",
        "sessions[0].status",
        "sessions[0].endTime",
        "sessions[0].workspaceId",
    }.issubset(paths)


def test_import_call_validation_collects_details(client: TestClient) -> None:
    session = make_session(
        calls=[
            make_call(
                "bad-call-1",
                type="unknown",
                status="error",
                startTime="not-a-time",
                endTime="also-not-a-time",
                round=0,
                seq=0,
                durationMs=-1,
                summary="",
            )
        ]
    )
    payload = make_dataset(sessions=[session])

    response = _post(client, payload)

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    paths = {item["path"] for item in body["error"]["details"]}
    assert {
        "sessions[0].calls[0].type",
        "sessions[0].calls[0].error",
        "sessions[0].calls[0].startTime",
        "sessions[0].calls[0].endTime",
        "sessions[0].calls[0].round",
        "sessions[0].calls[0].seq",
        "sessions[0].calls[0].durationMs",
        "sessions[0].calls[0].summary",
    }.issubset(paths)


def test_import_empty_calls_returns_422(client: TestClient) -> None:
    payload = make_dataset(sessions=[make_session(calls=[])])

    response = _post(client, payload)

    assert response.status_code == 422
    assert response.json()["error"]["details"] == [
        {"path": "sessions[0].calls", "message": "calls 不能为空数组"}
    ]


def test_import_error_status_requires_error_info(client: TestClient) -> None:
    payload = make_dataset(
        sessions=[make_session(calls=[make_call("c-err", status="error")])]
    )

    response = _post(client, payload)

    assert response.status_code == 422
    details = response.json()["error"]["details"]
    assert {
        "path": "sessions[0].calls[0].error",
        "message": "status 为 error 时必须提供 error 对象",
    } in details


def test_import_validation_details_truncated_to_50(client: TestClient) -> None:
    broken_calls = [make_call(f"c-{index}", type="bad") for index in range(60)]
    payload = make_dataset(sessions=[make_session(calls=broken_calls)])

    response = _post(client, payload)

    assert response.status_code == 422
    body = response.json()
    assert len(body["error"]["details"]) == 50
    assert "50" in body["error"]["message"]


def test_import_duplicate_with_sample_returns_409(client: TestClient, data_dir: Path) -> None:
    payload = make_dataset(
        workspaces=[{"id": "ws-1", "name": "复用示例工作区"}],
        sessions=[make_session(session_id="sess-main", workspace_id="ws-1")],
    )

    response = _post(client, payload)

    assert response.status_code == 409
    body = response.json()
    assert body["error"]["code"] == "DUPLICATE_SESSION_ID"
    assert body["error"]["details"] == [
        {"path": "sessions[0].id", "message": "会话 ID 与内置示例数据重复"}
    ]
    assert "sess-main" in body["error"]["message"]
    assert _imported_files(data_dir) == []


def test_import_duplicate_within_request_returns_409(client: TestClient) -> None:
    payload = make_dataset(
        sessions=[
            make_session(session_id="sess-dup"),
            make_session(session_id="sess-dup", calls=[make_call("c-2")]),
        ]
    )

    response = _post(client, payload)

    assert response.status_code == 409
    details = response.json()["error"]["details"]
    assert details == [{"path": "sessions[1].id", "message": "会话 ID 在本次请求内重复"}]


def test_import_duplicate_with_imported_returns_409(client: TestClient) -> None:
    payload = make_dataset()
    assert _post(client, payload).status_code == 201

    second = _post(client, payload)

    assert second.status_code == 409
    assert second.json()["error"]["details"] == [
        {"path": "sessions[0].id", "message": "会话 ID 与已导入数据重复"}
    ]


def test_import_duplicate_check_precedes_call_validation(client: TestClient) -> None:
    payload = make_dataset(
        workspaces=[{"id": "ws-1", "name": "复用示例工作区"}],
        sessions=[
            make_session(
                session_id="sess-main",
                workspace_id="ws-1",
                calls=[make_call("c-bad", type="bad")],
            )
        ],
    )

    response = _post(client, payload)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DUPLICATE_SESSION_ID"


def test_import_oversized_body_returns_413(client: TestClient, data_dir: Path) -> None:
    max_bytes = get_settings().max_import_bytes
    response = client.post(
        "/api/v1/sessions/import",
        content=b"x" * (max_bytes + 1),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    body = response.json()
    assert body["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert body["error"]["details"] == [
        {"path": "$", "message": f"请求体大小超过 {max_bytes} 字节上限"}
    ]
    assert _imported_files(data_dir) == []


def test_import_failure_does_not_modify_existing_data(
    client: TestClient, data_dir: Path
) -> None:
    before = client.get("/api/v1/dataset").json()
    payload = make_dataset(schemaVersion="9.9")

    response = _post(client, payload)

    assert response.status_code == 422
    assert client.get("/api/v1/dataset").json() == before
    assert _imported_files(data_dir) == []


def test_import_service_rejects_oversized_body_without_content_length() -> None:
    max_bytes = get_settings().max_import_bytes

    with pytest.raises(PayloadTooLargeError) as exc_info:
        dataset_service.import_dataset(b"x" * (max_bytes + 1))

    assert exc_info.value.status_code == 413
    assert exc_info.value.details == [
        {"path": "$", "message": f"请求体大小超过 {max_bytes} 字节上限"}
    ]


def test_import_atomic_write_failure_returns_500_and_cleans_tmp(
    client: TestClient, data_dir: Path, monkeypatch
) -> None:
    def broken_replace(src: object, dst: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(storage_service.os, "replace", broken_replace)

    response = _post(client, make_dataset())

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "STORAGE_ERROR", "message": "轨迹数据存储写入失败"}
    }
    assert _imported_files(data_dir) == []
    assert [path.name for path in (data_dir / "imported").iterdir()] == []


def test_import_multiple_sessions_and_workspaces_preserves_order(
    client: TestClient,
) -> None:
    payload = make_dataset(
        workspaces=[
            {"id": "ws-m1", "name": "多会话工作区 1"},
            {"id": "ws-m2", "name": "多会话工作区 2"},
        ],
        sessions=[
            make_session(session_id="sess-m1", workspace_id="ws-m1"),
            make_session(
                session_id="sess-m2",
                workspace_id="ws-m2",
                calls=[make_call("c-m2")],
            ),
        ],
    )

    response = _post(client, payload)

    assert response.status_code == 201
    body = response.json()
    assert body["importedCount"] == 2
    assert body["importedSessionIds"] == ["sess-m1", "sess-m2"]
    assert body["importedWorkspaceIds"] == ["ws-m1", "ws-m2"]

    merged = client.get("/api/v1/dataset").json()
    assert [s["id"] for s in merged["sessions"]][-2:] == ["sess-m1", "sess-m2"]
    assert all(s["source"] == "imported" for s in merged["sessions"][-2:])
    assert [w["id"] for w in merged["workspaces"]][-2:] == ["ws-m1", "ws-m2"]


def test_import_preserves_optional_fields_roundtrip(client: TestClient) -> None:
    call = make_call(
        "c-opt",
        turn=2,
        preview="预览内容",
        raw={"request": {"model": "deepseek-chat"}, "response": {"content": "ok"}},
        tokenUsage={"input": 10, "output": 20, "total": 30},
        timing={
            "timeToFirstTokenMs": 100,
            "generationMs": 900,
            "throughputTokPerSec": 22.2,
        },
        error={"code": "E1", "message": "msg", "detail": "detail"},
    )
    rounds = [
        {
            "round": 1,
            "title": "第一轮",
            "startTime": "2026-12-16T09:00:00.000+08:00",
            "endTime": "2026-12-16T09:00:02.500+08:00",
            "callIds": ["c-opt"],
        }
    ]
    session = make_session(
        session_id="sess-opt",
        workspace_id="ws-opt",
        rounds=rounds,
        calls=[call],
    )
    payload = make_dataset(
        workspaces=[{"id": "ws-opt", "name": "可选字段工作区"}],
        sessions=[session],
    )

    response = _post(client, payload)

    assert response.status_code == 201
    merged = client.get("/api/v1/dataset").json()
    imported = next(s for s in merged["sessions"] if s["id"] == "sess-opt")
    assert imported["rounds"] == rounds
    imported_call = imported["calls"][0]
    assert imported_call["turn"] == 2
    assert imported_call["preview"] == "预览内容"
    assert imported_call["raw"] == call["raw"]
    assert imported_call["tokenUsage"] == {"input": 10, "output": 20, "total": 30}
    assert imported_call["timing"] == {
        "timeToFirstTokenMs": 100,
        "generationMs": 900,
        "throughputTokPerSec": 22.2,
    }
    assert imported_call["error"] == {"code": "E1", "message": "msg", "detail": "detail"}


def test_concurrent_import_same_session_only_one_succeeds(data_dir: Path) -> None:
    payload_bytes = json.dumps(make_dataset()).encode("utf-8")
    successes: list[dict] = []
    failures: list[AppError] = []
    guard = threading.Lock()

    def worker() -> None:
        try:
            result = dataset_service.import_dataset(payload_bytes)
            with guard:
                successes.append(result)
        except AppError as exc:
            with guard:
                failures.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(successes) == 1
    assert len(failures) == 3
    assert all(
        exc.code in {"DUPLICATE_SESSION_ID", "STORAGE_ERROR"} for exc in failures
    )
    files = _imported_files(data_dir)
    assert len(files) == 1
    persisted = json.loads(files[0].read_text(encoding="utf-8"))
    assert [s["id"] for s in persisted["sessions"]] == ["sess-import-1"]
