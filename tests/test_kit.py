from pathlib import Path
import json
import runpy

import pytest


def test_reject_wrong_target(tmp_path):
    tools = runpy.run_path(str(Path("scripts/install/install.py")))
    path = tmp_path / "kit.json"
    path.write_text(json.dumps({"platform": "other", "profile": "offline"}))
    with pytest.raises(SystemExit):
        tools["install"](tmp_path, tmp_path / "home", "offline")
    path.write_text(
        json.dumps(
            {
                "platform": tools["target"](),
                "profile": "offline",
                "files": {"file": "0" * 64},
            }
        )
    )
    (tmp_path / "file").write_text("corrupt")
    with pytest.raises(SystemExit):
        tools["install"](tmp_path, tmp_path / "home", "offline")
    assert not (tmp_path / "home").exists()
