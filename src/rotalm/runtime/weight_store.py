"""Leitor portátil. Os contadores medem bytes lógicos, não tráfego do SSD."""

from dataclasses import dataclass
from pathlib import Path
from threading import Lock
import hashlib
from typing import Self
from io import FileIO
from rotalm.core.errors import DomainError
from rotalm.model.backend import ExpertKey
from rotalm.runtime.packing import Pack, reopen


@dataclass
class Stats:
    reads: int = 0
    logical_bytes: int = 0
    allocations: int = 0
    handles: int = 0
    failures: int = 0
    physical_ssd_bytes: None = None


class WeightStore:
    def __init__(self, pack: Pack, *, chunk: int = 1024**2):
        if chunk < 1:
            raise ValueError("Bloco inválido")
        self.pack = pack
        self.index = {b.key: b for b in pack.blocks}
        if not self.index or len(self.index) != len(pack.blocks):
            raise DomainError("INTEGRITY")
        self.stats = Stats()
        self.chunk = chunk
        self.lock = Lock()
        self.stream: FileIO | None = None
        self.closed = False

    @classmethod
    def open(cls, folder: Path, source: Path, identity: str) -> Self:
        pack = reopen(folder, source)
        if pack.identity != identity:
            raise DomainError("INTEGRITY")
        return cls(pack)

    def _release(self) -> None:
        if self.stream:
            self.stream.close()
            self.stream = None
            self.stats.handles = 0

    def close(self) -> None:
        with self.lock:
            self.closed = True
            self._release()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def read_into(
        self, key: ExpertKey, dest: bytearray | memoryview, limit: int
    ) -> int:
        with self.lock:
            if self.closed:
                raise ValueError("Leitor fechado")
            try:
                block = self.index[key]
                view = memoryview(dest).cast("B")
                if view.readonly or min(view.nbytes, limit) < block.size:
                    raise ValueError("Destino insuficiente ou somente leitura")
                if self.stream is None:
                    self.stream = FileIO(self.pack.file, "rb")
                    self.stats.handles = 1
                self.stream.seek(block.offset)
                offset = 0
                while offset < block.size:
                    n = self.stream.readinto(
                        view[offset : min(offset + self.chunk, block.size)]
                    )
                    if not n:
                        raise DomainError("INTEGRITY")
                    self.stats.logical_bytes += n
                    offset += n
                if hashlib.sha256(view[:offset]).hexdigest() != block.digest:
                    raise DomainError("INTEGRITY")
                self.stats.reads += 1
                return offset
            except BaseException:
                self._release()
                self.stats.failures += 1
                raise

    def get(self, key: ExpertKey) -> bytearray:
        size = self.index[key].size
        data = bytearray(size)
        self.stats.allocations += 1
        self.read_into(key, data, size)
        return data


class WholeReference:
    """Controle de memória integral, sem vínculo com o leitor paginado."""

    def __init__(self, pack: Pack):
        self.blocks = {b.key: b for b in pack.blocks}
        self.data = pack.file.read_bytes()

    def get(self, key: ExpertKey) -> bytearray:
        b = self.blocks[key]
        buf = bytearray(self.data[b.offset : b.offset + b.size])
        if hashlib.sha256(buf).hexdigest() != b.digest:
            raise DomainError("INTEGRITY")
        return buf
