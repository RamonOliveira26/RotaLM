from importlib.util import find_spec
import pytest
from rotalm.model import granite as g
from rotalm.core.errors import DomainError
from rotalm.model.miniature import tiny_granite


def test_version(monkeypatch):
    monkeypatch.setattr(g, "version", lambda name: "0")
    with pytest.raises(DomainError, match="adaptador"):
        g.compatible()


@pytest.mark.model
def test_map():
    rows = g.checkpoint(g.state_root() / g.REVISION)
    assert len(rows) == 24 * 32 * 3
    assert len({r.offset_bytes for r in rows}) == len(rows)
    assert sum(r.size_bytes for r in rows) == 24 * 32 * 3 * 1024 * 512 * 2
    assert all(r.dtype == "BF16" for r in rows)


@pytest.mark.skipif(find_spec("torch") is None, reason="requer perfil CPU")
def test_projection():
    import torch

    model = tiny_granite()
    table = g.mapped(model)
    assert len(table) == 24
    assert {r.name for r in table} == {"gate", "up", "down"}
    assert all(r.contiguous and r.dtype == "torch.float32" for r in table)
    assert table[1].offset_bytes - table[0].offset_bytes == 12 * 16 * 4
    with torch.inference_mode():
        moe = model.model.layers[0].block_sparse_moe
        x = torch.arange(64, dtype=torch.float32).reshape(1, 4, 16) / 100
        for weight in [moe.input_linear.weight, moe.output_linear.weight]:
            weight.copy_(
                torch.arange(weight.numel()).reshape_as(weight) / weight.numel() - 0.4
            )
        expected, _ = moe(x)
        result = g.reconstruct(moe, x)
        torch.testing.assert_close(result, expected, rtol=1e-5, atol=1e-6)
        assert not torch.allclose(result, torch.zeros_like(result))
        before = moe.input_linear.weight.clone()
        moe.input_linear.weight.copy_(before.roll(12, dims=1))
        assert not torch.allclose(g.reconstruct(moe, x), expected)
