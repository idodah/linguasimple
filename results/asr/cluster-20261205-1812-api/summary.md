# ASR evaluation `cluster-20261205-1812-api`

- FLEURS test, 100 sentences per language (seed 13, revision `70bb2e8`), own recordings: no
- Systems: gpt-transcribe
- Noise: white noise mixed at the given SNR, fixed seed per utterance

| Dataset | Lang | Noise (SNR dB) | System | n | WER | WER 95% CI | CER | Numeral recall | RTF | Language ID |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | 10 | openai | 100 | 4.9% | 3.8%–6.2% | 2.1% | 89% (44) | 0.10 | — |
| fleurs | en | 5 | openai | 100 | 8.8% | 7.0%–10.8% | 4.7% | 89% (44) | 0.10 | — |
| fleurs | en | clean | openai | 100 | 4.1% | 2.9%–5.6% | 1.7% | 91% (44) | 0.10 | — |
| fleurs | he | 10 | openai | 100 | 30.4% | 25.0%–36.4% | 17.1% | 57% (37) | 0.11 | — |
| fleurs | he | 5 | openai | 100 | 40.0% | 34.0%–46.4% | 22.8% | 57% (37) | 0.12 | — |
| fleurs | he | clean | openai | 100 | 20.7% | 15.8%–26.6% | 11.7% | 65% (37) | 0.11 | — |

WER/CER after normalization (no punctuation or nikud; Hebrew digits read as words; number-word gender ignored). RTF = processing time / audio time (lower is faster); cached results are excluded from RTF. Language ID = how often the local model's own language detection names the spoken language (clean audio; transcription itself always gets the true language as a hint).
