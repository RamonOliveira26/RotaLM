#!/usr/bin/env bash
set -eu
root="$(cd "$(dirname "$0")" && pwd)"
"${ROTALM_PYTHON:-python3.12}" "$root/bootstrap.py" "${1:-dev}"
