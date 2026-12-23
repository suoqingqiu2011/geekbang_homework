"""通用行为测试：未知 API 路径 404、请求体超限 413、CORS 预检。"""

from fastapi.testclient import TestClient

from app.core.config import get_settings


def test_unknown_api_route_returns_not_found(client: TestClient) -> None:
    response = client.get("/api/v1/unknown")

    assert response.status_code == 404
    assert response.json() == {"error": {"code": "NOT_FOUND", "message": "接口路径不存在"}}


def test_oversized_request_body_returns_413(client: TestClient) -> None:
    max_bytes = get_settings().max_import_bytes
    response = client.post(
        "/api/v1/sessions/import",
        content=b"x" * (max_bytes + 1),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json() == {
        "error": {
            "code": "PAYLOAD_TOO_LARGE",
            "message": "请求体大小超过 5MB 限制",
            "details": [
                {
                    "path": "$",
                    "message": f"请求体大小超过 {max_bytes} 字节上限",
                }
            ],
        }
    }


def test_cors_allows_configured_origin(client: TestClient) -> None:
    origin = get_settings().cors_origin_list[0]
    response = client.options(
        "/api/v1/dataset",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
