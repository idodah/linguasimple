# ASR evaluation `laptop-smoke`

- FLEURS test, 5 sentences per language (seed 13, revision `70bb2e8`), own recordings: no
- Systems: ivrit-ai/whisper-large-v3-turbo-ct2@72ad623, gpt-transcribe
- Noise: white noise mixed at the given SNR, fixed seed per utterance

| Dataset | Lang | Noise (SNR dB) | System | n | WER | WER 95% CI | CER | Numeral recall | RTF | Language ID |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | 10 | ivrit | 5 | 45.8% | 13.0%–87.3% | 41.1% | — | — | — |
| fleurs | en | 10 | openai | 5 | 1.4% | 0.0%–3.5% | 0.8% | — | — | — |
| fleurs | en | clean | ivrit | 5 | 26.4% | 6.8%–55.9% | 20.3% | — | — | 0% |
| fleurs | en | clean | openai | 5 | 5.6% | 0.0%–10.4% | 2.8% | — | — | — |
| fleurs | he | 10 | ivrit | 5 | 30.5% | 12.4%–52.3% | 14.5% | — | — | — |
| fleurs | he | 10 | openai | 5 | 29.5% | 10.9%–56.5% | 15.1% | — | — | — |
| fleurs | he | clean | ivrit | 5 | 21.1% | 7.7%–42.5% | 6.1% | — | — | 100% |
| fleurs | he | clean | openai | 5 | 16.8% | 7.3%–32.6% | 5.5% | — | — | — |

WER/CER after normalization (no punctuation or nikud; Hebrew digits read as words; number-word gender ignored). RTF = processing time / audio time (lower is faster); cached results are excluded from RTF. Language ID = how often the local model's own language detection names the spoken language (clean audio; transcription itself always gets the true language as a hint).
