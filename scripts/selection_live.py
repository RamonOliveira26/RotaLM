"""Piloto público sob tabela congelada. Não lê o teste científico."""

from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
from rotalm.bench.technical import setup, cell, CASES
from rotalm.policy.context_gate import FrozenTable
from rotalm.core.identity import canonical


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--table", type=Path, required=True)
    p.add_argument("--digest", required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--experimental", action="store_true", required=True)
    args = p.parse_args()
    table = FrozenTable.restore(args.table, args.digest)
    with TemporaryDirectory() as tmp, args.output.open("xb") as f:
        root = Path(tmp)
        setup(root, False)
        for case in CASES:
            for forced in (True, False):
                baseline = None
                for arm in ("lru", "tau1", "mass", "conditional"):
                    row = cell(
                        root,
                        False,
                        case,
                        "mass" if arm == "tau1" else arm,
                        trace=False,
                        forced=forced,
                        tau=1 if arm == "tau1" else 0.5,
                        length=8 if forced else 128,
                        table=table,
                        quality=True,
                    )
                    if arm == "lru":
                        baseline = row
                    if (
                        not baseline
                        or row["failed"]
                        or (forced and row["tokens"] != 8)
                        or (arm == "tau1" and row["output"] != baseline["output"])
                    ):
                        raise ValueError("Desvio na execução")
                    f.write(
                        canonical(
                            dict(
                                arm=arm,
                                table=args.digest,
                                stage="development",
                                observation=row,
                            )
                        )
                        + b"\n"
                    )
                    f.flush()


if __name__ == "__main__":
    main()
