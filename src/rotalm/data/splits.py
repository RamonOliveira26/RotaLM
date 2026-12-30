"""Separação por famílias declaradas antes da análise."""

from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path
import re
import unicodedata
from rotalm.core.identity import canonical, fingerprint

PARTS = ("calibration", "validation", "test")


@dataclass(frozen=True)
class Item:
    id: str
    family: str
    variant: str
    language: str
    label: str
    origin: str
    digest: str


@dataclass(frozen=True)
class Split:
    entries: tuple[tuple[Item, str], ...]
    seed: int
    review: tuple[tuple[str, str], ...]

    def ids(self, part: str) -> frozenset[str]:
        if part not in PARTS:
            raise ValueError("Partição inválida")
        return frozenset(i.id for i, p in self.entries if p == part)

    def allow_training(self, ids: set[str]) -> None:
        if not ids or not ids <= self.ids("calibration"):
            raise ValueError("Construção exige dados exclusivos de calibração")

    @property
    def digest(self) -> str:
        return fingerprint(asdict(self))

    def save(self, path: Path) -> None:
        with path.open("xb") as file:
            file.write(
                canonical(
                    {
                        "split": asdict(self),
                        "sha256": self.digest,
                        "partitions": {
                            p: fingerprint(sorted(self.ids(p))) for p in PARTS
                        },
                    }
                )
            )


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def split(
    records: list[tuple[Item, str]], seed: int, per_class: int | None = None
) -> Split:
    labels: dict[str, str] = {}
    texts: dict[str, str] = {}
    digests: set[str] = set()
    for item, text in records:
        norm = normalize(text)
        if (
            not norm
            or item.digest != fingerprint(norm)
            or item.digest in digests
            or item.id in texts
        ):
            raise ValueError("Duplicata, texto vazio ou impressão divergente")
        if not all(re.fullmatch(r"[\w.-]{1,96}", v) for v in asdict(item).values()):
            raise ValueError("Metadado inválido")
        if labels.setdefault(item.family, item.label) != item.label:
            raise ValueError("Família com classe divergente")
        texts[item.id] = norm
        digests.add(item.digest)
    if not texts:
        raise ValueError("Dados ausentes")
    assignment = {}
    for label in sorted(set(labels.values())):
        families = sorted(
            (f for f in labels if labels[f] == label),
            key=lambda f: fingerprint([seed, label, f]),
        )
        if per_class is not None:
            if not 3 <= per_class <= len(families):
                raise ValueError("Subamostra sem suporte")
            families = families[:per_class]
        if len(families) < 3:
            raise ValueError("Classe sem três famílias independentes")
        reserve = max(1, len(families) // 5)
        for index, family in enumerate(families):
            assignment[family] = (
                "test"
                if index < reserve
                else "validation"
                if index < 2 * reserve
                else "calibration"
            )
    review = tuple(
        (a, b)
        for a, b in combinations(sorted(texts), 2)
        if SequenceMatcher(None, texts[a], texts[b], autojunk=False).ratio() >= 0.88
    )
    entries = tuple(
        (item, assignment[item.family])
        for item, _ in sorted(records, key=lambda r: r[0].id)
        if item.family in assignment
    )
    return Split(entries, seed, review)
