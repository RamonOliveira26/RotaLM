import runpy
from copy import deepcopy
import pytest


def test_reject():
    module = runpy.run_path("scripts/accept_exact.py")
    validate = module["validate"]
    rows = [
        dict(
            case=case,
            mode=mode,
            input_id=case,
            outputs=[1, 2],
            routes={"0.0.0.ids": [1, 2]},
            parity={"exact": True},
            calls=1,
            loads=2,
            reads=16,
            capacity=16,
            peak_pool=16,
        )
        for case in module["CASES"]
        for mode in module["MODES"]
    ]
    assert validate(rows)
    assert not validate(rows[:-1])
    for field, value in [
        ("outputs", [2, 1]),
        ("loads", 0),
        ("reads", 0),
        ("calls", 0),
        ("degraded", True),
        ("capacity", 32),
        ("peak_pool", 17),
        ("parity", {"exact": False}),
    ]:
        changed = deepcopy(rows)
        changed[-1][field] = value
        assert not validate(changed)


@pytest.mark.model
@pytest.mark.slow
def test_live():
    report = runpy.run_path("scripts/accept_exact.py")["run"](False)
    if report["status"] == "blocked_external":
        pytest.skip(report["reason"])
    assert report["status"] == "pass"
