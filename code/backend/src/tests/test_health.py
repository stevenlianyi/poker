"""探活与请求号（S1 验收：`/api/health` 返回 ok/version）。"""

from config.basicSettings import VERSION


def test_health_ok(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["version"] == VERSION == "0.1.0"
    assert body["time"]
    assert isinstance(body["uptime_seconds"], int)
    assert response.headers.get("X-Request-Id")


def test_health_is_public_and_json(client):
    response = client.get("/api/health")
    assert response.headers["content-type"].startswith("application/json")


def test_request_id_is_echoed(client):
    response = client.get("/api/health", headers={"X-Request-Id": "abc123def456"})
    assert response.headers.get("X-Request-Id") == "abc123def456"
