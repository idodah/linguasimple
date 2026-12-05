# ASR evaluation `cluster-20261205-1812`

- FLEURS test, 100 sentences per language (seed 13, revision `70bb2e8`), own recordings: no
- Systems: ivrit-ai/whisper-large-v3-turbo-ct2@72ad623, mobiuslabsgmbh/faster-whisper-large-v3-turbo@0a363e9
- Noise: white noise mixed at the given SNR, fixed seed per utterance

| Dataset | Lang | Noise (SNR dB) | System | n | WER | WER 95% CI | CER | Numeral recall | RTF | Language ID |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | 10 | ivrit | 100 | 39.0% | 32.3%–46.1% | 30.0% | 73% (44) | 0.03 | — |
| fleurs | en | 10 | whisper | 100 | 8.4% | 6.7%–10.6% | 4.0% | 80% (44) | 0.02 | — |
| fleurs | en | 5 | ivrit | 100 | 54.4% | 47.9%–61.8% | 40.7% | 59% (44) | 0.03 | — |
| fleurs | en | 5 | whisper | 100 | 12.3% | 10.1%–14.7% | 6.6% | 80% (44) | 0.02 | — |
| fleurs | en | clean | ivrit | 100 | 29.4% | 22.2%–37.7% | 23.7% | 73% (44) | 0.02 | 0% |
| fleurs | en | clean | whisper | 100 | 5.1% | 3.8%–6.6% | 2.1% | 86% (44) | 0.02 | 100% |
| fleurs | he | 10 | ivrit | 100 | 31.0% | 25.6%–36.7% | 15.6% | 62% (37) | 0.03 | — |
| fleurs | he | 10 | whisper | 100 | 44.5% | 38.6%–50.2% | 20.2% | 54% (37) | 0.02 | — |
| fleurs | he | 5 | ivrit | 100 | 42.8% | 37.2%–48.6% | 21.5% | 49% (37) | 0.03 | — |
| fleurs | he | 5 | whisper | 100 | 56.6% | 51.1%–61.9% | 27.7% | 49% (37) | 0.02 | — |
| fleurs | he | clean | ivrit | 100 | 21.2% | 16.2%–26.7% | 11.2% | 68% (37) | 0.03 | 100% |
| fleurs | he | clean | whisper | 100 | 30.4% | 25.0%–36.2% | 14.1% | 59% (37) | 0.02 | 92% |

WER/CER after normalization (no punctuation or nikud; Hebrew digits read as words; number-word gender ignored). RTF = processing time / audio time (lower is faster); cached results are excluded from RTF. Language ID = how often the local model's own language detection names the spoken language (clean audio; transcription itself always gets the true language as a hint).
