from rotalm.core.progress import progress
from rotalm.bench.protocol import Study
from rotalm.bench.runner import persist
from rotalm.config.schema import Settings
from rotalm.worker.queue import Queue
from rotalm.storage.catalog import Catalog
from rotalm.api.runs import validated
from rotalm.core.errors import DomainError
import pytest
from types import SimpleNamespace


def test_partial(tmp_path, monkeypatch):
    study = Study(
        settings=Settings(policy="contextual", paired_with="lru"), cache=("cold",)
    )
    with pytest.raises(DomainError):
        validated(study.model_copy(update={"index_id": "privileged"}))
    db = Catalog(tmp_path)
    q = Queue(db)
    run = q.submit("campaign", {"study": study.model_dump(mode="json")}, "p")
    q.submit("demo", {}, "d")
    assert progress(db, run).ahead == 1
    folder = tmp_path / "campaigns" / run
    folder.mkdir(parents=True)
    study.freeze(folder / "plan.json")
    for i, (arm, state) in enumerate([("A", "pass"), ("B", "failed"), ("B", "pass")]):
        persist(
            folder / f"attempt-{i}.json",
            dict(
                id=str(i),
                status=state,
                sequence=i,
                arm=arm,
                pair=study.pairs()[0],
                study=study.digest,
            ),
        )
        p = progress(db, run)
        assert (
            p.pairs == 2
            and p.completed == int(i == 2)
            and p.failures == int(i > 0)
            and p.sha256 == study.digest
        )
    monkeypatch.setattr(
        "rotalm.bench.protocol.shutil.disk_usage", lambda p: SimpleNamespace(free=2)
    )
    assert "disco" in study.blockers()
