from io import BytesIO
import json
from zipfile import ZipFile
from statistics import mean
import pytest
from rotalm.reports.bundle import make, verify, safe
from rotalm.cli import main
from rotalm.storage.catalog import Catalog
from rotalm.worker.queue import Queue, work


def test_bundle(tmp_path, monkeypatch):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    db = Catalog(tmp_path)
    q = Queue(db)
    a, b = [q.submit("demo", dict(policy=k), "secret-" + k) for k in ("lru", "none")]
    work(tmp_path, "cpu")
    work(tmp_path, "cpu")
    blob = make(db, a, b)
    assert b"secret-" not in blob and blob == make(db, a, b)
    assert verify(blob)["rows"] == 2
    path = tmp_path / "teste.zip"
    assert main(["export", a, "--output", str(path)]) == 0
    assert main(["verify-bundle", str(path)]) == 0
    with ZipFile(BytesIO(blob)) as archive:
        data = {k: archive.read(k) for k in archive.namelist()}
    for bad, match in [
        ("edit", "table.csv"),
        ("remove", "Ausente"),
        ("path", "Caminho"),
    ]:
        out = BytesIO()
        with ZipFile(out, "w") as z:
            for name, body in data.items():
                if name == "table.csv":
                    if bad == "edit":
                        body = body.replace(b"loads,5", b"loads,9")
                    elif bad == "remove":
                        continue
                    else:
                        name = "../table.csv"
                z.writestr(name, body)
        with pytest.raises(ValueError, match=match):
            verify(out.getvalue())
    assert all(safe(x).startswith("'") for x in ("  =1", "-1", "+1", "@x", "\tfoo"))


def test_recompute(tmp_path):
    from rotalm.bench.protocol import Study
    from rotalm.config.schema import Settings
    from rotalm.bench.runner import run

    key = "1" * 32
    db = Catalog(tmp_path)
    study = Study(
        settings=Settings(paired_with="lru", policy="contextual"), cache=("cold",)
    )
    assert run(study, tmp_path / "campaigns" / key)["status"] == "complete"
    with ZipFile(BytesIO(make(db, key))) as z:
        obs = json.loads(z.read("observations.json"))
        expected = json.loads(z.read("summary.json"))["effects"]["cold"]["metrics"][
            "gain_pct"
        ]["mean"]
        costs = {(r["pair"], r["arm"]): r["metrics"]["ttft_ns"] for r in obs}
        assert mean(
            100 * (1 - costs[i, "B"] / costs[i, "A"]) for i in [0, 1]
        ) == pytest.approx(expected)
