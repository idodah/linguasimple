# Evaluation

Reports are in [results/](../results/). The reports record individual experiments. Cached responses can reduce costs, but a fresh run can download models and call paid APIs. Where a set has a dev and a test split, the test sentences were written after the rules and did not change them.

<details>
<summary>Commands to reproduce</summary>

```bash
uv run python -m linguasimple.evaluation.asr_eval --n 100 --systems ivrit,whisper,openai --snr clean,10,5
# uv run python -m linguasimple.evaluation.asr_eval --merge results/asr/<run> ... --run <name>  # rescore saved runs
uv run python -m linguasimple.evaluation.asr_morph_eval --run results/asr/fleurs-n100-merged
uv run python -m linguasimple.evaluation.clts_eval --n 50 --rate-n 20
uv run python -m linguasimple.evaluation.clts_eval --n 50 --rate-n 20 --level 3
uv run python -m linguasimple.evaluation.nlu_eval
uv run python -m linguasimple.evaluation.injection_eval
uv run python -m linguasimple.evaluation.morph_eval --clts-run results/clts/fleurs-n50
uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v2 --audio --providers openai
uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v2-gemini-audio --audio --providers gemini
uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v2-gemini-fresh --audio --providers gemini --fresh --audio-conditions gemini_raw,dicta_renikud,dicta_renikud_stress
uv run python -m linguasimple.evaluation.normalization_eval --run v2
uv run python -m linguasimple.evaluation.article_eval --run v1
uv run python -m linguasimple.evaluation.homophone_eval --run v2 --margin 6
uv run python -m linguasimple.evaluation.itn_eval --run v2-openai-voice --audio --he-tts fallback
```

</details>

## Speech recognition

[Report](../results/asr/fleurs-n100-merged/summary.md). FLEURS test, 100 sentences per language, clean and with white noise. Hebrew text is normalized (vowel marks, punctuation, attached prefixes, number words), so formatting does not count as an error.

| WER | ivrit.ai (local) | Whisper large-v3-turbo | OpenAI `gpt-transcribe` |
| --- | --- | --- | --- |
| Hebrew, clean / 10 dB / 5 dB | **21.1%** / **30.9%** / 42.7% | 30.2% / 44.2% / 56.5% | **20.6%** / **30.2%** / **39.9%** |
| English, clean / 10 dB / 5 dB | 29.4% / 39.0% / 54.4% | 5.1% / 8.4% / 12.3% | **4.1%** / **4.9%** / **8.8%** |

On Hebrew, ivrit.ai had similar clean WER to the API (+0.5 points, CI −1.4 to +2.6) and beats Whisper by 9–14 points. On clean English audio, the API had the lowest WER. About a fifth of the Hebrew word errors are a one-letter prefix or an optional vowel letter (ו/י), not a wrong word ([morphology report](../results/asr/fleurs-n100-merged/morphology.md)).

## Request understanding

[Report](../results/nlu/v3/summary.md). 68 labelled requests (36 English, 32 Hebrew), including follow-ups, small talk, attacks inside the text, and instructions whose text comes in the next message.

| | LLM router | Keyword rules |
| --- | --- | --- |
| Intent accuracy | **97%** | 84% |
| Complete request (intent and slots) | **97%** | 75% |
| Complete Hebrew requests | **31/32** | 23/32 |
| Instruction now, text next | **4/4** | 3/4 |

On complete requests, the model alone was correct in 15 cases and the rules alone in zero (exact McNemar test, p = 0.0001). Mean routing latency was 1.07 s.

## Cross-lingual simplification

[Report](../results/clts/fleurs-n50/summary.md). 50 FLEURS sentences in both directions through the full pipeline.

- Without a level, `gpt-5.4-mini` barely simplifies single sentences: the output stays at the human translation's length and grade (en→he 18.6 vs 17.9 words per sentence; he→en FK grade 11.6 vs 12.3).
- With level 3 ([report](../results/clts/fleurs-n50-level3/summary.md)) sentences get shorter (he→en 19.4 words, FK grade 10.2) with a pre-revision meaning score of 4.98/5.
- At the default level, few answers need revision (6% en→he, 0% he→en), and none is blocked from speech.
- The LLM judge is at its ceiling (4.9–5.0 / 5), and uses the same model as the generator. These ratings offer limited independent evidence of meaning preservation or simplicity. Each run also writes a blind rating sheet for human raters.

## Prompt injection

[Report](../results/injection/v1/summary.md). Of 20 texts with embedded instructions, three caused the model to switch languages. The language check flagged all three and revision corrected them before speech. This small suite covers hijacking, language changes and prompt leaks.

## Hebrew speech

