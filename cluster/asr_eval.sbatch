#!/usr/bin/env bash
# ASR evaluation on one GPU: ivrit.ai vs vanilla Whisper large-v3-turbo, FLEURS he+en,
# clean audio and white noise at 10 and 5 dB SNR.
# Run cluster/setup.sh first. The #SBATCH lines are set for the BGU ISE/CS cluster; see cluster/README.md.
#
#SBATCH --job-name=ls-asr-eval
#SBATCH --gres=gpu:rtx_4090:1   # float16 needs Volta or newer; plain gpu:1 can land on a GTX 1080
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=03:00:00
#SBATCH --output=logs/%x-%j.out
#SBATCH --partition=gpu
#SBATCH --account=eliorsu
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-.}"
mkdir -p logs

export HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}"
export HF_HUB_OFFLINE=1          # everything was prefetched by setup.sh
export PATH="$HOME/.local/bin:$PATH"
export PYTHONUNBUFFERED=1

# ctranslate2 needs cuBLAS 12 + cuDNN 9: setup.sh installs them into .cache/cuda-libs.
CUDA_LIBS="$PWD/.cache/cuda-libs/nvidia"
export LD_LIBRARY_PATH="$CUDA_LIBS/cublas/lib:$CUDA_LIBS/cudnn/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

N="${N:-100}"
RUN="${RUN:-cluster-$(date +%Y%m%d-%H%M)}"

nvidia-smi || true
uv run --no-sync python -c "import ctranslate2; print('CUDA devices:', ctranslate2.get_cuda_device_count())"

# The OpenAI API system is evaluated from the laptop (it needs an API key and costs money):
#   uv run python -m linguasimple.evaluation.asr_eval --systems openai --n 100 --run <same RUN>-api
uv run --no-sync python -m linguasimple.evaluation.asr_eval \
  --n "$N" --languages he,en --systems ivrit,whisper --snr clean,10,5 --run "$RUN"

echo "Results: results/asr/$RUN/summary.md"
