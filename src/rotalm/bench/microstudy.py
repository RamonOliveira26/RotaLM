"""Controle NumPy de memória pequena. Matrizes realmente copiadas e multiplicadas."""

from collections import OrderedDict
from time import perf_counter_ns as now
from typing import Any
from statistics import mean, stdev
import numpy as np
import psutil
from rotalm.model.miniature import weights
from rotalm.model.tokenize import EXAMPLES
from rotalm.core.identity import fingerprint
from rotalm.policy.least_stale import compare_groups
from rotalm.policy.search_exact import Exact, Corpus, Profile, unit
from rotalm.policy.search_index import Indexed
from rotalm.policy.context import Encoder, RULES
from rotalm.policy.context_gate import Gate, FrozenTable, Rule
from rotalm.policy.selection import SelectionRequest
from rotalm.bench.profiles import CAL

Row = dict[str, Any]
DEV = ("email-pt", "python-pt")
REV = "numpy-f64-17"


def vector(label: str, previous: tuple[int, ...]) -> tuple[tuple[int, float], ...]:
    values = [(i, 1.0) for i in previous]
    if label in RULES:
        values.append((4 + list(RULES).index(label), 1.0))
    return unit(tuple(values), 4 + len(RULES))


def forward(w: Any, token: int, layer: int, x: Any) -> tuple[tuple[int, ...], Any]:
    scores = w.gate[layer] @ x
    ids = tuple(sorted(range(4), key=lambda j: -scores[j])[:2])
    scale = np.exp(scores[list(ids)] - max(scores[list(ids)]))
    return ids, scale / scale.sum()


def projection(up: Any, down: Any, x: Any) -> Any:
    mid = up @ x
    return down @ (mid / (1 + np.exp(-mid)))


def signal(text: str) -> tuple[str, float]:
    s = Encoder().encode(text)
    return (s.labels[0] if len(s.labels) == 1 else "unknown", s.confidence)


def calibrate(w: Any, layer: int, indexed: bool) -> Exact:
    profiles: list[Profile] = []
    for text in CAL:
        prev: tuple[int, ...] = ()
        for b in text.encode()[:16]:
            x = w.embedding[b % 16].copy()
            for i in range(layer + 1):
                ids, scale = forward(w, b, i, x)
                if i < layer:
                    x += sum(
                        a * projection(w.up[i, j], w.down[i, j], x)
                        for a, j in zip(scale, ids)
                    )
            profiles.append(
                Profile(
                    str(len(profiles)),
                    vector(signal(text)[0], prev),
                    tuple(float(j in ids) for j in range(4)),
                    1,
                )
            )
            prev = ids
    meta = Corpus(REV, REV, 4 + len(RULES), 4, layer, "decode", 1, fingerprint(CAL), 17)
    return (
        Indexed(meta, tuple(profiles), small=0)
        if indexed
        else Exact(meta, tuple(profiles))
    )


