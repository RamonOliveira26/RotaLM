from importlib.util import find_spec
import pytest
from fastapi.testclient import TestClient
from rotalm.api.app import create_app
from rotalm.core.generation import generate, Generate
from rotalm.storage.catalog import Catalog
from rotalm.core.analysis import routes


def test_limits(tmp_path):
    app = create_app(tmp_path, workers=False)
    url = "http://127.0.0.1:8765"
    with TestClient(app, base_url=url, headers={"Origin": url, "X-RotaLM": "1"}) as c:
        c.post("/api/v1/session", json={"code": app.state.code})
        assert "python-pt" in c.get("/api/v1/examples").json()
        body = dict(key="test", resource="mini", policy="lru", capacity=2, tau=0.5)
        for patch in [
            {},
            {"consent": True, "capacity": 5},
            {"consent": True, "resource": "granite-cpu"},
            {"policy": "native"},
        ]:
            assert c.post("/api/v1/lab", json={**body, **patch}).status_code == 400
        assert (
            c.post(
                "/api/v1/token-count", json=dict(text="a" * 65537, output=10)
            ).status_code
            == 422
        )


@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_variants(tmp_path):
    db = Catalog(tmp_path)
    cases = [("native", 1), ("lru", 1), ("contextual", 1), ("lru", 0.5)]
    outputs = []
    for policy, tau in cases:
        run = db.create()
        seen = []
        result = generate(
            Generate(
                "mini",
                3,
                trace=True,
                policy=policy,
                tau=tau,
                capacity=2 if policy != "native" else None,
            ),
            db,
            run,
            seen.append,
        )
        assert seen and result["engine_ttft_ns"] > 0
        rows = list(routes(db, run))
        assert len(rows) == result["routes"]
        if policy != "native":
            assert result["executed_pairs"] == sum(len(r["executed"]) for r in rows)
            assert result["read_bytes"] > 0
        if tau < 1:
            assert any(r["omitted"] for r in rows)
        outputs.append(result["tokens"])
    assert outputs[0] == outputs[1] == outputs[2]


def test_repeat_requires_consent(tmp_path):
    app = create_app(tmp_path, workers=False)
    q = app.state.queue
    key = q.submit("trace", dict(profile="mini", tau=0.5), "one")
    q.cancel(key)
    url = "http://127.0.0.1:8765"
    with TestClient(app, base_url=url, headers={"Origin": url, "X-RotaLM": "1"}) as c:
        c.post("/api/v1/session", json={"code": app.state.code})
        assert (
            c.post(f"/api/v1/runs/{key}/retry", json={"key": "repeat"}).status_code
            == 400
        )
