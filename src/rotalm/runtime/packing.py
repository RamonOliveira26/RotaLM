"""Mapa auditável dos bytes de cada projeção e cópia alinhada opcional."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from rotalm.core.errors import DomainError
from rotalm.core.identity import canonical, fingerprint
from rotalm.model.backend import ExpertKey, header
from rotalm.model.granite import locations
from rotalm.model.registry import REVISION, FILES


@dataclass(frozen=True)
class Block:
    key: ExpertKey
    shape: tuple[int, int]
    offset: int
    size: int
    alignment: int
    digest: str


@dataclass(frozen=True)
class Pack:
    file: Path
    blocks: tuple[Block, ...]
    common: tuple[str, ...]
    identity: str

    def get(self, key: ExpertKey) -> Block:
        for block in self.blocks:
            if block.key == key:
                return block
        raise KeyError(key)


def scan(source: Path, revision: str) -> tuple[list[Block], list[str]]:
    cfg = json.loads((source / "config.json").read_bytes())
    if cfg["model_type"] != "granitemoe":
        raise DomainError("ADAPTER")
    path = source / "model.safetensors"
    tensors = header(path)
    common = set(tensors)
    blocks = []
    with path.open("rb") as stream:
        base = 8 + int.from_bytes(stream.read(8), "little")
    for layer in range(cfg["num_hidden_layers"]):
        count = cfg["num_local_experts"]
        for name, projection, j, start, rows, cols in locations(
            layer, count, cfg["hidden_size"], cfg["intermediate_size"]
        ):
            common.discard(name)
            info = tensors[name]
            dtype = info["dtype"]
            width = {"F32": 4, "BF16": 2}[dtype]
            stride = rows if projection == "down" else 2 * rows
            if info["shape"] != [count, stride, cols]:
                raise DomainError("INTEGRITY")
            offset = (
                base + info["data_offsets"][0] + (j * stride + start) * cols * width
            )
            key = ExpertKey(revision, layer, j, projection, dtype, "row-major")
            blocks.append(
                Block(key, (rows, cols), offset, rows * cols * width, width, "")
            )
    if not blocks or any("input_linear" in k or "output_linear" in k for k in common):
        raise DomainError("INTEGRITY")
    return blocks, sorted(common)


def required(blocks: list[Block], copy: bool) -> int:
    total = 0
    if copy:
        for item in blocks:
            total += (-total) % 64 + item.size
    return total + 1024 * len(blocks) + 65536


def reopen(folder: Path, source: Path, *, full: bool = True) -> Pack:
    envelope = json.loads((folder / "layout.json").read_bytes())
    data = envelope["data"]
    if (
        data["schema_version"] != 1
        or data["model"] != "granitemoe"
        or envelope["sha256"] != fingerprint(data)
    ):
        raise DomainError("INTEGRITY")
    original = source / "model.safetensors"
    blocks, common = scan(source, data["revision"])
    if common != data["common"] or len(data["blocks"]) != len(blocks):
        raise DomainError("INTEGRITY")
    copy = data["packed"]
    path = folder / "experts.bin" if copy else original
    if path.is_symlink() or path.stat().st_size != data["bytes"]:
        raise DomainError("INTEGRITY")
    verified = []
    end = 0
    with path.open("rb") as stream:
        for record, b in zip(data["blocks"], blocks, strict=True):
            align = 64 if copy else b.alignment
            start = end + (-end) % align if copy else b.offset
            block = Block(b.key, b.shape, start, b.size, align, record["digest"])
            if (
                start % align
                or canonical(asdict(block)) != canonical(record)
                or start + b.size > data["bytes"]
            ):
                raise DomainError("INTEGRITY")
            if full:
                stream.seek(start)
                if hashlib.sha256(stream.read(b.size)).hexdigest() != block.digest:
                    raise DomainError("INTEGRITY")
            verified.append(block)
            end = start + b.size
    if full:
        with original.open("rb") as original_stream:
            if (
                hashlib.file_digest(original_stream, "sha256").hexdigest()
                != data["source_sha256"]
            ):
                raise DomainError("INTEGRITY")
    if copy and end != data["bytes"]:
        raise DomainError("INTEGRITY")
    return Pack(path, tuple(verified), tuple(common), envelope["sha256"])


def pack(
    source: Path,
    target: Path,
    revision: str,
    *,
    copy: bool = True,
    cancel: Callable[[], bool] = lambda: False,
) -> Pack:
    if target.exists():
        raise FileExistsError(target.name)
    original = source / "model.safetensors"
    with original.open("rb") as inp:
        digest = hashlib.file_digest(inp, "sha256").hexdigest()
    if revision == REVISION and digest != FILES["model.safetensors"][1]:
        raise DomainError("INTEGRITY")
    blocks, common = scan(source, revision)
    target.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(target.parent).free < required(blocks, copy) + 128 * 1024**2:
        raise DomainError("RESOURCE")
    with TemporaryDirectory(dir=target.parent) as work:
        staging = Path(work) / "staging"
        staging.mkdir()
        path = staging / "experts.bin"
        records = []
        with original.open("rb") as inp:
            output = path.open("xb") if copy else None
            try:
                for item in blocks:
                    if cancel():
                        raise DomainError("CANCEL")
                    inp.seek(item.offset)
                    payload = inp.read(item.size)
                    if len(payload) != item.size:
                        raise DomainError("INTEGRITY")
                    offset = item.offset
                    if output:
                        output.write(bytes((-output.tell()) % 64))
                        offset = output.tell()
                        output.write(payload)
                    record = Block(
                        item.key,
                        item.shape,
                        offset,
                        item.size,
                        64 if copy else item.alignment,
                        hashlib.sha256(payload).hexdigest(),
                    )
                    records.append(asdict(record))
            finally:
                if output:
                    output.close()
        data = {
            "model": "granitemoe",
            "revision": revision,
            "schema_version": 1,
            "source_sha256": digest,
            "packed": copy,
            "blocks": records,
            "common": common,
            "bytes": (path if copy else original).stat().st_size,
        }
        (staging / "layout.json").write_bytes(
            canonical({"data": data, "sha256": fingerprint(data)})
        )
        reopen(staging, source)
        staging.rename(target)
    return reopen(target, source, full=False)
