# LinguaSimple

LinguaSimple simplifies a text across English and Hebrew (en→he, he→en) and reads the result aloud. It implements the five cross-lingual text simplification (CLTS) strategies from my MSc thesis. Every output is validated before it can be spoken.

> Status: complete (5 days). Text and voice input (ivrit.ai for Hebrew), both UI modes, validation, the speech gate, Hebrew speech preparation, DictaBERT morphology and TTS work, and every component is evaluated; see [Evaluation results](#evaluation-results). The blind human rating of the CLTS strategies is still being filled in.

## Two ways to use it

- **Mode B (natural language)**: type or say a request such as "Translate this into simple Hebrew: …", "תקריא שוב לאט יותר" or "What does anticoagulant mean?". Follow-ups ("make it simpler", "read it slower", "say it again", "translate the previous answer into English") reuse the last answer. Re-reading never calls the LLM.
- **Mode A (structured)**: choose direction, strategy, simplification level and form of address yourself; type or record the source text.
- **Research results**: the evaluation reports below, rendered in the app.
- **Real-time voice (LiveKit)**: a spoken conversation with turn-taking and interruptions; see below.

## Real-time voice conversation (LiveKit)

```bash
uv sync --all-extras                 # includes the voice extra (LiveKit Agents)
uv run linguasimple voice console    # talk through this computer's mic and speakers; no server
uv run linguasimple voice dev        # join rooms on a LiveKit server (set LIVEKIT_* in .env)
```

On Windows, the runner exports the Windows trusted root certificates to `.cache/tls/` and sets `SSL_CERT_FILE` to that file. LiveKit's Rust SDK reads only that variable, and otherwise falls back to certifi, which fails behind TLS-inspecting networks with "invalid peer certificate: UnknownIssuer".

For `dev`, use a LiveKit Cloud project or a local `livekit-server --dev`. Then join a room from the [Agents Playground](https://agents-playground.livekit.io) or any LiveKit client. The agent takes about a minute to start, because it loads DictaBERT and ivrit.ai before the first call.

What each part does:
- **Audio, turns and interruptions:** LiveKit Agents handles the audio transport. Silero VAD detects the end of each turn, and you can interrupt the agent while it speaks.
- **Speech recognition:** the same router as the web app. Hebrew goes to ivrit.ai on your machine, English to the OpenAI API.
- **Replies:** there is no free-form chat model. The agent's `llm_node` runs Mode B: NLU → CLTS strategy → checks → judge → refinement. All follow-ups work by voice: "תקריא שוב לאט יותר", "make it simpler", "translate the previous answer into English".
- **Speech gate:** only validated output, after Hebrew speech preparation, is spoken; otherwise the agent speaks only fixed app messages. A blocked result is posted to the room chat with a spoken notice. Term explanations also go to the chat and are not read aloud, as in the web app.
- **TTS:** ElevenLabs `eleven_v3` with the configured voice, streamed (OpenAI TTS without an ElevenLabs key). "Slower" and "faster" change the voice's speed.
- **Typed messages:** messages typed in the room chat go through the same path.

The wiring is in [src/linguasimple/voice/agent.py](src/linguasimple/voice/agent.py); the speak-or-chat rules are in [src/linguasimple/voice/replies.py](src/linguasimple/voice/replies.py). `linguasimple voice` uses LiveKit's Python runner; LiveKit now recommends its `lk` CLI, and `uv run -m livekit.agents` works too.

## Quick start

```bash
uv sync --all-extras          # morph: DictaBERT (~0.7 GB); asr: ivrit.ai Whisper (~1.6 GB). Both optional
cp .env.example .env          # add OPENAI_API_KEY (and optionally ELEVENLABS_API_KEY)
uv run linguasimple ui        # Gradio app on http://127.0.0.1:7860
uv run linguasimple translate -d en-he -s direct --speak out.mp3 "Your text here"
```

## How a request flows

1. **Strategy** generates a simplified translation.
2. **Deterministic checks**: the output is not empty, it is in the target language (by script share), and its numbers match the source (digits, Hebrew/English number words, "3 million" = "3,000,000").
3. **LLM judge** (strict JSON) scores meaning, simplicity and fluency, and lists added or omitted information, entity errors and reversed negations.
4. **Refinement**: issues go back to the model as a revision request, at most `max_refinements` times. The best attempt is kept.
5. **Speech gate**: only an output without critical issues becomes a `ValidatedOutput`. Speech preparation turns it into `SpeakableText`, the only type TTS accepts. Failed outputs are shown with a warning and are never spoken.
6. **Hebrew speech preparation** rewrites what the voice reads (the displayed text keeps its digits):
   - numbers agree with the counted noun: "2 טבליות" → "שתי טבליות", "3 ימים" → "שלושה ימים"; ages and years use the counting form;
   - dates and times: "12/01/2027 בשעה 9:30" → "שנים עשר בינואר אלפיים עשרים ושבע בשעה תשע וחצי";
   - percentages and shekels: "שני אחוז", "מאה ועשרים שקלים";
   - about 40 acronyms: "ד״ר" → "דוקטור", "בת״א" → "בתל אביב".

**Hebrew morphology (DictaBERT-joint)** runs locally on CPU. It downloads about 0.7 GB once, loads in about 10–20 s, and takes about 0.5 s per text. The model version is pinned in `configs/app.yaml`. It is used for three things:
- **Number gender** comes from the parse rather than word endings. The parse knows which noun a number counts, so irregular plurals come out right ("3 מוסדות" → "שלושה", "5 צפרדעים" → "חמש"), and numbers that count nothing ("גיל 65", "בשנת 2024") use the counting form.
- **Agreement check:** subject–verb and noun–adjective gender/number mismatches in Hebrew outputs ("הילדים משחק") become `warning` issues. They are shown but never trigger a revision: the evaluation below found that on real outputs the flags were false alarms. Coordinated subjects and coordinated nouns sharing an adjective are skipped.
- **Research panel:** Hebrew simplicity features (sentence length, dependency depth, lemma diversity) and named entities.

Without the `morph` extra, or with `hebrew.morphology: off`, everything falls back to the rule-based versions. Tests use saved model output ([tests/data/dictabert_samples.json](tests/data/dictabert_samples.json)), so CI needs no model. `LINGUASIMPLE_MODEL_TESTS=1` checks that output against the live model.

**Known TTS limit:** ElevenLabs follows Hebrew vowel marks but ignores the dagesh, so nikud cannot turn "לספר" into "lasapar" (it says "lasafar"). Homographs such as ספר (book / barber) are still open.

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

**Mode B understanding** is one forced function call (`route_request`) that returns an intent and slots. Code then checks the result: a source text that is not literally in the message is discarded. A keyword-based baseline (`nlu/rules.py`) is the fallback and the comparison point.

**Explaining a term** is the one place where the model picks its own actions. It calls `lookup_glossary` over a small curated glossary ([configs/glossary.json](configs/glossary.json)), at most 3 rounds. Answers cite the entries used, or say the term was not found. Explanations are shown as text and are not spoken, because they don't go through CLTS validation.

| Severity | Examples | Effect |
| --- | --- | --- |
| critical | wrong language, number not in source, reversed negation | triggers revision; blocks speech if it remains |
| error | number missing, added or omitted information, meaning ≤ 2/5 | triggers revision; speech allowed with a warning |

Numbers are matched as digits or words, including ordinals ("eleventh" = "ה-11"), Hebrew teens ("השישה עשר" = 16) and compounds ("עשרים ואחת", "twenty-one").
| warning | low simplicity or fluency, very long output, Hebrew agreement | shown only |

## Strategies

| Strategy | Calls | Thesis instruction |
| --- | --- | --- |
| `direct` | 1 | Please simplify the following text in {lang}: |
| `composition_ts` | 1 | Please first translate the following text to {lang} and then simplify the translated text in {lang}: |
| `composition_st` | 1 | Please first simplify the following text and then translate the simplification to {lang}: |
| `decomposition_ts` | 2 | Please translate the following text to {lang}: → Please simplify the following text in {lang}: |
| `decomposition_st` | 2 | Please simplify the following text: → Please translate the following text to {lang}: |

There is one prompt set, [configs/prompts/thesis.yaml](configs/prompts/thesis.yaml). It keeps each thesis instruction word for word (only the final ":" becomes ".") and adds three things:
- The source is delimited and marked as data, which defends against prompt injection.
- The model returns JSON with the intermediate task results (translation or simplification), shown in the research panel.
- There are options for a simplification level and a Hebrew form of address.

Each run records the prompt file's hash.

## Evaluation results

Every report lives in [results/](results/) (markdown + JSON + per-item rows) and is shown in the app's **Research results** tab. All comparisons are paired over the same items, with bootstrap 95% CIs (2000 resamples) and Holm correction when several strategies are compared with one baseline. LLM responses are cached, so rerunning a report costs nothing. The Day 5 text evaluations used about 1M `gpt-5.4-mini` tokens.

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

**Raw strategy output, no level (the thesis setting).** Words per sentence and grade are complexity measures: lower is simpler.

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

### Mode B understanding ([report](results/nlu/v1/summary.md))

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

### Not evaluated yet

- Your own recordings: 30 sentences with numbers, names, code-switching and homographs ([references](eval_data/own_recordings/references.tsv)).
- The TTS pronunciation of homographs (ספר).

## Configuration

[configs/app.yaml](configs/app.yaml) pins dated model snapshots and per-model API parameters, the refinement limit, the TTS voice (one voice for both languages) and the LLM price table (fill it to get cost reports). LLM responses and audio are cached in `.cache/` so repeated runs are free and reproducible.

On networks that inspect TLS, the app uses the OS certificate store (`truststore`). Set `LINGUASIMPLE_SYSTEM_TLS=0` to disable this.

## Development

```bash
uv run pytest                                  # unit tests, no API calls
LINGUASIMPLE_LIVE_TESTS=1 uv run pytest -m live   # real OpenAI/TTS calls
uv run ruff check src tests && uv run pyright
```

Layout: `src/linguasimple/` has `core` (types, settings, language ID, speech gate), `providers` (OpenAI LLM, ASR, TTS), `clts` (prompts, strategies), `validation` (checks, judge, refinement), `hebrew` (numbers, dates, acronyms, DictaBERT morphology), `speech_prep`, `nlu` (LLM router, rule baseline), `agent` (glossary, explain-term), `conversation.py` (Mode B sessions), `voice` (LiveKit real-time agent), `evaluation` (ASR, CLTS, NLU, injection and morphology runners, text metrics, paired statistics), `orchestrator.py`, `cli.py` and `ui/`. `cluster/` has the SLURM setup and job scripts.

## Privacy

Nothing is stored besides the local response, transcription and audio cache in `.cache/`. Mode B session context lives in memory only and disappears when the browser tab closes. Gradio analytics are disabled. API keys live only in `.env`. Local models run on your machine, so Hebrew speech transcribed with ivrit.ai never leaves it. Your evaluation recordings are gitignored; only their reference texts are tracked.
