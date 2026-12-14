# RunPod Serverless worker. Build from the studio root:
#     docker build -f serverless/Dockerfile -t vida-ai3d-worker .
# Model weights (~16 GB) are NOT baked in: put them on a network volume once
# (see serverless/README.md) - the worker reads /runpod-volume/models.
FROM nvidia/cuda:12.4.1-devel-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential git curl ca-certificates xz-utils \
      libgomp1 libx11-6 libgl1 libegl1 libglib2.0-0 libxrender1 libxi6 libxxf86vm1 libxfixes3 libxkbcommon0 libsm6 \
    && rm -rf /var/lib/apt/lists/*

# Blender 4.2 LTS (baking + GLB export), checksum verified
RUN cd /tmp && B=https://download.blender.org/release/Blender4.2 \
    && F=$(curl -fsSL $B/ | grep -o 'blender-4\.2\.[0-9]*-linux-x64\.tar\.xz' | sort -uV | tail -1) \
    && V=${F#blender-} && V=${V%-linux-x64.tar.xz} \
    && curl -fsSLO $B/$F && curl -fsSL $B/blender-$V.sha256 | grep " $F\$" | sha256sum -c - \
    && mkdir -p /opt/blender && tar xf $F -C /opt/blender --strip-components=1 && rm $F \
    && ln -s /opt/blender/blender /usr/local/bin/blender

# requirements.txt is pinned for Python 3.12 (numpy/scipy need >= 3.12); Ubuntu 22.04 ships 3.10.
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python

WORKDIR /app
COPY requirements.txt ./
# uv downloads in parallel: with plain pip this layer alone took 16 min and the RunPod
# build (30 min limit) was cut off.
ENV UV_HTTP_TIMEOUT=300 UV_NO_CACHE=1
RUN uv venv --python 3.12 --seed .venv \
    && export VIRTUAL_ENV=/app/.venv \
    && uv pip install -q pip wheel setuptools \
    && uv pip install -q torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cu124 \
    && printf "torch==2.5.1\ntorchvision==0.20.1\n" > constraints.txt \
    && uv pip install -q -c constraints.txt -r requirements.txt runpod

# pymeshlab plugins need libOpenGL.so.0 and open3d needs libusb at run time. Without them
# the import works but every mesh format is "unknown" - the job then fails on the GPU ("load: ply").
RUN apt-get update && apt-get install -y --no-install-recommends libopengl0 libfontconfig1 libfreetype6 libgmp10 libusb-1.0-0 libudev1 libidn2-0 \
    && rm -rf /var/lib/apt/lists/*
RUN .venv/bin/python -c "import numpy as np, pymeshlab as ml, torch, open3d, onnxruntime, rembg, trimesh, xatlas; \
a = ml.MeshSet(); a.add_mesh(ml.Mesh(np.array([[0,0,0],[1,0,0],[0,1,0]], np.float64), np.array([[0,1,2]], np.int32))); \
a.save_current_mesh('/tmp/t.ply'); b = ml.MeshSet(); b.load_new_mesh('/tmp/t.ply'); assert b.current_mesh().face_number() == 1"

# Hunyuan3D-2 source + its CUDA rasterizer / mesh processor
RUN git clone --depth 1 https://github.com/Tencent-Hunyuan/Hunyuan3D-2.git third_party/Hunyuan3D-2 \
    && export CUDA_HOME=/usr/local/cuda TORCH_CUDA_ARCH_LIST="8.6;8.9" FORCE_CUDA=1 MAX_JOBS=4 \
    && (cd third_party/Hunyuan3D-2/hy3dgen/texgen/custom_rasterizer && /app/.venv/bin/pip install --no-cache-dir -q --no-build-isolation .) \
    && (cd third_party/Hunyuan3D-2/hy3dgen/texgen/differentiable_renderer && /app/.venv/bin/python setup.py build_ext --inplace)

COPY backend ./backend
COPY scripts ./scripts
COPY serverless ./serverless

# VIDA_WM_KEY (watermark) is set in the endpoint's environment variables, never here.
ENV FAS_MODELS_DIR=/runpod-volume/models FAS_DATA_DIR=/tmp/fas-data
CMD ["/app/.venv/bin/python", "-u", "serverless/handler.py"]
