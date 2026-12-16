# LinguaSimple

[![CI](https://github.com/idodah/linguasimple/actions/workflows/ci.yml/badge.svg)](https://github.com/idodah/linguasimple/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![uv](https://img.shields.io/badge/packaged%20with-uv-6340ac)
![Ruff](https://img.shields.io/badge/lint-ruff-d7ff64)
![Pyright](https://img.shields.io/badge/types-pyright-2f74c0)

**A voice assistant that translates and simplifies text between English and Hebrew.**

Ask LinguaSimple to explain a complicated notice in simple Hebrew, then interrupt with “תקריא שוב לאט יותר” (“Read it again more slowly”). The agent reuses the validated answer and changes the speaking rate without generating a new translation.

[Listen to an example](#one-spelling-two-readings) · [Results](#evaluation) · [Architecture](#how-it-works) · [Quick start](#quick-start)

## One spelling, two readings

> הספר קרא ספר.<br>
> The barber read a book.

In Hebrew, **ספר** can mean *barber* (*sapar*) or *book* (*sefer*). Both appear in this sentence. The transcript keeps the familiar spelling while the speech pipeline adds vowel marks (*nikud*) based on context.

[Listen to the plain text](results/hebrew_speech/v2/audio/s01-plain__gemini_raw__openai.mp3) · [Listen with Dicta + RenikudPlus](results/hebrew_speech/v2/audio/s01-plain__dicta_renikud__openai.mp3)

Both clips use the same OpenAI fallback voice. Listen for *ha-sapar* at the beginning and *sefer* at the end. [Compare the inputs and transcripts](results/hebrew_speech/v2/audio.jsonl).

## Evaluation

| What was measured | Baseline | LinguaSimple |
| --- | ---: | ---: |
| [Correct intent and all required fields](results/nlu/v3/summary.md) on 68 English and Hebrew requests | 75% with keyword rules | **97%** |
| [Exact number recovery](results/itn/v2-openai-voice/summary.md) after synthetic speech and transcription | 3/30 raw transcripts | **24/30** |
| [Correct Hebrew prefix vowels](results/articles/v1/summary.md) on held-out nouns | 13/21 with vocalization alone | **21/21** |
| [Target words matching reference vowels](results/hebrew_speech/v2/summary.md) in text sent to speech synthesis | 32% without preparation | **89%** |

**Did the translation get simpler?** On 50 Hebrew-to-English FLEURS examples, specifying the strongest simplification level reduced the average English sentence length from [21.9 words](results/clts/fleurs-n50/summary.md) to [19.4 words](results/clts/fleurs-n50-level3/summary.md). The Flesch–Kincaid grade fell from 11.58 to 10.24. These scores describe the first drafts. The same model generated and judged them, and its near-perfect ratings tell us little about reader comprehension.

**What happened when the source contained instructions?** In [20 prompt-injection tests](results/injection/v1/summary.md), three first drafts followed an embedded instruction to switch languages. The language check caught all three and revision corrected them before speech. The suite covers a limited set of attacks.

### What does the second Hebrew model add?

Dicta + RenikudPlus and RenikudPlus alone matched the same **34 of 38** target readings. The difference appeared in the audio. Adding Dicta lowered transcription word error rate by **3.1 percentage points** at a cost of **573 ms** more preparation per plain sentence.

| Hebrew speech preparation | [Mean CPU time](results/hebrew_speech/v2/summary.md) | [Audio word error rate](results/hebrew_speech/v2/audio.md) ↓ |
| --- | ---: | ---: |
| No preparation | — | 21.9% |
| RenikudPlus | **250 ms** | 20.8% |
| Dicta + RenikudPlus (default) | 823 ms | **17.7%** |

The CPU benchmark timed 10 plain sentences with models already loaded. The audio benchmark used the OpenAI fallback voice for 20 clips per condition, each sentence with and without vowel marks. End-to-end time to first audio remains unmeasured.

All four text mismatches came from two acronyms that kept their written form in both versions. A transcript can spell *sapar* and *sefer* identically, so checking the actual pronunciation still requires a listener.

[Evaluation methods, additional baselines and reproduction commands](docs/evaluation.md)

## How it works

```mermaid
flowchart TD
    A[LiveKit audio] --> B[Transcription and Hebrew corrections]
    B --> C[Identify request and source text]
    D[Room chat] --> C
    C --> E[Translate and simplify]
    E --> F[Rule checks and LLM judge]
    F -->|Issues and retries left| G[Revise]
    G --> F
    F -->|Select best attempt| H{Critical issue?}
    H -->|Yes| I[Show in chat and speak a fixed notice]
    H -->|No| J[Prepare speech and synthesize audio]
```

The diagram follows a translation request. Three decisions shape the pipeline.

- **Keep the source grounded in the conversation.** The [request router](src/linguasimple/nlu/) extracts an intent and its fields. If the model supplies source text absent from the message, the app discards it. A request can also span two turns.
- **Check the answer before speaking.** One [generation prompt](configs/prompts/clts.yaml) handles translation and simplification together. [Rules](src/linguasimple/validation/) check language and numbers, while a model checks meaning, omissions and negation. After up to two revisions, a remaining critical issue keeps the answer in chat. A missing number can still pass the speech gate, while an invented number blocks speech.
- **Separate display text from speech text.** The [voice layer](src/linguasimple/voice/replies.py) passes a `ValidatedOutput` to the [speech preparer](src/linguasimple/speech_prep/). It returns `SpeakableText` with separate versions for the screen and the voice. Hebrew speech can expand dates, apply grammatical gender to numbers and add vowels without changing what the user reads.

[Hebrew processing examples](docs/hebrew-speech.md) · [Validation rules and code map](docs/development.md)

## Quick start

From the repository root, use Python 3.12+, [uv](https://docs.astral.sh/uv/) and an OpenAI API key. Copy [.env.example](.env.example) to `.env` and set `OPENAI_API_KEY`. Gemini and ElevenLabs keys enable the preferred Hebrew and English voices. OpenAI provides both fallbacks.

**Voice console** — Use your microphone and speakers without a LiveKit server. The Hebrew models download on first use (about 2.2 GB).

```bash
uv sync --extra voice --extra morph --extra g2p
uv run linguasimple voice console
```

**Text only** — Try a translation with the base dependencies.

```bash
uv run linguasimple translate -d en-he --level 3 "The application must be submitted prior to the deadline."
```

**Browser** — Set `LIVEKIT_URL`, `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` for a LiveKit project or local server. After installing the voice dependencies, run these in separate terminals and open [localhost:7860](http://127.0.0.1:7860).

```bash
uv run linguasimple voice dev
uv run linguasimple ui
```

## Development and privacy

Run `uv run pytest` for the offline suite. [CI](.github/workflows/ci.yml) also checks formatting, linting and types with Ruff and Pyright. The [development guide](docs/development.md) covers live tests, configuration and optional local speech recognition.

The default pipeline sends audio and text to configured API providers. Conversation state lasts for the voice session. Cached responses, transcripts and audio can persist locally in `.cache/`. Keep credentials in the ignored `.env` file.
