from fastapi.testclient import TestClient

from backend.main import app


def test_health_endpoints():
    client = TestClient(app)
    r1 = client.get("/health")
    r2 = client.get("/api/v1/health")
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["status"] == "ok"
    assert r1.json()["payment_adapter"] == "local_sandbox"
