from dataclasses import replace
from hashlib import sha256
import subprocess
import sys
import pytest
from rotalm.core.errors import DomainError
from rotalm.model.backend import ExpertKey
from rotalm.runtime.packing import Block, Pack
from rotalm.runtime.weight_store import WeightStore, WholeReference


def sample(path):
    payload = b"abcd----wxyz"
    path.write_bytes(payload)
    blocks = tuple(
        Block(
            ExpertKey("test", i, 0, "up", "F32", "row-major"),
            (1, 1),
            8 * i,
            4,
            4,
            sha256(payload[8 * i : 8 * i + 4]).hexdigest(),
        )
        for i in range(2)
    )
    return Pack(path, blocks, (), "synthetic")


def test_read(tmp_path):
    pack = sample(tmp_path / "pack.bin")
    reference = WholeReference(pack)
    a, b = [row.key for row in pack.blocks]
    with WeightStore(pack, chunk=1) as store:
        assert store.get(b) == reference.get(b) == b"wxyz"
        buf = bytearray(5)
        assert store.read_into(a, buf, 4) == 4
        assert buf == b"abcd\x00"
        assert store.get(a) == reference.get(a)
        assert store.stats.logical_bytes == 12 and store.stats.allocations == 2
        assert store.stats.handles == 1 and store.stats.physical_ssd_bytes is None
        with pytest.raises(KeyError):
            store.read_into(replace(a, dtype="F16"), buf, 4)
        assert not store.stats.handles
        with pytest.raises(ValueError):
            store.read_into(a, buf, 3)
    with pytest.raises(ValueError):
        store.get(a)


def test_error(tmp_path):
    pack = sample(tmp_path / "weights.bin")
    key = pack.blocks[0].key
    with WeightStore(pack) as store:
        for data in [b"x", b"fake"]:
            pack.file.write_bytes(data)
            with pytest.raises(DomainError):
                store.get(key)
        pack.file.unlink()
        with pytest.raises(FileNotFoundError):
            store.get(key)
        assert store.stats.handles == 0 and store.stats.failures == 3


def test_process(tmp_path):
    code = """from pathlib import Path
import runpy,sys
pack=runpy.run_path("tests/test_store.py")["sample"](Path(sys.argv[1]))
from rotalm.runtime.weight_store import WeightStore
with WeightStore(pack) as store:
    for _ in range(20):
        assert store.get(pack.blocks[1].key)==b"wxyz"
assert store.stats.allocations==20 and not store.stats.handles
"""
    subprocess.run([sys.executable, "-c", code, str(tmp_path / "pack.bin")], check=True)
