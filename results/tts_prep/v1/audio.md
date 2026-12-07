# Hebrew TTS preprocessing (audio)

Each clip transcribed with the app's Hebrew ASR. WER/CER against the expected spoken words (numbers in either form count). ASR cannot hear which reading of a homograph was spoken (same letters), so homograph accuracy comes from manual ratings (manual/). TTS latency: uncached requests only. Cost: estimates from configs/app.yaml.

| condition | provider | clips | WER | CER | target words heard | TTS s | audio s | $/clip | errors |
|---|---|---|---|---|---|---|---|---|---|
| unprocessed | elevenlabs | 39 | 17.3% | 11.6% | 96% | 1.85 | 2.0 | $0.00209 | 0 |
| unprocessed | openai | 39 | 16.8% | 11.1% | 96% | 1.96 | 4.1 | $0.00103 | 0 |
| normalized | elevenlabs | 39 | 10.1% | 7.0% | 96% | 6.64 | 2.0 | $0.00243 | 0 |
| normalized | openai | 39 | 12.3% | 7.6% | 96% | 2.20 | 4.2 | $0.00104 | 0 |
| source_aware_selective | elevenlabs | 39 | 17.3% | 9.8% | 81% | 3.13 | 2.2 | $0.00371 | 0 |
| source_aware_selective | openai | 39 | 15.6% | 10.3% | 100% | 3.19 | 4.5 | $0.00112 | 0 |
| source_aware_full | elevenlabs | 39 | 20.1% | 10.5% | 81% | 13.07 | 2.2 | $0.00389 | 0 |
| source_aware_full | openai | 39 | 17.3% | 11.8% | 100% | 4.89 | 4.6 | $0.00115 | 0 |
