import json
from itertools import repeat
from fastapi.testclient import TestClient
from rotalm.api.app import create_app
from rotalm.core.analysis import page
from rotalm.cli import main
from rotalm.worker.queue import work
from rotalm.core.identity import canonical


def test_large():
    row = dict(layer=1, token_pos=3, experts=[1, 2], phase="decode")
    view = page(repeat(row, 2000000), offset=1999998)
    assert (
        len(view.items) == 2
        and view.next is None
        and view.demands == 4000000
        and view.hits is None
    )


def test_analysis(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    app = create_app(tmp_path, workers=False)
    db = app.state.db
    url = "http://127.0.0.1:8765"
    prefix = "/api/v1"
    with TestClient(app, base_url=url, headers={"Origin": url, "X-RotaLM": "1"}) as c:
        c.post(prefix + "/session", json={"code": app.state.code})
        a, b, third = [
            c.post(prefix + "/runs", json={"key": str(i), "policy": p}).json()["run_id"]
            for i, p in enumerate(("lru", "fifo", "lfu"))
        ]
        assert (
            main(["cancel", third]) == 0
            and json.loads(capsys.readouterr().out)["status"] == "cancelled"
        )
        assert c.get(prefix + "/runs/" + third + "/summary").status_code == 400
        for _ in range(2):
            work(tmp_path, "cpu")
        path = prefix + "/runs/" + a
        summary = c.get(path + "/summary").json()
        assert (
            summary["metrics"]["hits"] == 3 and summary["metrics"]["energy_j"] is None
        )
        assert summary["missing"]["energy_j"]
        rows = []
        for offset in (0, 3):
            pg = c.get(path + f"/routes?limit=3&offset={offset}").json()
            rows.extend(pg["items"])
        assert pg["next"] is None and pg["total"] == summary["routes"] == len(rows) == 4
        assert [len(r["hits"]) for r in rows] == [0, 1, 2, 0]
        assert c.get(path + "/routes?layer=0&start=1&stop=3").json()["hits"] == 3
        assert c.get(path + "/routes?start=2&stop=2").status_code == 400
        assert c.get(path + "/routes?limit=257").status_code == 422
        assert main(["compare", a, b]) == 0
        result = json.loads(capsys.readouterr().out)
        assert (
            c.post(prefix + "/comparisons", json=dict(left=a, right=b)).json() == result
        )
        assert "hits" in result["differences"]
        x = db.create()
        for state in ("preparing", "running", "finalizing"):
            db.transition(x, state)
        artifact = db.publish(
            x, canonical(dict(run_id=x, status="succeeded", profile="other"))
        )
        db.transition(x, "succeeded")
        pair = dict(left=a, right=x)
        assert c.post(prefix + "/comparisons", json=pair).status_code == 400
        exp = c.post(
            prefix + "/comparisons", json=dict(**pair, exploratory=True)
        ).json()
        assert (
            "profile" in exp["incompatible"]
            and not exp["causal"]
            and not exp["differences"]
        )
        key = c.post(prefix + "/exports", json={"run_id": a}).json()["artifact_id"]
        download = c.get(prefix + "/artifacts/" + key)
        assert (
            "parameters" not in download.json()
            and download.headers["content-type"] == "application/json"
        )
        assert c.get(prefix + "/artifacts/" + artifact).status_code == 404
        db._path(x, artifact).rename(tmp_path / "detached")
        assert c.get(prefix + "/runs/" + x + "/summary").status_code == 409
