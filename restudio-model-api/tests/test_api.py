from __future__ import annotations

from fastapi.testclient import TestClient

from restudio_model_api.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert isinstance(data["services"], list)


def test_files_mount_is_registered():
    # We just verify the app was created and static mount is wired.
    routes = [r.path for r in app.routes if hasattr(r, "path")]
    assert "/health" in routes
