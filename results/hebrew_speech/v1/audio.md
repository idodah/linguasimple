# Hebrew TTS preprocessing (audio)

Each clip transcribed with the app's Hebrew ASR. WER/CER against the expected spoken words (numbers in either form count). ASR cannot hear which reading of a homograph was spoken (same letters), so homograph accuracy comes from manual ratings (manual/). TTS latency: uncached requests only. Cost: estimates from configs/app.yaml.

| condition | provider | clips | WER | CER | target words heard | TTS s | audio s | $/clip | errors |
|---|---|---|---|---|---|---|---|---|---|
| gemini_raw | gemini | 4 | 0.0% | 0.0% | 100% | 6.88 | 2.8 | $0.00138 | 14 |
| dicta | gemini | 4 | 0.0% | 0.0% | 100% | 3.49 | 3.0 | $0.00147 | 14 |
| renikud | gemini | 5 | 0.0% | 0.0% | 100% | 3.82 | 2.9 | $0.00144 | 13 |
| dicta_renikud | gemini | 5 | 0.0% | 0.0% | 100% | 4.50 | 2.9 | $0.00146 | 13 |
| dicta_renikud_stress | gemini | 5 | 0.0% | 0.0% | 100% | 5.11 | 2.9 | $0.00144 | 13 |

Not spoken (failed validation): s09-plain, s09-vocalized
