"""Snapshot fixado do Granite. A rede só é usada em prepare sem origem local."""

from collections.abc import Iterator
from contextlib import contextmanager
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import shutil
from typing import BinaryIO
from urllib.request import Request, urlopen
from urllib.parse import urlparse

from rotalm.core.errors import DomainError

ORIGIN = "https://huggingface.co/ibm-granite/granite-3.0-1b-a400m-instruct"
REVISION = "ffec3c35bdfd97a06f0b4cd5fcc92cd9b1584445"
PROFILE = "granite-cpu"
# Arquivos comuns usam identificador de blob Git. Para LFS, SHA-256 do conteúdo.
FILES = {
    "added_tokens.json": (87, "183eb810668f005a1ed0e0c8be060e5f47c23f2f"),
    "config.json": (888, "9b0f708a78e577737127cfcda0dc2a6dd4a476e6"),
    "generation_config.json": (137, "7deebc860cf6aec74ac8929e1e9fd25bd6bc85c5"),
    "merges.txt": (441810, "f8479fb696fe07332c55300a6accf8cc191acc6a"),
    "model.safetensors": (
        2669283096,
        "f7ae1cee56a9ea6c5360437b1c0407f8d84816b2cc75470f4e7e5236fa2a07dc",
    ),
    "special_tokens_map.json": (701, "386500a5040da66c6db3d8b9c44ccd1ee202c744"),
    "tokenizer.json": (3475806, "11f3f2c66235d30bc9bf04ad7e1b4a19d80e84da"),
    "tokenizer_config.json": (5643, "d74ee73a87b784306471df88cdd53b819b0d3450"),
    "vocab.json": (776995, "0a11f2016e660fd490f7bf168e6d1f9c86a8f744"),
}


def state_root() -> Path:
    return Path(os.environ.get("ROTALM_STATE", Path.home() / ".rotalm")) / "models"


def _check(path: Path, size: int, expected: str) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        raise DomainError("INTEGRITY")
    digest = hashlib.sha256()
    blob = (
        hashlib.sha1(f"blob {size}\0".encode(), usedforsecurity=False)
        if len(expected) == 40
        else None
    )
    with path.open("rb") as inp:
        while data := inp.read(1024 * 1024):
            digest.update(data)
            if blob:
                blob.update(data)
    if (blob or digest).hexdigest() != expected:
        raise DomainError("INTEGRITY")
    return digest.hexdigest()


@contextmanager
def _source(
    name: str, start: int, local: Path | None
) -> Iterator[tuple[BinaryIO, int]]:
    if local:
        path = local / name
        if not path.is_file():
            raise DomainError("RESOURCE")
        with path.open("rb") as stream:
            stream.seek(start)
            yield stream, start
        return
    request = Request(
        f"{ORIGIN}/resolve/{REVISION}/{name}",
        headers={"Range": f"bytes={start}-"} if start else {},
    )
    with urlopen(request, timeout=60) as response:
        url = urlparse(response.geturl())
        if url.scheme != "https" or not (
            url.hostname == "huggingface.co"
            or (url.hostname or "").endswith((".huggingface.co", ".hf.co"))
        ):
            raise DomainError("INTEGRITY")
        if response.status == 206:
            if not response.headers.get("Content-Range", "").startswith(
                f"bytes {start}-"
            ):
                raise DomainError("INTEGRITY")
        elif response.status == 200:
            start = 0
        else:
            raise DomainError("RESOURCE")
        yield response, start


def _manifest(directory: Path) -> dict[str, object]:
    return {
        "schema_version": 1,
        "revision": REVISION,
        "origin": ORIGIN,
        "license": "apache-2.0",
        "files": {
            name: {"bytes": size, "sha256": _check(directory / name, size, digest)}
            for name, (size, digest) in FILES.items()
        },
    }


def verify(root: Path) -> dict[str, object]:
    folder = root / REVISION
    if not folder.is_dir() or folder.is_symlink():
        raise DomainError("RESOURCE")
    if {p.name for p in folder.iterdir()} != set(FILES) | {"manifest.json"}:
        raise DomainError("INTEGRITY")
    manifest = _manifest(folder)
    file = folder / "manifest.json"
    if (
        file.is_symlink()
        or file.stat().st_size > 65536
        or not file.is_file()
        or file.read_bytes() != json.dumps(manifest, sort_keys=True).encode("utf-8")
    ):
        raise DomainError("INTEGRITY")
    return manifest


def prepare(root: Path, local: Path | None = None) -> dict[str, object]:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = root / REVISION
    if target.exists():
        return verify(root)
    staging = root / (REVISION + ".partial")
    if staging.is_symlink():
        raise DomainError("INTEGRITY")
    staging.mkdir(mode=0o700, exist_ok=True)
    if any(
        p.is_symlink()
        or not p.is_file()
        or p.name not in set(FILES) | {"manifest.json"}
        for p in staging.iterdir()
    ):
        raise DomainError("INTEGRITY")
    if local and (local / "snapshots" / REVISION).is_dir():
        local = local / "snapshots" / REVISION
    if local and any(not (local / name).is_file() for name in FILES):
        raise DomainError("RESOURCE")
    offsets = {
        name: (staging / name).stat().st_size if (staging / name).exists() else 0
        for name in FILES
    }
    needed = sum(size - offsets[name] for name, (size, _) in FILES.items())
    if any(offsets[n] > s for n, (s, _) in FILES.items()):
        raise DomainError("INTEGRITY")
    if shutil.disk_usage(root).free < needed + 512 * 1024**2:
        raise DomainError("RESOURCE")
    for name, (size, digest) in FILES.items():
        path = staging / name
        if offsets[name] < size:
            with _source(name, offsets[name], local) as (stream, start):
                with path.open("ab" if start else "wb") as out:
                    while chunk := stream.read(1024 * 1024):
                        if out.tell() + len(chunk) > size:
                            raise DomainError("INTEGRITY")
                        if out.tell() % (64 * 1024**2) == 0 and shutil.disk_usage(
                            root
                        ).free < 512 * 1024**2 + len(chunk):
                            raise DomainError("RESOURCE")
                        out.write(chunk)
                    out.flush()
                    os.fsync(out.fileno())
        if path.stat().st_size < size:
            raise DomainError("RESOURCE")
        try:
            _check(path, size, digest)
        except DomainError:
            # Preserve o material incorreto para diagnóstico fora do snapshot.
            from rotalm.core.identity import new_id

            path.rename(root / (new_id() + ".invalid"))
            raise
    manifest = _manifest(staging)
    (staging / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True), encoding="utf-8"
    )
    staging.rename(target)
    return manifest


def command(action: str, local: str | None) -> int:
    root = state_root()
    try:
        if action == "prepare":
            result = prepare(root, Path(local) if local else None)
        elif action == "verify":
            result = verify(root)
        else:
            result = {
                "profile": PROFILE,
                "revision": REVISION,
                "bytes": sum(v[0] for v in FILES.values()),
                "installed": (root / REVISION / "manifest.json").is_file(),
            }
        print(json.dumps(result))
        return 0
    except DomainError as exc:
        print(json.dumps(exc.public()))
        return exc.status
    except (OSError, ValueError, HTTPException) as exc:
        error = DomainError(
            "INTEGRITY" if isinstance(exc, ValueError) else "RESOURCE", private=exc
        )
        print(json.dumps(error.public()))
        return error.status
