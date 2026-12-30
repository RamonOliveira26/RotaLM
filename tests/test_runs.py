from concurrent.futures import ThreadPoolExecutor
import json
from fastapi.testclient import TestClient
import pytest
from rotalm.api.app import create_app
from rotalm.worker.queue import work, Queue
from rotalm.storage.catalog import Catalog
from rotalm.core.errors import DomainError

URL = "http://127.0.0.1:8765"
HEAD = {"Origin": URL, "X-RotaLM": "1"}
P = "/api/v1"
R = P + "/runs"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    app = create_app(tmp_path, workers=False)
    with TestClient(app, base_url=URL, headers=HEAD) as c:
        assert c.post(P + "/session", json={"code": app.state.code}).is_success
        yield c


def test_runs(client, tmp_path):
    c = client
    body = dict(key="k", capacity=2)
    a = c.post(R, json=body)
    assert a.status_code == 202
    run = a.json()["run_id"]
    path = a.headers["location"]
    assert c.post(R, json=body).json() == a.json()
    assert c.post(R, json={**body, "capacity": 3}).status_code == 409
    for args in [
        dict(capacity=5),
        dict(text="secret"),
        dict(policy="native"),
        dict(resource="mini", policy="lru"),
    ]:
        assert not c.post(R, json={**body, **args}).is_success
    assert c.get(R + "?state=queued").json()["items"][0]["run_id"] == run
    assert c.post(path + "/retry", json=dict(key="x")).status_code == 400
    assert c.post(path + "/cancel").json()["status"] == "cancelled"
    b = c.post(path + "/retry", json=dict(key="x"))
    assert b.json()["run_id"] != run
    work(tmp_path, "cpu")
    detail = c.get(b.headers["location"]).json()
    assert (
        detail["status"] == "succeeded"
        and detail["previous"] == run
        and detail["result"]
    )
    assert c.get(R + "?limit=1").json()["next"]
    assert c.post(b.headers["location"] + "/cancel").json() == detail


def test_plan(client):
    c = client
    path = P + "/campaigns"
    study = {"settings": {"policy": "contextual", "paired_with": "lru"}}
    preview = c.post(path + "/plan", json=study).json()
    data = {"key": "camp", "study": study, "sha256": preview["sha256"]}
    assert (
        c.post(path, json={**data, "study": {**study, "threads": 2}}).status_code == 409
    )
    assert c.post(path, json=data).status_code == 202
    assert (
        c.post(path + "/plan", json={**study, "cases": ["../tmp"]}).status_code == 422
    )


def test_cancel_race(tmp_path):
    q = Queue(Catalog(tmp_path))
    run = q.submit("demo", {}, "a")
    job = q.claim()
    q.db.transition(run, "running")
    q.db.transition(run, "finalizing")
    result = q.db.publish(run, b"{}")
    with ThreadPoolExecutor(2) as t:
        tasks = [t.submit(q.cancel, run), t.submit(q.finish, job, "succeeded", result)]
        for task in tasks:
            task.result()
    with q.db.connect() as db:
        key = db.execute("SELECT result FROM jobs").fetchone()[0]
        assert (q.state(run), key) in [("cancelled", None), ("succeeded", result)]


def test_fail_private(client, tmp_path, monkeypatch):
    app = client.app
    monkeypatch.setattr(app.state.services, "prepare_model", lambda: None)
    from rotalm.core.services import Services
    from rotalm.core.resources import Resource

    def fail(self):
        raise DomainError("INTEGRITY")

    monkeypatch.setattr(Services, "prepare_model", fail)
    rid = client.post(
        P + "/prepare", json={"key": "a", "resource": "granite-cpu"}
    ).json()["run_id"]
    work(tmp_path, "cpu")
    assert client.get(R + "/" + rid).json()["status"] == "failed"
    monkeypatch.setattr(
        app.state.services,
        "resources",
        lambda: dict(
            capabilities=dict(
                observed=dict(torch=True, inference=True), cpu_candidate=True
            )
        ),
    )
    real = app.state.resources.require
    monkeypatch.setattr(
        app.state.resources,
        "require",
        lambda k, i: Resource(id=i, kind=k, compatible=["native"])
        if k == "models"
        else real(k, i),
    )
    body = dict(key="a", resource="granite-cpu", policy="native", text="privado-123")
    path = client.post(R, json=body).headers["location"]
    assert client.post(path + "/cancel").is_success and not app.state.queue.private
    assert not client.post(path + "/retry", json={"key": "new"}).is_success
    with app.state.db.connect() as db:
        assert all(
            "privado" not in json.dumps(json.loads(row[0]))
            for row in db.execute("SELECT body FROM jobs")
        )
