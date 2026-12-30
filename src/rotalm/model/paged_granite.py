"""Granite CPU com parâmetros comuns e despacho paginado separado."""

from importlib import import_module
from pathlib import Path
from typing import Any
from types import MethodType
import psutil

from rotalm.core.hardware import granite
from rotalm.core.errors import DomainError
from rotalm.model.backend import Capabilities
from rotalm.model.granite import compatible
from rotalm.model.registry import REVISION, state_root, verify
from rotalm.runtime.native import Native
from rotalm.runtime.residency import Residency
from rotalm.runtime.pool import Pool
from rotalm.runtime.packing import Pack
from rotalm.runtime.weight_store import WeightStore
from rotalm.runtime.dispatch_cpu import Dispatcher


def _forward(module: Any, hidden: Any) -> tuple[Any, Any]:
    torch = import_module("torch")
    flat = hidden.reshape(-1, hidden.shape[-1])
    order, positions, gates, counts, logits = module.router(flat)
    ids = torch.repeat_interleave(torch.arange(len(counts)), torch.tensor(counts))
    requested = torch.empty_like(ids)
    requested[order] = ids
    return module.dispatcher.grouped(
        module.layer_index, hidden, ids, positions, gates, requested.tolist(), order
    ), logits


def inventory(model: Any) -> list[dict[str, Any]]:
    seen = set()
    records = []
    for role, items in [
        ("common", model.named_parameters(remove_duplicate=False)),
        ("buffer", model.named_buffers(remove_duplicate=False)),
    ]:
        for name, tensor in items:
            if (
                tensor.is_meta
                or "input_linear" in name
                or "output_linear" in name
                or tensor.untyped_storage().nbytes()
                != tensor.numel() * tensor.element_size()
            ):
                raise DomainError("INTEGRITY")
            key = tensor.untyped_storage().data_ptr()
            records.append(
                {
                    "name": name,
                    "role": role,
                    "origin": "derived" if role == "buffer" else "safetensors",
                    "bytes": 0 if key in seen else tensor.untyped_storage().nbytes(),
                    "tied": key in seen,
                }
            )
            seen.add(key)
    return records


class Paged(Native):
    capabilities = Capabilities(True, True, True)

    def __init__(
        self,
        source: Path,
        pack: Pack,
        pool: Pool,
        *,
        miniature: bool = False,
        control: Residency | None = None,
        **kwargs: Any,
    ):
        super().__init__(miniature=miniature, **kwargs)
        self.source = source
        self.store = WeightStore(pack)
        self.dispatch = Dispatcher(self.store, pool, control)
        self.pool = pool

    def open(self) -> None:
        if self.model is not None or self.store.closed:
            raise DomainError("CONFIG")
        if not self.miniature:
            if (
                self.source.resolve() != (state_root() / REVISION).resolve()
                or self.dispatch.revision != REVISION
            ):
                raise DomainError("INTEGRITY")
            verify(state_root())
            if (
                psutil.virtual_memory().available
                < granite()["total"] - granite()["experts"] + self.pool.limit
            ):
                raise DomainError("RESOURCE")
        self.spec = self.inspect()
        compatible()
        torch = self.torch = import_module("torch")
        lib = import_module("transformers")
        cfg = lib.GraniteMoeConfig.from_pretrained(self.source, local_files_only=True)
        cfg._attn_implementation = "eager"
        if (
            cfg.num_hidden_layers != len(self.spec.layers)
            or cfg.hidden_size != self.spec.hidden
            or cfg.num_local_experts != self.spec.layers[0].experts
            or cfg.num_experts_per_tok != self.spec.layers[0].top_k
        ):
            raise DomainError("ADAPTER")
        with torch.device("meta"):
            model = lib.GraniteMoeForCausalLM(cfg)
        for index, layer in enumerate(model.model.layers):
            moe = layer.block_sparse_moe
            del moe.input_linear, moe.output_linear
            moe.layer_index = index
            moe.dispatcher = self.dispatch
            moe.forward = MethodType(_forward, moe)
        if model.model.rotary_emb is not None:
            model.model.rotary_emb = type(model.model.rotary_emb)(
                cfg, device=torch.device("cpu")
            )
        allowed = set(self.store.pack.common)
        expected = set(dict(model.named_parameters(remove_duplicate=False)))
        if cfg.tie_word_embeddings:
            expected.discard("lm_head.weight")
        if expected != allowed:
            raise DomainError("INTEGRITY")
        safe = import_module("safetensors")
        with safe.safe_open(
            self.source / "model.safetensors", framework="pt", device="cpu"
        ) as handle:
            for key in sorted(allowed):
                parent, name = key.rsplit(".", 1)
                module = model.get_submodule(parent)
                value = handle.get_tensor(key)
                if value.shape != getattr(module, name).shape:
                    raise DomainError("INTEGRITY")
                param = value.to(torch.float32, copy=True)
                setattr(module, name, torch.nn.Parameter(param, requires_grad=False))
                del value, param
        model.tie_weights()
        inventory(model)
        self.dispatch.control.prepare(self.dispatch)
        self.model = model.eval()
        if self.eos is None:
            value = cfg.eos_token_id
            self.eos = tuple(value if isinstance(value, list) else [value])

    def close(self) -> None:
        super().close()
        self.dispatch.control.close()
        self.store.close()
        self.pool.pinned.clear()
        for key in list(self.pool.entries):
            self.pool.discard(key)
