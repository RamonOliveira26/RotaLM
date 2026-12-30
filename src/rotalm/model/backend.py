"""Contrato de inferência e inspeção estrutural sem materializar pesos."""

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any, Literal, Protocol

from rotalm.core.errors import DomainError
from rotalm.model.registry import REVISION


@dataclass(frozen=True)
class LayerSpec:
    layer: int
    layout: Literal["dense", "fused", "separate"]
    shared: bool
    experts: int
    top_k: int


@dataclass(frozen=True)
class ModelSpec:
    revision: str
    hidden: int
    vocab_size: int
    context: int
    layers: tuple[LayerSpec, ...]
    template: bool
    tensor_count: int


@dataclass(frozen=True)
class ExpertKey:
    revision: str
    layer: int
    expert: int
    projection: str
    dtype: str
    layout: str


@dataclass(frozen=True)
class GenerationRequest:
    tokens: tuple[int, ...]
    max_new_tokens: int
    trace: bool = False
    dispatch: bool = False
    selection: bool = False


@dataclass(frozen=True)
class OutputEvent:
    position: int
    token: int | None
    reason: Literal["eos", "length", "cancelled"] | None = None


@dataclass(frozen=True)
class Capabilities:
    generate: bool
    observe: bool = False
    dispatch: bool = False
    select: bool = False

    def validate(self, request: GenerationRequest, spec: ModelSpec) -> None:
        if (
            not request.tokens
            or request.max_new_tokens < 1
            or len(request.tokens) + request.max_new_tokens > spec.context
            or any(
                type(t) is not int or not 0 <= t < spec.vocab_size
                for t in request.tokens
            )
        ):
            raise DomainError("CONFIG")
        if (
            not self.generate
            or (request.trace and not self.observe)
            or (request.dispatch and not self.dispatch)
            or (
                request.selection
                and not (self.select and self.dispatch and request.dispatch)
            )
            or (request.dispatch and not any(layer.experts for layer in spec.layers))
        ):
            raise DomainError("RESOURCE")


class Backend(Protocol):
    capabilities: Capabilities

    def inspect(self) -> ModelSpec: ...
    def open(self) -> None: ...
    def prefill(self, request: GenerationRequest) -> OutputEvent: ...
    def step(self) -> OutputEvent: ...
    def cancel(self) -> None: ...
    def close(self) -> None: ...


def _require(condition: bool) -> None:
    if not condition:
        raise DomainError("INTEGRITY")


def header(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        length = int.from_bytes(stream.read(8), "little")
        _require(0 < length <= 16 * 1024**2)
        tensors = json.loads(stream.read(length))
    _require(isinstance(tensors, dict))
    tensors.pop("__metadata__", None)
    ranges = []
    for tensor in tensors.values():
        shape = tensor["shape"]
        _require(all(type(d) is int and d > 0 for d in shape))
        size = {"BF16": 2, "F32": 4, "F16": 2}[tensor["dtype"]]
        start, end = tensor["data_offsets"]
        _require(
            type(start) is int
            and type(end) is int
            and end - start == math.prod(shape) * size
        )
        ranges.append((start, end))
    cursor = 0
    for start, end in sorted(ranges):
        _require(start == cursor)
        cursor = end
    _require(cursor + length + 8 == path.stat().st_size)
    return dict(tensors)


def describe(
    config: dict[str, Any], tensors: dict[str, Any], revision: str, template: bool
) -> ModelSpec:
    def number(key: str) -> int:
        value = config[key]
        _require(type(value) is int and value > 0)
        return int(value)

    def check(name: str, shape: list[int]) -> None:
        _require(tensors[name]["shape"] == shape)
        if revision == REVISION:
            _require(tensors[name]["dtype"] == "BF16")

    layers, hidden, inner = map(
        number, ("num_hidden_layers", "hidden_size", "intermediate_size")
    )
    vocab = number("vocab_size")
    heads = number("num_attention_heads")
    kv = number("num_key_value_heads")
    _require(layers <= 1024 and hidden % heads == 0 and heads % kv == 0)
    check("model.embed_tokens.weight", [vocab, hidden])
    check("model.norm.weight", [hidden])
    specs = []
    for i in range(layers):
        prefix = f"model.layers.{i}."
        for name in ("input_layernorm", "post_attention_layernorm"):
            check(prefix + name + ".weight", [hidden])
        for proj in "qkvo":
            output = hidden if proj in "qo" else hidden // heads * kv
            check(prefix + f"self_attn.{proj}_proj.weight", [output, hidden])
        moe = prefix + "block_sparse_moe."
        shared = any(
            k.startswith((prefix + "shared_expert", moe + "shared_expert"))
            for k in tensors
        )
        if prefix + "mlp.gate_proj.weight" in tensors:
            _require(not any(k.startswith(moe) for k in tensors))
            for proj in ("gate", "up", "down"):
                check(
                    prefix + f"mlp.{proj}_proj.weight",
                    [hidden, inner] if proj == "down" else [inner, hidden],
                )
            specs.append(LayerSpec(i, "dense", shared, 0, 0))
            continue
        count = number("num_local_experts")
        k = number("num_experts_per_tok")
        _require(k <= count <= 65536)
        check(moe + "router.layer.weight", [count, hidden])
        if moe + "input_linear.weight" in tensors:
            check(moe + "input_linear.weight", [count, 2 * inner, hidden])
            check(moe + "output_linear.weight", [count, hidden, inner])
            _require(not any(key.startswith(moe + "experts.") for key in tensors))
            specs.append(LayerSpec(i, "fused", shared, count, k))
        else:
            for expert in range(count):
                name = moe + f"experts.{expert}."
                check(name + "input_linear.weight", [2 * inner, hidden])
                check(name + "output_linear.weight", [hidden, inner])
            specs.append(LayerSpec(i, "separate", shared, count, k))
    context = number("max_position_embeddings")
    if revision == REVISION:
        _require(
            config["model_type"] == "granitemoe"
            and config["architectures"] == ["GraniteMoeForCausalLM"]
        )
        _require(
            (layers, hidden, inner, vocab, heads, kv, context, len(tensors))
            == (24, 1024, 512, 49155, 16, 8, 4096, 218)
        )
        _require(all(s == LayerSpec(s.layer, "fused", False, 32, 8) for s in specs))
        _require(template)
    return ModelSpec(
        revision, hidden, vocab, context, tuple(specs), template, len(tensors)
    )


def inspect(folder: Path, revision: str = REVISION) -> ModelSpec:
    def read(name: str) -> Any:
        file = folder / name
        _require(not file.is_symlink() and file.stat().st_size <= 16 * 1024**2)
        return json.loads(file.read_bytes())

    try:
        cfg = read("config.json")
        tok = read("tokenizer.json")
        meta = read("tokenizer_config.json")
        ids = set(tok["model"]["vocab"].values()) | {
            item["id"] for item in tok["added_tokens"]
        }
        _require(
            bool(ids)
            and min(ids) == 0
            and max(ids) + 1 == len(ids) == cfg["vocab_size"]
        )
        _require(not cfg.get("auto_map") and not meta.get("auto_map"))
        return describe(
            cfg,
            header(folder / "model.safetensors"),
            revision,
            bool(meta.get("chat_template")),
        )
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise DomainError("INTEGRITY") from exc
