"""Perfis públicos da demonstração. Calibração separada do pedido."""

from pathlib import Path
from typing import Any
import json
from rotalm.bench.calibration import environment, estimate
from rotalm.core.identity import fingerprint
from rotalm.model.backend import GenerationRequest
from rotalm.model.paged_granite import Paged
from rotalm.model.tokenize import encode, local_tokenizer
from rotalm.policy.context import RULES
from rotalm.policy.history import History
from rotalm.policy.planner import Planner
from rotalm.policy.search_index import Indexed
from rotalm.policy.search_exact import Corpus, Profile
from rotalm.runtime.contextual import Contextual
from rotalm.runtime.native import Native
from rotalm.runtime.trace import observe, Route

CAL = (
    "Redija uma carta agradecendo a visita.",
    "Implemente uma função que dobre um número.",
)


def tokens(text: str, mini: bool) -> tuple[int, ...]:
    if mini:
        return (1, *(3 + b % 29 for b in text.encode()[:24]))
    return encode(local_tokenizer(), text).tokens


def fit(engine: Native) -> list[dict[str, Any]]:
    result = []
    for category, text in enumerate(CAL):
        routes: list[Route] = []
        with observe(engine.model, routes.extend):
            list(engine.stream(GenerationRequest(tokens(text, engine.miniature), 3)))
        for route in routes:
            if route.output_index is not None and route.step < 2:
                result.append(
                    dict(
                        category=category,
                        layer=route.layer,
                        phase=route.phase,
                        experts=route.experts,
                    )
                )
    return result


def policy(root: Path, engine: Paged, mode: str) -> Contextual:
    spec = engine.inspect()
    d = engine.dispatch
    layers = len(spec.layers)
    e, k = spec.layers[0].experts, spec.layers[0].top_k
    rows = json.loads((root / "profiles.json").read_text())
    indexes = {}
    dim = layers * e * 3
    for phase in ("prefill", "decode"):
        for layer in range(layers):
            meta = Corpus(
                "granite",
                d.revision,
                dim + len(RULES),
                e,
                layer,
                phase,
                1,
                fingerprint(CAL),
                17,
            )
            profiles = tuple(
                Profile(
                    str(r["category"]),
                    ((dim + r["category"], 1.0),),
                    tuple(float(i in r["experts"]) for i in range(e)),
                    1,
                )
                for r in rows
                if (r["phase"], r["layer"]) == (phase, layer)
            )
            indexes[phase, layer] = Indexed(meta, profiles)
    table = json.loads((root / "costs.json").read_text())
    size = d.spec(0, 0)[1]
    cost, _ = estimate(table, environment(engine.store.pack), size, k)
    costs = {i: cost for i in range(e)} if cost else {}
    return Contextual(
        mode, History(layers, e), k, indexes, costs, Planner(1, size, 1), 100
    )
