import json
from pathlib import Path
import pytest
from rotalm.bench.protocol import read, Study
from rotalm.config.schema import Settings
from rotalm.cli import main


def test_plan(tmp_path, capsys):
    cfg = Settings(policy="contextual", paired_with="lru", repetitions=2)
    plan = Study(settings=cfg, prior_bytes=10, prior_time_ms=30)
    assert plan.runs == 16 and plan.payload()["projected_ms"] == 480
    assert [p["order"] for p in plan.pairs()].count("BA") == 4
    path = tmp_path / "plan.json"
    plan.freeze(path)
    plan.freeze(path)
    with pytest.raises(ValueError):
        Study(settings=cfg, gain_pct=4.0).freeze(path)
    for patch in (
        dict(runs_limit=15),
        dict(training=("python",)),
        dict(stage="confirmation"),
        dict(disk_limit_bytes=100, prior_bytes=10),
        dict(cases=()),
        dict(cache=("cold", "cold")),
    ):
        with pytest.raises(ValueError):
            Study(settings=cfg, **patch)
    with pytest.raises(ValueError):
        Study(settings=Settings())
    assert main(["bench", "plan", "--config", "examples/pareado.json"]) == 0
    actual = json.loads(capsys.readouterr().out)
    example = read(Path("examples/pareado.json"))
    assert actual["sha256"] == example.digest and actual["plan"]["runs"] == 40
    assert actual["plan"]["projected_ms"] is None