def trial(
    case: str,
    mode: str,
    *,
    warm: bool = False,
    trace: bool = False,
    forced: bool = False,
    tau: float = 0.5,
    length: int = 8,
) -> Row:
    if (
        case not in DEV
        or mode
        not in {
            "native",
            "fixed",
            "lru",
            "observe",
            "contextual",
            "scan",
            "mass",
            "conditional",
        }
        or length < 2
    ):
        raise ValueError
    text = EXAMPLES[case]
    w = weights()
    indexes = [calibrate(w, i, mode != "scan") for i in range(2)]
    rules = tuple(
        Rule(
            label=category,
            low=0.0,
            high=1.0,
            phase="decode",
            layers=(0, 1),
            support=16,
            tau=tau,
            entropy_max=0.98,
            min_gap=0.05,
        )
        for category in ("writing", "code")
    )
    gate = Gate(
        REV,
        FrozenTable(
            model_revision=REV, calibration_id=fingerprint(CAL), minimum=8, rules=rules
        ),
    )
    caches: list[OrderedDict[int, Any]] = [OrderedDict(), OrderedDict()]
    previous: list[tuple[int, ...]] = [(), ()]
    predicted: set[tuple[int, int]] = set()
    size = w.up[0, 0].nbytes + w.down[0, 0].nbytes
    copies = waste = search = decision = pairs = 0

    def read(i: int, j: int, spec: bool = False) -> tuple[Any, Any]:
        nonlocal copies, waste
        if mode == "native":
            return w.up[i, j], w.down[i, j]
        cache = caches[i]
        if j not in cache:
            if len(cache) == 2:
                old = cache.popitem(last=False)[0]
                if (i, old) in predicted:
                    waste += size
                    predicted.remove((i, old))
            cache[j] = (w.up[i, j].copy(), w.down[i, j].copy())
            copies += 1
            if spec:
                predicted.add((i, j))
        elif not spec:
            cache.move_to_end(j)
        if not spec:
            predicted.discard((i, j))
        return cache[j][0], cache[j][1]

    if warm:
        for i in range(2):
            for j in (1, 2):
                read(i, j)
        copies = 0
    raw = text.encode()
    token = sum(raw) % 16
    stamps = []
    output = []
    route = []
    start = now()
    label, confidence = signal(text)
    if mode == "fixed":
        for i, index in enumerate(indexes):
            read(
                i,
                max(
                    range(4),
                    key=lambda j: sum(
                        p.probabilities[j] for p in index.records.values()
                    ),
                ),
                True,
            )
    for step in range(length):
        x = w.embedding[token].copy()
        for i, index in enumerate(indexes):
            if mode in ("observe", "contextual", "scan"):
                tic = now()
                result = index.query(vector(label, previous[i]), index.meta, 3)
                search += result.duration_ns
                candidate = (
                    int(np.argmax(result.probabilities))
                    if result.probabilities
                    else None
                )
                decision += now() - tic
                if candidate is not None and mode != "observe":
                    read(i, candidate, True)
            ids, scale = forward(w, token, i, x)
            previous[i] = ids
            if trace:
                route.append((step, i, ids))
            if mode in ("mass", "conditional"):
                pick = gate.decide(
                    SelectionRequest(
                        layer=i,
                        position=step,
                        phase="decode",
                        ids=ids,
                        weights=tuple(scale.tolist()),
                        origin="synthetic",
                        backend="paged_cpu",
                        experimental=True,
                        execution="mass" if mode == "mass" else "conditional",
                        tau=tau,
                        context=label,
                        confidence=confidence,
                    )
                )
                ids, scale = pick.kept, pick.weights
            pairs += len(ids)
            x += sum(a * projection(*read(i, j), x) for j, a in zip(ids, scale))
        value = int(np.argmax(x @ w.head.T))
        output.append(value)
        token = raw[step % len(raw)] % 16 if forced else value
        stamps.append(now())
    mem = psutil.Process().memory_info()
    row = dict(
        case=case,
        mode=mode,
        warm=warm,
        diagnostic=trace,
        forced=forced,
        tau=tau if mode in ("mass", "conditional") else 1.0,
        ttft_ns=stamps[0] - start,
        tpot_ns=(stamps[-1] - stamps[0]) / (length - 1),
        total_ns=stamps[-1] - start,
        output=fingerprint(output),
        tokens=length,
        routes=fingerprint(route) if trace else None,
        peak_bytes=getattr(mem, "peak_wset", None),
        rss=mem.rss,
        read_bytes=copies * size,
        waste=waste + len(predicted) * size,
        limit=4 * size,
        pairs=pairs,
        search_ns=search,
        decision_ns=decision + gate.elapsed_ns,
        failed=0,
    )
    if trace and mode == "native":
        row["literature"] = compare_groups(route, [2, 4])
    return row


def pilot() -> Row:
    start = now()
    rows = []
    modes = ["native", "lru", "fixed", "contextual", "mass"]
    for case in DEV:
        for rep in range(3):
            for mode in modes if rep % 2 == 0 else modes[::-1]:
                rows.append(dict(rep=rep, **trial(case, mode, trace=True)))
    families = {}
    for case in DEV:
        times = [
            r["total_ns"] for r in rows if r["case"] == case and r["mode"] == "lru"
        ]
        families[case] = dict(
            mean_ns=mean(times), sd_ns=stdev(times), cv=stdev(times) / mean(times)
        )
    return dict(
        source=REV,
        calibration=fingerprint(CAL),
        family=families,
        rows=rows,
        failures=sum(r["failed"] for r in rows),
        rss_max=max(r["rss"] for r in rows),
        elapsed_ns=now() - start,
    )
