from pathlib import Path
import pytest
from rotalm.bench.freeze import validate, read_plan
from rotalm.bench.microstudy import trial
from rotalm.bench.protocol import read


def test_envelope(tmp_path):
    path = Path("examples/studies/technical.json")
    data = read_plan(path)
    assert validate(data) == 96
    for changes in [
        dict(reserved=["email-pt"]),
        dict(reps=30),
        dict(calibration="other"),
        dict(confirmatory=True),
    ]:
        with pytest.raises(ValueError):
            validate({**data, **changes})
    assert read(path.with_name("live-pilot.json")).stage == "pilot"
    copy = tmp_path / path.name
    copy.write_bytes(path.read_bytes())
    copy.with_suffix(".sha256").write_text("bad")
    with pytest.raises(ValueError):
        read_plan(copy)


def test_small():
    r = [
        trial("email-pt", p, trace=True)
        for p in ("native", "lru", "fixed", "contextual")
    ]
    assert len({(i["output"], i["routes"]) for i in r}) == 1
    assert trial("email-pt", "mass")["pairs"] < r[0]["pairs"]
    with pytest.raises(ValueError):
        trial("test", "lru")
