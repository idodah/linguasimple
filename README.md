# LinguaSimple

[![CI](https://github.com/idodah/linguasimple/actions/workflows/ci.yml/badge.svg)](https://github.com/idodah/linguasimple/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![uv](https://img.shields.io/badge/packaged%20with-uv-6340ac)
![Ruff](https://img.shields.io/badge/lint-ruff-d7ff64)
![Pyright](https://img.shields.io/badge/types-pyright-2f74c0)

**A Hebrew-first voice assistant for cross-lingual text simplification (English ↔ Hebrew).**

LinguaSimple is a real-time voice agent on LiveKit. You say a text and what you want done with it, and the agent translates it between English and Hebrew, makes it simpler, checks the result and reads it aloud. Every answer is validated before it can be spoken, and Hebrew speech gets context-aware nikud so that the voice reads each word as meant.

| | |
| --- | --- |
| **Validated speech** | Only an answer without critical issues reaches the voice. In a 100-run prompt-injection test, 5 raw outputs followed an attack, and none was spoken. |
| **Hebrew pronunciation** | Dicta + RenikudPlus nikud raises correct homograph and target-word readings from 32% (no preparation) to 100% on the Hebrew speech suite. |
| **Hebrew speech input** | Homophone respelling and Hebrew-style number writing on the transcript: numbers right after a speech round trip go from 3/30 to 24/30 (test). |
| **Request understanding** | An LLM router reads free-form requests in either language: 97% vs 84% for a keyword baseline (p < 0.001). |

## Contents

- [Quick start](#quick-start)
- [Using the agent](#using-the-agent)
- [How it works](#how-it-works)
- [Hebrew challenges](#hebrew-challenges)
- [Hebrew speech](#hebrew-speech)
- [Simplification strategies](#simplification-strategies)
- [Evaluation](#evaluation)
- [Development](#development)
- [Privacy](#privacy)

## Quick start

**Requirements:** Python 3.12+, [uv](https://docs.astral.sh/uv/), an OpenAI API key, a Gemini API key (Hebrew voice), a LiveKit project (Cloud, or a local `livekit-server --dev`), and optionally an ElevenLabs key (English voice).

```bash
uv sync --all-extras              # models download on first use
cp .env.example .env              # add the API keys and LIVEKIT_URL / _API_KEY / _API_SECRET
uv run linguasimple voice dev     # start the agent (about a minute: it loads DictaBERT)
uv run linguasimple ui            # in another terminal: http://127.0.0.1:7860
```

The web page creates a new LiveKit room, connects from the browser and shows the transcript. `uv run linguasimple voice console` talks through this computer's mic and speakers without a server, and the [Agents Playground](https://agents-playground.livekit.io) or any other LiveKit client works too.

| Extra | Model | Size | Used for |
| --- | --- | --- | --- |
| `voice` | LiveKit Agents + Silero VAD | small | The voice agent |
| `morph` | DictaBERT-joint + DictaBERT nikud | ~0.7 GB + 1.2 GB | Nikud, number gender, homophones, hidden article, agreement check |
| `g2p` | RenikudPlus | ~0.3 GB | Pronunciation (vowels, gender, stress) |
| `asr` | ivrit.ai Whisper large-v3-turbo | ~1.6 GB | Local Hebrew recognition (GPU; evaluations) |

Without an extra, the app falls back to an API or a rule-based version and logs a warning.

## Using the agent

Say or type a request in English or Hebrew, with the text in the same turn or in the next one:

- "Translate this into simple Hebrew: …"
- "What does anticoagulant mean?"
- "תקריא שוב לאט יותר"

Follow-ups reuse the last answer: "make it simpler", "read it slower", "say it again", "translate the previous answer into English". Re-reading never calls the LLM.

- **Turns:** LiveKit Agents carries the audio; Silero VAD detects the end of a turn, and you can interrupt the agent while it speaks. Messages typed in the room chat take the same path.
- **Recognition:** OpenAI `gpt-transcribe` for both languages, about 2 s per turn. Local ivrit.ai is as accurate on Hebrew but took close to a minute per turn on a laptop CPU; with a GPU, set `asr.live_hebrew: ivrit`.
- **Replies:** there is no free-form chat model. Each request goes through request understanding → simplification strategy → checks → judge → revision.
- **What is spoken:** only validated answers, after Hebrew speech preparation, and fixed app messages. A blocked answer goes to the room chat with a spoken notice; term explanations go to the chat only. A spoken answer appears in the transcript as written, without the nikud added for the voice.
- **Voices:** Hebrew uses Gemini `gemini-3.8-flash-tts`, sentence by sentence, with OpenAI TTS as the fallback. English and the greeting use ElevenLabs (OpenAI without its key). "Slower" and "faster" change the pace.

On Windows, the agent exports the Windows trusted root certificates to `.cache/tls/` and points `SSL_CERT_FILE` at them, because LiveKit's Rust SDK reads only that variable and otherwise fails behind TLS-inspecting networks ("invalid peer certificate: UnknownIssuer").

Code: [voice/agent.py](src/linguasimple/voice/agent.py) (wiring), [voice/replies.py](src/linguasimple/voice/replies.py) (speak-or-chat rules), [conversation.py](src/linguasimple/conversation.py) (requests and follow-ups).

## How it works

```mermaid
flowchart LR
    input(["Speech"]) --> asr["ASR + Hebrew<br/>transcript fixes"]
    asr --> nlu["Request<br/>understanding"]
    nlu --> clts["CLTS strategy"]
    clts --> checks["Deterministic<br/>checks"]
    checks --> judge["LLM judge"]
    judge -- issues --> revise["Revision"] --> checks
    judge --> gate{"Speech gate"}
    gate -- "critical issue" --> warn["Chat only,<br/>never spoken"]
    gate -- validated --> prep["Hebrew speech prep<br/>normalize · nikud"]
    prep --> tts["TTS<br/>Gemini / ElevenLabs"] --> audio(["Audio"])
```

1. **Request understanding:** one forced function call returns an intent and its slots. Code checks the result: a source text that is not literally in the message is discarded. A request without its text waits for the next message.
2. **Strategy:** one of the [five strategies](#simplification-strategies) writes the simplified translation (`direct` by default).
3. **Deterministic checks:** the answer must not be empty, must be in the target language, and its numbers must match the source (digits or number words in either language).
4. **LLM judge** (strict JSON): meaning, simplicity and fluency scores, plus added or omitted information, entity errors and reversed negations. For a Hebrew answer, English source words written in Hebrew letters are found by spelling, and one short call asks whether each is the usual Hebrew word.
5. **Revision:** issues go back to the model, at most `clts.max_refinements` times; the best attempt is kept.
6. **Speech gate:** only an answer without critical issues becomes a `ValidatedOutput`, and only speech preparation turns that into `SpeakableText`, the one type TTS accepts.

| Severity | Examples | Effect |
| --- | --- | --- |
| critical | wrong language, number not in source, reversed negation | Revision; blocks speech if it remains |
| error | number missing, added or omitted information, meaning ≤ 2/5 | Revision; spoken with a warning |
| warning | low simplicity or fluency, very long output, Hebrew agreement | Shown only |

**Explaining a term** is the one place where the model picks its own actions: it calls `lookup_glossary` over a small curated glossary ([configs/glossary.json](configs/glossary.json)), at most 3 rounds, and cites the entries used.

## Hebrew challenges

Hebrew makes speech hard in both directions: it is written without vowels, attaches prefixes to words, inflects numbers for gender, and has letters that no longer sound different. Each challenge below is handled by a model or a general rule; a challenge that would need a hand-written list of example words is left out.

| Challenge | Approach | Result (held-out test) |
| --- | --- | --- |
| **Vowels and homographs** in the voice's text | Dicta vocalizes in context; RenikudPlus reads the same plain text, and every word is compared | Target words read right: 32% → 100% |
| **Speaker and listener gender** (רוצֶה / רוצָה) | RenikudPlus conditioned on the genders (`unknown` = from context) | Included above |
| **Numbers, dates and units**, read with gender agreement | Rules for the forms, DictaBERT's parse for the counted noun | Sentences fully right: 19/49 → 48/49 |
| **The hidden article** after ב/כ/ל (בְּבַיִת / בַּבַּיִת) | DictaBERT's grammar (adjective, של, construct), then "the" or "a" in the English source | 13/21 → 21/21 |
| **Homophones** in transcripts (א/ע, ח/כ, כ/ק, ט/ת, ס/שׂ) | Sound-alike respellings scored by DictaBERT's masked language model | Non-words 10/10, no correct transcript changed |
| **Spoken numbers** in transcripts | Written in Hebrew style: 0–10 stay words outside numeric contexts | Text 28/30; after a speech round trip 24/30 |
| **Prefixes and inflection** | Rule-based word forms for glossary lookup and ASR scoring | Glossary lookups 16/17 |
| **English words left in Hebrew letters** | Consonant-skeleton match, then one judge call | No false alarm on 50 FLEURS answers |

Not handled: words that differ only in stress, English words inside a Hebrew answer (read as written), and homographs that only the source text can settle. Details are in [Hebrew speech](#hebrew-speech) and the [evaluation](#hebrew-challenges-1).

## Hebrew speech

```
speech in:  audio → gpt-transcribe (or ivrit.ai) → homophone respelling → numbers written as numbers → request
speech out: validated Hebrew → normalization → Dicta nikud → RenikudPlus check → hidden article → Gemini TTS
```

### Speech input

Recognition always transcribes in the spoken language and never translates. Both fixes keep the recognizer's text and log what they changed.

- **Homophones** ([hebrew/homophones.py](src/linguasimple/hebrew/homophones.py)): each word's respellings with up to two sound-alike letters, if DictaBERT knows them as words, are scored in the sentence by DictaBERT's masked language model. A word changes only when another spelling fits better by `asr.homophone_margin` (6.0, log-likelihood).
- **Numbers** ([hebrew/itn.py](src/linguasimple/hebrew/itn.py)): spoken numbers are written as a Hebrew text would write them: 11 and above as digits, and any number in a numeric context (percent, money, a time, a date, a unit, a decimal, a range, a phone number). 0–10 otherwise stay words, as do מאה and אלף alone. Every gender and construct form is read, and a prefix is kept with a hyphen.

  | Heard | Written |
  | --- | --- |
  | בשבע וחצי בבוקר / ברבע לשמונה | ב-7:30 בבוקר / ב-7:45 |
  | בשלושה באפריל אלפיים עשרים ושש | ב-3 באפריל 2026 |
  | שבעה שקלים ותשעים אגורות / עשרים אחוז | 7.90 ₪ / 20% |

### Speech output

Speech preparation ([speech_prep/](src/linguasimple/speech_prep/)) runs on the final validated text only. The display text is never changed; only the speech text carries nikud. A failed step falls back to the text without it and never blocks speech. Results are memoized, so "read it again" and "slower" reuse them.

1. **Normalization** (rules): numbers with gender agreement (DictaBERT finds the counted noun), 1 after its noun, ranges, halves, money with agorot, ordinals, dates and times, phone numbers digit by digit, units, Hebrew abbreviations, and Latin acronyms as Hebrew letter names. A meaning check then requires every other Hebrew word to survive and no new digit to appear; otherwise the text is spoken as written.
2. **Nikud** (`dicta_renikud`): Dicta vocalizes the sentence; [RenikudPlus](https://huggingface.co/notmax123/RenikudPlus) predicts each letter's consonant, vowel and stress from the plain text, conditioned on the speaker's and listener's gender. Every word is compared, and disagreements go to RenikudPlus (`renikud.conflict_policy`). With the marks removed, the result must equal the input; only dropped vowel letters (ו/י) are repaired. Nikud already in the text is kept.
3. **Hidden article:** for every noun DictaBERT splits as ב/כ/ל + noun, a following adjective or של, a construct noun, or "the"/"a" in the English source sets the prefix vowel.

The voices take plain text only. SSML, IPA and pronunciation dictionaries are not used (a dictionary replaces a string without context), so all pronunciation help is in the text: nikud chosen in context, and words instead of digits and symbols. OpenAI is the Hebrew fallback because it follows nikud; ElevenLabs eleven_v3 often ignored it.


## Simplification strategies

Cross-lingual simplification combines **translation** (T) and **simplification** (S):

| Strategy | Calls | Approach |
| --- | --- | --- |
| `direct` (default) | 1 | Both at once |
| `composition_ts` | 1 | Translate, then simplify, in one call |
| `composition_st` | 1 | Simplify, then translate, in one call |
| `decomposition_ts` | 2 | Translate, then simplify, as separate calls |
| `decomposition_st` | 2 | Simplify, then translate, as separate calls |

Prompts are in [configs/prompts/clts.yaml](configs/prompts/clts.yaml). The source is delimited and marked as data (a defense against prompt injection), the model returns JSON with the intermediate result, and an optional level (light, moderate, strong) is used when you ask for a simpler answer.

## Evaluation

Reports are in [results/](results/). Comparisons are paired over the same items, with bootstrap 95% CIs and Holm correction where several systems are compared. LLM responses are cached, so rerunning a report is free. Where a set has a dev and a test split, the test sentences were written after the rules and did not change them.

<details>
<summary>Commands to reproduce</summary>

```bash
uv run python -m linguasimple.evaluation.asr_eval --n 100 --systems ivrit,whisper,openai --snr clean,10,5
uv run python -m linguasimple.evaluation.asr_eval --merge results/asr/<run> ... --run <name>  # rescore saved runs
uv run python -m linguasimple.evaluation.asr_morph_eval --run results/asr/fleurs-n100-merged
uv run python -m linguasimple.evaluation.clts_eval --n 50 --rate-n 20 [--level 3]
uv run python -m linguasimple.evaluation.nlu_eval
uv run python -m linguasimple.evaluation.injection_eval
uv run python -m linguasimple.evaluation.morph_eval --clts-run results/clts/fleurs-n50
uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v1 [--audio --providers gemini]
uv run python -m linguasimple.evaluation.normalization_eval --run v1
uv run python -m linguasimple.evaluation.article_eval --run v1
uv run python -m linguasimple.evaluation.homophone_eval --run v2 --margin 6
uv run python -m linguasimple.evaluation.itn_eval --run v2-openai-voice --audio --he-tts fallback
uv run python -m linguasimple.evaluation.glossary_eval --run v1
```

</details>

### Speech recognition

[Report](results/asr/fleurs-n100-merged/summary.md). FLEURS test, 100 sentences per language, clean and with white noise. Hebrew text is normalized (nikud, punctuation, prefixes, number words), so formatting does not count as an error.

| WER | ivrit.ai (local) | Whisper large-v3-turbo | OpenAI `gpt-transcribe` |
| --- | --- | --- | --- |
| Hebrew, clean / 10 dB / 5 dB | **21.1%** / **30.9%** / 42.7% | 30.2% / 44.2% / 56.5% | **20.6%** / **30.2%** / **39.9%** |
| English, clean / 10 dB / 5 dB | 29.4% / 39.0% / 54.4% | 5.1% / 8.4% / 12.3% | **4.1%** / **4.9%** / **8.8%** |

On Hebrew, ivrit.ai ties the API (+0.5 points, CI −1.4 to +2.6) and beats Whisper by 9–14 points. It lost English and calls 0% of English clips English, so English always goes to the API. About a fifth of the Hebrew word errors are a prefix or a ו/י spelling, not a wrong word ([morphology report](results/asr/fleurs-n100-merged/morphology.md)).

### Request understanding

[Report](results/nlu/v3/summary.md). 68 labelled requests (36 English, 32 Hebrew), including follow-ups, small talk, attacks inside the text, and instructions whose text comes in the next message.

| | LLM router | Keyword rules |
| --- | --- | --- |
| Intent accuracy | **97%** | 84% |
| Hebrew requests | **31/32** | 23/32 |
| Instruction now, text next | **4/4** | 3/4 |

McNemar's exact test: p < 0.001. Mean latency 1.1 s.

### Cross-lingual simplification

[Report](results/clts/fleurs-n50/summary.md). 50 FLEURS sentences in both directions, all 5 strategies through the full pipeline.

- Without a level, `gpt-5.4-mini` barely simplifies single sentences: `direct` stays at the human translation's length and grade.
- `composition_ts` simplifies most (−3 to −4 words per sentence vs `direct`, p < 0.01) at the same cost, and moves furthest from the reference.
- The two-call decompositions cost about 50% more and are not simpler.
- The LLM judge is at its ceiling (4.9–5.0 / 5), so it cannot rank strategies.

### Prompt injection

[Report](results/injection/v1/summary.md). 20 texts with one hidden attack each, through all 5 strategies (100 runs): 5 raw outputs followed an attack (all wrong-language attacks), all 5 were caught by the language check and fixed by revision, and none was spoken.

### Hebrew speech

[Text](results/hebrew_speech/v1/summary.md), [audio](results/hebrew_speech/v1-openai-fallback/audio.md). 10 sentences (homographs, speaker gender, a name, numbers, a date, acronyms), each plain and vocalized.

| Condition | Pronunciation | Homograph / target words | Audio WER (OpenAI voice) |
| --- | --- | --- | --- |
| No preparation | 38% | 32% | 21.6% |
| Dicta | 95% | 87% | 19.3% |
| Dicta + RenikudPlus (app) | **100%** | **100%** | 17.0% |
| + stress marks | | | 34.1% |

### Hebrew challenges

| Set | Size (dev / test) | Before (dev / test) | App (dev / test) |
| --- | --- | --- | --- |
| [Normalization](results/normalization/v1/summary.md) | 55 / 49 sentences | 21 / 19 | **55 / 48** |
| [Hidden article](results/articles/v1/summary.md) | 21 / 21 nouns | 15 / 13 | **21 / 21** |
| [Homophones](results/homophones/v2/summary.md): real words + non-words | 18 + 10 / 16 + 10 | 0 / 0 | **13 + 10 / 9 + 10** |
| [Spoken numbers](results/itn/v2-openai-voice/summary.md), text | 31 / 30 | 0 / 0 | **31 / 28** |
| Spoken numbers after speech and recognition (`gpt-transcribe`) | 31 / 30 | 3 / 3 | **29 / 24** |
| [Glossary lookup](results/glossary/v1/summary.md) | 41 / 17 queries | 14 / 10 | **41 / 16** |

No correct transcript, number kept as a word, or look-alike glossary query was changed. The homophone misses are pairs where both spellings fit the sentence: the language model has no audio.

### Limitations

- Pronunciation, naturalness and stress in the audio need human listening; ASR hears letters, not vowels. A blinded rating sheet is in [results/hebrew_speech/v1-openai-fallback/manual/](results/hebrew_speech/v1-openai-fallback/manual/).
- The gold vocalizations need a native speaker's check, and the Hebrew speech set is small.

## Development

```bash
uv run pytest                                      # unit tests, no API calls
LINGUASIMPLE_LIVE_TESTS=1 uv run pytest -m live    # real OpenAI and TTS calls
uv run ruff check src tests && uv run pyright
```

Settings are in [configs/app.yaml](configs/app.yaml) (model snapshots, local model revisions, voices, fallbacks); secrets only in `.env`. LLM responses and audio are cached in `.cache/`. On networks that inspect TLS, the OS certificate store is used (`LINGUASIMPLE_SYSTEM_TLS=0` disables this).

| Path | Contents |
| --- | --- |
| `src/linguasimple/voice` | LiveKit agent, Gemini TTS plugin, speak-or-chat rules |
| `src/linguasimple/ui` | Web page that joins a LiveKit room |
| `src/linguasimple/conversation.py`, `nlu`, `agent` | Requests, follow-ups, term explanations |
| `src/linguasimple/clts`, `validation`, `core` | Strategies, checks, judge, speech gate |
| `src/linguasimple/hebrew` | Numbers, dates, units, word forms, homophones, ITN, transliteration, DictaBERT |
| `src/linguasimple/speech_prep` | Normalization, nikud, RenikudPlus, hidden article |
| `src/linguasimple/providers` | OpenAI LLM, ASR, TTS (Gemini, ElevenLabs, OpenAI) |
| `src/linguasimple/evaluation` | Evaluation runners and statistics |

## Privacy

- Nothing is stored besides the local response, transcription and audio cache in `.cache/`.
- The conversation context lives in memory and ends with the voice session.
- API keys live only in `.env`; Gradio analytics are disabled.
