# Hebrew TTS preprocessing (audio)

Each clip transcribed with the app's Hebrew ASR. WER/CER against the expected spoken words (numbers in either form count). ASR cannot hear which reading of a homograph was spoken (same letters), so homograph accuracy comes from manual ratings (manual/). TTS latency: uncached requests only. Cost: estimates from configs/app.yaml.

| condition | provider | clips | WER | CER | target words heard | TTS s | audio s | $/clip | errors |
|---|---|---|---|---|---|---|---|---|---|
| gemini_raw | openai | 18 | 21.6% | 13.4% | 56% | 2.14 | 4.6 | $0.00115 | 0 |
| dicta | openai | 18 | 19.3% | 10.9% | 75% | 3.00 | 4.6 | $0.00115 | 0 |
| renikud | openai | 18 | 17.0% | 9.3% | 83% | 2.43 | 5.2 | $0.00131 | 0 |
| dicta_renikud | openai | 18 | 17.0% | 11.6% | 69% | 2.73 | 4.9 | $0.00123 | 0 |
| dicta_renikud_stress | openai | 18 | 34.1% | 31.9% | 72% | 3.29 | 5.8 | $0.00144 | 0 |

Not spoken (failed validation): s09-plain, s09-vocalized
