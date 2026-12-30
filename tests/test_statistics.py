from dataclasses import replace
import pytest
from rotalm.bench.statistics import Pair, analyze


def test_constant():
    rows = [Pair(str(i), str(i), 0, 100, 80, 90, 89) for i in range(6)]
    result = analyze(rows)
    assert (
        result["gain_pct"]["ci"] == [20.0, 20.0] and result["speedup"]["mean"] == 1.25
    )
    assert result["quality_pp"]["mean"] == -1.0 and result["delta"]["p95"] == -20.0
    assert result == analyze(rows[::-1])
    more = analyze(rows + [replace(p, repetition=1) for p in rows])
    assert more["families"] == 6 and more["delta"] == result["delta"]
    assert (
        analyze([replace(p, control=80, treatment=100) for p in rows])["gain_pct"][
            "mean"
        ]
        == -25
    )


def test_limits():
    p = Pair("a", "p", 0, 100.0, 80.0)
    assert analyze([p])["gain_pct"]["ci"] is None
    assert analyze([replace(p, treatment=None)])["missing"] == 1
    assert analyze([replace(p, control=0)])["gain_pct"] is None
    with pytest.raises(ValueError):
        analyze([p, p])
    rows = [
        p,
        Pair("a", "p", 1, 200, 160),
        Pair("a", "q", 0, 100, 100),
        Pair("b", "j", 0, 100, 90),
    ]
    assert analyze(rows)["gain_pct"]["mean"] == 10.0
    assert analyze(rows, minimum=2, comparisons=2)["gain_pct"]["ci"] == [10.0, 10.0]
