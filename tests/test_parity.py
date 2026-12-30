from importlib.util import find_spec
import pytest
import numpy as np
import psutil
from rotalm.cli.doctor import granite
from rotalm.bench.parity import compare, run


def test_mutations():
    base = {
        "0.0.0.ids": np.array([2, 3]),
        "0.0.0.weights": np.array([0.8, 0.2]),
        "0.0.state": np.array([[1.0, 2.0], [3.0, 4.0]]),
        "0.logits": np.array([0.5, 0.5000001]),
        "0.token": np.array(1),
        "1.0.state": np.eye(2),
    }
    assert compare(base, base)["near_tie"]
    for key, value in [
        ("0.0.0.ids", base["0.0.0.ids"][::-1]),
        ("0.0.0.weights", base["0.0.0.weights"] * 2),
        ("0.0.state", base["0.0.state"].T),
        ("1.0.state", base["0.0.state"]),
        ("0.token", np.array(0)),
        ("0.logits", np.array([np.nan, 0.5])),
    ]:
        trial = {**base, key: value}
        report = compare(base, trial)
        assert not report["exact"] and report["first"] == key


@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_parity():
    reports = run()
    print(reports)
    assert len(reports) == 4 and all(
        r["exact"] and r["arrays"] == 36 and r["min_margin"] >= 0
        for r in reports.values()
    )


@pytest.mark.model
@pytest.mark.parametrize("case", ["email-pt", "python-pt"])
def test_public(case):
    if psutil.virtual_memory().available < granite()["total"]:
        pytest.skip("RAM FP32 insuficiente")
    assert all(r["exact"] for r in run(case).values())