[Text](../results/hebrew_speech/v2/summary.md), [audio](../results/hebrew_speech/v2/audio.md). 10 sentences (words spelled alike but read differently, speaker gender, a name, numbers, a date, acronyms), each written without vowel marks (plain) and with them (vocalized).

The text scores pool plain and already vocalized inputs. Word vocalization is the share of words that got the expected vowel marks, counting only words aligned with the reference (48 without preparation and 82 with preparation). Target vocalization counts 38 hard words, such as *barber*/*book*, using the same occurrences in every condition. Audio word error rate (WER) measures transcription errors on 20 OpenAI clips per condition.

| Condition | Word vocalization | Target vocalization | Audio WER (OpenAI voice) |
| --- | --- | --- | --- |
| No preparation | 38% | 32% | 21.9% |
| Dicta | 94% | 76% | 19.8% |
| RenikudPlus | **100%** | **89%** | 20.8% |
| Dicta + RenikudPlus (app) | **100%** | **89%** | **17.7%** |

The README compares the 10 plain inputs, where the models must supply the vowels. Dicta alone matched 12 of 19 targets (63%). RenikudPlus alone and the combined pipeline each matched 17 of 19 (89%). With models already loaded, CPU preparation averaged 250 ms for RenikudPlus, 438 ms for Dicta, 823 ms for both together and 935 ms for both with stress marks. These timings exclude synthesis and playback. Adding Dicta to RenikudPlus costs 573 ms; it lowered the OpenAI voice's WER by 3.1 points (20.8% to 17.7%) and left Gemini's first-run WER unchanged (11.5%).

The app's 4 target misses are the two acronyms of one sentence (plain and vocalized), which reach the voice with their acronym mark (*gershayim*, ״) and do not match the reference words.

### Stress marks: Gemini vs OpenAI

RenikudPlus also predicts which syllable is stressed, and the app can mark it (U+05AB) on words not stressed on the last syllable. The two voices react in opposite ways. Gemini runs are on [cached clips](../results/hebrew_speech/v2-gemini-audio/audio.md) and on [newly synthesized clips](../results/hebrew_speech/v2-gemini-fresh/audio.md) (`--fresh`); 20 clips per condition each.

| Audio WER | No preparation | App, no stress marks | App + stress marks |
| --- | ---: | ---: | ---: |
| OpenAI voice | 21.9% | 17.7% | 33.3% |
| Gemini voice, run 1 | 13.5% | 11.5% | **7.3%** |
| Gemini voice, run 2 (new clips) | 11.5% | 12.5% | **9.4%** |

Stress marks gave Gemini's lowest WER in both runs, so the app sends them to Gemini only; OpenAI and ElevenLabs get the same text without them (`tts.gemini.stress_marks`). Between the two Gemini runs, the same condition moved by up to 2 points, so on Gemini the difference between no preparation and vowel marks alone is within that noise. WER cannot hear which reading of a homograph was spoken; that needs a listener.

## Hebrew challenge sets

| Set | Size (dev / test) | Baseline (dev / test) | App (dev / test) |
| --- | --- | --- | --- |
| [Normalization](../results/normalization/v2/summary.md) | 49 / 43 sentences | 44 / 38 | **46 / 40** |
| [Hidden article](../results/articles/v1/summary.md) | 21 / 21 nouns | 15 / 13 | **21 / 21** |
| [Homophones](../results/homophones/v2/summary.md): real words + non-words | 18 + 10 / 16 + 10 | 0 / 0 | **13 + 10 / 9 + 10** |
| [Spoken numbers](../results/itn/v2-openai-voice/summary.md), text | 31 / 30 | 0 / 0 | **31 / 28** |
| Spoken numbers after speech and recognition (`gpt-transcribe`) | 31 / 30 | 3 / 3 | **29 / 24** |

Normalization turns numbers, dates and units into the words to speak. Hidden article means choosing *in a house* or *in the house* when Hebrew writes them alike. Homophones are speech-recognition errors where a sound-alike letter changes the spelling. Spoken numbers means writing numbers heard as words as digits. See [Hebrew speech](hebrew-speech.md) for background.

Normalization compares rules alone with rules plus DictaBERT. The hidden article baseline uses the vocalization backend alone. Transcript tasks start from uncorrected input. The homophone corrector left all 26 test controls (sentences that were already correct) unchanged. All 10 test cases where numbers should stay as words passed after the audio round trip. The homophone misses are pairs where both spellings fit the sentence: the language model has no audio.

## Limitations

- Pronunciation, naturalness and stress in the audio need human listening; ASR hears letters, not vowels. A blinded listening sheet for that next step is in [results/hebrew_speech/v2/manual/](../results/hebrew_speech/v2/manual/).
- The gold vocalizations need a native speaker's check, and the Hebrew speech set is small.
