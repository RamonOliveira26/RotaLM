from dataclasses import replace
import pytest
from rotalm.bench.quality import paired, Answer, blind, consensus
from rotalm.data.tasks import tasks


def test_scores():
    bank = [t for t in tasks() if t.family == "math-00" or t.id == "python-00-a"]
    rows = [
        Answer(t.id, a, "2,5 7,5" if a == "native" else "5 8", "eos", 10)
        for t in bank
        for a in ("native", "trial")
    ]
    report = paired(bank, rows[::-1], "native", "trial")
    assert report["arms"]["native"]["macro"] == report["arms"]["trial"]["macro"] == 50
    assert report["human"] is None
    rows[1] = replace(rows[1], text=None, end="failed")
    rows[3] = replace(rows[3], text="", end="length")
    bad = paired(bank, rows, "trial", "native")
    assert bad["loss"] is None and bad["arms"]["trial"]["counts"] == {
        "failed": 1,
        "length": 1,
        "empty": 1,
        "eos": 1,
    }
    with pytest.raises(ValueError):
        paired(bank, rows[:-1], "native", "trial")
    empty = paired(
        bank, [Answer(r.task_id, r.arm, "?", "eos", 3) for r in rows], "native", "trial"
    )
    assert not empty["reference_informative"] and empty["loss"] == 0


def test_review():
    task = tasks()[0]
    pair = [Answer(task.id, arm, "texto", "eos", 1) for arm in ("a", "b")]
    forms, key = blind(task, pair, 17)
    assert (forms, key) == blind(task, pair[::-1], 17) and all(
        "arm" not in form for form in forms
    )
    with pytest.raises(ValueError):
        blind(task, [replace(pair[0], private=True), pair[1]], 17)
    votes = consensus({"a": {"R1": 0, "R2": 60}, "b": {"R1": 80, "R2": 80}}, set(key))
    assert votes["R1"]["score"] is None and votes["R2"]["score"] == 70
    assert consensus({}, set(key)) is None
