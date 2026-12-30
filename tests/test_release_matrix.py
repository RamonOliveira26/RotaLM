import runpy
import pytest
from rotalm.cli import main


def test_matrix():
    m = runpy.run_path("scripts/release_check.py")
    checks = dict.fromkeys(
        (
            *m["BASE"],
            "cpu",
            "cuda",
            "weights",
            "generation",
            "parity",
            "exact",
            "real_report",
        ),
        "pass",
    )
    verify = m["verdict"]
    assert all(verify(checks, k) == "pass" for k in ("offline", "cpu", "cuda"))
    checks.pop("cuda")
    assert (
        verify(checks, "cuda") == "blocked_external" and verify(checks, "cpu") == "pass"
    )
    checks["parity"] = "fail"
    assert verify(checks, "cpu") == "fail"
    checks["browser"] = "skipped"
    assert verify(checks, "offline") == "blocked_external"


def test_verify(monkeypatch, tmp_path):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    assert main(["verify", "--profile", "offline"]) == 0
    with pytest.raises(SystemExit):
        main(["verify", "--profile", "invalid"])
