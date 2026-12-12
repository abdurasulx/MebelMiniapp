#!/usr/bin/env bash
# FURNITURE AI 3D STUDIO - one-time installer for Ubuntu + NVIDIA GPU.
#
#   ./install.sh                 install everything + download models (~16 GB)
#   ./install.sh --skip-models   install software only
#   ./install.sh --turbo         also download the fast turbo shape model (+5 GB)
#
# Needs internet only during installation. Nothing is installed system-wide
# except optional apt packages you approve (Blender via snap).
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"
SKIP_MODELS=0; TURBO=""
for a in "$@"; do
  case "$a" in --skip-models) SKIP_MODELS=1 ;; --turbo) TURBO="--turbo" ;; esac
done
say() { printf "\n\033[1;33m==> %s\033[0m\n" "$*"; }
die() { printf "\n\033[1;31mERROR: %s\033[0m\n" "$*"; exit 1; }

say "Checking NVIDIA driver"
command -v nvidia-smi >/dev/null || die "nvidia-smi not found - install the NVIDIA driver first"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader

say "Checking Python (3.10 - 3.12)"
PY=${PYTHON:-python3}
$PY -c 'import sys; assert (3,10) <= sys.version_info[:2] <= (3,12), sys.version' || die "Python 3.10-3.12 required (set PYTHON=/path/to/python)"
$PY -c 'import venv' || die "python3-venv missing: sudo apt install python3-venv"

say "Creating virtual environment .venv"
[ -d .venv ] || $PY -m venv .venv
.venv/bin/pip install -q --upgrade pip wheel setuptools
printf "torch==2.5.1\ntorchvision==0.20.1\n" > constraints.txt

say "Installing PyTorch 2.5.1 (CUDA 12.4 wheels)"
.venv/bin/pip install -q torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cu124

say "Installing Python dependencies"
.venv/bin/pip install -q -c constraints.txt -r requirements.txt

say "Fetching Tencent Hunyuan3D-2 source"
if [ ! -d third_party/Hunyuan3D-2/hy3dgen ]; then
  mkdir -p third_party
  git clone --depth 1 https://github.com/Tencent-Hunyuan/Hunyuan3D-2.git third_party/Hunyuan3D-2
fi

say "Compiling Hunyuan3D CUDA rasterizer + mesh processor"
command -v nvcc >/dev/null || die "nvcc (CUDA toolkit) not found: sudo apt install nvidia-cuda-toolkit"
NVCC_VER=$(nvcc --version | sed -n 's/.*release \([0-9]*\)\.\([0-9]*\).*/\1\2/p')
# CUDA < 12.4 does not accept gcc 13 - use gcc-12 when available
if command -v gcc-12 >/dev/null && [ "${NVCC_VER:-0}" -lt 124 ]; then export CC=gcc-12 CXX=g++-12 CUDAHOSTCXX=g++-12; fi
export TORCH_CUDA_ARCH_LIST="${TORCH_CUDA_ARCH_LIST:-8.9}" MAX_JOBS=${MAX_JOBS:-8}
export CUDA_HOME=${CUDA_HOME:-$(dirname "$(dirname "$(readlink -f "$(command -v nvcc)")")")}
( cd third_party/Hunyuan3D-2/hy3dgen/texgen/custom_rasterizer && "$ROOT/.venv/bin/pip" install -q --no-build-isolation . )
( cd third_party/Hunyuan3D-2/hy3dgen/texgen/differentiable_renderer && "$ROOT/.venv/bin/python" setup.py build_ext --inplace >/dev/null )

say "Checking Blender (normal/AO baking, FBX/OBJ export)"
if ! command -v blender >/dev/null; then
  echo "Blender not found. Install with:  sudo snap install blender --classic"
  echo "(The studio still works without it, but without baked normal/AO maps and FBX/OBJ export.)"
fi

say "Node.js for the web interface"
NODE_BIN=""
if command -v node >/dev/null && [ "$(node -p 'process.versions.node.split(".")[0]')" -ge 18 ]; then
  NODE_BIN="$(dirname "$(command -v node)")"
else
  NODE_DIR=.tools/node-v22.11.0-linux-x64
  if [ ! -x "$NODE_DIR/bin/node" ]; then
    mkdir -p .tools && cd .tools
    curl -sSLO https://nodejs.org/dist/v22.11.0/node-v22.11.0-linux-x64.tar.xz
    curl -sSL https://nodejs.org/dist/v22.11.0/SHASUMS256.txt | grep linux-x64.tar.xz | sha256sum -c -
    tar xf node-v22.11.0-linux-x64.tar.xz && rm node-v22.11.0-linux-x64.tar.xz
    cd "$ROOT"
  fi
  NODE_BIN="$ROOT/$NODE_DIR/bin"
fi
export PATH="$NODE_BIN:$PATH"
( cd frontend && npm install --no-audit --no-fund --silent && \
  mkdir -p public/draco && cp node_modules/three/examples/jsm/libs/draco/gltf/* public/draco/ && npm run build )

if [ "$SKIP_MODELS" = "0" ]; then
  say "Downloading AI models (one time, ~16 GB)"
  .venv/bin/python scripts/download_models.py $TURBO
fi

say "Verifying installation"
.venv/bin/python scripts/verify_gpu.py || true
say "Done. Start the studio with:  ./start.sh"
