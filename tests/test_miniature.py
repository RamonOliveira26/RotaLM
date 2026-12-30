import subprocess
import sys
from importlib.util import find_spec

import numpy as np
import pytest
from rotalm.model.miniature import INPUT, weights, direct, micro, tiny_granite

torch_only = pytest.mark.skipif(
    find_spec("torch") is None, reason="instale o perfil cpu com dev"
)


def test_oracle():
    w = weights()
    logits, route = direct(w)
    assert logits.shape == (4, 16)
    assert len(route) == 2 and len(route[0][0]) == 2
    assert np.array_equal(direct(weights())[0], logits)
    a, b = route[0][0]
    for mat in [w.up, w.down]:
        mat[0, [a, b]] = mat[0, [b, a]]
    assert not np.allclose(direct(w)[0], logits)


@torch_only
@pytest.mark.parametrize("dense,tie", [(None, False), (1, False), (None, True)])
def test_torch(dense, tie):
    w = weights()
    if tie:
        w.gate.fill(0)
    expected, routes = direct(w, dense)
    actual, trace = micro(w, dense)
    np.testing.assert_allclose(expected, actual, rtol=1e-12, atol=1e-12)
    assert routes == trace
    if tie:
        assert trace[0][0] == [0, 1]
    if dense is not None:
        assert trace[dense] == []


@torch_only
def test_process():
    code = "from rotalm.model.miniature import micro,weights; print(micro(weights())[0].tobytes().hex())"
    assert (
        subprocess.check_output(
            [sys.executable, "-c", code], text=True, timeout=240
        ).strip()
        == micro(weights())[0].tobytes().hex()
    )


@torch_only
def test_roundtrip(tmp_path):
    import torch

    model = tiny_granite()
    tokens = torch.tensor([INPUT])
    with torch.inference_mode():
        expected = model(tokens, output_router_logits=True)
        model.save_pretrained(tmp_path, safe_serialization=True)
        copy = type(model).from_pretrained(
            tmp_path,
            local_files_only=True,
            use_safetensors=True,
            attn_implementation="eager",
        )
        actual = copy(tokens, output_router_logits=True)
    torch.testing.assert_close(expected.logits, actual.logits, atol=0, rtol=0)
    assert len(actual.router_logits) == 2
    for a, b in zip(expected.router_logits, actual.router_logits, strict=True):
        assert a.shape == (4, 4)
        assert torch.equal(a, b)
