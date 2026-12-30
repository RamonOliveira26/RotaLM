from rotalm.core.analysis import compare, Summary
from rotalm.core.errors import DomainError
import pytest


def test_costs():
    spec = dict(
        profile="mini",
        hardware="host",
        phase="decode",
        precision="fp32",
        device="cpu",
        revision="v1",
        mode="instrumented",
        source="synthetic",
        capacity=2,
        example=None,
        max_new_tokens=16,
        policy="lru",
    )

    def example(id, latency, **args):
        return Summary(
            run_id=id,
            parameters={**spec, **args},
            metrics={"latency_ns": latency, "energy_j": None},
            missing={"energy_j": "ausente"},
            routes=4,
        )

    a = example("a", 6)
    b = example("b", 9, policy="contextual")
    assert compare(a, b).differences["latency_ns"]["percent"] == 50
    assert compare(b, a).differences["latency_ns"]["percent"] == pytest.approx(-100 / 3)
    assert "energy_j" not in compare(a, b).differences
    with pytest.raises(DomainError):
        compare(a, example("c", 5, precision="bf16"))


def test_effects(tmp_path):
    from rotalm.storage.catalog import Catalog
    from rotalm.core.effects import strata
    from rotalm.core.identity import canonical
    from rotalm.bench.protocol import Study
    from rotalm.bench.runner import persist
    from rotalm.config.schema import Settings

    db = Catalog(tmp_path)
    rid = db.create()
    study = Study(
        settings=Settings(policy="contextual", paired_with="lru"),
        cases=tuple("abcde"),
        families=tuple("ABCDE"),
        cache=("cold",),
    )
    folder = tmp_path / "campaigns" / rid
    folder.mkdir(parents=True)
    study.freeze(folder / "plan.json")
    for pair in study.pairs():
        for i, arm in enumerate("AB"):
            seq = pair["id"] * 2 + i
            row = dict(
                id=str(seq),
                status="pass",
                study=study.digest,
                sequence=seq,
                pair=pair,
                arm=arm,
                observation=dict(
                    timing=dict(ttft_ns=10 + i, total_ns=20), deterministic="control"
                ),
            )
            persist(folder / f"attempt-{seq}.json", row)
    for state in ["preparing", "running", "finalizing"]:
        db.transition(rid, state)
    db.publish(
        rid,
        canonical(
            dict(run_id=rid, status="succeeded", campaign=rid, sha256=study.digest)
        ),
    )
    db.transition(rid, "succeeded")
    view = strata(db, rid)[0]
    assert view.gain == -10 and view.interval == [-10, -10] and view.pairs == 5
