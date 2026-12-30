from importlib.util import find_spec
import pytest
from rotalm.config.schema import Settings
from rotalm.runtime.dispatch_cpu import Dispatcher
from rotalm.runtime.pool import Pool
from rotalm.runtime.sparse_execution import SparseDispatcher
from rotalm.runtime.weight_store import WeightStore
from rotalm.runtime.packing import pack
from rotalm.policy.context_gate import Gate
from rotalm.model.miniature import tiny_granite


@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_sparse(tmp_path):
    import torch

    model = tiny_granite()
    model.save_pretrained(tmp_path)
    moe = model.model.layers[0].block_sparse_moe
    x = torch.arange(32, dtype=torch.float32).view(1, 2, 16) / 10
    ids = torch.tensor([[1, 0], [0, 1]])
    gates = torch.tensor([[0.9, 0.1], [0.8, 0.2]])
    with (
        WeightStore(pack(tmp_path, tmp_path / "pack", "tiny")) as store,
        torch.inference_mode(),
    ):

        def dispatch():
            return Dispatcher(store, Pool(4608, 2))

        exact = dispatch().execute(0, x, ids, gates)
        expected = []
        for i, j in enumerate([1, 0]):
            a, b = (moe.input_linear.weight[j] @ x[0, i]).chunk(2)
            expected.append(moe.output_linear.weight[j] @ (a.sigmoid() * a * b))
        for tau in (0.7, 1.0):
            cfg = Settings(
                execution="mass", experimental=True, tau=tau, mode="instrumented"
            )
            d = SparseDispatcher(dispatch(), cfg, Gate("tiny"), "code", 1.0)
            projected = []
            real = d.project

            def count(key, buffer, data):
                projected.append((key.expert, len(data)))
                return real(key, buffer, data)

            d.project = count
            actual = d.execute(0, x, ids, gates)
            summary = d.counters()
            print(summary)
            assert (
                summary["requested"] == 4 and summary["calls"] == summary["blocks"] == 2
            )
            assert summary["selection_ns"] > 0 and summary["rebuild_ns"] > 0
            if tau == 1:
                assert torch.equal(actual, exact) and projected == [(0, 2), (1, 2)]
            else:
                torch.testing.assert_close(actual[0], torch.stack(expected))
                assert projected == [(0, 1), (1, 1)] and summary["executed"] == 2
                d.execute(0, x[:, :1], ids[:1], gates[:1])
                assert (
                    d.work[-1].groups == (1,)
                    and d.decisions[-1].request.phase == "decode"
                )
