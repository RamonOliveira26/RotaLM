"""Sage E1. Nenhum índice de especialista é compartilhado com Granite."""

from dataclasses import dataclass
from collections.abc import Iterator
from typing import Any
import json
import numpy as np
import hashlib
from importlib import import_module
import os
from pathlib import Path
import shutil
from urllib.request import urlopen

REV = "323f524347d1239825a03e267a2bcb1e026aa5d9"
SHA = "8c324acacbb2863bd89f57d5e21b0b870042dd21071ea32a51fb79c134c8ba27"
NAME = "e1-sage-a1.5.parquet"
SIZE = 16166925
URL = f"https://huggingface.co/datasets/carlosfelipe/moe-anywhere-routing-traces/resolve/{REV}/{NAME}"


def default_file() -> Path:
    return (
        Path(os.environ.get("ROTALM_STATE", Path.home() / ".rotalm"))
        / "datasets"
        / REV
        / NAME
    )


def check(path: Path) -> None:
    if path.stat().st_size == SIZE:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == SHA:
                return
    raise ValueError("Arquivo divergente da revisão E1")


def prepare(local: Path | None = None, target: Path | None = None) -> Path:
    target = target or default_file()
    if local is not None:
        check(local)
    if target.exists():
        check(target)
        return target
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if shutil.disk_usage(target.parent).free < SIZE + 128 * 1024**2:
        raise OSError("Espaço insuficiente")
    stage = target.with_suffix(".partial")
    if stage.is_symlink():
        raise ValueError("Destino inválido")
    with (
        local.open("rb") if local else urlopen(URL, timeout=60) as stream,
        stage.open("wb") as output,
    ):
        while chunk := stream.read(1024**2):
            if output.tell() + len(chunk) > SIZE:
                raise ValueError("Tamanho divergente")
            output.write(chunk)
    check(stage)
    stage.replace(target)
    return target


@dataclass(frozen=True)
class Profile:
    prompts: int
    categories: int
    positions: int
    layers: int
    experts: int
    k: int


E1 = Profile(74, 10, 257, 40, 256, 8)


@dataclass(frozen=True)
class Sample:
    prompt: int
    task: str
    first: int
    ids: Any
    weights: Any

    def rows(self) -> Iterator[dict[str, Any]]:
        for step, layers in enumerate(self.ids):
            for layer, group in enumerate(layers):
                yield dict(
                    schema_version=1,
                    source="public_trace",
                    run_id="sage-e1-" + REV,
                    request_id=str(self.prompt),
                    category=self.task,
                    phase="decode",
                    step=step,
                    token_pos=self.first + step,
                    layer=layer,
                    experts=group.tolist(),
                    weights=self.weights[step, layer].tolist(),
                    normalization="original fp16",
                    missing_reason="sem telemetria física",
                )


def parse(table: Any, profile: Profile) -> list[Sample]:
    pa = import_module("pyarrow")
    kinds = {
        "prompt_id": pa.int32(),
        "task": pa.string(),
        "token_pos": pa.int32(),
        "layer": pa.int16(),
        "experts": pa.list_(pa.int16(), profile.k),
        "weights": pa.list_(pa.float16(), profile.k),
    }
    if any(
        table.schema.field(name).type != dtype or table[name].null_count
        for name, dtype in kinds.items()
    ):
        raise ValueError("Tipos ou nulos inválidos")
    size = profile.positions * profile.layers
    if len(table) != size * profile.prompts:
        raise ValueError("Grupo incompleto")
    prompt = table["prompt_id"].to_numpy()
    pos = table["token_pos"].to_numpy()
    layer = table["layer"].to_numpy()
    order = np.lexsort((layer, pos, prompt))
    labels = table["task"].combine_chunks().dictionary_encode()
    categories = labels.indices.to_numpy()
    if len(labels.dictionary) != profile.categories:
        raise ValueError("Categorias divergentes")
    ids = table["experts"].combine_chunks().values.to_numpy().reshape(-1, profile.k)
    weights = table["weights"].combine_chunks().values.to_numpy().reshape(-1, profile.k)
    result = []
    for offset in range(0, len(order), size):
        chosen = order[offset : offset + size]
        start = int(pos[chosen[0]])
        if (
            np.any(prompt[chosen] != prompt[chosen[0]])
            or (offset and prompt[order[offset - 1]] == prompt[chosen[0]])
            or np.any(categories[chosen] != categories[chosen[0]])
        ):
            raise ValueError("Prompt ou categoria inconsistente")
        if (
            start < 0
            or not np.array_equal(
                pos[chosen],
                np.repeat(np.arange(start, start + profile.positions), profile.layers),
            )
            or not np.array_equal(
                layer[chosen], np.tile(np.arange(profile.layers), profile.positions)
            )
        ):
            raise ValueError("Posição ou camada inconsistente")
        groups = ids[chosen]
        coefficients = weights[chosen]
        if (
            groups.min() < 0
            or groups.max() >= profile.experts
            or np.any(np.diff(np.sort(groups, axis=1), axis=1) == 0)
            or not np.isfinite(coefficients).all()
            or coefficients.min() < 0
        ):
            raise ValueError("Grupo inválido")
        shape = (profile.positions - 1, profile.layers, profile.k)
        result.append(
            Sample(
                int(prompt[chosen[0]]),
                labels.dictionary[int(categories[chosen[0]])].as_py(),
                start + 1,
                groups[profile.layers :].reshape(shape),
                coefficients[profile.layers :].reshape(shape),
            )
        )
    return result


def load(path: Path | None = None) -> list[Sample]:
    path = path or default_file()
    check(path)
    parquet = import_module("pyarrow.parquet")
    return parse(parquet.read_table(path, use_threads=False, memory_map=True), E1)


def audit(path: Path | None = None) -> dict[str, Any]:
    samples = load(path)
    return {
        "revision": REV,
        "source": URL,
        "sha256": SHA,
        "license": "apache-2.0",
        "profile": "sage-e1",
        "sorted_by": ["prompt_id", "token_pos", "layer"],
        "excluded_first": {s.prompt: s.first - 1 for s in samples},
        "phase": "decode",
        "prompts": len(samples),
        "categories": len({s.task for s in samples}),
        "input_rows": E1.prompts * E1.positions * E1.layers,
        "demands": sum(s.ids.size for s in samples),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    origin = parser.add_mutually_exclusive_group()
    origin.add_argument("--prepare", action="store_true")
    origin.add_argument("--file", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(prepare() if args.prepare else args.file)))
