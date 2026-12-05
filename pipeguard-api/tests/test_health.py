from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_ok_and_runtime_defaults() -> None:
    client = TestClient(app)
    res = client.get("/health")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["autonomy_mode"] in {"SHADOW", "COPILOT", "AUTOPILOT"}
    assert "repair_provider" in body
