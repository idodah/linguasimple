# Hebrew TTS preprocessing (audio)

Each clip transcribed with the app's Hebrew ASR. WER/CER against the expected spoken words (numbers in either form count). ASR cannot hear which reading of a homograph was spoken (same letters), so homograph accuracy comes from manual ratings (manual/). TTS latency: uncached requests only. Cost: estimates from configs/app.yaml.

| condition | provider | clips | WER | CER | target words heard | TTS s | audio s | $/clip | errors |
|---|---|---|---|---|---|---|---|---|---|
| gemini_raw | gemini | 20 | 11.5% | 9.9% | 71% | 2.44 | 2.3 | $0.00051 | 0 |
| dicta_renikud | gemini | 20 | 12.5% | 10.1% | 71% | 2.52 | 2.2 | $0.00051 | 0 |
| dicta_renikud_stress | gemini | 20 | 9.4% | 7.8% | 74% | 2.65 | 2.2 | $0.00049 | 0 |
