import json
from pathlib import Path
import pytest
from scripts.study_exact import study, audit
from rotalm.bench.series import PLAN, launch, load
from rotalm.bench.freeze import read_plan


def test_series():
    p = read_plan(PLAN)
    data = study(p)
    assert len(data["rows"]) == 48 and len(audit(data, p)) == 16
    data["rows"].pop()
    with pytest.raises(ValueError):
        audit(data, p)


def test_death(tmp_path: Path):
    script = tmp_path / "worker.py"
    script.write_text("raise SystemExit(7)")
    target = tmp_path / "failed.json"
    with pytest.raises(RuntimeError):
        launch(script, target, read_plan(PLAN))
    assert json.loads(target.read_bytes())["exit_code"] == 7
    with pytest.raises(ValueError):
        load(target)
    with pytest.raises(FileExistsError):
        launch(script, target, read_plan(PLAN))
