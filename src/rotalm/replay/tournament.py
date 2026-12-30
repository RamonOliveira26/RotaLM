"""Torneio de validação com cenários simulados e sem dados reservados."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns
from typing import Any, cast

from rotalm.core.identity import canonical, fingerprint
from rotalm.data.splits import Split, normalize
from rotalm.policy.context import Encoder, RULES
from rotalm.policy.eviction import Eviction
from rotalm.policy.history import History
from rotalm.policy.planner import Planner, Cost
from rotalm.policy.predict import predict
from rotalm.policy.search_exact import Corpus, Exact, Pair, Vector, build
from rotalm.policy.search_index import Indexed
from rotalm.replay.engine import Replay, Budget, Layer

POLICIES = (
    "lru",
    "lfu",
    "fifo",
    "global",
    "fixed",
    "warm",
    "exact",
    "indexed",
    "declared",
)


@dataclass(frozen=True)
class Trial:
    id: str
    text: str
    groups: tuple[tuple[int, ...], ...]


def signature(labels: tuple[str, ...], history: History) -> Vector:
    known = tuple(RULES)
    coords = history.snapshot(0).vector(history.experts)
    for label in labels:
        if label in known:
            coords[3 * history.experts + known.index(label)] = 1.0
    return tuple(sorted(coords.items()))


def tournament(
    split: Split,
    trials: list[Trial],
    *,
    experts: int,
    k: int,
    capacity: int,
    grid: tuple[int, ...] = (0, 1, 2),
    policies: tuple[str, ...] = POLICIES,
    fixed_ms: float = 0.05,
    waste_ms: float = 0.25,
    max_load_ratio: float = 1.25,
) -> dict[str, Any]:
    train = split.ids("calibration")
    valid = split.ids("validation")
    items = {item.id: item for item, part in split.entries if part != "test"}
    if (
        not train
        or not valid
        or set(items) != {s.id for s in trials}
        or len(items) != len(trials)
        or set(policies) != set(POLICIES)
        or not 0 < k <= capacity <= experts
        or not grid
        or min(grid) < 0
        or max(grid) > capacity
        or min(fixed_ms, waste_ms) < 0
        or max_load_ratio < 1
    ):
        raise ValueError("Protocolo inválido")
    meta = Corpus(
        "replay",
        "v1",
        3 * experts + len(RULES),
        experts,
        0,
        "decode",
        1,
        split.digest,
        split.seed,
    )
    pairs = []
    frequency: dict[str, Counter[int]] = {"*": Counter()}
    encoder = Encoder()
    for trial in trials:
        if (
            not trial.groups
            or items[trial.id].digest != fingerprint(normalize(trial.text))
            or any(
                len(g) != k or len(set(g)) != k or min(g) < 0 or max(g) >= experts
                for g in trial.groups
            )
        ):
            raise ValueError("Entrada inválida")
        if trial.id not in train:
            continue
        h = History(1, experts)
        labels = encoder.encode(trial.text).labels
        for pos, group in enumerate(trial.groups):
            pairs.append(Pair(trial.id, pos - 1, pos, signature(labels, h), group))
            h.observe("decode", pos, 0, group)
            frequency["*"].update(group)
            frequency.setdefault(items[trial.id].label, Counter()).update(group)
    records = build(meta, split, pairs)
    exact = Exact(meta, records)
    index = Indexed(meta, records, small=0)
    costs = {i: Cost(64, 1.0, 1.0, waste_ms) for i in range(experts)}
    rows: list[dict[str, Any]] = []
    for trial in trials:
        if trial.id not in valid:
            continue
        for policy in policies:
            context = policy in ("exact", "indexed", "declared")
            for delayed in (False, True):
                for p in grid if context else (0,):
                    engine = Replay(
                        Budget(capacity),
                        policy=cast(
                            Eviction, policy if policy in ("fifo", "lfu") else "lru"
                        ),
                    )
                    state = engine.layers.setdefault(0, Layer())
                    h = History(1, experts)
                    planner = Planner(p, 64 * p, p)
                    reasons: Counter[str] = Counter()
                    signal = encoder.encode(trial.text)
                    labels = (
                        (items[trial.id].label,)
                        if policy == "declared"
                        else signal.labels
                    )
                    label = labels[0] if len(labels) == 1 else "*"
                    freq = (
                        frequency.get(label, frequency["*"])
                        if policy != "global"
                        else frequency["*"]
                    )
                    rank = sorted(range(experts), key=lambda i: (-freq[i], i))[
                        :capacity
                    ]
                    hits = loads = issued = waits = queries = 0
                    cost = (
                        signal.duration_ns
                        if context or policy in ("fixed", "warm")
                        else 0
                    )
                    if policy in ("fixed", "global", "warm"):
                        state.ready.update(dict.fromkeys(reversed(rank), 64))
                        loads = issued = len(rank)
                    for pos, group in enumerate(trial.groups):
                        predicted: set[int] = set()
                        if context:
                            start = perf_counter_ns()
                            if not p or fixed_ms >= 1 or not labels and not h.seq:
                                reasons["disabled" if not p else "cost_or_unknown"] += 1
                            else:
                                queries += 1
                                search = index if policy == "indexed" else exact
                                neighbors = search.query(signature(labels, h), meta, 3)
                                forecast = predict(meta, h, k, neighbors)
                                plan = planner.plan(
                                    forecast,
                                    costs,
                                    available=capacity * 64,
                                    deadline_ms=2.0,
                                    resident=frozenset(state.ready),
                                    fixed_ms=fixed_ms,
                                )
                                reasons[plan.reason] += 1
                                reasons.update(reason for _, reason in plan.rejected)
                                for copy in plan.copies:
                                    if len(state.ready) == capacity:
                                        del state.ready[next(iter(state.ready))]
                                    state.ready[copy.expert] = 64
                                    predicted.add(copy.expert)
                                issued += len(predicted)
                                loads += len(predicted)
                            cost += perf_counter_ns() - start
                        if policy in ("fixed", "global"):
                            matched = sum(i in state.ready for i in group)
                            loads += k - matched
                        else:
                            event = engine.step(0, group)
                            state = engine.layers[0]
                            matched = len(event.hits)
                            loads += len(event.loads)
                        if delayed:
                            late = (
                                matched
                                if pos == 0 and policy in ("fixed", "global", "warm")
                                else len(predicted.intersection(group))
                            )
                            waits += late
                            matched -= late
                        hits += matched
                        if context:
                            planner.feedback(
                                len(predicted.difference(group)), len(predicted)
                            )
                            h.observe("decode", pos, 0, group)
                    rows.append(
                        dict(
                            id=trial.id,
                            policy=policy,
                            p=p,
                            delayed=delayed,
                            hits=hits,
                            loads=loads,
                            issued=issued,
                            waits=waits,
                            queries=queries,
                            cost_ns=cost,
                            reasons=dict(reasons),
                        )
                    )
    results: list[dict[str, Any]] = []
    for policy, p in sorted({(row["policy"], row["p"]) for row in rows}):
        subset = [row for row in rows if (row["policy"], row["p"]) == (policy, p)]
        results.append(
            dict(
                policy=policy,
                p=p,
                **{
                    key: sum(row[key] for row in subset)
                    for key in ("hits", "loads", "queries", "issued")
                },
            )
        )
    baseline = next(r for r in results if r["policy"] == "lru")
    for r in results:
        r["delta_hits"] = r["hits"] - baseline["hits"]
        r["eligible"] = (
            r["loads"] <= baseline["loads"] * max_load_ratio
            and r["policy"] != "declared"
        )
        r["objective"] = r["hits"] - fixed_ms * r["queries"] - waste_ms * r["issued"]
    winner = min(
        (r for r in results if r["eligible"]),
        key=lambda r: (-r["objective"], r["loads"], r["p"], r["policy"]),
    )
    return dict(
        mode="simulation",
        split=split.digest,
        grid=grid,
        selected=winner,
        rows=rows,
        results=results,
        calibration={
            "fixed_ms": fixed_ms,
            "waste_ms": waste_ms,
            "max_load_ratio": max_load_ratio,
            "capacity": capacity,
            "experts": experts,
            "k": k,
        },
    )


def freeze(report: dict[str, Any], path: Path) -> None:
    with path.open("xb") as output:
        output.write(canonical({"report": report, "digest": fingerprint(report)}))
