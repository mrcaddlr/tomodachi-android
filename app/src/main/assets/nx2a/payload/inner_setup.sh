#!/bin/bash
# First-run Ubuntu setup. Keep package installation in as few transactions as possible:
# proot and dpkg are expensive on phones, and every extra pip invocation adds overhead.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
D="$(cd "$(dirname "$0")" && pwd)"

cat > /etc/apt/apt.conf.d/98nx2a-fast <<'CONF'
Acquire::Languages "none";
Acquire::GzipIndexes "true";
Acquire::Retries "2";
Acquire::http::Timeout "20";
Acquire::https::Timeout "20";
APT::Install-Recommends "false";
APT::Install-Suggests "false";
Dpkg::Options { "--force-unsafe-io"; };
CONF

echo "[setup] refreshing package indexes"
apt-get update -o Acquire::Languages=none
echo "[setup] installing system packages"
apt-get install -y --no-install-recommends \
    python3 python3-venv ca-certificates clang lld binutils glslc adb \
    fonts-dejavu-core xz-utils
command -v glslc >/dev/null || echo "WARNING: glslc is missing, the Android host build will fail"

echo "[setup] creating Python environment"
if [ ! -x /root/venv/bin/python ]; then
    python3 -m venv /root/venv
fi

# Install all required wheels in one pip transaction. Only request the zstd
# compatibility wheel on Python versions that do not ship compression.zstd.
PYTHON_PACKAGES=(lz4 capstone pillow fonttools pyyaml pycryptodome)
if ! /root/venv/bin/python -c 'import compression.zstd' 2>/dev/null; then
    PYTHON_PACKAGES+=(backports.zstd)
fi
/root/venv/bin/pip install -q --disable-pip-version-check --no-cache-dir --prefer-binary "${PYTHON_PACKAGES[@]}"

echo "[setup] cleaning package indexes and downloaded archives"
apt-get clean
rm -rf /var/lib/apt/lists/*

/root/venv/bin/python -c "import lz4, capstone, PIL, fontTools, yaml, Crypto"
/root/venv/bin/python -c "import json; print(json.load(open('$D/payload.json'))['setup'])" > /root/.nx2a_setup
echo "[setup] finished"
