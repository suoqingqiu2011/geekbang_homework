"""健康检查接口测试（脚手架示例）。"""

from fastapi.testclient import TestClient

from app import __version__


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {
        "status": "ok",
        "service": "agent-trajectory-api",
        "version": __version__,
    }


def test_health_response_has_expected_fields(client: TestClient) -> None:
    body = client.get("/api/v1/health").json()

    assert set(body.keys()) == {"status", "service", "version"}
    assert body["version"] == "1.0.0"
