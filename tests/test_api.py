from fastapi.testclient import TestClient
from rotalm.api.app import create_app, serve, LIMIT

URL = "http://127.0.0.1:8765"
HEAD = {"Origin": URL, "X-RotaLM": "1"}


def test_session(tmp_path):
    now = [0.0]
    app = create_app(tmp_path, workers=False, clock=lambda: now[0])
    with TestClient(app, base_url=URL) as client:
        assert client.get("/api/v1/health").json() == {"schema_version": 1}
        assert client.get("/api/v1/capabilities").status_code == 401
        url = "/api/v1/session"
        body = {"code": app.state.code}
        for patch in [
            {"Origin": "http://foreign.invalid"},
            {"Host": "example.com"},
            {"X-RotaLM": "0"},
        ]:
            assert (
                client.post(url, json=body, headers={**HEAD, **patch}).status_code
                == 403
            )
        assert (
            client.post(url, headers=HEAD, content="x" * (LIMIT + 1)).status_code == 413
        )
        response = client.post(url, json=body, headers=HEAD)
        assert (
            response.status_code == 200 and "HttpOnly" in response.headers["set-cookie"]
        )
        assert client.post(url, json=body, headers=HEAD).status_code == 403
        assert client.get("/api/v1/capabilities").status_code == 200
        now[0] = 3601
        assert client.get("/api/v1/capabilities").status_code == 401


def test_limits(tmp_path):
    now = [0.0]
    app = create_app(tmp_path, workers=False, clock=lambda: now[0], rate=1)
    now[0] = 300
    with TestClient(app, base_url=URL) as client:
        assert (
            client.post(
                "/api/v1/session", json={"code": app.state.code}, headers=HEAD
            ).status_code
            == 403
        )
        assert client.get("/api/v1/health").status_code == 429
    assert serve("0.0.0.0", 8765, False) == 2
