from fastapi.testclient import TestClient

from restudio_model_api.config import settings
from restudio_model_api.main import app


def test_global_auth_boundary_protects_admin_and_files(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "secret")
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/admin/status").status_code == 401
    assert client.get("/admin/status", headers={"Authorization": "Bearer wrong"}).status_code == 403
    assert client.get("/admin/status", headers={"Authorization": "Bearer secret"}).status_code == 200
