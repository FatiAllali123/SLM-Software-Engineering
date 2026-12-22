from fastapi.testclient import TestClient

from Backend.app.main import app

client = TestClient(app)


def _preflight(origin):
    return client.options("/analyze", headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                               "Access-Control-Request-Headers": "content-type"})


def test_the_frontend_origin_is_allowed():
    assert _preflight("http://localhost:5173").headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_other_origins_are_not_allowed():
    assert "access-control-allow-origin" not in _preflight("http://evil.example").headers