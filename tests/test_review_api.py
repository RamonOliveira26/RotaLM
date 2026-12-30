from fastapi.testclient import TestClient
from rotalm.reports.review import create
from rotalm.api.app import create_app
from rotalm.core.identity import canonical
from rotalm.worker.queue import work, Queue


def test_review(tmp_path):
    url = "http://127.0.0.1:8765"
    app = create_app(tmp_path, workers=False)
    db = app.state.db
    key = create(db, "writing-00-a", {"original": "texto A", "variante": "texto B"})
    with TestClient(app, base_url=url, headers={"Origin": url, "X-RotaLM": "1"}) as c:
        path = "/api/v1/reviews/" + key
        assert c.get(path).status_code == 401
        c.post("/api/v1/session", json={"code": app.state.code})
        r = c.get(path)
        assert (
            len(r.json()) == 2 and "variante" not in r.text and "original" not in r.text
        )
        scores = {x["id"]: dict(correct=50, follows=20, clarity=18) for x in r.json()}
        assert c.post(path, json=dict(grades=scores)).is_error
        body = dict(reviewer="av1", grades=scores)
        assert c.post(path, json=body).is_success
        assert c.post(path, json=body).status_code == 409
        a = Queue(db).submit("demo", {}, "abc")
        work(tmp_path, "cpu")
        route = "/api/v1/reports/"
        data = c.post(route + "download", json=dict(run=a, format="zip")).json()
        assert c.post(route + "verify", json=data).json()["verified"]
        assert c.post(route + "verify", json={"data": "AAAA"}).status_code == 409
        run = db.create()
        db.transition(run, "preparing")
        db.transition(run, "running")
        db.publish(
            run,
            canonical(
                dict(
                    profile="granite-cpu",
                    run_id=run,
                    status="succeeded",
                    text="private",
                )
            ),
        )
        db.transition(run, "finalizing")
        db.transition(run, "succeeded")
        assert c.post(
            route + "download", json=dict(run=run, format="md", details=True)
        ).is_error
