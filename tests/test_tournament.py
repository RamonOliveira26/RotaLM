from dataclasses import replace
import pytest
from rotalm.data.splits import Item, Split, normalize
from rotalm.core.identity import fingerprint
from rotalm.replay.tournament import tournament, Trial, POLICIES, freeze


def test_order(tmp_path):
    texts = ["Implemente uma função", "Escreva código", "Isto", "Reservado"]
    trials = [
        Trial(str(i), text, ((0, 1), (1, 2), (2, 3), (0, 1)))
        for i, text in enumerate(texts)
    ]
    plan = Split(
        tuple(
            (
                Item(
                    t.id,
                    t.id,
                    "v",
                    "pt",
                    "code",
                    "synthetic",
                    fingerprint(normalize(t.text)),
                ),
                part,
            )
            for t, part in zip(
                trials, ["calibration", "validation", "validation", "test"], strict=True
            )
        ),
        17,
        (),
    )

    def run(**kw):
        return tournament(plan, trials[:3], experts=4, k=2, capacity=2, **kw)

    a = run()
    b = run(policies=POLICIES[::-1])
    assert a["results"] == b["results"] and a["selected"] == b["selected"]
    assert a["mode"] == "simulation" and a["selected"]["policy"] != "declared"
    assert any(row["waits"] for row in a["rows"] if row["delayed"])
    assert any(row["queries"] and row["cost_ns"] > 0 for row in a["rows"])
    assert any(
        "cost_or_unknown" in row["reasons"] for row in a["rows"] if row["id"] == "2"
    )
    costly = run(fixed_ms=5, waste_ms=8)
    assert not any(row["queries"] for row in costly["rows"])
    assert not any(
        row["issued"] for row in costly["rows"] if row["policy"] == "indexed"
    )
    with pytest.raises(ValueError):
        tournament(plan, trials, experts=4, k=2, capacity=2)
    with pytest.raises(ValueError):
        run(grid=(3,))
    with pytest.raises(ValueError):
        tournament(
            plan,
            [replace(trials[0], text="alterado"), *trials[1:3]],
            experts=4,
            k=2,
            capacity=2,
        )
    path = tmp_path / "selection.json"
    freeze(a, path)
    with pytest.raises(FileExistsError):
        freeze(b, path)
    print(len(a["rows"]), a["selected"], costly["selected"])
