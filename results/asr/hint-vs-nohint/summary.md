# ASR evaluation `hint-vs-nohint`

- FLEURS test, 100 sentences per language (seed 13, revision `70bb2e8`), own recordings: no
- Systems: gpt-transcribe, gpt-transcribe (no language hint)
- Noise: white noise mixed at the given SNR, fixed seed per utterance
- Cache: on

| Dataset | Lang | Noise (SNR dB) | System | n | WER | WER 95% CI | CER | Numeral recall | RTF | Language ID |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | 10 | openai | 100 | 4.9% | 3.8%–6.2% | 2.1% | 92% (40) | — | — |
| fleurs | en | 10 | openai-nohint | 100 | 5.2% | 4.1%–6.7% | 2.2% | 98% (40) | 0.10 | 100% |
| fleurs | en | 5 | openai | 100 | 8.8% | 7.0%–10.8% | 4.7% | 92% (40) | — | — |
| fleurs | en | 5 | openai-nohint | 100 | 9.8% | 7.9%–11.9% | 5.0% | 90% (40) | 0.10 | 100% |
| fleurs | en | clean | openai | 100 | 4.1% | 2.9%–5.6% | 1.7% | 98% (40) | — | — |
| fleurs | en | clean | openai-nohint | 100 | 3.9% | 2.9%–5.2% | 1.6% | 98% (40) | 0.10 | 100% |
| fleurs | he | 10 | openai | 100 | 30.2% | 24.9%–36.2% | 17.1% | 68% (34) | — | — |
| fleurs | he | 10 | openai-nohint | 100 | 37.6% | 31.2%–44.3% | 22.4% | 62% (34) | 0.13 | 94% |
| fleurs | he | 5 | openai | 100 | 39.9% | 34.0%–46.4% | 22.8% | 68% (34) | — | — |
| fleurs | he | 5 | openai-nohint | 100 | 50.0% | 43.4%–57.1% | 32.3% | 56% (34) | 0.11 | 87% |
| fleurs | he | clean | openai | 100 | 20.6% | 15.8%–26.5% | 11.7% | 76% (34) | — | — |
| fleurs | he | clean | openai-nohint | 100 | 23.6% | 18.0%–29.9% | 15.5% | 74% (34) | 0.12 | 93% |

WER/CER after normalization (no punctuation or nikud; Hebrew digits read as words; number-word gender ignored). RTF = processing time / audio time (lower is faster); cached results are excluded from RTF. Language ID = how often the local model's own language detection names the spoken language (clean audio; transcription itself gets the true language as a hint). For a system without the hint (no language hint), Language ID = how often its transcript is written in the spoken language's script.

| Dataset | Lang | Noise | System | timed calls | median latency | p90 latency |
| --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | 10 | openai-nohint | 100 | 0.92 s | 1.27 s |
| fleurs | en | 5 | openai-nohint | 100 | 0.86 s | 1.25 s |
| fleurs | en | clean | openai-nohint | 100 | 0.85 s | 1.21 s |
| fleurs | he | 10 | openai-nohint | 100 | 0.99 s | 1.57 s |
| fleurs | he | 5 | openai-nohint | 100 | 0.99 s | 1.33 s |
| fleurs | he | clean | openai-nohint | 100 | 1.00 s | 1.36 s |

## Paired comparisons (same utterances)

| Dataset | Lang | Noise | A | B | WER A − B | 95% CI | p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | 10 | openai | openai-nohint | -0.3% | -0.8% to +0.1% | 0.201 |
| fleurs | en | 5 | openai | openai-nohint | -1.1% | -1.8% to -0.3% | 0.005 |
| fleurs | en | clean | openai | openai-nohint | +0.2% | -0.3% to +0.7% | 0.515 |
| fleurs | he | 10 | openai | openai-nohint | -7.3% | -10.3% to -4.6% | <0.001 |
| fleurs | he | 5 | openai | openai-nohint | -10.1% | -12.8% to -7.6% | <0.001 |
| fleurs | he | clean | openai | openai-nohint | -3.0% | -6.0% to -0.5% | 0.007 |

Negative = A has fewer errors. Paired bootstrap over utterances (2000 resamples); p is two-sided.
