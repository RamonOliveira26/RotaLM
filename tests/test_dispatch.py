from importlib.util import find_spec
import pytest

from rotalm.model.miniature import tiny_granite
from rotalm.runtime.dispatch_cpu import Dispatcher
from rotalm.runtime.packing import pack
from rotalm.runtime.pool import Pool
from rotalm.runtime.weight_store import WeightStore


@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_dispatch(tmp_path):
    import torch

    model = tiny_granite()
    model.save_pretrained(tmp_path, safe_serialization=True)
    original = pack(tmp_path, tmp_path / "pack", "tiny")
    moe = model.model.layers[0].block_sparse_moe
    unit = 3 * 16 * 12 * 4
    with torch.inference_mode(), WeightStore(original) as store:
        x = torch.arange(64, dtype=torch.float32).reshape(1, 4, 16) / 20
        for slots in (1, 8):
            dispatch = Dispatcher(store, Pool(unit * slots, slots))
            for k in (1, 2):
                moe.router.top_k = k
                for inputs in (x, x[:, :1]):
                    expected, _ = moe(inputs)
                    values, ids = moe.router.layer(inputs[0]).topk(k)
                    actual = dispatch.execute(0, inputs, ids, values.softmax(-1))
                    torch.testing.assert_close(actual, expected, rtol=1e-5, atol=1e-6)
                    assert dispatch.work[-1].pairs == inputs.size(1) * k
                    assert dispatch.work[-1].accumulator_bytes == inputs.numel() * 4
                    assert dispatch.pool.peak <= slots * unit
        chosen = torch.tensor([[3, 1], [1, 2], [2, 3], [1, 2]])
        weights = torch.tensor([[0.8, 0.2]] * 4)
        before = dispatch.execute(0, x, chosen, weights)
        assert dispatch.work[-1].groups == (1, 2, 3)
        moe.output_linear.weight[3].add_(1)
        copy = tmp_path / "copy"
        model.save_pretrained(copy, safe_serialization=True)
        altered = pack(copy, tmp_path / "altered", "changed")
        with WeightStore(altered) as other:
            modified = Dispatcher(other, Pool(unit, 1)).execute(0, x, chosen, weights)
        assert torch.equal(before[:, [1, 3]], modified[:, [1, 3]])
        assert not torch.equal(before[:, [0, 2]], modified[:, [0, 2]])
        assert torch.equal(before, dispatch.execute(0, x, chosen, weights))
