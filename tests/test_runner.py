from rotalm.bench.protocol import Study
from rotalm.config.schema import Settings
from rotalm.bench.runner import run, results, terminate
import pytest


def tiny(**options):
    return Study(
        settings=Settings(policy="contextual", paired_with="lru"),
        cases=("email-pt",),
        families=("email",),
        **options,
    )


def test_resume(tmp_path):
    study = tiny()
    processes = []

    def start(p):
        assert all(x.poll() is not None for x in processes)
        processes.append(p)
        if len(processes) == 2:
            terminate(p)

    failed = run(study, tmp_path, started=start)
    assert failed["status"] == "failed" and failed["valid"] == 1
    done = run(study, tmp_path, started=start)
    assert done == dict(status="complete", valid=4, attempts=5, failures=1)
    rows = results(tmp_path, study)
    assert rows[0]["arm"] == "A" and rows[1]["arm"] == rows[2]["arm"] == "B"
    good = [r["observation"] for r in rows if r["status"] == "pass"]
    assert [r["warmups"] for r in good] == [0, 0, 2, 2]
    assert all(r["timing"]["tokens"] == 4 for r in good)
    assert run(study, tmp_path) == done
    with pytest.raises(ValueError):
        run(tiny(gain_pct=6.0), tmp_path)


def test_limits(tmp_path):
    assert (
        run(tiny(), tmp_path / "cancel", cancel=lambda: True)["status"] == "cancelled"
    )
    assert run(tiny(disk_limit_bytes=2000), tmp_path / "space")["status"] == "budget"
    calls = []

    def cancel():
        calls.append(True)
        return len(calls) > 1

    assert run(tiny(), tmp_path / "active", cancel=cancel)["status"] == "cancelled"
