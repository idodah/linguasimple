# Running the ASR evaluation on a GPU cluster (SLURM)

The laptop runs ivrit.ai at about real time on CPU, which is fine for the app but slow for
1,200 transcriptions. On one RTX 4090 the full evaluation (200 sentences × 2 systems × 3 noise
levels) takes about 5 minutes.

The scripts are set up for the BGU ISE/CS cluster: partition `gpu`, account `eliorsu`, one
RTX 4090. On another cluster, change the `#SBATCH` lines in `cluster/asr_eval.sbatch`.

| Step | Where | Command |
| --- | --- | --- |
| 1. Get the code | login node | `git clone https://github.com/idodah/linguasimple.git && cd linguasimple` |
| 2. Install and prefetch | login node or an interactive GPU job | `bash cluster/setup.sh` |
| 3. Submit | same | `sbatch cluster/asr_eval.sbatch` (`N=20 sbatch …` for a quick test) |
| 4. Watch | same | `squeue -u $USER`, `tail -f logs/ls-asr-eval-<job>.out` |
| 5. Bring results back | — | `git add results/asr && git commit && git push`, then `git pull` on the laptop |
| 6. API system | laptop | `uv run python -m linguasimple.evaluation.asr_eval --systems openai --n 100 --run <run>-api` |

`setup.sh` installs the locked environment, downloads both models and the FLEURS audio, and
installs cuBLAS 12 and cuDNN 9 into `.cache/cuda-libs`. Run it again after the
Hugging Face cache is cleared or `.cache/` is deleted. The job itself runs offline
(`HF_HUB_OFFLINE=1`), so anything `setup.sh` didn't download makes it fail.

No API keys go to the cluster: the job evaluates only the two local models. The OpenAI system
costs a few dollars, so it runs from the laptop with the same seed and sentences.

## Things this cluster needs

- **A recent GPU.** The models run in float16, which a GTX 1080 can't do (the job fails with
  `Requested float16 compute type`). Plain `--gres=gpu:1` can land on one, so the job asks for
  `gpu:rtx_4090:1`. `rtx_3090`, `rtx_6000`, `l40s` and `rtx_pro_6000` also work.
- **cuBLAS 12 and cuDNN 9.** ctranslate2 4.x needs both. The `cuda` modules only add `bin/` to
  `PATH`, and there is no cuDNN module, so `module load` doesn't help (the job fails with
  `libcublas.so.12 is not found`). `setup.sh` installs NVIDIA's wheels into
  `.cache/cuda-libs`, and the job adds them to `LD_LIBRARY_PATH`. They live outside `.venv`
  because `uv sync` would remove them from there.
- **Internet:** compute nodes have it, so `setup.sh` can also run inside an interactive job.

## Disk

Two models (1.6 GB each), FLEURS test files (about 0.7 GB) and the CUDA libraries (about
1.7 GB). They stay in `~/.cache/huggingface` and `.cache/`, on `/home`, which every node sees.
Don't point `HF_HOME` at `/scratch`: it is the node's local disk, made per job, and erased
when the job ends.
