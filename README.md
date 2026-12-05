# LinguaSimple

LinguaSimple simplifies a text across English and Hebrew (en→he, he→en) and reads the result aloud. It implements the five cross-lingual text simplification (CLTS) strategies from my MSc thesis. Every output is validated before it can be spoken.

> Status: Day 4 of 5. Text and voice input (ivrit.ai for Hebrew), both UI modes, validation, the speech gate, Hebrew speech preparation, DictaBERT morphology, TTS and the ASR evaluation harness work. The full evaluation (Day 5) is next.

## Two ways to use it

- **Mode B (natural language)**: type or say a request such as "Translate this into simple Hebrew: …", "תקריא שוב לאט יותר" or "What does anticoagulant mean?". Follow-ups ("make it simpler", "read it slower", "say it again", "translate the previous answer into English") reuse the last answer. Re-reading never calls the LLM.
- **Mode A (structured)**: choose direction, strategy, simplification level and form of address yourself; type or record the source text.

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
- **Agreement check:** subject–verb and noun–adjective gender/number mismatches in Hebrew outputs ("הילדים משחק") become `error` issues. They trigger a revision but never block speech, since the parser can be wrong. Known miss: when the parser attaches a mismatched adjective to the verb ("קנינו ספרים חדשה"), the error is not seen.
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
| warning | low simplicity or fluency, very long output | shown only |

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

## Configuration

[configs/app.yaml](configs/app.yaml) pins dated model snapshots and per-model API parameters, the refinement limit, the TTS voice (one voice for both languages) and the LLM price table (fill it to get cost reports). LLM responses and audio are cached in `.cache/` so repeated runs are free and reproducible.

On networks that inspect TLS, the app uses the OS certificate store (`truststore`). Set `LINGUASIMPLE_SYSTEM_TLS=0` to disable this.

## Development

```bash
uv run pytest                                  # unit tests, no API calls
LINGUASIMPLE_LIVE_TESTS=1 uv run pytest -m live   # real OpenAI/TTS calls
uv run ruff check src tests && uv run pyright
```

Layout: `src/linguasimple/` has `core` (types, settings, language ID, speech gate), `providers` (OpenAI LLM, ASR, TTS), `clts` (prompts, strategies), `validation` (checks, judge, refinement), `hebrew` (numbers, dates, acronyms, DictaBERT morphology), `speech_prep`, `nlu` (LLM router, rule baseline), `agent` (glossary, explain-term), `conversation.py` (Mode B sessions), `evaluation` (ASR metrics, datasets, runner), `orchestrator.py`, `cli.py` and `ui/`. `cluster/` has the SLURM setup and job scripts.

## Privacy

Nothing is stored besides the local response, transcription and audio cache in `.cache/`. Mode B session context lives in memory only and disappears when the browser tab closes. Gradio analytics are disabled. API keys live only in `.env`. Local models run on your machine, so Hebrew speech transcribed with ivrit.ai never leaves it. Your evaluation recordings are gitignored; only their reference texts are tracked.
