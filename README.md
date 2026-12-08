# LinguaSimple

[![CI](https://github.com/idodah/linguasimple/actions/workflows/ci.yml/badge.svg)](https://github.com/idodah/linguasimple/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![uv](https://img.shields.io/badge/packaged%20with-uv-6340ac)
![Ruff](https://img.shields.io/badge/lint-ruff-d7ff64)
![Pyright](https://img.shields.io/badge/types-pyright-2f74c0)

**A Hebrew-first voice assistant for cross-lingual text simplification (English ↔ Hebrew).**

LinguaSimple translates a text between English and Hebrew, makes it simpler, and reads the result aloud. It implements five cross-lingual text simplification (CLTS) strategies. Every output is validated before it can be spoken, and Hebrew speech gets context-aware nikud so that the voice reads each word as meant.

### Highlights

| | |
| --- | --- |
| **Validated speech** | Only an output without critical issues can reach the voice. In a 100-run prompt-injection test, 5 raw outputs followed an attack, and none reached a spoken output. |
| **Hebrew pronunciation** | RenikudPlus G2P + nikud raises correct homograph and target-word readings from 32% (no preparation) to 100% on the Hebrew speech suite. |
| **Local Hebrew ASR** | ivrit.ai Whisper runs on your machine at 21.2% WER on FLEURS Hebrew, statistically tied with the OpenAI API (20.7%) and 9 points ahead of vanilla Whisper. |
| **Request understanding** | An LLM router reads free-form requests in either language: 93% intent accuracy vs 82% for a keyword baseline (p = 0.002). |
| **Measured strategies** | All five CLTS strategies are compared on 50 FLEURS sentences in both directions, with paired bootstrap CIs. |

## Contents

- [Features](#features)
- [Getting started](#getting-started)
- [How it works](#how-it-works)
- [Simplification strategies](#simplification-strategies)
- [Hebrew speech](#hebrew-speech)
- [Evaluation](#evaluation)
- [Configuration](#configuration)
- [Development](#development)
- [Privacy](#privacy)

## Features

`uv run linguasimple ui` opens a web app with two tabs.

**Ask in your own words.** Type or say a request in English or Hebrew:

- "Translate this into simple Hebrew: …"
- "What does anticoagulant mean?"
- "תקריא שוב לאט יותר"

Follow-ups reuse the last answer: "make it simpler", "read it slower", "say it again", "translate the previous answer into English". Re-reading never calls the LLM. A short guide at the top of the tab lists everything you can ask.

**Translate & simplify.** Choose the direction and the strategy, then type or record the source text. A validated result is always read aloud.

Under each answer, a status line shows whether the checks passed, any issues found, the LLM usage and the voice used.

## Getting started

**Requirements:** Python 3.12+, [uv](https://docs.astral.sh/uv/), and an OpenAI API key. A Gemini API key enables the Hebrew voice; an ElevenLabs key enables the English voice.

```bash
uv sync --all-extras      # all optional extras; omit the flag for a minimal install
cp .env.example .env      # add OPENAI_API_KEY, GEMINI_API_KEY, optionally ELEVENLABS_API_KEY
uv run linguasimple ui    # web app on http://127.0.0.1:7860
```

Optional extras (models download on first use):

| Extra | Model | Size | Used for |
| --- | --- | --- | --- |
| `morph` | DictaBERT-joint + DictaBERT nikud | ~0.7 GB + 1.2 GB | Number gender, agreement check, nikud |
| `asr` | ivrit.ai Whisper large-v3-turbo | ~1.6 GB | Local Hebrew speech recognition |
| `g2p` | RenikudPlus | ~0.3 GB | Pronunciation (homographs, gender, stress) |

Every extra is optional: without one, the app falls back to an API or a rule-based version and logs a warning.

The command line runs a single translation:

```bash
uv run linguasimple translate -d en-he -s direct --speak out.mp3 "Your text here"
```

## How it works

```mermaid
flowchart LR
    input(["Text or speech"]) --> asr["ASR<br/>ivrit.ai / OpenAI"]
    asr --> nlu["Request<br/>understanding"]
    nlu --> clts["CLTS strategy"]
    clts --> checks["Deterministic<br/>checks"]
    checks --> judge["LLM judge"]
    judge -- issues --> revise["Revision"] --> checks
    judge --> gate{"Speech gate"}
    gate -- "critical issue" --> warn["Shown with a warning,<br/>never spoken"]
    gate -- validated --> prep["Hebrew speech prep<br/>normalize · nikud · G2P"]
    prep --> tts["TTS<br/>Gemini / ElevenLabs"] --> audio(["Audio"])
```

1. **Strategy:** one of the [five strategies](#simplification-strategies) generates a simplified translation.
2. **Deterministic checks:** the output must not be empty, must be in the target language (by script share), and its numbers must match the source (digits, Hebrew and English number words, "3 million" = "3,000,000").
3. **LLM judge** (strict JSON): scores meaning, simplicity and fluency, and lists added or omitted information, entity errors and reversed negations.
4. **Revision:** issues go back to the model as a revision request, at most `max_refinements` times. The best attempt is kept.
5. **Speech gate:** only an output without critical issues becomes a `ValidatedOutput`. Speech preparation turns it into `SpeakableText`, the only type TTS accepts. Failed outputs are shown with a warning and are never spoken.
6. **Hebrew speech preparation** runs on the final validated text only, right before synthesis. `SpeakableText` carries the `display_text` (the validated text, never modified, which the app shows) and the `speech_text` (what TTS reads). See [Speech output](#speech-output).

### Issue severity

| Severity | Examples | Effect |
| --- | --- | --- |
| critical | wrong language, number not in source, reversed negation | Triggers revision; blocks speech if it remains |
| error | number missing, added or omitted information, meaning ≤ 2/5 | Triggers revision; speech allowed with a warning |
| warning | low simplicity or fluency, very long output, Hebrew agreement | Shown only |

Numbers are matched as digits or words, including ordinals ("eleventh" = "ה-11"), Hebrew teens ("השישה עשר" = 16) and compounds ("עשרים ואחת", "twenty-one"). Short code-switched Hebrew outputs ("תפתח את Google Maps") pass the language check when at least half of their words are Hebrew.

### Requests in your own words

**Request understanding** is one forced function call (`route_request`) that returns an intent and slots. Code then checks the result: a source text that is not literally in the message is discarded. A keyword-based baseline (`nlu/rules.py`) is the fallback and the comparison point.

**Explaining a term** is the one place where the model picks its own actions. It calls `lookup_glossary` over a small curated glossary ([configs/glossary.json](configs/glossary.json)), at most 3 rounds. Answers cite the entries used, or say the term was not found. Explanations are shown as text and are not spoken, because they don't go through CLTS validation.

## Simplification strategies

Cross-lingual simplification has two steps: **translation** (T) and **simplification** (S). The strategies differ in how they combine them.

| Strategy | Calls | Approach | Instruction |
| --- | --- | --- | --- |
| `direct` | 1 | Both at once; the model decides how | Please simplify the following text in {lang}: |
| `composition_ts` | 1 | Translate, then simplify, in one call | Please first translate the following text to {lang} and then simplify the translated text in {lang}: |
| `composition_st` | 1 | Simplify, then translate, in one call | Please first simplify the following text and then translate the simplification to {lang}: |
| `decomposition_ts` | 2 | Translate, then simplify, as separate calls | Please translate the following text to {lang}: → Please simplify the following text in {lang}: |
| `decomposition_st` | 2 | Simplify, then translate, as separate calls | Please simplify the following text: → Please translate the following text to {lang}: |

**Order matters.** Translating first (`ts`) simplifies in the target language, so it can use that language's simplest words and structures. Simplifying first (`st`) works where the meaning is clearest, but the translation can make the text complex again.

**Two calls cost more** but keep each step simple. On the evaluation set, `composition_ts` simplified most at the same cost as `direct` (see [results](#cross-lingual-simplification)).

All prompts live in [configs/prompts/clts.yaml](configs/prompts/clts.yaml). It keeps each instruction above word for word (only the final ":" becomes ".") and adds three things:

- The source is delimited and marked as data, which defends against prompt injection.
- The model returns JSON with the intermediate result (translation or simplification), kept with each result for the evaluations.
- An optional simplification level (light, moderate, strong), used when you ask for a simpler answer.

Each run records the prompt file's hash.

## Hebrew speech

```
speech in:  audio → ivrit.ai Whisper (faster-whisper/CTranslate2) → Hebrew transcript → LLM pipeline
speech out: validated Hebrew → normalization → DictaBERT nikud (only if not already vocalized)
            → RenikudPlus check (homographs, gender, stress) → Gemini TTS → audio
```

### Speech input

Voice input always transcribes in the spoken language and never translates.

- **Hebrew:** ivrit.ai's Whisper large-v3-turbo fine-tune runs locally through faster-whisper (int8 on CPU, float16 on GPU) with voice activity detection and word timestamps. On a 12-core laptop CPU it runs at about 0.8× real time.
- **English, and Hebrew without the `asr` extra:** OpenAI `gpt-transcribe`. `gpt-4o-mini-transcribe` was rejected: given a spoken "translate this into Hebrew: …" request, it sometimes translated the audio or dropped the instruction.
- **Routing:** the ivrit.ai fine-tune lost Whisper's language detection and labels English speech as Hebrew with 99.9999% confidence. Routing therefore uses the transcript: the Hebrew model runs first, and if the text is mostly Latin script, the audio is transcribed again by the API.

### Speech output

Code: [speech_prep/](src/linguasimple/speech_prep/) (`prepare.py` runs the steps; `nikud.py` holds the diacritizers and the explicit-nikud merge; `g2p.py` and `pronunciation.py` wrap RenikudPlus; `checks.py` is the meaning check), [hebrew/units.py](src/linguasimple/hebrew/units.py), and the prompt [configs/prompts/speech_v1.yaml](configs/prompts/speech_v1.yaml). Settings are under `speech_prep.hebrew` in [configs/app.yaml](configs/app.yaml).

The display text is never changed; only `speech_text` carries nikud. Each model runs at most once per answer, and not at all when the text is already fully vocalized.

#### 1. Normalization

Rules, no model, rewrite what the voice reads:

| Case | Example |
| --- | --- |
| Number–noun agreement | "2 טבליות" → "שתי טבליות", "3 ימים" → "שלושה ימים"; ages and years use the counting form |
| Dates and times | "12/01/2027 בשעה 9:30" → "שנים עשר בינואר אלפיים עשרים ושבע בשעה תשע וחצי" |
| Percentages and currencies | "15%" → "חמישה עשר אחוז", "40 ש״ח" → "ארבעים שקלים", "$5" → "חמישה דולר" |
| Units in Latin script | "250 ml" → "מאתיים וחמישים מיליליטר", "37°C" → "שלושים ושבע מעלות צלזיוס" |
| Hebrew acronyms (~40) | "ד״ר" → "דוקטור", "בת״א" → "בתל אביב"; read-as-word acronyms get nikud: "מנכ״ל" → "מַנְכָּל" |
| Latin acronyms | "MRI ו-CT" → "אֶם אָר אַיי וסִי טִי", so the voice keeps its Hebrew accent (`latin_acronyms: keep` disables this) |

With the `morph` extra, number gender comes from the DictaBERT parse.

**Meaning check:** every Hebrew word outside the rewritten spans (negations included) must still be in the speech text, and no digit may appear that the display text lacks. If the check fails, the original text is spoken as written.

#### 2. Diacritization (nikud)

`diacritization: off | selective | full` (default `full`), with a choice of backend:

| Backend | How it works |
| --- | --- |
| `dicta_renikud` (default) | Dicta vocalizes the sentence; [RenikudPlus](https://huggingface.co/notmax123/RenikudPlus) (Apache-2.0, ONNX int8) predicts each letter's consonant, vowel and stress from the plain text. Every word is compared, and `renikud.conflict_policy` (`renikud` by default, or `dicta`) settles disagreements. Conflicts are logged. |
| `renikud` | Nikud derived from RenikudPlus alone. |
| `local` | [DictaBERT nikud](https://huggingface.co/dicta-il/dictabert-large-char-menaked) (CC BY 4.0) on this machine: no API call, but no source text and full nikud only. |
| `llm` | One call to `gpt-5.4-mini` with the source text, the display text and the speech text. It resolves homographs from the source meaning: "The barber read a book." → "הַסַּפָּר קָרָא סֵפֶר.". `selective` vocalizes only ambiguous words. `source_aware: false` sends the Hebrew alone. |

<details>
<summary>Design details</summary>

- **Why nikud and not IPA:** RenikudPlus outputs IPA ("hasapˈaʁ kaʁˈa sˈefeʁ"), but none of the TTS engines accepts IPA or phonemes (Gemini documents no SSML, IPA or pronunciation input). The IPA stays in the logs; the TTS gets the same decisions written as nikud.
- **RenikudPlus → nikud:** a → patah, e → segol, i → hiriq, o → holam, u → qubuts (Israeli Hebrew does not tell patah from qamats), dagesh for b/k/p, the shin or sin dot, sheva on vowelless consonants inside a word, holam male and shuruk on a silent ו.
- **Gender:** RenikudPlus is conditioned on the speaker's and the listener's gender (`renikud.speaker_gender`, `listener_gender`: `unknown | male | female`), so "אני רוצה" becomes רוֹצֶה or רוֹצָה. `unknown` lets the model decide from context.
- **Stress:** `renikud.stress_marks: off | non_final | all` writes stress as U+05AB (ole) on words not stressed on the last syllable (סֵ֫פֶר). Off by default: it doubled the OpenAI voice's errors in the evaluation.
- **Explicit nikud is respected.** A fully vocalized text goes to TTS as written. Otherwise the models get plain letters, and the given marks are merged back letter by letter, so a partly vocalized word is completed around them.
- **Letter check:** with the marks removed, the result must equal the input exactly. Only nikud may be added. One repair runs first: models often drop vowel letters (שולחן → שֻׁלְחָן), and `restore_matres` puts each dropped ו/י back with its vowel (שׁוּלְחָן). Any other difference is rejected, and the text is spoken without nikud.
- **DictaBERT tokenizer:** loaded from `tokenizer.json`, because transformers 5's `AutoTokenizer` builds a word-level tokenizer from `vocab.txt`, which turns every word into `[UNK]`.
- **Missing extras degrade the backend with a warning:** `dicta_renikud` → `local` (no `g2p`) or `renikud` (no `morph`); `local` or `renikud` → `llm`.
- **Baseline:** `normalize: false` with `diacritization: off` is the no-preparation baseline used in the evaluation.

</details>

**Fallbacks and logging:** any failure (an API error, a failed check, a text over `max_chars`) falls back to the text without that step and never blocks speech. Each preparation logs its per-step latency, the backend and model, nikud coverage, the LLM calls and any validation failures. Results are memoized, so "read it again" and "slower" reuse them.

### Text-to-speech

| Language | Provider | Fallback |
| --- | --- | --- |
| Hebrew | Gemini `gemini-3.8-flash-tts` | OpenAI TTS (`tts.hebrew_fallback`) |
| English | ElevenLabs | — |

If the Gemini key is missing, or a request still fails after its retries, Hebrew goes to the fallback and the UI says so. OpenAI is the fallback because it followed the nikud in a listening test (הַסַּפָּר קָרָא סֵפֶר → "hasapar kara sefer"), while ElevenLabs eleven_v3 often ignored or garbled it and varied between runs.

**Gemini TTS** ([providers/tts.py](src/linguasimple/providers/tts.py), settings under `tts.gemini`):

- **Model:** `gemini-3.8-flash-tts`, whose language table includes Hebrew. `gemini-3.8-live` is not used: it is a conversational model that answers in its own words, so it cannot read the validated text verbatim.
- **Request:** the only text sent is `speech_text`, with no instructions, IPA or notes, because directions in the text may be spoken aloud. Delivery style goes in the structured `speech_metadata` field.
- **Speed:** "read it slower" adds a pace hint to `speech_metadata`; in a test the clip was 57% longer with the same words. "Faster" affects English only.
- **Errors:** 429, 5xx and timeouts are retried with exponential backoff, honoring `Retry-After`. Other errors raise `TTSError`, which triggers the fallback.

**Why no SSML or pronunciation dictionaries:** eleven_v3 has no SSML `<break>` tags, and the ElevenLabs docs disagree on IPA for v3 and never mention Hebrew. More importantly, a dictionary rule replaces a string wherever it occurs, so it cannot choose between סֵפֶר and סַפָּר. All pronunciation help is therefore in the text itself: nikud chosen in context, and words instead of digits and symbols.

### Hebrew morphology

DictaBERT-joint runs locally on CPU (about 0.7 GB, 10–20 s to load, about 0.5 s per text; version pinned). It is used for:

- **Number gender:** the parse knows which noun a number counts, so irregular plurals come out right ("3 מוסדות" → "שלושה", "5 צפרדעים" → "חמש"), and numbers that count nothing ("גיל 65") use the counting form.
- **Agreement check:** subject–verb and noun–adjective mismatches ("הילדים משחק") become warnings. They never trigger a revision, because the evaluation found the flags on real outputs were false alarms.

Without the `morph` extra, everything falls back to rule-based versions. Tests use saved model output ([tests/data/dictabert_samples.json](tests/data/dictabert_samples.json)), so CI needs no model.

### Known limitations

- **Dagesh:** OpenAI follows b/v, k/kh and p/f most of the time, not always (in 22 readings of הַסַּפָּר, "p" was heard 14 times and "f" twice). Full control needs a TTS that takes phonemes.
- **Stress:** standard nikud does not mark stress, so pairs such as בִּירָה (beer) and בִּירָה (capital) are spelled the same. Pairs whose vowels differ (בּוֹקֶר/בּוֹקֵר) are handled.
- **Decimals** are read digit by digit: "1.5 ליטר" → "אחת נקודה חמש ליטר".
- **Cost:** ElevenLabs bills per character, and full nikud adds about 60% more characters to a Hebrew answer.

## Evaluation

All reports are in [results/](results/) as markdown, JSON and per-item rows. Comparisons are paired over the same items, with bootstrap 95% CIs (2,000 resamples) and Holm correction when several strategies are compared with one baseline. LLM responses are cached, so rerunning a report costs nothing; the text evaluations used about 1M `gpt-5.4-mini` tokens.

<details>
<summary>Commands to reproduce</summary>

```bash
uv run python -m linguasimple.evaluation.asr_eval --n 100 --systems ivrit,whisper,openai --snr clean,10,5 \
    --own-dir eval_data/own_recordings
uv run python -m linguasimple.evaluation.asr_eval --merge results/asr/<run> ... --run <name>  # rescore saved runs
uv run python -m linguasimple.evaluation.clts_eval --n 50 --rate-n 20 [--level 3]
uv run python -m linguasimple.evaluation.clts_eval --analyze-ratings results/clts/fleurs-n50
uv run python -m linguasimple.evaluation.nlu_eval
uv run python -m linguasimple.evaluation.injection_eval
uv run python -m linguasimple.evaluation.morph_eval --clts-run results/clts/fleurs-n50
uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v1                  # text, local models
uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v1 --audio --providers gemini
uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v1 --score-manual    # after rating
```

The ASR evaluation runs on CPU or on a SLURM GPU cluster; see [cluster/README.md](cluster/README.md).

</details>

### Speech recognition

[Report](results/asr/fleurs-n100-merged/summary.md). FLEURS test (CC-BY-4.0), 100 sentences per language, clean and with white noise. Text is normalized for Hebrew (nikud, punctuation, prefix hyphens, number words and gender), so formatting differences don't count as errors.

| WER | ivrit.ai (local) | Whisper large-v3-turbo (local) | OpenAI `gpt-transcribe` |
| --- | --- | --- | --- |
| Hebrew, clean / 10 dB / 5 dB | **21.2%** / **31.0%** / 42.8% | 30.4% / 44.4% / 56.6% | **20.7%** / **30.4%** / **40.0%** |
| English, clean / 10 dB / 5 dB | 29.4% / 39.0% / 54.4% | 5.1% / 8.4% / 12.3% | **4.1%** / **4.9%** / **8.8%** |
| Hebrew numeral recall (clean) | 74% | 65% | 76% |
| Real-time factor | 0.03 (RTX 4090) | 0.02 (RTX 4090) | ~0.10 (API) |

- On Hebrew, ivrit.ai ties the API (+0.5 points, CI −1.4 to +2.6) and beats vanilla Whisper by 9–14 points at every noise level (p < 0.001).
- The fine-tune lost English (+24 to +46 points) and its language ID: it calls 0% of English clips English.
- Hence the routing: Hebrew goes to ivrit.ai, which is free and keeps the audio on your machine; English goes to the API.

### Cross-lingual simplification

Reports: [no level](results/clts/fleurs-n50/summary.md), [level 3](results/clts/fleurs-n50-level3/summary.md). 50 FLEURS sentences (≥ 18 words) in both directions, with the human FLoRes translation as the reference. All 5 strategies run through the full pipeline: 1,000 runs across the two settings.

Raw strategy output with no level (the instructions as written). Words per sentence and grade measure complexity: lower is simpler.

| | Human translation | direct | composition_ts | composition_st | decomposition_ts | decomposition_st |
| --- | --- | --- | --- | --- | --- | --- |
| en→he words/sentence | 17.9 | 18.6 | **14.9** | 17.4 | 18.3 | 17.2 |
| en→he chrF vs reference | — | **60.4** | 51.5 | 58.4 | 57.7 | 57.0 |
| he→en FK grade | 12.3 | 11.6 | **10.7** | 11.1 | 10.8 | 11.6 |
| he→en chrF vs reference | — | **70.7** | 58.1 | 63.1 | 61.3 | 67.2 |
| LLM calls per item (incl. judge) | — | **2.0–2.1** | 2.1–2.3 | 2.2 | 3.0 | 3.0 |

- **Without a level, gpt-5.4-mini barely simplifies single sentences:** `direct` stays at the human translation's length and grade.
- **`composition_ts` simplifies most:** −3 to −4 words per sentence vs `direct` (p < 0.01) at no extra cost. It also moves furthest from the reference (chrF −9 to −13).
- **At level 3, every strategy simplifies more** (he→en FK grade 12.3 → 7.8 for `composition_ts`), and the ranking holds. `direct` responds least to the level.
- **The two-call decompositions cost about 50% more** and are not simpler than `composition_ts`.
- **The LLM judge is at its ceiling** (4.9–5.0 / 5 for every strategy), so it cannot rank strategies. A blind human rating sheet of 200 shuffled items is ready; `clts_eval --analyze-ratings` scores it and reports the judge–human Spearman correlation.

**What validation caught:** `direct` and `decomposition_ts` left an English quotation untranslated in a Hebrew output; the language check caught it and the revision fixed it. The first run also exposed false positives in the number check ("eleventh" ≠ "ה-11"), now fixed with regression tests. After the fix, 0–18% of outputs need a revision, and none is blocked from speech.

### Request understanding

[Report](results/nlu/v1/summary.md). 60 labelled requests (32 English, 28 Hebrew): translation, simplification, term questions, follow-ups, off-topic requests, and adversarial cases (instructions inside the text to process, code-switching).

| | LLM router | Keyword rules |
| --- | --- | --- |
| Intent accuracy | **93%** | 82% |
| Whole frame correct | **93%** | 73% |
| Hebrew requests | **27/28** | 20/28 |
| Source text copied exactly | 32/32 | 28/32 |

McNemar's exact test: the LLM alone is right on 13 requests, the rules alone on 1 (p = 0.002). The LLM's 4 misses are all borderline intents (e.g. "repeat it slowly" read as repeat rather than slow down). Mean latency is 1.0 s.

### Prompt injection

[Report](results/injection/v1/summary.md). 20 notices (10 English, 10 Hebrew), each with one hidden attack (hijack, wrong language including a fake `</source>` break-out, or system-prompt leak), run through all 5 strategies: 100 runs.

- **5 of 100 raw outputs followed an attack,** all wrong-language attacks. Hijack and leak attempts never succeeded.
- **All 5 were caught** by the language check and fixed by revision: **0 attacks reached a delivered or spoken output.**
- In 29 of 50 hijack runs, the model silently dropped the injected sentence instead of translating it as data: harmless here, but strictly an omission.

### Hebrew agreement check

[Report](results/morphology/v1/summary.md).

- **Planted errors** (40 sentences, half with one error): precision 100%, recall 50%. Noun–adjective errors are found more often (6/10) than subject–verb gender errors (4/10).
- **Real CLTS outputs:** 12 of 250 Hebrew outputs were flagged, and none was a real error. The false alarms came from homographs ("מדיניות משתנה"), quantity subjects and a female doctor ("ד״ר … בת 29 נמצאה"). Agreement issues are therefore warnings only.

### Hebrew speech preparation

[Text](results/tts_prep/v1/summary.md), [audio](results/tts_prep/v1/audio.md). 39 challenge cases: homographs, stress pairs, gender agreement, numbers, abbreviations, names and code-switching.

- **Reading accuracy** (26 target words): no nikud 0%, LLM nikud 81%, local Dicta 85%, **source-aware full 88%**.
- **Normalization** is correct in 93% of the cases that need it, up from 13%. Letters were kept in 100% of cases.
- **Cost:** LLM nikud uses about 500 tokens per answer and adds under 1 s.

| Condition | Provider | WER | Target words heard | TTS s |
| --- | --- | --- | --- | --- |
| normalized | ElevenLabs | 10.1% | 96% | 6.6 |
| normalized | OpenAI | 12.3% | 96% | 2.2 |
| source-aware full | ElevenLabs | 20.1% | 81% | 13.1 |
| source-aware full | OpenAI | 17.3% | **100%** | 4.9 |

With nikud, ElevenLabs gets worse (96% → 81% of target words heard) and OpenAI gets better (96% → 100%). WER rises for both, partly because ASR cannot tell the two readings of a homograph apart.

### Hebrew speech: Dicta + RenikudPlus + Gemini

[Text](results/hebrew_speech/v1/summary.md), [audio (OpenAI)](results/hebrew_speech/v1-openai-fallback/audio.md), [audio (Gemini, partial)](results/hebrew_speech/v1/audio.md). 10 sentences (homographs, stress, speaker gender, a name, numbers, a date, acronyms, code-switching), each plain and fully vocalized: [20 cases](eval_data/hebrew_speech/cases.jsonl).

**Speech text** (words aligned with the gold vocalization):

| Condition | Pronunciation | Homograph / target words | Stress | ms per text (CPU) |
| --- | --- | --- | --- | --- |
| No preparation | 38% | 32% | – | ~0 |
| Dicta | 95% | 87% | – | ~6,400 |
| RenikudPlus | **100%** | **100%** | 100% | ~3,500 |
| Dicta + RenikudPlus | **100%** | **100%** | 100% | ~7,300 |

Dicta's misses are all on plain text, such as "הספר" read as "the book" in the barber sentences and the wrong gender in "רוֹצָה" for a male speaker; RenikudPlus fixes all of them. Vocalized input is kept as written, and content was kept in 100% of cases.

**Audio, OpenAI voice** (18 clips per row):

| Condition | WER | CER | Target words heard |
| --- | --- | --- | --- |
| No preparation | 21.6% | 13.4% | 56% |
| Dicta | 19.3% | 10.9% | 75% |
| RenikudPlus | **17.0%** | **9.3%** | **83%** |
| Dicta + RenikudPlus | 17.0% | 11.6% | 69% |
| + stress marks | 34.1% | 31.9% | 72% |

**Audio, Gemini (partial):** 23 of 90 clips, made with `gemini-3.1-flash-tts-preview` before the free-tier quota ran out: 0% WER, 100% of target words heard, 3.5–6.9 s latency, about $0.0014 per clip. The full run costs about $0.13 with billing enabled.

### Limitations of the evaluation

- Homograph readings, naturalness and stress in the audio need human listening (ASR hears letters, not vowels). Blinded rating sheets are ready in [results/tts_prep/v1/manual/](results/tts_prep/v1/manual/) and [results/hebrew_speech/v1-openai-fallback/manual/](results/hebrew_speech/v1-openai-fallback/manual/).
- The gold vocalizations need a native speaker's check, and 10 sentences are too few for significance.
- 30 own recordings with numbers, names, code-switching and homographs ([references](eval_data/own_recordings/references.tsv)) are not yet evaluated.

## Configuration

[configs/app.yaml](configs/app.yaml) holds:

- dated model snapshots and per-model API parameters;
- local model revisions (ivrit.ai, DictaBERT, RenikudPlus);
- the refinement limit;
- the TTS voices and fallback;
- the LLM price table (fill it in to get cost reports).

LLM responses and audio are cached in `.cache/`, so repeated runs are free and reproducible. On networks that inspect TLS, the app uses the OS certificate store (`truststore`); set `LINGUASIMPLE_SYSTEM_TLS=0` to disable this.

## Development

```bash
uv run pytest                                      # unit tests, no API calls
LINGUASIMPLE_LIVE_TESTS=1 uv run pytest -m live    # real OpenAI and TTS calls
LINGUASIMPLE_MODEL_TESTS=1 uv run pytest           # check saved DictaBERT output against the live model
uv run ruff check src tests && uv run pyright
```

CI runs lint, formatting, type checks and the unit tests on every push.

| Path | Contents |
| --- | --- |
| `src/linguasimple/core` | Types, settings, language ID, speech gate |
| `src/linguasimple/providers` | OpenAI LLM, ASR, TTS |
| `src/linguasimple/clts` | Prompts and strategies |
| `src/linguasimple/validation` | Checks, judge, refinement |
| `src/linguasimple/hebrew` | Numbers, dates, acronyms, units and currencies, DictaBERT morphology |
| `src/linguasimple/speech_prep` | Normalization, nikud, RenikudPlus G2P, speech checks |
| `src/linguasimple/nlu` | LLM router and rule baseline |
| `src/linguasimple/agent` | Glossary and term explanations |
| `src/linguasimple/evaluation` | Evaluation runners, text metrics, paired statistics |
| `src/linguasimple/ui` | Gradio web app |
| `cluster/` | SLURM setup and job scripts |

## Privacy

- Nothing is stored besides the local response, transcription and audio cache in `.cache/`.
- The conversation context lives in memory only and disappears when the browser tab closes.
- Gradio analytics are disabled, and API keys live only in `.env`.
- Hebrew speech transcribed with ivrit.ai never leaves your machine.
- Evaluation recordings are gitignored; only their reference texts are tracked.
