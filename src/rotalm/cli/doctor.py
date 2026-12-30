"""Diagnóstico sem abrir pesos nem consultar a rede."""

from dataclasses import dataclass, asdict
from importlib import import_module
from importlib.util import find_spec
import json
import os
from pathlib import Path
import platform
import shutil
import psutil

GIB = 1024**3


def estimate(
    *,
    fixed: int,
    experts: int,
    layers: int,
    batch: int,
    length: int,
    kv_heads: int,
    head_dim: int,
    width: int,
    activations: int,
    reserve: int,
) -> dict[str, int]:
    sizes = (fixed, experts, activations, reserve)
    dims = (layers, batch, length, kv_heads, head_dim, width)
    if any(type(x) is not int for x in sizes + dims) or min(sizes) < 0 or min(dims) < 1:
        raise ValueError("Dimensões inválidas")
    kv = layers * 2 * batch * length * kv_heads * head_dim * width
    return dict(
        fixed=fixed,
        experts=experts,
        kv=kv,
        activations=activations,
        reserve=reserve,
        total=sum(sizes) + kv,
    )


def granite() -> dict[str, int]:
    parameters = 24 * 32 * 3 * 1024 * 512
    return estimate(
        fixed=(1334628352 - parameters) * 4,
        experts=parameters * 4,
        layers=24,
        batch=1,
        length=512,
        kv_heads=8,
        head_dim=64,
        width=4,
        activations=256 * 1024**2,
        reserve=GIB,
    )


@dataclass(frozen=True)
class Inventory:
    system: str
    cpu: str
    threads: int
    ram_free: int
    disk_free: int
    torch: str | None = None
    inference: bool = False
    cuda_free: int | None = None
    cuda_total: int | None = None
    cuda_bf16: bool = False
    energy_sensor: bool = False


def energy_available(root: Path = Path("/sys/class/powercap")) -> bool:
    try:
        for path in root.glob("*/energy_uj"):
            if int(path.read_text(encoding="ascii")) >= 0:
                return True
    except (OSError, ValueError):
        return False
    return False


def detect() -> Inventory:
    version = None
    free = total = None
    bf16 = False
    try:
        torch = import_module("torch")
        version = str(torch.__version__)
        if torch.cuda.is_available():
            free, total = torch.cuda.mem_get_info()
            bf16 = bool(torch.cuda.is_bf16_supported())
    except (ImportError, RuntimeError, OSError, AssertionError):
        free = total = None
    return Inventory(
        platform.system(),
        platform.processor() or platform.machine(),
        os.cpu_count() or 1,
        psutil.virtual_memory().available,
        shutil.disk_usage(Path.home()).free,
        version,
        all(find_spec(name) is not None for name in ("transformers", "safetensors")),
        free,
        total,
        bf16,
        energy_available(),
    )


def report(inv: Inventory) -> dict[str, object]:
    budget = granite()
    actions: list[str] = []
    if not inv.torch or not inv.inference:
        actions.append("Prepare o perfil cpu ou cuda com o bootstrap.")
    if inv.ram_free < budget["total"]:
        actions.append(
            "RAM insuficiente para a estimativa CPU. Reduza o uso e repita doctor."
        )
    if inv.disk_free < 2675000000:
        actions.append("Escolha um volume com espaço para o modelo.")
    if inv.cuda_free is None:
        actions.append("CUDA indisponível. Confira o perfil e o driver ou use CPU.")
    elif inv.cuda_free < budget["total"]:
        actions.append(
            "VRAM insuficiente para residência integral. Reavalie o orçamento."
        )
    if not inv.energy_sensor:
        actions.append("Energia ausente. Use um sensor legível para medir joules.")
    backend = bool(inv.torch and inv.inference)
    return {
        "observed": asdict(inv),
        "estimated_granite_fp32_bytes": budget,
        "assumptions": "lote 1, 512 posições, 256 MiB de ativações e 1 GiB de reserva",
        "cpu_types": ["fp32"],
        "cuda_types": (
            []
            if inv.cuda_free is None
            else ["fp32"] + (["bf16"] if inv.cuda_bf16 else [])
        ),
        "offline_diagnostics": True,
        "cpu_candidate": backend and inv.ram_free >= budget["total"],
        "cuda_candidate": backend
        and inv.cuda_free is not None
        and inv.cuda_free >= budget["total"],
        "weights": "não verificados",
        "actions": actions,
    }


def doctor(as_json: bool) -> int:
    data = report(detect())
    if as_json:
        print(json.dumps(data))
    else:
        print("Diagnóstico local | memória em bytes")
        for key, value in data.items():
            if isinstance(value, dict):
                for field, entry in value.items():
                    print(f"{key}.{field:<18} | {entry}")
            elif isinstance(value, list):
                print(f"{key:<28} | {', '.join(value) or '—'}")
            else:
                print(f"{key:<28} | {value}")
    return 0
