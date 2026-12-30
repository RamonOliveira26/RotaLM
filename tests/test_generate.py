from argparse import Namespace
from io import StringIO
import json
import sys
from importlib.util import find_spec
import pytest
from rotalm.cli import main
from rotalm.cli import generate as api
from rotalm.core.errors import DomainError
from rotalm.model.backend import OutputEvent
from rotalm.storage.catalog import Catalog


def test_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    assert main(["generate", "--profile", "granite-cpu", "--example", "email-pt"]) == 3
    captured = capsys.readouterr()
    assert "model prepare" in captured.err and not captured.out
    assert main(["generate", "--profile", "mini", "--example", "python-pt"]) == 2


@pytest.mark.parametrize("failure", [KeyboardInterrupt, BrokenPipeError, None])
def test_interrupt_and_private(tmp_path, monkeypatch, failure):
    from rotalm.model.registry import REVISION

    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    folder = tmp_path / "models" / REVISION
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text("{}")

    class Tokenizer:
        chat_template = "control"
        all_special_tokens = []

        def apply_chat_template(self, messages, **kwargs):
            assert messages[0]["content"] == "prompt-privado"
            return [1]

        def decode(self, *a, **kw):
            return "resposta-privada"

    class Stub:
        spec = None

        def __init__(self, **kw):
            self.cancelled = False

        def open(self):
            self.active = True

        def stream(self, req):
            if failure:
                raise failure()
            yield OutputEvent(0, 1, "length")

        def close(self):
            self.active = False

        def cancel(self):
            self.cancelled = True

    monkeypatch.setattr(api, "Native", Stub)
    monkeypatch.setattr(api, "local_tokenizer", Tokenizer)
    monkeypatch.setattr(api, "version", lambda name: "controle")
    monkeypatch.setattr(sys, "stdin", StringIO("prompt-privado"))
    args = Namespace(
        command="generate",
        profile="granite-cpu",
        stdin=True,
        file=None,
        example=None,
        max_new_tokens=1,
        truncate=False,
        json=True,
    )
    db = Catalog(tmp_path)
    run = db.create()
    if failure:
        with pytest.raises(DomainError) as exc:
            api.perform(args, db, run)
        assert exc.value.status == 130
    else:
        output = api.perform(args, db, run)
        assert output["text"] == "resposta-privada"
    with db.connect() as conn:
        assert db._state(conn, run) == ("cancelled" if failure else "succeeded")
    for file in tmp_path.rglob("*"):
        if file.is_file():
            assert b"privad" not in file.read_bytes()


@pytest.mark.skipif(find_spec("torch") is None, reason="requer perfil CPU")
def test_cli_mini(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    responses = []
    for cmd in ("generate", "trace"):
        assert main([cmd, "--profile", "mini", "--json", "--max-new-tokens", "3"]) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["source"] == "synthetic" and result["text"] is None
        responses.append(result)
    a, b = responses
    assert a["tokens"] == b["tokens"]
    assert a["routes"] == 0 and b["routes"] == 2 * (4 + len(b["tokens"]) - 1)
    db = Catalog(tmp_path)
    stored = json.loads(db.read(b["run_id"], b["manifest"]))
    assert "tokens" not in stored and stored["status"] == "succeeded"
    assert (
        sum(len(db.read(b["run_id"], key).splitlines()) for key in b["route_artifacts"])
        == b["routes"]
    )
