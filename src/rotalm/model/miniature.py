"""Controles sintéticos. Sem treinamento nem capacidade linguística."""

from dataclasses import dataclass
from importlib import import_module
from typing import Any

import numpy as np

INPUT = (1, 7, 3, 5)


@dataclass
class Weights:
    embedding: Any
    gate: Any
    up: Any
    down: Any
    head: Any


def weights(seed: int = 17) -> Weights:
    rng = np.random.default_rng(seed)

    def sample(*shape: int) -> Any:
        return rng.normal(0, 0.3, shape).astype(np.float64)

    return Weights(
        sample(16, 8),
        sample(2, 4, 8),
        sample(2, 4, 12, 8),
        sample(2, 4, 8, 12),
        sample(16, 8),
    )


def direct(w: Weights, dense: int | None = None) -> tuple[Any, list[Any]]:
    """Oráculo NumPy por token, sem agrupar especialistas."""
    state = w.embedding[list(INPUT)].copy()
    routes: list[list[list[int]]] = []
    for layer in range(2):
        if layer == dense:
            state = np.tanh(state)
            routes.append([])
            continue
        row = []
        for token, x in enumerate(state):
            scores = w.gate[layer] @ x
            ids = sorted(range(4), key=lambda j: -scores[j])[:2]
            scale = np.exp(scores[ids] - max(scores[ids]))
            scale /= scale.sum()
            row.append(ids)
            delta = np.zeros_like(x)
            for j, p in zip(ids, scale, strict=True):
                mid = w.up[layer, j] @ x
                delta += p * (w.down[layer, j] @ (mid / (1 + np.exp(-mid))))
            state[token] += delta
        routes.append(row)
    return state @ w.head.T, routes


def micro(w: Weights, dense: int | None = None) -> tuple[Any, list[Any]]:
    """Despacho vetorizado dos dois especialistas selecionados por token."""
    torch = import_module("torch")
    t = torch.as_tensor
    x = t(w.embedding)[list(INPUT)]
    routes: list[list[list[int]]] = []
    for layer in range(2):
        if layer == dense:
            x = x.tanh()
            routes.append([])
            continue
        scores = torch.nn.functional.linear(x, t(w.gate[layer]))
        ids = torch.argsort(scores, descending=True, stable=True)[:, :2]
        probs = torch.softmax(scores.gather(1, ids), dim=-1)
        routes.append(ids.tolist())
        hidden = torch.einsum("tkij,tj->tki", t(w.up[layer])[ids], x)
        result = torch.einsum(
            "tkij,tkj->tki", t(w.down[layer])[ids], torch.nn.functional.silu(hidden)
        )
        x = x + torch.sum(result * probs.unsqueeze(-1), dim=1)
    return torch.nn.functional.linear(x, t(w.head)).numpy(), routes


def tiny_granite(seed: int = 17) -> Any:
    torch = import_module("torch")
    lib = import_module("transformers")
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(seed)
        cfg = lib.GraniteMoeConfig(
            vocab_size=32,
            hidden_size=16,
            intermediate_size=12,
            num_hidden_layers=2,
            num_attention_heads=4,
            num_key_value_heads=2,
            num_local_experts=4,
            num_experts_per_tok=2,
            max_position_embeddings=64,
            pad_token_id=0,
            bos_token_id=1,
            eos_token_id=2,
            attn_implementation="eager",
            tie_word_embeddings=True,
        )
        return lib.GraniteMoeForCausalLM(cfg).eval()
