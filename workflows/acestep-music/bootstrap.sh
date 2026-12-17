#!/usr/bin/env bash
# Start command for the RunPod serverless template (image: python:3.11-slim). Installs ACE-Step 1.5 at a
# pinned commit with its own lockfile, adds the RunPod SDK and Demucs, writes the handler, and starts it.
# First boot ~5-8 min (wheels + ~10 GB of weights from Hugging Face); a warm worker answers in seconds.
set -euo pipefail
mkdir -p /var/log/ace
exec > >(tee -a /var/log/ace/boot.log) 2>&1
echo "boot $(date -u +%FT%TZ)"
ACE_SHA="${ACE_SHA:-2e59c9d00d62c86ddb3d3b779203a20663f001f7}"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq --no-install-recommends git ffmpeg libsndfile1 ca-certificates build-essential >/dev/null
pip install -q uv
if [ ! -d /ace/.git ]; then
  git clone -q https://github.com/ace-step/ACE-Step-1.5.git /ace
fi
cd /ace && git checkout -q "$ACE_SHA"
uv sync --frozen --no-dev --python /usr/local/bin/python3.11 -q
# keep ACE-Step's locked torch: Demucs only needs torch/torchaudio >= 1.8, but an unconstrained install can
# swap them for a build that no longer matches the CUDA wheels in the lock
uv pip freeze --python /ace/.venv/bin/python | grep -E '^(torch|torchaudio|numpy)==' > /tmp/pins.txt || true
uv pip install -q --python /ace/.venv/bin/python -c /tmp/pins.txt runpod
uv pip install -q --python /ace/.venv/bin/python -c /tmp/pins.txt demucs || echo "WARN demucs install failed: stems disabled"
echo "$HANDLER_B64" | base64 -d > /ace/rp_handler.py
export TOKENIZERS_PARALLELISM=false PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
echo "handler start $(date -u +%FT%TZ)"
exec /ace/.venv/bin/python /ace/rp_handler.py >> /var/log/ace/worker.log 2>&1
