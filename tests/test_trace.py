from importlib.util import find_spec
import pytest
from rotalm.core.errors import DomainError
from rotalm.model.backend import GenerationRequest
from rotalm.model.miniature import INPUT
from rotalm.runtime.trace import ungroup, observe
from rotalm.runtime.native import Native


def test_inverse():
    result = ungroup([1, 2, 1], [1, 0, 3, 2], [0, 0, 1, 1], [0.1, 0.9, 0.3, 0.7], 2)
    assert result == [((1, 0), (0.9, 0.1)), ((2, 1), (0.7, 0.3))]
    for counts in [[2, 0], [1, 0]]:
        with pytest.raises(DomainError):
            ungroup(counts, [0, 1], [0, 0], [0.5, 0.5], 2)


@pytest.mark.skipif(find_spec("torch") is None, reason="requer perfil CPU")
def test_capture():
    import torch

    backend = Native(miniature=True, eos=())
    backend.open()
    try:
        model = backend.model
        req = GenerationRequest(INPUT, 3)
        expected = list(backend.stream(req))
        blocks = []
        with observe(model, blocks.append, limit=5, include_logits=True):
            assert expected == list(backend.stream(req))
        rows = [r for block in blocks for r in block]
        assert len(rows) == (4 + 3 - 1) * 2
        assert [len(b) for b in blocks] == [5, 5, 2]
        assert [r.output_index for r in rows if r.layer == 0] == [
            None,
            None,
            None,
            0,
            1,
            2,
        ]
        for row in rows:
            assert row.token_pos < 6
            assert len(row.logits) == 4
            assert (
                tuple(sorted(range(4), key=lambda j: -row.logits[j])[:2]) == row.experts
            )
        before = len(model.model.layers[0].block_sparse_moe.router._forward_hooks)

        def crash(_):
            raise RuntimeError("sink")

        with pytest.raises(RuntimeError, match="sink"), observe(model, crash, limit=1):
            list(backend.stream(req))
        assert (
            len(model.model.layers[0].block_sparse_moe.router._forward_hooks)
            == before
            == 0
        )
        assert not model._forward_pre_hooks
        assert expected == list(backend.stream(req))
        padded = []
        with torch.inference_mode(), observe(model, padded.extend):
            model(
                input_ids=torch.tensor([[0, 1, 3]]),
                attention_mask=torch.tensor([[0, 1, 1]]),
                use_cache=False,
            )
        assert [r.token_pos for r in padded] == [0, 1, 0, 1]
        assert all(r.logits is None for r in padded)
        backend.eos = (expected[0].token,)
        eos = []
        with observe(model, eos.extend):
            assert len(list(backend.stream(req))) == 1
        assert len(eos) == 8
    finally:
        backend.close()
