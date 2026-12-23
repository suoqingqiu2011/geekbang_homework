"""应用装配层测试：请求日志、统一异常兜底、HTTP 异常映射与静态托管 / SPA 回退。"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.services import dataset_service


def _build_client(*, raise_server_exceptions: bool = True) -> TestClient:
    return TestClient(create_app(), raise_server_exceptions=raise_server_exceptions)


def _write_dist(dist: Path) -> None:
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>index</html>", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")


def test_request_logging_records_metadata_without_body(client: TestClient, caplog) -> None:
    caplog.set_level(logging.INFO, logger="app")

    response = client.post(
        "/api/v1/sessions/import",
        content=b'{"secret-marker": "do-not-log-this-body"}',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    messages = [record.getMessage() for record in caplog.records]
    assert any("POST /api/v1/sessions/import -> 422" in message for message in messages)
    assert all("do-not-log-this-body" not in message for message in messages)


def test_http_405_maps_to_not_found(client: TestClient) -> None:
    response = client.put("/api/v1/dataset")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert response.json()["error"]["message"] == "请求方法不被允许"


def test_unexpected_exception_returns_internal_error_without_stack(
    data_dir: Path, monkeypatch
) -> None:
    def boom() -> dict:
        raise RuntimeError("boom-secret-detail")

    monkeypatch.setattr(dataset_service, "get_dataset", boom)

    with _build_client(raise_server_exceptions=False) as client:
        response = client.get("/api/v1/dataset")

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "INTERNAL_ERROR", "message": "服务内部错误"}
    }
    assert "boom-secret-detail" not in response.text
    assert "Traceback" not in response.text


def test_missing_dist_dir_skips_static_hosting(
    data_dir: Path, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("FRONTEND_DIST_DIR", str(tmp_path / "no-dist"))
    get_settings.cache_clear()
    try:
        with _build_client() as client:
            response = client.get("/")
    finally:
        get_settings.cache_clear()

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_static_hosting_and_spa_fallback(
    data_dir: Path, tmp_path: Path, monkeypatch
) -> None:
    dist = tmp_path / "dist"
    _write_dist(dist)
    (tmp_path / "secret.txt").write_text("TOP-SECRET", encoding="utf-8")
    monkeypatch.setenv("FRONTEND_DIST_DIR", str(dist))
    get_settings.cache_clear()
    try:
        with _build_client() as client:
            root = client.get("/")
            assert root.status_code == 200
            assert root.text == "<html>index</html>"

            spa = client.get("/sessions/sess-main/calls/c-main-01")
            assert spa.status_code == 200
            assert spa.text == "<html>index</html>"

            favicon = client.get("/favicon.svg")
            assert favicon.status_code == 200
            assert favicon.text == "<svg/>"

            asset = client.get("/assets/app.js")
            assert asset.status_code == 200
            assert asset.text == "console.log(1)"

            unknown_api = client.get("/api/v1/unknown")
            assert unknown_api.status_code == 404
            assert unknown_api.json()["error"]["code"] == "NOT_FOUND"

            api_root = client.get("/api")
            assert api_root.status_code == 404
            assert api_root.json()["error"]["code"] == "NOT_FOUND"

            # 路径穿越尝试不应读出 dist 之外的文件，回退为 SPA 入口
            traversal = client.get("/..%2Fsecret.txt")
            assert traversal.status_code == 200
            assert traversal.text == "<html>index</html>"
            assert "TOP-SECRET" not in traversal.text
    finally:
        get_settings.cache_clear()
