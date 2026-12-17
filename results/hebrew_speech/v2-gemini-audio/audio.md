# Hebrew TTS preprocessing (audio)

Each clip transcribed with the app's Hebrew ASR. WER/CER against the expected spoken words (numbers in either form count). ASR cannot hear which reading of a homograph was spoken (same letters), so homograph accuracy comes from manual ratings (manual/). TTS latency: uncached requests only. Cost: estimates from configs/app.yaml.

| condition | provider | clips | WER | CER | target words heard | TTS s | audio s | $/clip | errors |
|---|---|---|---|---|---|---|---|---|---|
| gemini_raw | gemini | 20 | 13.5% | 10.3% | 68% | 2.60 | 2.2 | $0.00050 | 0 |
| dicta | gemini | 20 | 11.5% | 9.9% | 71% | 2.59 | 2.2 | $0.00050 | 0 |
| renikud | gemini | 20 | 11.5% | 9.9% | 71% | 2.90 | 2.4 | $0.00054 | 0 |
| dicta_renikud | gemini | 20 | 11.5% | 9.9% | 71% | 3.78 | 2.2 | $0.00050 | 0 |
| dicta_renikud_stress | gemini | 20 | 7.3% | 6.5% | 71% | 2.86 | 2.3 | $0.00051 | 0 |
