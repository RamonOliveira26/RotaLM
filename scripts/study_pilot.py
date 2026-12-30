import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from rotalm.bench.technical import pilot


def main() -> None:
    p = argparse.ArgumentParser()
    profiles = p.add_mutually_exclusive_group()
    profiles.add_argument("--live", action="store_true")
    profiles.add_argument("--numpy", action="store_true")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    with TemporaryDirectory() as tmp:
        if args.numpy:
            from rotalm.bench.microstudy import pilot as small

            result = small()
        else:
            result = pilot(Path(tmp), not args.live)
        with args.output.open("x", encoding="utf8") as f:
            json.dump(result, f)
        del result["rows"]
        print(json.dumps(result))


if __name__ == "__main__":
    main()
