from importlib.util import find_spec
from types import SimpleNamespace as NS
import pytest
from rotalm.runtime.contextual import Contextual
from rotalm.policy.history import History
from rotalm.policy.search_index import Indexed
from rotalm.policy.search_exact import Corpus, Profile
from rotalm.policy.planner import Planner, Cost
from rotalm.runtime.pool import Pool
from rotalm.runtime.dispatch_cpu import Dispatcher
from rotalm.runtime.packing import pack
from rotalm.runtime.weight_store import WeightStore
from rotalm.model.miniature import tiny_granite


def policy(mode="contextual", target=0):
    indexes = {}
    for phase in ("prefill", "decode"):
        for layer in (0, 1):
            meta = Corpus("tiny", "tiny", 29, 4, layer, phase, 1, "test", 0)
            profile = Profile(
                "writing", ((24, 1.0),), tuple(float(j == target) for j in range(4)), 1
            )
            indexes[phase, layer] = Indexed(meta, (profile,))
    return Contextual(
        mode,
        History(2, 4),
        1,
        indexes,
        {i: Cost(2304, 200, 200, 1) for i in range(4)},
        Planner(1, 2304, 1),
        500,
        sync=True,
    )


def test_prefix():
    def run(last):
        p = policy()
        p.prepare(NS(pool=Pool(4608, 1, layers=2), revision="tiny"))
        p.strategy = "observe"
        p.step = 0
        p.decide(0, "input", "email")
        p.trace.observe("prefill", 0, 0, (0,))
        p.step = 1
        p.decide(0, "between")
        p.trace.observe("decode", 1, 0, (last,))
        return [(d.point, d.cut, d.choices) for d in p.decisions]

    assert run(0) == run(3) == [("input", 0, (0,)), ("between", 1, (0,))]
    p = policy("observe")
    p.prepare(NS(pool=Pool(4608, 1, layers=2), revision="tiny"))
    p.step = 0
    p.decide(0, "input", "?")
    p.indexes.clear()
    p.decide(1, "layer")
    assert [d.reason for d in p.decisions] == ["insufficient", "no_index"]


@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_live(tmp_path):
    import torch

    tiny_granite().save_pretrained(tmp_path)
    with WeightStore(pack(tmp_path, tmp_path / "pack", "tiny")) as store:
        for mode, j in [
            ("lru", 0),
            ("observe", 0),
            ("contextual", 0),
            ("contextual", 3),
        ]:
            p = policy(mode, j)
            d = Dispatcher(store, Pool(4608, 1, layers=2), p)
            p.prepare(d)

            class Layer(torch.nn.Module):
                def __init__(self, i):
                    super().__init__()
                    self.i = i

                def forward(self, x):
                    return d.execute(self.i, x, torch.tensor([[0]]), torch.ones(1, 1))

            class Model(torch.nn.Module):
                def __init__(self):
                    super().__init__()
                    self.model = NS(layers=[Layer(0), Layer(1)])

                def forward(self, x):
                    for layer in self.model.layers:
                        x = layer(x)
                    return x

            model = Model()
            p.bind(model, "escreva email")
            try:
                result = [model(torch.ones(1, 1, 16)) for _ in range(2)]
                if mode == "lru":
                    control = result
                for a, b in zip(result, control, strict=True):
                    assert torch.equal(a, b)
                assert [s.point for s in p.decisions] == [
                    "input",
                    "layer",
                    "between",
                    "layer",
                ]
                assert [s.cut for s in p.decisions] == [0, 0, 2, 2]
                assert bool(any(t.first for t in p.log)) == (
                    mode == "contextual" and j == 0
                )
                assert len(d.work) == 4
            finally:
                p.close()
