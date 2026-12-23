"""GET /api/v1/dataset 测试：合并、去重、source 派生、幂等与损坏文件容错。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from tests.factories import make_dataset, make_session


def _write_imported(data_dir: Path, filename: str, content: str | dict) -> Path:
    path = data_dir / "imported" / filename
    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    else:
        path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    return path


def test_get_dataset_returns_sample_sessions_with_source(client: TestClient) -> None:
    response = client.get("/api/v1/dataset")

    assert response.status_code == 200
    body = response.json()
    assert body["schemaVersion"] == "1.0"
    assert body["generatedAt"] == "2026-12-15T11:05:00.000+08:00"
    assert [ws["id"] for ws in body["workspaces"]] == ["ws-1", "ws-2"]
    assert [s["id"] for s in body["sessions"]] == [
        "sess-main",
        "sess-error",
        "sess-quick",
    ]
    assert all(session["source"] == "sample" for session in body["sessions"])


def test_get_dataset_is_idempotent_and_read_only(client: TestClient, data_dir: Path) -> None:
    sample_path = data_dir / "samples" / "dataset.json"
    before = sample_path.read_bytes()

    first = client.get("/api/v1/dataset")
    second = client.get("/api/v1/dataset")

    assert first.status_code == 200
    assert first.json() == second.json()
    assert sample_path.read_bytes() == before
    assert list((data_dir / "imported").iterdir()) == []


def test_get_dataset_merges_imported_and_dedupes_workspaces(
    client: TestClient, data_dir: Path
) -> None:
    imported = make_dataset(
        workspaces=[
            {"id": "ws-1", "name": "不应覆盖示例工作区名称"},
            {"id": "ws-3", "name": "导入工作区"},
        ],
        sessions=[make_session(session_id="sess-import-1", workspace_id="ws-3")],
    )
    _write_imported(data_dir, "b-import.json", imported)

    response = client.get("/api/v1/dataset")

    assert response.status_code == 200
    body = response.json()
    assert [ws["id"] for ws in body["workspaces"]] == ["ws-1", "ws-2", "ws-3"]
    assert body["workspaces"][0]["name"] == "agent-core 研发工作区"
    assert [s["id"] for s in body["sessions"]] == [
        "sess-main",
        "sess-error",
        "sess-quick",
        "sess-import-1",
    ]
    imported_session = body["sessions"][-1]
    assert imported_session["source"] == "imported"
    assert "source" not in json.loads(
        (data_dir / "imported" / "b-import.json").read_text(encoding="utf-8")
    )["sessions"][0]


def test_get_dataset_orders_imported_files_by_filename(
    client: TestClient, data_dir: Path
) -> None:
    first = make_dataset(
        workspaces=[{"id": "ws-a", "name": "A"}],
        sessions=[make_session(session_id="sess-a", workspace_id="ws-a")],
    )
    second = make_dataset(
        workspaces=[{"id": "ws-b", "name": "B"}],
        sessions=[make_session(session_id="sess-b", workspace_id="ws-b")],
    )
    _write_imported(data_dir, "002-second.json", second)
    _write_imported(data_dir, "001-first.json", first)

    body = client.get("/api/v1/dataset").json()

    assert [s["id"] for s in body["sessions"]][-2:] == ["sess-a", "sess-b"]
    assert [ws["id"] for ws in body["workspaces"]][-2:] == ["ws-a", "ws-b"]


def test_get_dataset_skips_empty_imported_file(client: TestClient, data_dir: Path) -> None:
    empty = make_dataset(
        workspaces=[{"id": "ws-empty", "name": "空导入文件工作区"}],
        sessions=[],
    )
    _write_imported(data_dir, "empty.json", empty)

    response = client.get("/api/v1/dataset")

    assert response.status_code == 200
    body = response.json()
    assert [ws["id"] for ws in body["workspaces"]] == ["ws-1", "ws-2"]
    assert [s["id"] for s in body["sessions"]] == [
        "sess-main",
        "sess-error",
        "sess-quick",
    ]


def test_get_dataset_ignores_tmp_and_hidden_files(
    client: TestClient, data_dir: Path
) -> None:
    _write_imported(data_dir, ".tmp-abc.json", "{broken")
    _write_imported(data_dir, ".hidden.json", "{broken")

    response = client.get("/api/v1/dataset")

    assert response.status_code == 200
    assert len(response.json()["sessions"]) == 3


def test_get_dataset_missing_sample_returns_storage_error(
    client: TestClient, data_dir: Path
) -> None:
    (data_dir / "samples" / "dataset.json").unlink()

    response = client.get("/api/v1/dataset")

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "STORAGE_ERROR", "message": "轨迹数据存储读取失败"}
    }


def test_get_dataset_corrupt_imported_file_returns_storage_error(
    client: TestClient, data_dir: Path
) -> None:
    _write_imported(data_dir, "broken.json", "{not-json")

    response = client.get("/api/v1/dataset")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "STORAGE_ERROR"


def test_get_dataset_invalid_imported_structure_returns_storage_error(
    client: TestClient, data_dir: Path
) -> None:
    _write_imported(data_dir, "invalid.json", {"schemaVersion": "1.0", "workspaces": []})

    response = client.get("/api/v1/dataset")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "STORAGE_ERROR"


def test_get_dataset_treats_missing_imported_dir_as_empty(
    client: TestClient, data_dir: Path
) -> None:
    (data_dir / "imported").rmdir()

    response = client.get("/api/v1/dataset")

    assert response.status_code == 200
    assert len(response.json()["sessions"]) == 3
