#!/usr/bin/env bash
# Download all AI checkpoints once (~16 GB). Afterwards the studio runs offline.
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python scripts/download_models.py "$@"
