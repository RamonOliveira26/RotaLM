from dataclasses import asdict
import json
import pytest
from rotalm.policy.predict import Forecast, predict, evaluate
from rotalm.policy.history import History
from rotalm.policy.search_exact import Corpus, Result


def test_mixture():
    h = History(1, 4)
    meta = Corpus("tiny", "1", 12, 4, 0, "decode", 1, "test", 0)
    assert not predict(meta, h, 2).sources
    signal = Result((("p", 1.0),), (1.0, 1.0, 0.0, 0.0), 1, 10, 128, 1)
    first = predict(meta, h, 2, signal)
    logged = Forecast(**json.loads(json.dumps(asdict(first))))
    assert logged.top(2) == first.top(2) == (0, 1)
    assert first.duration_ns >= 10 and sum(first.probabilities) == pytest.approx(2)
    for pos in range(5):
        h.observe("decode", pos, 0, (0, 1) if pos % 2 == 0 else (2, 3))
    transition = predict(meta, h, 2, mix=(0, 0, 1), smoothing=0)
    assert transition.top(2) == (2, 3)
    assert predict(meta, h, 2, mix=(0, 1, 0)).top(2) == (0, 1)
    assert predict(meta, h, 2, mix=(1, 0, 0)).probabilities == ()
    combo = predict(meta, h, 2, signal)
    assert all(0 <= x <= 1 for x in combo.probabilities)
    assert sum(combo.probabilities) == pytest.approx(2)
    assert len(combo.sources) == 3
    with pytest.raises(ValueError):
        predict(meta, h, 2, Result((), (float("nan"), 0, 0, 0), 1, 1, 1, 1))


def test_uniform():
    h = History(1, 4)
    meta = Corpus("tiny", "1", 12, 4, 0, "decode", 1, "test", 0)
    uniform = predict(meta, h, 2, Result((), (0.5,) * 4, 2, 7, 10, 1))
    score = evaluate(
        [(uniform, (0, 1)), (uniform, (2, 3)), (predict(meta, h, 2), (1, 2))], 2
    )
    assert score["brier"] == 0.25 and score["abstention"] == pytest.approx(1 / 3)
    assert score["precision"] == score["coverage"] == 0.5
    assert score["calibration"][5] == (8, 0.5, 0.5)
