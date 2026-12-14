#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
echo "== apt"
apt-get install -y -qq --no-install-recommends cuda-toolkit-12-6 libgl1 libegl1 libglib2.0-0 libxrender1 libxi6 libxxf86vm1 libxfixes3 libxkbcommon0 libsm6 xz-utils >/workspace/apt.log 2>&1
echo "== blender"
if [ ! -x /opt/blender/blender ]; then
  B=https://download.blender.org/release/Blender4.2
  F=$(curl -fsSL $B/ | grep -o 'blender-4\.2\.[0-9]*-linux-x64\.tar\.xz' | sort -uV | tail -1)
  V=${F#blender-}; V=${V%-linux-x64.tar.xz}
  cd /tmp && curl -fsSLO $B/$F && curl -fsSL $B/blender-$V.sha256 | grep " $F\$" | sha256sum -c -
  mkdir -p /opt/blender && tar xf $F -C /opt/blender --strip-components=1 && rm $F
  ln -sf /opt/blender/blender /usr/local/bin/blender
fi
blender --version | head -1
echo "== install.sh"
export CUDA_HOME=/usr/local/cuda-12.6 PATH=/usr/local/cuda-12.6/bin:$PATH
cd /workspace/fas && ./install.sh
echo "== SETUP_DONE"
