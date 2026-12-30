import json
import pytest
from rotalm.storage.catalog import Catalog
from rotalm.reports.render import collect, render
from rotalm.core.errors import DomainError
from rotalm.worker.queue import Queue, work
from rotalm.cli import main


def test_empty(tmp_path):
    db = Catalog(tmp_path)
    key = db.create()
    db.transition(key, "blocked", "resource")
    data = collect(db, key)
    assert data["errors"] == ["blocked"]
    assert b"Sem registros" in render(data, "md")
    data["errors"] = []
    assert render(data, "pdf").startswith(b"%PDF")
    with pytest.raises(DomainError):
        collect(db, "../outside")


def test_formats(tmp_path, monkeypatch):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    db = Catalog(tmp_path)
    q = Queue(db)
    a, b = [q.submit("demo", dict(policy=k), k) for k in ("lru", "none")]
    work(tmp_path, "cpu")
    work(tmp_path, "cpu")
    d = collect(db, a, b)
    assert d["differences"]["loads"]["delta"] == 3 and d["negative"]
    assert json.loads(render(d, "json")) == d
    assert b"3" in render(d, "html")
    assert (
        main(["report", a, "--format", "md", "--output", str(tmp_path / "d.md")]) == 0
    )
    assert "Execução" in (tmp_path / "d.md").read_text("utf8")
    d["observations"] = [
        dict(
            arm="A",
            cache="fria",
            policy="lru",
            capacity=2,
            case="ação <script>" + "x" * 90,
            metrics=dict(latency_ns=200, quality=97, ttft_ns=8),
        )
    ] * 60
    html = render(d, "html").decode()
    assert "<script>" not in html and html.count("<svg") == 3 and "<table>" in html
    pdf = render(d, "pdf")
    assert pdf == render(d, "pdf") and pdf.count(b"/Type /Page") > 5
