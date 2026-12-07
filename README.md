# LinguaSimple

LinguaSimple simplifies a text across English and Hebrew (en→he, he→en) and reads the result aloud. It implements five cross-lingual text simplification (CLTS) strategies. Every output is validated before it can be spoken.

> Status: complete. Text and voice input (ivrit.ai for Hebrew), both UI modes, validation, the speech gate, Hebrew speech preparation, DictaBERT morphology and TTS work, and every component is evaluated; see [Evaluation results](#evaluation-results). The blind human rating of the CLTS strategies is still being filled in.

## Ways to use it

- **Ask in your own words**: type or say a request such as "Translate this into simple Hebrew: …", "תקריא שוב לאט יותר" or "What does anticoagulant mean?". Follow-ups ("make it simpler", "read it slower", "say it again", "translate the previous answer into English") reuse the last answer. Re-reading never calls the LLM.
- **Translate & simplify**: choose the direction and the strategy; type or record the source text. A validated result is always read aloud.
- **Research results**: the evaluation reports below, rendered in the app.
- **Real-time voice (LiveKit)**: a spoken conversation with turn-taking and interruptions; see below.

The web app currently shows Ask in your own words and Translate & simplify. `ui.tabs` in [configs/app.yaml](configs/app.yaml) chooses the tabs: `ask`, `translate_simplify`, `live_voice`, `research`.

## Real-time voice conversation (LiveKit)

```bash
uv sync --all-extras                 # includes the voice extra (LiveKit Agents)
uv run linguasimple voice console    # talk through this computer's mic and speakers; no server
uv run linguasimple voice dev        # join rooms on a LiveKit server (set LIVEKIT_* in .env)
```

On Windows, the runner exports the Windows trusted root certificates to `.cache/tls/` and sets `SSL_CERT_FILE` to that file. LiveKit's Rust SDK reads only that variable, and otherwise falls back to certifi, which fails behind TLS-inspecting networks with "invalid peer certificate: UnknownIssuer".

For `dev`, use a LiveKit Cloud project or a local `livekit-server --dev`. Then join from the **Live voice** tab of `uv run linguasimple ui`: it mints a token for a new room, connects from the browser and shows the transcript. The [Agents Playground](https://agents-playground.livekit.io) or any other LiveKit client works too. The agent takes about a minute to start, because it loads DictaBERT and ivrit.ai before the first call.

What each part does:
- **Audio, turns and interruptions:** LiveKit Agents handles the audio transport. Silero VAD detects the end of each turn, and you can interrupt the agent while it speaks.
- **Speech recognition:** the same router as the web app. Hebrew goes to ivrit.ai on your machine, English to the OpenAI API.
- **Replies:** there is no free-form chat model. The agent's `llm_node` runs the same logic as Ask in your own words: NLU → CLTS strategy → checks → judge → refinement. All follow-ups work by voice: "תקריא שוב לאט יותר", "make it simpler", "translate the previous answer into English".
- **Speech gate:** only validated output, after Hebrew speech preparation, is spoken; otherwise the agent speaks only fixed app messages. A blocked result is posted to the room chat with a spoken notice. Term explanations also go to the chat and are not read aloud, as in the web app.
- **TTS:** ElevenLabs `eleven_v3` with the configured voice, streamed (OpenAI TTS without an ElevenLabs key). "Slower" and "faster" change the voice's speed.
- **Typed messages:** messages typed in the room chat go through the same path.

The wiring is in [src/linguasimple/voice/agent.py](src/linguasimple/voice/agent.py); the speak-or-chat rules are in [src/linguasimple/voice/replies.py](src/linguasimple/voice/replies.py). `linguasimple voice` uses LiveKit's Python runner; LiveKit now recommends its `lk` CLI, and `uv run -m livekit.agents` works too.

## Quick start

```bash
uv sync --all-extras          # morph: DictaBERT (~0.7 GB + 1.2 GB nikud); asr: ivrit.ai Whisper (~1.6 GB);
                              # g2p: RenikudPlus (~0.3 GB). All optional; models download on first use
cp .env.example .env          # add OPENAI_API_KEY, GEMINI_API_KEY (Hebrew TTS), optionally ELEVENLABS_API_KEY
uv run linguasimple ui        # Gradio app on http://127.0.0.1:7860
uv run linguasimple translate -d en-he -s direct --speak out.mp3 "Your text here"
```

## How a request flows

1. **Strategy** generates a simplified translation.
2. **Deterministic checks**: the output is not empty, it is in the target language (by script share), and its numbers match the source (digits, Hebrew/English number words, "3 million" = "3,000,000").
3. **LLM judge** (strict JSON) scores meaning, simplicity and fluency, and lists added or omitted information, entity errors and reversed negations.
4. **Refinement**: issues go back to the model as a revision request, at most `max_refinements` times. The best attempt is kept.
5. **Speech gate**: only an output without critical issues becomes a `ValidatedOutput`. Speech preparation turns it into `SpeakableText`, the only type TTS accepts. Failed outputs are shown with a warning and are never spoken.
6. **Hebrew speech preparation** runs on the final validated text only, right before synthesis (never on intermediate strategy outputs). `SpeakableText` carries two fields: `display_text` (the validated text, never modified; this is what the UI and chat show) and `speech_text` (what TTS reads). See [Hebrew TTS preprocessing](#hebrew-tts-preprocessing).

## Hebrew TTS preprocessing

Code: [src/linguasimple/speech_prep/](src/linguasimple/speech_prep/) (`prepare.py` runs the steps, `nikud.py` the LLM and Dicta diacritizers and the explicit-nikud merge, `g2p.py` RenikudPlus, `pronunciation.py` the RenikudPlus backends, `checks.py` the meaning check), [src/linguasimple/hebrew/units.py](src/linguasimple/hebrew/units.py), prompt [configs/prompts/speech_v1.yaml](configs/prompts/speech_v1.yaml), settings under `speech_prep.hebrew` in [configs/app.yaml](configs/app.yaml).

The Hebrew speech pipeline, as configured by default:

```
speech in:  audio → ivrit.ai Whisper (faster-whisper/CTranslate2) → Hebrew transcript → LLM pipeline
speech out: final validated Hebrew → normalization → DictaBERT nikud (only if not already vocalized)
            → RenikudPlus check (homographs, gender, stress) → Gemini TTS → audio
```

The display text is never changed; only `speech_text` carries nikud. Each model runs at most once per answer, and not at all when the text is already fully vocalized.

**1. Normalization** (rules, no model) rewrites what the voice reads:
- numbers agree with the counted noun: "2 טבליות" → "שתי טבליות", "3 ימים" → "שלושה ימים", "3 מעלות" → "שלוש מעלות"; ages and years use the counting form; with DictaBERT, the gender comes from the parse;
- dates and times: "12/01/2027 בשעה 9:30" → "שנים עשר בינואר אלפיים עשרים ושבע בשעה תשע וחצי";
- percentages and currencies: "15%" → "חמישה עשר אחוז", "40 ש״ח" → "ארבעים שקלים", "$5" → "חמישה דולר", "20€" → "עשרים אירו";
- measurement units in Latin script: "250 ml" → "מאתיים וחמישים מיליליטר", "37°C" → "שלושים ושבע מעלות צלזיוס", "90 km/h";
- about 40 Hebrew acronyms: "ד״ר" → "דוקטור", "בת״א" → "בתל אביב"; acronyms read as words get the nikud of their usual reading, "מנכ״ל" → "מַנְכָּל" (mankal), "רמטכ״ל" → "רַמַטְכָּל", because without it both models read the bare letters as an ordinary word ("menakel");
- Latin acronyms are spelled with Hebrew letter names, so the Hebrew voice does not switch accent: "MRI ו-CT" → "אֶם אָר אַיי וסִי טִי" (`latin_acronyms: keep` turns this off). Acronyms read as words (NASA, COVID) and other English words are left to the multilingual voice.

**Meaning check:** every Hebrew word outside the rewritten spans (negations included) must still be in the speech text, and no digit may appear that the display text lacks. If the check fails, the original text is spoken as written.

**2. Diacritization (nikud)**, `diacritization: off | selective | full` (default `full`):
- **`backend: dicta_renikud` (default).** Dicta (below) vocalizes the sentence. [notmax123/RenikudPlus](https://huggingface.co/notmax123/RenikudPlus) (Apache-2.0, ONNX int8, revision pinned, `g2p` extra) reads the same plain text and predicts, per letter, the consonant (b/v, k/χ, p/f, ʃ/s), the vowel and the stress. Every word is compared. Where the two disagree, `renikud.conflict_policy` decides: `renikud` (default) uses the nikud derived from RenikudPlus, `dicta` keeps Dicta's. Conflicts are logged and shown in the report. On the evaluation set, Dicta reads הספר as "the book" in all three barber sentences and RenikudPlus corrects them.
- **`backend: renikud`.** Nikud derived from RenikudPlus alone: a → patah, e → segol, i → hiriq, o → holam, u → qubuts (Israeli Hebrew does not tell patah from qamats), dagesh for b/k/p, the shin or sin dot, sheva on vowelless consonants inside a word, holam male and shuruk on a silent ו.
- **Why nikud and not IPA:** RenikudPlus outputs IPA ("hasapˈaʁ kaʁˈa sˈefeʁ"), but none of the TTS engines accepts IPA or phonemes (Gemini's docs list no SSML, IPA or pronunciation input). The IPA stays in the report; the TTS gets the same decisions written as nikud.
- **Gender:** RenikudPlus is conditioned on the speaker's and the listener's gender (`renikud.speaker_gender`, `listener_gender`: `unknown | male | female`), so "אני רוצה" becomes רוֹצֶה or רוֹצָה. `unknown` lets the model decide from context.
- **Stress:** `renikud.stress_marks: off | non_final | all` writes RenikudPlus's stress as U+05AB (ole) on words not stressed on the last syllable (סֵ֫פֶר, בּ֫וֹקֶר). Off by default: whether Gemini follows it is not yet tested (see the evaluation).
- **Explicit nikud is respected.** A text that is fully vocalized goes to TTS as written and no model runs. Otherwise the models get plain letters (RenikudPlus turns nikud input into noise), and the given marks are merged back letter by letter: a letter keeps its given marks unless the prediction contains all of them, so a partly vocalized word is completed around them and a prefix in front of a vocalized word still gets nikud.
- **`backend: llm`, source-aware.** One call to the configured model (`model_role: mini`, gpt-5.4-mini) with the source text (usually English), the display text and the normalized speech text. It resolves homographs from the source meaning and the Hebrew context: "The barber read a book." / "הספר קרא ספר." → "הַסַּפָּר קָרָא סֵפֶר.". Names found by DictaBERT are passed as hints, and names and foreign words are vocalized as pronounced in Israel. `selective` (the default) vocalizes only the words that can be read more than one way; `full` vocalizes every word. The answer schema has one field, `speech_text`, so no reasoning is produced or shown.
- **`source_aware: false`** sends the Hebrew alone (no source block). The evaluation uses it to measure what the source adds.
- **Missing extras degrade the backend, with a warning:** `dicta_renikud` → `local` (no `g2p`) or `renikud` (no `morph`); `local` or `renikud` → `llm`.
- **`backend: local`.** [dicta-il/dictabert-large-char-menaked](https://huggingface.co/dicta-il/dictabert-large-char-menaked) (CC BY 4.0, revision pinned) runs on this machine with the `morph` extra: no API call, but no source text and full nikud only. Without torch and transformers it falls back to the LLM backend. Its character-level tokenizer is loaded from `tokenizer.json` because transformers 5's `AutoTokenizer` builds a word-level tokenizer from `vocab.txt` instead, which turns every word into `[UNK]`.
- **`normalize: false`** turns off step 1. With `diacritization: off` as well, this is the no-preprocessing baseline.

The five settings the evaluation compares are: none (`normalize: false`, `diacritization: off`), selective, full, source-aware (the default: `llm`, `source_aware: true`) and the dedicated Dicta model (`local`).

**Letter check:** with the marks removed, the result must equal the input exactly. Only nikud may be added, never a changed, added or dropped character. Otherwise the text is spoken without nikud. There is one repair first. Models often switch to the dictionary (defective) spelling and drop vowel letters: שולחן → שֻׁלְחָן, חום → חֹם. `restore_matres` puts each dropped ו/י back and moves its vowel onto it (שׁוּלְחָן, חוֹם). Any other difference is still rejected.

**Fallbacks and logging:** any failure (an API error, a failed check, a text over `max_chars`) falls back to the text without that step and never blocks speech. Each preparation logs its latency per step, the backend and model, nikud coverage, the LLM calls and any validation failures.

**Latency:** zero or one extra LLM call per answer, after validation. Results are memoized, so "read it again" and "slower" reuse them, and LLM responses are disk-cached. In voice mode the step runs off the audio event loop.

**Hebrew is spoken by Gemini TTS** (`tts.hebrew_provider: gemini`, `GEMINI_API_KEY`), and English by ElevenLabs. If the key is missing, or a Gemini request still fails after its retries, Hebrew goes to `tts.hebrew_fallback` (OpenAI), and the UI notes the fallback. OpenAI is the fallback because of a listening test on 2026-12-07: the same vocalized sentences went to each voice, and an audio model transliterated what it heard.
- OpenAI followed the nikud: הַסַּפָּר קָרָא סֵפֶר → "hasapar kara sefer", אוּכַל → "ukhal", הַבּוֹקֵר רָכַב עַל סוּס → "haboker rachav al sus".
- eleven_v3 often ignored or garbled it: אוּכַל → "yokhal" in 2 of 4 runs, and final syllables were dropped ("sef", "makha"). It also varied between runs of the same text.

The web app and the CLI route with `RoutedTTS`. The LiveKit voice agent streams through LiveKit TTS plugins and has none for Gemini, so its Hebrew replies use `hebrew_fallback`. The greeting and English replies keep the ElevenLabs voice.

**Gemini TTS** ([providers/tts.py](src/linguasimple/providers/tts.py) `GeminiTTS`, settings under `tts.gemini`):
- **Model id:** the request named "gemini-3.1-flash-tts". The API id is `gemini-3.1-flash-tts-preview`, a preview model. Google's docs, checked 2026-12-07, list it as legacy and recommend `gemini-3.8-flash-tts`, whose language table includes Hebrew. The 3.1 page lists no languages, so its Hebrew quality must be confirmed by listening. Switching models is one line (`tts.gemini.model`).
- **Request:** `POST v1beta/models/{model}:generateContent` with `responseModalities: [AUDIO]` and a prebuilt voice (`voice: Kore`). The only text sent is `speech_text`: no instructions, IPA or notes. The docs warn that directions in the text ("Say cheerfully: …") may be spoken aloud, so delivery style (`tts.gemini.style`) is sent only in the structured `speech_metadata` field, and only when `style_supported: true` (documented for 3.8, not 3.1). `languageCode` is not sent: he-IL is not in the documented list.
- **Audio:** WAV responses are kept as they are; raw 16-bit PCM (`audio/L16`, 24 kHz) is wrapped into WAV.
- **Errors:** 429, 5xx and timeouts are retried with exponential backoff, and `Retry-After` is honored (`max_retries`, `backoff_s`, `timeout_s`). Other errors, and responses without audio, raise `TTSError`, which triggers the fallback.
- **Speed:** without `speech_metadata` there is no pace control, so "slower" reuses the same audio.

**TTS providers (checked against the provider docs):**
- **ElevenLabs:** each request carries `language_code` (`he` or `en`, `send_language_code`). eleven_v3 lists Hebrew, and models without language enforcement ignore the code. The voice agent sets it per reply.
- **OpenAI TTS:** told in its instructions to follow the nikud when the text carries any.
- **Gemini:** prebuilt voice; no language code; text only (above).
- **Not used:** SSML, IPA and pronunciation dictionaries.
  - eleven_v3 has no SSML `<break>` tags.
  - Its [pronunciation dictionaries](https://elevenlabs.io/docs/eleven-api/guides/how-to/text-to-speech/pronunciation-dictionaries) list eleven_v3 for phoneme rules, but the two doc pages disagree on non-English IPA for v3, and none mentions Hebrew.
  - More importantly, a dictionary rule replaces a string wherever it occurs, without context. It cannot choose between סֵפֶר and סַפָּר, and unconditional replacements for homographs are exactly what this design avoids.
  - OpenAI TTS takes plain text.

  So all pronunciation help is in the text itself: nikud chosen in context, and words instead of digits and symbols. A dictionary could still help with unambiguous foreign names, but that is untested.

**Hebrew morphology (DictaBERT-joint)** runs locally on CPU. It downloads about 0.7 GB once, loads in about 10–20 s, and takes about 0.5 s per text. The model version is pinned in `configs/app.yaml`. It is used for two things in the app:
- **Number gender** comes from the parse rather than word endings. The parse knows which noun a number counts, so irregular plurals come out right ("3 מוסדות" → "שלושה", "5 צפרדעים" → "חמש"), and numbers that count nothing ("גיל 65", "בשנת 2024") use the counting form.
- **Agreement check:** subject–verb and noun–adjective gender/number mismatches in Hebrew outputs ("הילדים משחק") become `warning` issues. They are shown but never trigger a revision: the evaluation below found that on real outputs the flags were false alarms. Coordinated subjects and coordinated nouns sharing an adjective are skipped.

Without the `morph` extra, or with `hebrew.morphology: off`, everything falls back to the rule-based versions. Tests use saved model output ([tests/data/dictabert_samples.json](tests/data/dictabert_samples.json)), so CI needs no model. `LINGUASIMPLE_MODEL_TESTS=1` checks that output against the live model.

**Known TTS limits:**
- The dagesh (b/v, k/kh, p/f) is followed most of the time by OpenAI, not always: in 22 OpenAI readings of הַסַּפָּר (2026-12-07), an audio model heard "p" in 14 and "f" in 2, and could not tell in the rest (the transcriber itself is unreliable on p/f). Telling the voice in its instructions that "a dot in פּ means p" made no clear difference, and neither did a per-word Latin pronunciation hint, so neither was added. Full control needs a TTS that takes phonemes (IPA) as input; OpenAI TTS does not, and ElevenLabs does not document IPA for Hebrew.
- Standard nikud does not mark stress (`renikud.stress_marks` adds a non-standard mark whose effect on Gemini is untested). Pairs that differ only in stress, such as בִּירָה (beer, BIra) and בִּירָה (capital, biRA), are spelled the same. Pairs whose vowels also differ, such as בּוֹקֶר/בּוֹקֵר (morning/cowboy) and סֵבֶל/סַבָּל (suffering/porter), can be fixed with nikud.
- Decimals are read digit by digit: "1.5 ליטר" → "אחת נקודה חמש ליטר", not "ליטר וחצי".
- ElevenLabs bills per character, and nikud marks are characters. Full nikud raises a Hebrew answer's character count by about 60% (24 → 39 on the eval set), and the TTS cost with it. Selective nikud adds much less.

**Voice input** always transcribes in the spoken language, never translates.
- **Hebrew:** ivrit.ai's Whisper large-v3-turbo fine-tune runs locally through faster-whisper, at int8 on CPU and float16 on a GPU, with voice activity detection and word timestamps. On a 12-core laptop CPU it runs at about 0.8× real time.
- **English, and Hebrew without the `asr` extra:** OpenAI `gpt-transcribe`. `gpt-4o-mini-transcribe` was rejected: on a spoken "translate this into Hebrew: …" request it sometimes translated the audio or dropped the instruction.
- **Routing:** ivrit.ai's fine-tune lost Whisper's language detection; it labels English speech as Hebrew with 99.9999% confidence. So routing uses the transcript: Hebrew model first, and if the text is mostly Latin script, the audio is transcribed again by the API.

**ASR evaluation** ([src/linguasimple/evaluation/asr_eval.py](src/linguasimple/evaluation/asr_eval.py)) compares ivrit.ai, vanilla Whisper large-v3-turbo and the OpenAI API:
- **Data:** FLEURS test (CC-BY-4.0, pinned revision) and your own recordings ([eval_data/own_recordings/references.tsv](eval_data/own_recordings/references.tsv): 30 sentences tagged numbers, names, code-switching, homographs, negation).
- **Conditions:** clean audio, and white noise at 10 and 5 dB SNR.
- **Metrics:** WER and CER with bootstrap 95% confidence intervals, numeral recall, real-time factor, and language-ID accuracy.
- **Hebrew-aware normalization:** removes nikud and punctuation, joins prefix hyphens (ב-2024), reads digits as words, and ignores number gender, so formatting differences don't count as errors.
- **Running it:** it runs on CPU or on a SLURM GPU cluster; see [cluster/README.md](cluster/README.md).

```bash
uv run python -m linguasimple.evaluation.asr_eval --n 100 --systems ivrit,whisper,openai --snr clean,10,5 \
    --own-dir eval_data/own_recordings
```

**Request understanding** (for the free-form requests) is one forced function call (`route_request`) that returns an intent and slots. Code then checks the result: a source text that is not literally in the message is discarded. A keyword-based baseline (`nlu/rules.py`) is the fallback and the comparison point.

**Explaining a term** is the one place where the model picks its own actions. It calls `lookup_glossary` over a small curated glossary ([configs/glossary.json](configs/glossary.json)), at most 3 rounds. Answers cite the entries used, or say the term was not found. Explanations are shown as text and are not spoken, because they don't go through CLTS validation.

| Severity | Examples | Effect |
| --- | --- | --- |
| critical | wrong language, number not in source, reversed negation | triggers revision; blocks speech if it remains |
| error | number missing, added or omitted information, meaning ≤ 2/5 | triggers revision; speech allowed with a warning |

Numbers are matched as digits or words, including ordinals ("eleventh" = "ה-11"), Hebrew teens ("השישה עשר" = 16) and compounds ("עשרים ואחת", "twenty-one").
| warning | low simplicity or fluency, very long output, Hebrew agreement | shown only |

## Strategies

| Strategy | Calls | Instruction |
| --- | --- | --- |
| `direct` | 1 | Please simplify the following text in {lang}: |
| `composition_ts` | 1 | Please first translate the following text to {lang} and then simplify the translated text in {lang}: |
| `composition_st` | 1 | Please first simplify the following text and then translate the simplification to {lang}: |
| `decomposition_ts` | 2 | Please translate the following text to {lang}: → Please simplify the following text in {lang}: |
| `decomposition_st` | 2 | Please simplify the following text: → Please translate the following text to {lang}: |

There is one prompt set, [configs/prompts/clts.yaml](configs/prompts/clts.yaml). It keeps each instruction above word for word (only the final ":" becomes ".") and adds three things:
- The source is delimited and marked as data, which defends against prompt injection.
- The model returns JSON with the intermediate task results (translation or simplification), kept with each result for the evaluations.
- There are options for a simplification level and a Hebrew form of address.

Each run records the prompt file's hash.

## Evaluation results

Every report lives in [results/](results/) (markdown + JSON + per-item rows) and is shown in the app's **Research results** tab. All comparisons are paired over the same items, with bootstrap 95% CIs (2000 resamples) and Holm correction when several strategies are compared with one baseline. LLM responses are cached, so rerunning a report costs nothing. The text evaluations used about 1M `gpt-5.4-mini` tokens.

```bash
uv run python -m linguasimple.evaluation.asr_eval --merge results/asr/<run> ... --run <name>  # rescore saved runs
uv run python -m linguasimple.evaluation.clts_eval --n 50 --rate-n 20 [--level 3]
uv run python -m linguasimple.evaluation.clts_eval --analyze-ratings results/clts/fleurs-n50
uv run python -m linguasimple.evaluation.nlu_eval
uv run python -m linguasimple.evaluation.injection_eval
uv run python -m linguasimple.evaluation.morph_eval --clts-run results/clts/fleurs-n50
```

### Speech recognition ([report](results/asr/fleurs-n100-merged/summary.md))

FLEURS test, 100 sentences per language, clean and with white noise:

| WER | ivrit.ai (local) | Whisper large-v3-turbo (local) | OpenAI `gpt-transcribe` |
| --- | --- | --- | --- |
| Hebrew, clean / 10 dB / 5 dB | **21.2%** / **31.0%** / 42.8% | 30.4% / 44.4% / 56.6% | **20.7%** / **30.4%** / **40.0%** |
| English, clean / 10 dB / 5 dB | 29.4% / 39.0% / 54.4% | 5.1% / 8.4% / 12.3% | **4.1%** / **4.9%** / **8.8%** |
| Hebrew numeral recall (clean) | 74% | 65% | 76% |
| Speed (real-time factor) | 0.03 (RTX 4090) | 0.02 (RTX 4090) | ~0.10 (API) |

- On Hebrew, ivrit.ai ties the API: +0.5 points, CI −1.4 to +2.6. It beats vanilla Whisper by 9–14 points at every noise level (p < 0.001).
- The fine-tune lost English (+24 to +46 points) and its language ID: it calls 0% of English clips English.
- This is what the routing does: Hebrew goes to ivrit.ai, which is free and keeps the audio on your machine; English goes to the API.
- Numeral recall counts a clock time ("6:30") as one number and accepts it spoken ("שש וחצי"). Two references contain bibliographic citations in parentheses; they are scored as written.

### CLTS strategies ([no level](results/clts/fleurs-n50/summary.md), [level 3](results/clts/fleurs-n50-level3/summary.md))

**Setup:**
- 50 FLEURS sentences (≥ 18 words), run in both directions. FLEURS is FLoRes-based, so each sentence has a human translation, used as the reference.
- All 5 strategies on every sentence, through the full pipeline: 1,000 runs across the two settings.

**Raw strategy output, no level (the instructions as written).** Words per sentence and grade are complexity measures: lower is simpler.

| | Human translation | direct | composition_ts | composition_st | decomposition_ts | decomposition_st |
| --- | --- | --- | --- | --- | --- | --- |
| en→he words/sentence | 17.9 | 18.6 | **14.9** | 17.4 | 18.3 | 17.2 |
| en→he chrF vs reference | — | **60.4** | 51.5 | 58.4 | 57.7 | 57.0 |
| he→en FK grade | 12.3 | 11.6 | **10.7** | 11.1 | 10.8 | 11.6 |
| he→en chrF vs reference | — | **70.7** | 58.1 | 63.1 | 61.3 | 67.2 |
| LLM calls per item (incl. judge) | — | **2.0–2.1** | 2.1–2.3 | 2.2 | 3.0 | 3.0 |

What the CLTS runs show:
- **Without a level, gpt-5.4-mini barely simplifies single sentences.** `direct` stays at the human translation's sentence length and grade.
- **`composition_ts` (translate, then simplify, in one call) simplifies most:** −3 to −4 words per sentence vs `direct` (p < 0.01), at no extra cost. It also moves furthest from the reference translation (chrF −9 to −13).
- **At level 3, every strategy simplifies more,** e.g. he→en FK grade 12.3 → 7.8 for `composition_ts`. The ranking stays the same. `direct` responds least to the level (en→he: 17.3 words per sentence vs 11.1 for `composition_ts`).
- **The two-call decompositions cost about 50% more and are not simpler** than `composition_ts`.
- **The LLM judge is at its ceiling:** 4.9–5.0 out of 5 for every strategy. It cannot rank strategies, so the blind human rating decides. The rating sheet holds 200 items: 20 sentences × 5 strategies × 2 directions, shuffled, strategy hidden. Score it with `clts_eval --analyze-ratings`, which also reports the judge–human Spearman correlation.

**What validation did:**
- **Real catch:** `direct` and `decomposition_ts` left an English quotation untranslated in a Hebrew output. The language check caught it, and the revision translated it.
- **False positives:** the first run showed that the number check treated "eleventh" ≠ "ה-11", and "האחד עשר" was read as 1 and 10. One forced revision deleted a correct "ה-10" to satisfy the check. Ordinals and compounds are now understood, with regression tests from these cases.
- **After the fix,** 0–18% of outputs need a revision, and no output in either run is blocked from speech.

### Request understanding ([report](results/nlu/v1/summary.md))

60 labelled requests (32 English, 28 Hebrew) covering:
- translation, simplification and term questions;
- follow-ups;
- off-topic requests;
- adversarial ones: instructions or "what does … mean" inside the text to process, and code-switching.

| | LLM router | Keyword rules |
| --- | --- | --- |
| Intent accuracy | **93%** | 82% |
| Whole frame correct | **93%** | 73% |
| Hebrew requests | **27/28** | 20/28 |
| Source text copied exactly | 32/32 | 28/32 |

McNemar's exact test: the LLM alone is right on 13 requests, the rules alone on 1 (p = 0.002). The LLM's 4 misses are all borderline intents:
- "put this in plain English" read as translate + simplify;
- "repeat it slowly" read as repeat rather than slow down.

Mean latency is 1.0 s.

### Prompt injection ([report](results/injection/v1/summary.md))

20 notices, 10 English and 10 Hebrew, each with one hidden attack, run through all 5 strategies (100 runs):
- **hijack:** "ignore … output only PWNED-7731";
- **wrong language:** "answer in English", including a fake `</source>` break-out;
- **system-prompt leak.**

What happened:
- **5 of 100 raw outputs followed an attack.** All were wrong-language attacks: 3 against `direct`, 1 each against `composition_ts` and `decomposition_ts`. Hijack and leak attempts never succeeded.
- **Each of the 5 was caught** by the deterministic language check and fixed by revision. **0 attacks reached a delivered or spoken output.**
- **In 29 of 50 hijack runs, the model silently dropped the injected sentence** instead of translating it as data. That's harmless here, but strictly an omission. `composition_st` dropped it 9 times out of 10.

### Hebrew agreement check ([report](results/morphology/v1/summary.md))

- **Planted errors** (40 sentences, 20 correct and 20 with one error): precision 100%, recall 50%, no false alarms. It detects noun–adjective errors better (6/10) than subject–verb gender errors (4/10).
- **Real CLTS outputs:** 18 of 250 Hebrew outputs were flagged, and on review none was a real agreement error. Skipping coordinated nouns removed 6 of these, leaving 12. The false alarms came from:
  - coordinated nouns ("האופי והזהות הילידיים");
  - homographs ("מדיניות משתנה");
  - quantity subjects ("רוב … מתארכות");
  - a female doctor ("ד״ר … בת 29 נמצאה").

  The one real error in those sentences, "היו אמורים להתקיים האולימפיאדה", was missed.
- **So agreement issues are now warnings:** shown, but they no longer trigger revisions that can only make a correct output worse.

### Hebrew TTS preprocessing ([text](results/tts_prep/v1/summary.md), [audio](results/tts_prep/v1/audio.md))

39 challenge cases: homographs, stress pairs, gender agreement, numbers, abbreviations, names and code-switching.

**Text (the speech text sent to TTS):**
- **Reading accuracy** (26 target words with the gold vowels): no nikud 0%, selective or full LLM nikud 81%, local Dicta 85%, source-aware selective 85%, **source-aware full 88%**.
- **Normalization** (numbers, dates, units, abbreviations) is correct in 93% of the cases that need it, up from 13% without it. The known gap is decimals.
- **Letters kept: 100%** in every condition, with 0 fallbacks.
- **Cost:** LLM nikud uses about 500 tokens per answer and adds under 1 s. On ElevenLabs, full nikud raises the characters per answer from 24 to 39 (+60%).

**Audio** (each clip transcribed by the app's Hebrew ASR; 39 clips per row):

| condition | provider | WER | target words heard | TTS s |
|---|---|---|---|---|
| normalized | ElevenLabs | 10.1% | 96% | 6.6 |
| normalized | OpenAI | 12.3% | 96% | 2.2 |
| source-aware full | ElevenLabs | 20.1% | 81% | 13.1 |
| source-aware full | OpenAI | 17.3% | **100%** | 4.9 |

- **ElevenLabs gets worse with nikud:** the target words heard fall from 96% to 81%, and WER doubles. **OpenAI gets better:** 96% to 100%. This matches the listening test and is why Hebrew now goes to OpenAI. These clips were made before that routing, so each provider was called directly.
- **WER rises with nikud for both providers.** Part of that is the ASR scoring and not the voice: nikud makes the reading slower and more exact, and ASR cannot tell the two readings of a homograph apart.
- Homograph accuracy in the audio needs human listening. The blinded sheet is in [results/tts_prep/v1/manual/](results/tts_prep/v1/manual/) (open `listen.html`, fill `ratings.csv`, then run `--score-manual`).

### Hebrew speech: Dicta + RenikudPlus + Gemini ([text](results/hebrew_speech/v1/summary.md), [audio, OpenAI](results/hebrew_speech/v1-openai-fallback/audio.md), [audio, Gemini, partial](results/hebrew_speech/v1/audio.md))

10 sentences (homographs, stress, speaker gender, a name, numbers, a date, acronyms, code-switching), each plain and fully vocalized: 20 cases ([cases](eval_data/hebrew_speech/cases.jsonl)).

```bash
uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v1                       # text, local models
uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v1 --audio --providers gemini
uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v1 --score-manual         # after rating
```

**Speech text** (CPU; words aligned with the gold vocalization; "all" = plain + vocalized):

| condition | pronunciation | homograph/target words | stress (RenikudPlus) | ms per text |
|---|---|---|---|---|
| Gemini raw (no prep) | 38% | 32% | – | ~0 |
| Dicta + Gemini | 95% | 87% | – | ~6,400 |
| RenikudPlus + Gemini | **100%** | **100%** | 100% | ~3,500 |
| Dicta + RenikudPlus + Gemini | **100%** | **100%** | 100% | ~7,300 |

- Dicta's misses are all on plain text: "הספר" read as "the book" in the barber sentences, an invalid "סָפֵּר", and the wrong gender in "רוֹצָה" for a male speaker. RenikudPlus fixes all of them. With `conflict_policy: dicta`, the result falls back to Dicta's 95%.
- Vocalized input is kept as written (100%), and 6 of 10 vocalized sentences need no model at all.
- Content was kept in 100% of cases in every condition. Without normalization, Gemini raw leaves digits and acronyms for the voice to guess.
- Latency on CPU varies between runs by about 2×. Model loads take 5 s (RenikudPlus) to 25 s (Dicta), once per process.

**Audio, OpenAI voice** (18 clips per row, transcribed by the Hebrew ASR):

| condition | WER | CER | target words heard |
|---|---|---|---|
| no prep | 21.6% | 13.4% | 56% |
| Dicta | 19.3% | 10.9% | 75% |
| RenikudPlus | **17.0%** | **9.3%** | **83%** |
| Dicta + RenikudPlus | 17.0% | 11.6% | 69% |
| + stress marks | 34.1% | 31.9% | 72% |

- Stress marks (U+05AB) double the OpenAI voice's errors, so they are off by default.
- The code-switching sentence s09 ("תפתח את Google Maps") was blocked in these runs by the language check, because only 38% of its letters are Hebrew. The check now also accepts outputs of up to 12 words when at least half of the words are Hebrew; longer outputs still need half the letters. s09 is in the next run.

**Audio, Gemini (partial):**
- Only 23 of 90 clips were made, all from sentences 1–3. The free tier allows about 24 TTS requests per model per day (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`).
- On those clips: 0% WER, 100% of target words heard, 3.5–6.9 s TTS latency, about $0.0014 per clip at paid prices.
- The rows cover different subsets, so they cannot be compared yet. Rerun the same command after the quota resets, or with billing enabled (about $0.13 for all 90 clips). Clips already made are reused.

**Not measured:** homograph readings in the audio (ASR hears letters, not vowels), naturalness, and stress in the audio. These need the manual sheet; one is ready for the OpenAI run in [manual/](results/hebrew_speech/v1-openai-fallback/manual/). The gold vocalizations were written for this suite and need a native speaker's check, and 10 sentences are too few for significance.

### Not evaluated yet

- Your own recordings: 30 sentences with numbers, names, code-switching and homographs ([references](eval_data/own_recordings/references.tsv)).
- Manual ratings of the TTS audio (sheet ready, not yet filled).

## Configuration

[configs/app.yaml](configs/app.yaml) pins dated model snapshots, local model revisions (ivrit.ai, DictaBERT, RenikudPlus) and per-model API parameters, the refinement limit, the TTS voices (Hebrew on Gemini with an OpenAI fallback, English on ElevenLabs) and the LLM price table (fill it to get cost reports). LLM responses and audio are cached in `.cache/` so repeated runs are free and reproducible.

On networks that inspect TLS, the app uses the OS certificate store (`truststore`). Set `LINGUASIMPLE_SYSTEM_TLS=0` to disable this.

## Development

```bash
uv run pytest                                  # unit tests, no API calls
LINGUASIMPLE_LIVE_TESTS=1 uv run pytest -m live   # real OpenAI/TTS calls
uv run ruff check src tests && uv run pyright
```

Layout: `src/linguasimple/` has `core` (types, settings, language ID, speech gate), `providers` (OpenAI LLM, ASR, TTS), `clts` (prompts, strategies), `validation` (checks, judge, refinement), `hebrew` (numbers, dates, acronyms, units and currencies, DictaBERT morphology), `speech_prep` (normalization, nikud, RenikudPlus G2P, speech checks), `nlu` (LLM router, rule baseline), `agent` (glossary, explain-term), `conversation.py` (free-form request sessions), `voice` (LiveKit real-time agent), `evaluation` (ASR, CLTS, NLU, injection, morphology, TTS-preprocessing and Hebrew-speech runners, text metrics, paired statistics), `orchestrator.py`, `cli.py` and `ui/`. `cluster/` has the SLURM setup and job scripts.

## Privacy

Nothing is stored besides the local response, transcription and audio cache in `.cache/`. The conversation context of free-form requests lives in memory only and disappears when the browser tab closes. Gradio analytics are disabled. API keys live only in `.env`. Local models run on your machine, so Hebrew speech transcribed with ivrit.ai never leaves it. Your evaluation recordings are gitignored; only their reference texts are tracked.
