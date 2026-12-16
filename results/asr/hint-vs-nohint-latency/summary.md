# ASR evaluation `hint-vs-nohint-latency`

- FLEURS test, 50 sentences per language (seed 13, revision `70bb2e8`), own recordings: no
- Systems: gpt-transcribe, gpt-transcribe (no language hint)
- Noise: white noise mixed at the given SNR, fixed seed per utterance
- Cache: off for API systems (every call timed)

| Dataset | Lang | Noise (SNR dB) | System | n | WER | WER 95% CI | CER | Numeral recall | RTF | Language ID |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | clean | openai | 50 | 4.5% | 3.0%–6.2% | 2.0% | 100% (14) | 0.10 | — |
| fleurs | en | clean | openai-nohint | 50 | 4.2% | 2.7%–5.8% | 1.8% | 100% (14) | 0.10 | 100% |
| fleurs | he | clean | openai | 50 | 25.8% | 18.1%–34.7% | 15.5% | 85% (20) | 0.11 | — |
| fleurs | he | clean | openai-nohint | 50 | 30.3% | 21.4%–40.6% | 20.8% | 75% (20) | 0.12 | 90% |

WER/CER after normalization (no punctuation or nikud; Hebrew digits read as words; number-word gender ignored). RTF = processing time / audio time (lower is faster); cached results are excluded from RTF. Language ID = how often the local model's own language detection names the spoken language (clean audio; transcription itself gets the true language as a hint). For a system without the hint (no language hint), Language ID = how often its transcript is written in the spoken language's script.

| Dataset | Lang | Noise | System | timed calls | median latency | p90 latency |
| --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | clean | openai | 50 | 0.87 s | 1.17 s |
| fleurs | en | clean | openai-nohint | 50 | 0.86 s | 1.27 s |
| fleurs | he | clean | openai | 50 | 0.90 s | 1.26 s |
| fleurs | he | clean | openai-nohint | 50 | 0.93 s | 1.40 s |

## Paired comparisons (same utterances)

| Dataset | Lang | Noise | A | B | WER A − B | 95% CI | p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fleurs | en | clean | openai | openai-nohint | +0.4% | +0.0% to +0.9% | 0.100 |
| fleurs | he | clean | openai | openai-nohint | -4.5% | -9.9% to -0.1% | 0.047 |

Negative = A has fewer errors. Paired bootstrap over utterances (2000 resamples); p is two-sided.
