#!/usr/bin/env bash
# Run on the checked-out revision with the service binaries outside the source tree.
set -euo pipefail
root=$(realpath "${1:?Supply the service installation directory}")
export ESKU_NEO4J_DIST="$root/neo4j-community-5.26.35"
export PATH="$root/bin:$PATH"
python -m venv "$root/venv"
"$root/venv/bin/python" -m pip install --disable-pip-version-check --require-hashes -r requirements.lock
"$root/venv/bin/python" -m pip check
python -m venv "$root/pdf-venv"
export ESKU_PDF_PYTHON="$root/pdf-venv/bin/python"
"$ESKU_PDF_PYTHON" -m pip install --disable-pip-version-check --only-binary=:all: --require-hashes -r requirements-pdf.lock
"$ESKU_PDF_PYTHON" -m pip check
"$root/venv/bin/python" scripts/check_foundation.py
