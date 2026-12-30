#!/usr/bin/env bash
set -eu
exec "${ROTALM_PYTHON:-python3.12}" -I "$(dirname "$0")/install.py" "${1:?Informe a pasta}" "${2:-offline}"
