#!/usr/bin/env bash
# FURNITURE AI 3D STUDIO - launcher.
#   ./start.sh              http://127.0.0.1:8000 (this computer only)
#   ./start.sh --lan        also reachable from phones/tablets on your network
#   ./start.sh --port 9000
set -euo pipefail
cd "$(dirname "$0")"
HOST=127.0.0.1; PORT=8000; OPEN=1
while [ $# -gt 0 ]; do
  case "$1" in
    --lan) HOST=0.0.0.0 ;;
    --port) PORT="$2"; shift ;;
    --no-browser) OPEN=0 ;;
  esac
  shift
done
[ -x .venv/bin/python ] || { echo "Run ./install.sh first"; exit 1; }
[ -f frontend/dist/index.html ] || echo "WARNING: frontend not built - run ./install.sh"

# fully offline: never contact HuggingFace at runtime
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PYTHONPATH="$(pwd)/backend:$(pwd)/third_party/Hunyuan3D-2${PYTHONPATH:+:$PYTHONPATH}"

URL="http://127.0.0.1:$PORT"
echo "Furniture AI 3D Studio -> $URL"
[ "$HOST" = "0.0.0.0" ] && echo "LAN access: http://$(hostname -I | awk '{print $1}'):$PORT"
if [ "$OPEN" = "1" ] && command -v xdg-open >/dev/null; then
  ( sleep 4; xdg-open "$URL" >/dev/null 2>&1 || true ) &
fi
exec .venv/bin/python -m uvicorn app.main:app --app-dir backend --host "$HOST" --port "$PORT" --log-level info
