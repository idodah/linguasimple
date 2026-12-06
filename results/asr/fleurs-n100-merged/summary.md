# ASR evaluation `fleurs-n100-merged`

- Merged from: `results/asr/cluster-20261205-1812`, `results/asr/cluster-20261205-1812-api`
- Metrics recomputed from the saved transcripts with the current scorer

| Dataset | Lang | Noise (SNR dB) | System | n | WER | WER 95% CI | CER | Numeral recall | RTF | Language ID |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | 10 | ivrit | 100 | 39.0% | 32.3%–46.1% | 30.0% | 80% (40) | 0.03 | — |
| fleurs | en | 10 | openai | 100 | 4.9% | 3.8%–6.2% | 2.1% | 92% (40) | 0.10 | — |
| fleurs | en | 10 | whisper | 100 | 8.4% | 6.7%–10.6% | 4.0% | 92% (40) | 0.02 | — |
| fleurs | en | 5 | ivrit | 100 | 54.4% | 47.9%–61.8% | 40.7% | 65% (40) | 0.03 | — |
| fleurs | en | 5 | openai | 100 | 8.8% | 7.0%–10.8% | 4.7% | 92% (40) | 0.10 | — |
| fleurs | en | 5 | whisper | 100 | 12.3% | 10.1%–14.7% | 6.6% | 88% (40) | 0.02 | — |
| fleurs | en | clean | ivrit | 100 | 29.4% | 22.2%–37.7% | 23.7% | 80% (40) | 0.02 | 0% |
| fleurs | en | clean | openai | 100 | 4.1% | 2.9%–5.6% | 1.7% | 98% (40) | 0.10 | — |
| fleurs | en | clean | whisper | 100 | 5.1% | 3.8%–6.6% | 2.1% | 95% (40) | 0.02 | 100% |
| fleurs | he | 10 | ivrit | 100 | 31.0% | 25.6%–36.7% | 15.6% | 71% (34) | 0.03 | — |
| fleurs | he | 10 | openai | 100 | 30.4% | 25.0%–36.4% | 17.1% | 68% (34) | 0.11 | — |
| fleurs | he | 10 | whisper | 100 | 44.4% | 38.6%–50.1% | 20.2% | 59% (34) | 0.02 | — |
| fleurs | he | 5 | ivrit | 100 | 42.8% | 37.2%–48.6% | 21.5% | 62% (34) | 0.03 | — |
| fleurs | he | 5 | openai | 100 | 40.0% | 34.0%–46.4% | 22.8% | 68% (34) | 0.12 | — |
| fleurs | he | 5 | whisper | 100 | 56.6% | 51.1%–61.9% | 27.7% | 53% (34) | 0.02 | — |
| fleurs | he | clean | ivrit | 100 | 21.2% | 16.2%–26.7% | 11.2% | 74% (34) | 0.03 | 100% |
| fleurs | he | clean | openai | 100 | 20.7% | 15.8%–26.6% | 11.7% | 76% (34) | 0.11 | — |
| fleurs | he | clean | whisper | 100 | 30.4% | 25.0%–36.2% | 14.1% | 65% (34) | 0.02 | 92% |

WER/CER after normalization (no punctuation or nikud; Hebrew digits read as words; number-word gender ignored). RTF = processing time / audio time (lower is faster); cached results are excluded from RTF. Language ID = how often the local model's own language detection names the spoken language (clean audio; transcription itself always gets the true language as a hint).

## Paired comparisons (same utterances)

| Dataset | Lang | Noise | A | B | WER A − B | 95% CI | p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | 10 | ivrit | openai | +34.1% | +26.7% to +41.3% | <0.001 |
| fleurs | en | 10 | ivrit | whisper | +30.5% | +23.7% to +37.5% | <0.001 |
| fleurs | en | 10 | openai | whisper | -3.5% | -5.4% to -1.9% | <0.001 |
| fleurs | en | 5 | ivrit | openai | +45.6% | +39.3% to +52.0% | <0.001 |
| fleurs | en | 5 | ivrit | whisper | +42.1% | +36.2% to +48.3% | <0.001 |
| fleurs | en | 5 | openai | whisper | -3.5% | -5.6% to -1.6% | <0.001 |
| fleurs | en | clean | ivrit | openai | +25.3% | +18.1% to +33.3% | <0.001 |
| fleurs | en | clean | ivrit | whisper | +24.3% | +16.8% to +32.5% | <0.001 |
| fleurs | en | clean | openai | whisper | -1.1% | -2.4% to +0.3% | 0.127 |
| fleurs | he | 10 | ivrit | openai | +0.6% | -1.9% to +3.1% | 0.618 |
| fleurs | he | 10 | ivrit | whisper | -13.4% | -16.5% to -10.5% | <0.001 |
| fleurs | he | 10 | openai | whisper | -14.0% | -17.5% to -10.9% | <0.001 |
| fleurs | he | 5 | ivrit | openai | +2.8% | +0.2% to +5.5% | 0.044 |
| fleurs | he | 5 | ivrit | whisper | -13.8% | -16.6% to -11.1% | <0.001 |
| fleurs | he | 5 | openai | whisper | -16.6% | -19.8% to -13.5% | <0.001 |
| fleurs | he | clean | ivrit | openai | +0.5% | -1.4% to +2.6% | 0.647 |
| fleurs | he | clean | ivrit | whisper | -9.1% | -11.8% to -6.8% | <0.001 |
| fleurs | he | clean | openai | whisper | -9.7% | -12.6% to -7.0% | <0.001 |

Negative = A has fewer errors. Paired bootstrap over utterances (2000 resamples); p is two-sided.
