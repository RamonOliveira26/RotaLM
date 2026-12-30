"""Mapa de projeções da implementação GraniteMoe auditada."""

from dataclasses import asdict, dataclass
import hashlib
from importlib import import_module
from importlib.metadata import version
import json
from pathlib import Path
from typing import Any

from rotalm.core.errors import DomainError
from rotalm.model.backend import header, inspect
from rotalm.model.registry import REVISION, state_root

SOURCE = "84511c7123e99c480ccca2bf6b6a6c854456dba5b0ec823a1a45229be3a8a108"
COMPATIBILITY = f"granitemoe:4.53.3:{SOURCE}"


def compatible() -> None:
    if version("transformers") != "4.53.3":
        raise DomainError("ADAPTER")
    source = import_module(
        "transformers.models.granitemoe.modeling_granitemoe"
    ).__file__
    if not source or hashlib.sha256(Path(source).read_bytes()).hexdigest() != SOURCE:
        raise DomainError("ADAPTER")


@dataclass(frozen=True)
class Projection:
    module: str
    expert: int
    name: str
    shape: tuple[int, int]
    dtype: str
    contiguous: bool
    offset_bytes: int
    size_bytes: int
    origin: str


def locations(
    layer: int, count: int, hidden: int, inner: int
) -> list[tuple[str, str, int, int, int, int]]:
    prefix = f"model.layers.{layer}.block_sparse_moe."
    rows = []
    for expert in range(count):
        for name, unit, start, out, inp in [
            ("gate", "input_linear", 0, inner, hidden),
            ("up", "input_linear", inner, inner, hidden),
            ("down", "output_linear", 0, hidden, inner),
        ]:
            rows.append((prefix + unit + ".weight", name, expert, start, out, inp))
    return rows


def checkpoint(folder: Path) -> list[Projection]:
    spec = inspect(folder)
    path = folder / "model.safetensors"
    tensors = header(path)
    with path.open("rb") as stream:
        base = 8 + int.from_bytes(stream.read(8), "little")
    table = []
    for layer in spec.layers:
        for key, name, j, start, out, inp in locations(
            layer.layer, layer.experts, spec.hidden, 512
        ):
            info = tensors[key]
            begin, end = info["data_offsets"]
            offset = begin + 2 * (j * info["shape"][1] + start) * inp
            size = out * inp * 2
            if not begin <= offset < offset + size <= end:
                raise DomainError("INTEGRITY")
            table.append(
                Projection(
                    key,
                    j,
                    name,
                    (out, inp),
                    info["dtype"],
                    True,
                    base + offset,
                    size,
                    "file",
                )
            )
    return table


def mapped(model: Any) -> list[Projection]:
    compatible()
    cfg = model.config
    if cfg.model_type != "granitemoe" or cfg.hidden_act != "silu":
        raise DomainError("ADAPTER")
    table = []
    for index in range(cfg.num_hidden_layers):
        for key, name, j, start, out, inp in locations(
            index, cfg.num_local_experts, cfg.hidden_size, cfg.intermediate_size
        ):
            weight = model.get_parameter(key)
            rows = out if name == "down" else 2 * out
            if tuple(weight.shape) != (cfg.num_local_experts, rows, inp):
                raise DomainError("ADAPTER")
            view = weight[j, start : start + out]
            width = view.element_size()
            table.append(
                Projection(
                    key,
                    j,
                    name,
                    (out, inp),
                    str(view.dtype),
                    view.is_contiguous(),
                    view.storage_offset() * width,
                    view.numel() * width,
                    "storage",
                )
            )
    return table


def reconstruct(moe: Any, x: Any) -> Any:
    """Oráculo por par na ordem de agregação do roteador original."""
    torch = import_module("torch")
    flat = x.reshape(-1, x.shape[-1])
    _, indices, gates, counts, _ = moe.router(flat)
    result = torch.zeros_like(flat)
    cursor = 0
    for j, count in enumerate(counts):
        gate, up = moe.input_linear.weight[j].chunk(2, dim=0)
        down = moe.output_linear.weight[j]
        for _ in range(count):
            position = int(indices[cursor])
            vector = flat[position]
            hidden = torch.nn.functional.silu(gate @ vector) * (up @ vector)
            result[position] += gates[cursor] * (down @ hidden)
            cursor += 1
    return result.view_as(x)


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "revision": REVISION,
                "compatibility": COMPATIBILITY,
                "projections": [
                    asdict(row) for row in checkpoint(state_root() / REVISION)
                ],
            }
        )
    )
