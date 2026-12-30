import json
from rotalm.core.hardware import (
    Inventory,
    estimate,
    report,
    granite,
    energy_available,
    detect,
)

__all__ = [
    "Inventory",
    "estimate",
    "report",
    "granite",
    "energy_available",
    "detect",
    "doctor",
]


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
