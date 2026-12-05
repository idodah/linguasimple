#!/usr/bin/env bash
# One-time setup: run on the login node or in an interactive GPU job (both need internet).
#   git clone https://github.com/idodah/linguasimple.git && cd linguasimple
#   bash cluster/setup.sh
set -euo pipefail

# HF_HOME must be on a disk every node sees (not /scratch, which is per job and erased after it).
export HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$HOME/.cache/uv}"

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

# Same locked versions as the laptop, plus local ASR. (No `morph` extra: not needed here.)
uv sync --locked --extra asr

# ctranslate2 4.x on GPU needs cuBLAS 12 and cuDNN 9, which many clusters lack (no cuDNN module
# here). Install NVIDIA's wheels into a side folder that `uv sync` leaves alone; the sbatch file
# puts their lib/ folders on LD_LIBRARY_PATH.
uv pip install --quiet --target .cache/cuda-libs nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"

# Download the pinned models and the FLEURS audio now, so jobs can run offline.
uv run python -m linguasimple.evaluation.asr_eval --prefetch-only \
  --systems ivrit,whisper --languages he,en --n 100

echo
echo "Setup done. HF_HOME=$HF_HOME"
echo "GPU check (run inside a GPU job): uv run python -c 'import ctranslate2; print(ctranslate2.get_cuda_device_count())'"
echo "Submit: sbatch cluster/asr_eval.sbatch"
