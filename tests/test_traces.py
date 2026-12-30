import json
from pathlib import Path
import sys
import subprocess

import pytest
from rotalm.data.traces import Layout, write, raw, ordered, summary, local
from rotalm.storage.catalog import Catalog

manual = Path("examples/public/manual.jsonl")
layout = Layout(1, 4, positions=4, first=12)


@pytest.mark.parametrize("ext", [".arrow", ".jsonl"])
def test_roundtrip(tmp_path, ext):
    path = tmp_path / ("file" + ext)
    rows = list(ordered(raw(manual), layout, batch=2))
    write(path, reversed(rows), 2)
    assert list(ordered(raw(path, 2), layout, 2)) == rows
    assert summary(rows) == {"routes": 4, "demands": 8}
    path.write_bytes(path.read_bytes()[:-2])
    with pytest.raises((ValueError, OSError)):
        list(raw(path))


@pytest.mark.parametrize(
    "key,value",
    [
        ("phase", "other"),
        ("weights", [1, float("inf")]),
        ("experts", [4, 3]),
        ("layer", -1),
    ],
)
def test_invalid(key, value):
    data = list(raw(manual))
    data[1][key] = value
    with pytest.raises(ValueError, match="linha 2, campo " + key):
        list(ordered(data, layout))


def test_blocks():
    data = list(raw(manual))
    with pytest.raises(ValueError, match="bloco 3, linha 5, campo chave"):
        list(ordered(data + [data[0]], layout, 2))
    with pytest.raises(ValueError, match="lacuna"):
        list(ordered(data[:1] + data[2:], layout))
    with pytest.raises(ValueError, match="incompleta"):
        list(ordered(data[:-1], layout))
    for row in data:
        del row["weights"]
    data[0]["experts"] = [1]
    assert summary(ordered(data, Layout(1, 4, weighted=False)))["demands"] == 7


def test_catalog(tmp_path):
    db = Catalog(tmp_path)
    run = db.create()
    db.transition(run, "preparing")
    db.transition(run, "running")
    route = db.publish(
        run,
        b'{"phase":"prefill","step":0,"token_pos":0,"layer":0,"experts":[0],"weights":[1]}',
    )
    manifest = db.publish(run, json.dumps({"route_artifacts": [route]}).encode())
    assert (
        list(ordered(local(db, run, manifest), Layout(1, 1)))[0]["source"]
        == "local_trace"
    )


def test_light():
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from rotalm.data.traces import schema; import sys; schema(); assert 'torch' not in sys.modules",
        ],
        check=True,
    )
