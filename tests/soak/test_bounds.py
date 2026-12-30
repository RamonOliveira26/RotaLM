import pytest
import runpy
from pathlib import Path


def test_quota():
    scope = runpy.run_path(
        str(Path(__file__).resolve().parents[2] / "scripts" / "soak.py")
    )
    for cycles in (7, 513):
        with pytest.raises(ValueError):
            scope["run"](cycles)
