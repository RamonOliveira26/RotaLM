import json
import hashlib
from importlib.util import find_spec
import pytest
from rotalm.core.errors import DomainError
from rotalm.core.identity import fingerprint
from rotalm.runtime.packing import pack, reopen
from rotalm.model.registry import state_root, REVISION


@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU necessário")
def test_mini(tmp_path):
    from rotalm.model.miniature import tiny_granite

    source = tmp_path / "source"
    model = tiny_granite()
    model.save_pretrained(source, safe_serialization=True)
    file = source / "model.safetensors"
    original = file.read_bytes()
    with pytest.raises(DomainError, match="cancelada"):
        pack(source, tmp_path / "abort", "tiny", cancel=lambda: True)
    assert not (tmp_path / "abort").exists()
    target = tmp_path / "packed"
    result = pack(source, target, "tiny")
    assert len(result.blocks) == 24
    assert sum(b.size for b in result.blocks) == 2 * 4 * 3 * 16 * 12 * 4
    for block in result.blocks:
        key = block.key
        moe = model.model.layers[key.layer].block_sparse_moe
        parts = moe.input_linear.weight[key.expert].chunk(2, dim=0)
        expected = {
            "gate": parts[0],
            "up": parts[1],
            "down": moe.output_linear.weight[key.expert],
        }[key.projection]
        assert (
            result.file.read_bytes()[block.offset : block.offset + block.size]
            == expected.detach().numpy().tobytes()
        )
    assert reopen(target, source) == result
    layout = target / "layout.json"
    clean = layout.read_bytes()
    envelope = json.loads(clean)
    envelope["data"]["blocks"][0]["offset"] += 64
    envelope["sha256"] = fingerprint(envelope["data"])
    layout.write_text(json.dumps(envelope))
    with pytest.raises(DomainError):
        reopen(target, source)
    layout.write_bytes(clean)
    result.file.write_bytes(result.file.read_bytes()[:-1])
    with pytest.raises(DomainError):
        reopen(target, source)
    assert file.read_bytes() == original


@pytest.mark.model
def test_layers(tmp_path):
    from rotalm.model.granite import checkpoint

    source = state_root() / REVISION
    result = pack(source, tmp_path / "layout", REVISION, copy=False)
    oracle = checkpoint(source)
    assert len(result.blocks) == 2304
    with result.file.open("rb") as stream:
        for layer in range(24):
            index = layer * 96 + 3 * ((layer * 7) % 32)
            expected = oracle[index]
            stream.seek(expected.offset_bytes)
            assert (
                hashlib.sha256(stream.read(expected.size_bytes)).hexdigest()
                == result.blocks[index].digest
            )
