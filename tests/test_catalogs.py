import json
from fastapi.testclient import TestClient
from rotalm.api.app import create_app
from rotalm.cli import main

URL = "http://127.0.0.1:8765"
HEAD = {"Origin": URL, "X-RotaLM": "1"}


def paired(app):
    c = TestClient(app, base_url=URL, headers=HEAD)
    assert c.post("/api/v1/session", json={"code": app.state.code}).is_success
    return c


def test_discovery(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    app = create_app(tmp_path, workers=False)
    with paired(app) as c:
        assert main(["catalog"]) == 0
        data = json.loads(capsys.readouterr().out)
        for k, page in data["resources"].items():
            assert page == c.get("/api/v1/" + k).json()
        caps = c.get("/api/v1/capabilities").json()
        assert caps["capabilities"]["cpu_types"] == data["capabilities"]["cpu_types"]
        assert c.get("/api/v1/resources/models/manual").status_code == 400
        assert c.get("/api/v1/resources/models/other").status_code == 404
        assert (
            c.post(
                "/api/v1/prepare", json={"resource": "file:///private", "key": "test"}
            ).status_code
            == 404
        )
        job = c.post("/api/v1/prepare", json={"resource": "sage-e1", "key": "test"})
        assert (
            job.status_code == 202
            and app.state.queue.state(job.json()["run_id"]) == "queued"
        )
        tmp = tmp_path / "truncated"
        tmp.write_bytes(b"PAR1")
        assert main(["catalog", "--register-e1", str(tmp)]) != 0


def test_upload(tmp_path):
    app = create_app(tmp_path, workers=False)
    with paired(app) as c:
        path = "/api/v1/policies"
        assert (
            c.post(
                path,
                content=b'{"schema_version":',
                headers={"content-type": "application/json"},
            ).status_code
            == 422
        )
        payload = dict(schema_version=1, policy="fifo", capacity=4)
        assert c.post(path, json={**payload, "url": "x"}).status_code == 422
        assert c.post(path, json={**payload, "capacity": 5}).status_code == 422
        key = c.post(path, json=payload).json()["id"]
        assert key == c.post(path, json=payload).json()["id"]
        page = c.get(path + "?limit=1").json()
        assert page["next"] == key
        assert key not in [
            i["id"] for i in c.get(path + "?after=" + key).json()["items"]
        ]
        run = app.state.db.create()
        with app.state.db.connect(True) as db:
            db.execute("INSERT INTO config_usage VALUES(?,?)", (run, key))
        assert c.delete(path + "/" + key).status_code == 409
        other = c.post(path, json={**payload, "capacity": 2}).json()["id"]
        assert c.delete(path + "/" + other).is_success
