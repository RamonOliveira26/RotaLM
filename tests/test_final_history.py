from pathlib import Path
import runpy
import pytest


def test_history(tmp_path, monkeypatch):
    history = runpy.run_path("scripts/finalize.py")["history"]
    monkeypatch.chdir(tmp_path)
    path = Path("docs/execucao/001.md")
    path.parent.mkdir(parents=True)
    path.write_text("**pass**")
    key = "a" * 40
    values = [
        key + " feat(rotalm): [RLM-001] Primeiro",
        str(path.as_posix()),
        "commit-" + key + "\n" + path.as_posix(),
    ]

    def git(*args):
        if "ls-files" in args:
            return values[1]
        if "--name-only" in args:
            return values[2]
        return values[0]

    monkeypatch.setitem(history.__globals__, "git", git)
    assert history(1)[0]["sha"] == key
    with pytest.raises(ValueError):
        history(2)
    values[2] += "\nother"
    with pytest.raises(ValueError):
        history(1)
    values[0] = values[0].replace("001", "002")
    with pytest.raises(ValueError):
        history(1)
