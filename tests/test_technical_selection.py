import pytest
from scripts.study_selection import study, audit
from rotalm.bench.freeze import read_plan
from rotalm.bench.series import PLAN
from rotalm.bench.protocol import Study
from rotalm.config.schema import Settings
from rotalm.data.tasks import eligible


def test_control():
    p = read_plan(PLAN)
    d = study(p)
    rows = audit(d, p)
    assert all(
        r["identical"] == 3 and not r["omitted"] for r in rows if r["arm"] == "tau1"
    )
    assert all(
        r["omitted"] == 48 and r["status"] == "pending"
        for r in rows
        if r["arm"] == "mass"
    )
    d["rows"][0]["tokens"] -= 1
    with pytest.raises(ValueError):
        audit(d, p)


def test_no_demo_in_confirmation():
    assert "mixed-00-a" not in eligible()
    with pytest.raises(ValueError, match="desenvolvimento"):
        Study(
            settings=Settings(
                paired_with="lru", policy="contextual", mode="instrumented"
            ),
            cases=("mixed-00-b",),
            families=("mixed-00",),
            validation=("other",),
            reserved=("mixed-00",),
            stage="confirmation",
        )
