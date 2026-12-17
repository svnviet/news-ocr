import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_health_is_open(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_ocr_requires_api_key(client):
    r = client.post("/ocr", files={"file": ("a.png", b"x", "image/png")})
    assert r.status_code == 401


def test_correlation_id_is_echoed(client):
    pytest.importorskip("svn_obskit")
    r = client.get("/health", headers={"x-correlation-id": "abc-123"})
    assert r.headers.get("x-correlation-id") == "abc-123"
