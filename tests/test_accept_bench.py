import json
import runpy
import pytest
from rotalm.bench.audit import audit


@pytest.mark.slow
def test_rebuild(tmp_path):
    accept = runpy.run_path("scripts/accept_bench.py")["accept"]
    first, second = [accept(tmp_path / key) for key in ("x", "y")]
    for mode in ("minimal", "detailed"):
        a, b = first["reports"][mode], second["reports"][mode]
        assert a["plan"] == b["plan"] and a["deterministic"] == b["deterministic"]
        assert audit(tmp_path / "x" / mode) == a and a["valid"] == 4
        assert a["results"]["cold"]["status"] == "pendente"
        for key, value in a["total_ns"].items():
            assert abs(value - b["total_ns"][key]) <= 300 * 10**9
    print(first["difference_ns"], second["difference_ns"], a["deterministic"])
    directory = tmp_path / "x" / "detailed"
    path = next(directory.glob("attempt-*.json"))
    data = json.loads(path.read_bytes())
    data["data"]["observation"]["events"][0]["after"] = [42]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        audit(directory)
