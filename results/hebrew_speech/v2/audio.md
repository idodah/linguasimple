# Hebrew TTS preprocessing (audio)

Each clip transcribed with the app's Hebrew ASR. WER/CER against the expected spoken words (numbers in either form count). ASR cannot hear which reading of a homograph was spoken (same letters), so homograph accuracy comes from manual ratings (manual/). TTS latency: uncached requests only. Cost: estimates from configs/app.yaml.

| condition | provider | clips | WER | CER | target words heard | TTS s | audio s | $/clip | errors |
|---|---|---|---|---|---|---|---|---|---|
| gemini_raw | openai | 20 | 21.9% | 14.3% | 58% | 2.36 | 4.4 | $0.00110 | 0 |
| dicta | openai | 20 | 19.8% | 10.7% | 76% | 2.10 | 4.5 | $0.00112 | 0 |
| renikud | openai | 20 | 20.8% | 11.5% | 79% | 2.82 | 4.9 | $0.00122 | 0 |
| dicta_renikud | openai | 20 | 17.7% | 11.3% | 71% | – | 4.7 | $0.00119 | 0 |
| dicta_renikud_stress | openai | 20 | 33.3% | 30.0% | 74% | – | 5.5 | $0.00138 | 0 |
