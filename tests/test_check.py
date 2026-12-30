import json
import runpy
import sys


def test_failures_and_timeout(tmp_path):
    run = runpy.run_path("scripts/check.py")["execute"]
    report = tmp_path / "report.json"
    (tmp_path / "test_bad.py").write_text("def test_bad(): assert False")
    assert (
        run(
            {
                "unit": [sys.executable, "-m", "pytest", "-q"],
                "missing": [str(tmp_path / "missing-command")],
            },
            30,
            tmp_path,
            report,
        )
        == 1
    )
    assert json.loads(report.read_text(encoding="utf-8")) == {
        "unit": "fail",
        "missing": "indisponível",
    }
    assert (
        run(
            {"slow": [sys.executable, "-c", "import time; time.sleep(5)"]},
            0.05,
            tmp_path,
            report,
        )
        == 1
    )
    assert json.loads(report.read_text()) == {"slow": "timeout"}
    assert run({"ok": [sys.executable, "-V"]}, 10, tmp_path) == 0
