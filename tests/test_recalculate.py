import json
from pathlib import Path
import pytest
from scripts.recalculate import audit, digest


def test_recreate(tmp_path):
    for name, n in [("h1-h3.json", 16), ("h2.json", 8)]:
        path = Path("docs/pesquisa") / name
        assert len(audit(path)[1]) == n
        envelope = json.loads(path.read_bytes())
        envelope["data"]["summary"][0]["tpot_ns"] += 10
        envelope["sha256"] = digest(envelope["data"])
        copy = tmp_path / name
        copy.write_text(json.dumps(envelope))
        with pytest.raises(ValueError, match="Quadro"):
            audit(copy)
