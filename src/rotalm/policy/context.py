"""Sinais textuais disponíveis antes do primeiro forward."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import math
import re
from time import perf_counter_ns
from rotalm.core.identity import fingerprint
from rotalm.data.splits import Split, normalize

RULES = {
    "writing": r"\b(e-?mail|mensagem|carta|redija|message|letter)\b",
    "code": r"\b(c[oó]digo|funç[aã]o|function|programa|implemente|def|script|code)\b",
    "summary": r"\b(resuma|resumo|sintetize|summari[sz]e|summary)\b",
    "math": r"\b(calcule|equaç[aã]o|derivada|calculate|equation)\b|\d\s*[+*/-]\s*\d",
    "chat": r"\b(olá|oi|hello|converse|obrigado|hi)\b",
}


@dataclass(frozen=True)
class Signal:
    labels: tuple[str, ...]
    confidence: float
    source: str
    duration_ns: int
    reason: str | None = None


def grams(text: str) -> dict[str, float]:
    counts = Counter(text[i : i + 3] for i in range(len(text) - 2))
    norm = math.sqrt(sum(n * n for n in counts.values()))
    return {g: n / norm for g, n in counts.items()}


class Encoder:
    def __init__(self) -> None:
        self.centroids: dict[str, dict[str, float]] = {}

    def fit(self, split: Split, texts: dict[str, str]) -> None:
        split.allow_training(set(texts))
        centers: dict[str, dict[str, float]] = defaultdict(dict)
        for item, part in split.entries:
            if item.id not in texts:
                continue
            text = normalize(texts[item.id])
            if (
                part != "calibration"
                or item.digest != fingerprint(text)
                or item.label not in RULES
            ):
                raise ValueError("Identidade de calibração divergente")
            for g, value in grams(text).items():
                centers[item.label][g] = centers[item.label].get(g, 0) + value
        self.centroids = {}
        for label, values in centers.items():
            norm = math.sqrt(sum(x * x for x in values.values()))
            self.centroids[label] = {k: x / norm for k, x in values.items()}

    def encode(
        self, text: str | None, *, method: str = "rules", declared: str | None = None
    ) -> Signal:
        start = perf_counter_ns()
        clean = normalize(text or "")
        labels: tuple[str, ...] = ()
        confidence = 0.0
        reason = None
        if declared:
            if declared not in RULES:
                raise ValueError("Categoria desconhecida")
            labels = (declared,)
            confidence = 1
            method = "declared"
        elif not clean:
            reason = "sem texto"
            method = "unavailable"
        elif method == "rules":
            labels = tuple(
                label for label, pattern in RULES.items() if re.search(pattern, clean)
            )
            confidence = 1 / len(labels) if labels else 0
        elif method == "ngrams":
            vector = grams(clean)
            scores = {
                k: sum(v * center.get(g, 0) for g, v in vector.items())
                for k, center in self.centroids.items()
            }
            confidence = min(1, max(scores.values(), default=0))
            labels = tuple(
                sorted(k for k, v in scores.items() if v >= max(0.2, confidence * 0.9))
            )
        else:
            raise ValueError("Método desconhecido")
        if not labels:
            reason = reason or "sinal insuficiente"
        return Signal(labels, confidence, method, perf_counter_ns() - start, reason)


def confusion(
    split: Split, validation: dict[str, str], encoder: Encoder, method: str
) -> dict[str, dict[str, int]]:
    if set(validation) != split.ids("validation"):
        raise ValueError("Use apenas a validação completa")
    counts: dict[str, dict[str, int]] = {}
    for item, part in split.entries:
        if part != "validation":
            continue
        text = validation[item.id]
        if item.digest != fingerprint(normalize(text)):
            raise ValueError("Impressão divergente")
        predicted = encoder.encode(text, method=method)
        key = "+".join(predicted.labels) or "unknown"
        row = counts.setdefault(item.label, {})
        row[key] = row.get(key, 0) + 1
    return counts
