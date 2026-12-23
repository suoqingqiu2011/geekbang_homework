"""DELETE /api/v1/sessions/{session_id} 测试：403/404/200、孤立工作区清理与空文件删除。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from tests.factories import make_call, make_dataset, make_session


def _import(client: TestClient, payload: dict) -> dict:
    response = client.post("/api/v1/sessions/import", json=payload)
    assert response.status_code == 201
    return response.json()


def test_delete_sample_session_returns_403(client: TestClient, data_dir: Path) -> None:
    sample_path = data_dir / "samples" / "dataset.json"
    before = sample_path.read_bytes()

    response = client.delete("/api/v1/sessions/sess-main")

    assert response.status_code == 403
    assert response.json() == {
        "error": {"code": "READONLY_SESSION", "message": "内置示例会话为只读，不可删除"}
    }
    assert sample_path.read_bytes() == before


def test_delete_unknown_session_returns_404(client: TestClient) -> None:
    response = client.delete("/api/v1/sessions/sess-not-exist")

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "SESSION_NOT_FOUND", "message": "会话不存在或已被删除"}
    }


def test_delete_last_session_in_file_removes_file(
    client: TestClient, data_dir: Path
) -> None:
    result = _import(client, make_dataset())
    import_id = result["importId"]
    target = data_dir / "imported" / f"{import_id}.json"
    assert target.is_file()

    response = client.delete("/api/v1/sessions/sess-import-1")

    assert response.status_code == 200
    assert response.json() == {"deleted": True, "sessionId": "sess-import-1"}
    assert not target.exists()
    assert list((data_dir / "imported").iterdir()) == []
    merged = client.get("/api/v1/dataset").json()
    assert [s["id"] for s in merged["sessions"]] == [
        "sess-main",
        "sess-error",
        "sess-quick",
    ]


def test_delete_rewrites_file_and_cleans_orphan_workspace(
    client: TestClient, data_dir: Path
) -> None:
    payload = make_dataset(
        workspaces=[
            {"id": "ws-a", "name": "工作区 A"},
            {"id": "ws-b", "name": "工作区 B"},
        ],
        sessions=[
            make_session(
                session_id="sess-a",
                workspace_id="ws-a",
                calls=[make_call("c-a")],
            ),
            make_session(
                session_id="sess-b",
                workspace_id="ws-b",
                calls=[make_call("c-b")],
            ),
        ],
    )
    result = _import(client, payload)
    target = data_dir / "imported" / f"{result['importId']}.json"

    first = client.delete("/api/v1/sessions/sess-a")

    assert first.status_code == 200
    assert target.is_file()
    persisted = json.loads(target.read_text(encoding="utf-8"))
    assert [ws["id"] for ws in persisted["workspaces"]] == ["ws-b"]
    assert [s["id"] for s in persisted["sessions"]] == ["sess-b"]
    assert persisted["schemaVersion"] == "1.0"
    assert persisted["generatedAt"] == payload["generatedAt"]

    second = client.delete("/api/v1/sessions/sess-b")

    assert second.status_code == 200
    assert not target.exists()


def test_delete_twice_returns_404(client: TestClient) -> None:
    _import(client, make_dataset())

    first = client.delete("/api/v1/sessions/sess-import-1")
    second = client.delete("/api/v1/sessions/sess-import-1")

    assert first.status_code == 200
    assert second.status_code == 404
    assert second.json()["error"]["code"] == "SESSION_NOT_FOUND"


def test_delete_only_affects_matching_import_file(
    client: TestClient, data_dir: Path
) -> None:
    first = _import(
        client,
        make_dataset(
            workspaces=[{"id": "ws-a", "name": "A"}],
            sessions=[make_session(session_id="sess-a", workspace_id="ws-a")],
        ),
    )
    second = _import(
        client,
        make_dataset(
            workspaces=[{"id": "ws-b", "name": "B"}],
            sessions=[make_session(session_id="sess-b", workspace_id="ws-b")],
        ),
    )
    second_file = data_dir / "imported" / f"{second['importId']}.json"
    second_before = second_file.read_bytes()

    response = client.delete("/api/v1/sessions/sess-a")

    assert response.status_code == 200
    assert not (data_dir / "imported" / f"{first['importId']}.json").exists()
    assert second_file.read_bytes() == second_before
    merged = client.get("/api/v1/dataset").json()
    imported_ids = [s["id"] for s in merged["sessions"] if s["source"] == "imported"]
    assert imported_ids == ["sess-b"]


def test_delete_with_corrupt_imported_file_returns_500(
    client: TestClient, data_dir: Path
) -> None:
    (data_dir / "imported" / "broken.json").write_text("{broken", encoding="utf-8")

    response = client.delete("/api/v1/sessions/sess-any")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "STORAGE_ERROR"


def test_delete_with_path_like_session_id_is_not_traversal(
    client: TestClient, data_dir: Path
) -> None:
    sample_path = data_dir / "samples" / "dataset.json"
    before = sample_path.read_bytes()

    # URL 编码的斜杠路径不匹配路由（框架层 404/405，统一映射为 NOT_FOUND），不会触碰示例文件
    response = client.delete("/api/v1/sessions/..%2F..%2Fsamples%2Fdataset.json")

    assert response.status_code in (404, 405)
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert sample_path.read_bytes() == before


def test_delete_with_backslash_session_id_treated_as_plain_id(
    client: TestClient, data_dir: Path
) -> None:
    sample_path = data_dir / "samples" / "dataset.json"
    before = sample_path.read_bytes()

    # session_id 仅用于会话标识匹配，不用于构造文件路径（Windows 反斜杠同样不会穿越目录）
    response = client.delete("/api/v1/sessions/..%5Csamples%5Cdataset.json")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SESSION_NOT_FOUND"
    assert sample_path.read_bytes() == before


def test_delete_keeps_workspace_still_referenced_by_remaining_session(
    client: TestClient, data_dir: Path
) -> None:
    payload = make_dataset(
        workspaces=[{"id": "ws-shared", "name": "共享工作区"}],
        sessions=[
            make_session(
                session_id="sess-s1",
                workspace_id="ws-shared",
                calls=[make_call("c-s1")],
            ),
            make_session(
                session_id="sess-s2",
                workspace_id="ws-shared",
                calls=[make_call("c-s2")],
            ),
        ],
    )
    result = _import(client, payload)
    target = data_dir / "imported" / f"{result['importId']}.json"

    response = client.delete("/api/v1/sessions/sess-s1")

    assert response.status_code == 200
    persisted = json.loads(target.read_text(encoding="utf-8"))
    assert [ws["id"] for ws in persisted["workspaces"]] == ["ws-shared"]
    assert [s["id"] for s in persisted["sessions"]] == ["sess-s2"]

