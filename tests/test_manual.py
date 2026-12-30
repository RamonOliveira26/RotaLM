from pathlib import Path
import re
import pytest
from rotalm.cli import main
from rotalm.bench.protocol import read
from rotalm.model.tokenize import EXAMPLES
from rotalm.core.simulation import demo
from rotalm.config.schema import Settings


def test_guide(capsys):
    for path in (Path("README.md"), *Path("docs/operacao").glob("*.md")):
        content = path.read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)]+)\)", content):
            if "://" not in link:
                assert (path.parent / link.split("#")[0]).exists(), link
    assert set(("email-pt", "python-pt")) <= EXAMPLES.keys()
    assert read(Path("examples/pareado.json")).runs == 40
    assert [demo(Settings(capacity=b))["hits"] for b in (2, 4)] == [3, 4]
    for command, option in [
        ("verify", "--profile"),
        ("demo", "--offline"),
        ("replay", "--config"),
        ("compare", "--exploratory"),
        ("report", "--format"),
        ("generate", "--example"),
    ]:
        with pytest.raises(SystemExit) as e:
            main([command, "--help"])
        assert e.value.code == 0 and option in capsys.readouterr().out
