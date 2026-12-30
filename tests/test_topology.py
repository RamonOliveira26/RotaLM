import json
import pytest
from rotalm.core.errors import DomainError
from rotalm.model.backend import inspect, Capabilities, GenerationRequest
from rotalm.model.registry import state_root, REVISION


def miniature(root, layout="fused", swap=False):
    cfg = dict(
        num_hidden_layers=1,
        hidden_size=4,
        intermediate_size=3,
        vocab_size=2,
        num_attention_heads=2,
        num_key_value_heads=1,
        num_local_experts=2,
        num_experts_per_tok=1,
        max_position_embeddings=8,
    )
    for name, data in [
        ("config", cfg),
        ("tokenizer", {"model": {"vocab": {"a": 0, "b": 1}}, "added_tokens": []}),
        ("tokenizer_config", {}),
    ]:
        (root / (name + ".json")).write_text(json.dumps(data))
    shapes = {"model.embed_tokens.weight": [2, 4], "model.norm.weight": [4]}
    layer = "model.layers.0."
    for proj in "qkvo":
        shapes[layer + f"self_attn.{proj}_proj.weight"] = [4 if proj in "qo" else 2, 4]
    for norm in ["input_layernorm", "post_attention_layernorm"]:
        shapes[layer + norm + ".weight"] = [4]
    moe = layer + "block_sparse_moe."
    if layout == "dense":
        for name in ["gate", "up", "down"]:
            shapes[layer + f"mlp.{name}_proj.weight"] = (
                [4, 3] if name == "down" else [3, 4]
            )
    else:
        shapes[moe + "router.layer.weight"] = [2, 4]
        if layout == "fused":
            shapes[moe + "input_linear.weight"] = [6, 2, 4] if swap else [2, 6, 4]
            shapes[moe + "output_linear.weight"] = [2, 4, 3]
        else:
            shapes[layer + "shared_expert.weight"] = [4, 4]
            for i in range(2):
                shapes[moe + f"experts.{i}.input_linear.weight"] = [6, 4]
                shapes[moe + f"experts.{i}.output_linear.weight"] = [4, 3]
    import math

    tensors = {}
    start = 0
    for key, shape in shapes.items():
        end = start + 4 * math.prod(shape)
        tensors[key] = dict(dtype="F32", shape=shape, data_offsets=[start, end])
        start = end
    header = json.dumps(tensors).encode()
    (root / "model.safetensors").write_bytes(
        len(header).to_bytes(8, "little") + header + bytes(start)
    )


@pytest.mark.parametrize("layout", ["dense", "fused", "separate"])
def test_layout(tmp_path, layout):
    miniature(tmp_path, layout)
    spec = inspect(tmp_path, "mini")
    assert spec.layers[0].layout == layout
    assert spec.layers[0].shared == (layout == "separate")
    basic = Capabilities(True)
    basic.validate(GenerationRequest((1,), 7), spec)
    with pytest.raises(DomainError):
        basic.validate(GenerationRequest((1,), 8), spec)
    with pytest.raises(DomainError):
        basic.validate(GenerationRequest((1,), 1, dispatch=True), spec)
    with pytest.raises(DomainError):
        inspect(tmp_path)


def test_conflict(tmp_path):
    miniature(tmp_path, swap=True)
    with pytest.raises(DomainError):
        inspect(tmp_path, "mini")
    miniature(tmp_path)
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps(json.loads(cfg.read_text()) | {"num_experts_per_tok": 3}))
    with pytest.raises(DomainError):
        inspect(tmp_path, "mini")
    cfg.write_text("{}")
    with pytest.raises(DomainError):
        inspect(tmp_path, "mini")


@pytest.mark.model
def test_real():
    model = inspect(state_root() / REVISION)
    assert model.tensor_count == 218
    assert len(model.layers) == 24
    assert all(s.experts == 32 and s.top_k == 8 for s in model.layers)
