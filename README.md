# LinguaSimple

[![CI](https://github.com/idodah/linguasimple/actions/workflows/ci.yml/badge.svg)](https://github.com/idodah/linguasimple/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![uv](https://img.shields.io/badge/packaged%20with-uv-6340ac)
![Ruff](https://img.shields.io/badge/lint-ruff-d7ff64)
![Pyright](https://img.shields.io/badge/types-pyright-2f74c0)

**A voice assistant that translates and simplifies text between English and Hebrew.**

Official letters, medical instructions and government notices are hard to read in a second language. LinguaSimple is for people who need them explained simply, such as new immigrants, their families and older readers.

Paste a Hebrew notice into the chat and ask, “Can you explain this in simple English?” LinguaSimple translates it, checks the result and reads it aloud. Say “Read it again more slowly” and the agent reuses the validated answer at a slower pace.

**Built with:** LiveKit Agents for real-time voice · OpenAI `gpt-5.4-mini` for understanding, translating and judging · OpenAI `gpt-transcribe` for speech recognition · Gemini (Hebrew) and ElevenLabs (English) voices · DictaBERT and RenikudPlus for Hebrew vowels and grammar

[English example](#simplification-in-action) · [Audio demo](#one-spelling-two-readings) · [Results](#evaluation) · [Architecture](#how-it-works) · [Quick start](#quick-start)

## Simplification in action

Here are two English outputs from the same Hebrew sentence in [FLEURS](https://huggingface.co/datasets/google/fleurs), a public benchmark of the same sentences in many languages.

**[Default translation](results/clts/fleurs-n50/items.jsonl#L67)**
> Since Asunción was founded in 1537, Paraguay **has managed to preserve** much of its original character and identity.

**[Strong simplification](results/clts/fleurs-n50-level3/items.jsonl#L67)**
> Since Asunción was founded in 1537, Paraguay **has kept** much of its original character and identity.

The shorter phrase keeps the main idea, both place names and the year. It also drops the suggestion that preservation took effort. That trade-off is why the pipeline checks meaning as well as readability.

## One spelling, two readings

Consider “I **read** every day” and “Yesterday I **read** a book.” A voice assistant needs context to choose between *reed* and *red*.

Hebrew writers usually omit vowel marks, so readers often rely on context to supply the vowels. In the Hebrew version of **“The barber read a book,”** the same three letters (ספר, roughly *S-P-R*) stand for both *barber* (*sapar*) and *book* (*sefer*). LinguaSimple adds the optional vowel marks (*nikud*) to the copy sent to the voice while leaving the on-screen text unchanged.

[Listen to the plain text](results/hebrew_speech/v2-gemini-audio/audio/s01-plain__gemini_raw__gemini.wav?raw=true) · [Listen with vowel marks](results/hebrew_speech/v2-gemini-audio/audio/s01-plain__dicta_renikud__gemini.wav?raw=true) · [Listen with vowel and stress marks](results/hebrew_speech/v2-gemini-audio/audio/s01-plain__dicta_renikud_stress__gemini.wav?raw=true)

All three clips use the same Gemini voice. The third uses the app’s default settings. Listen for **ha-sa-PAR** (“the barber”) at the start and **SEH-fer** (“a book”) at the end. Without vowel marks, the voice starts with *ha-SEH-fer*, so the sentence becomes “The book read a book.” [Compare the inputs and transcripts](results/hebrew_speech/v2-gemini-audio/audio.jsonl).

## Evaluation

| What was measured | Baseline | LinguaSimple |
| --- | ---: | ---: |
| [Correct intent and all required fields](results/nlu/v3/summary.md) on 68 English and Hebrew requests | 75% with keyword rules | **97%** |
| [Exact number recovery](results/itn/v2-openai-voice/summary.md) after synthetic speech and transcription | 3/30 raw transcripts | **24/30** |
| [Choosing the vowel that distinguishes “in a house” from “in the house”](results/articles/v1/summary.md) and similar cases | 13/21 without grammar or source clues | **21/21** |
| [Target words given the correct vowel marks](results/hebrew_speech/v2/summary.md) from plain Hebrew text | 12/19 with Dicta alone | **17/19** with Dicta + RenikudPlus |

**Did the translation get simpler?** On 50 Hebrew-to-English FLEURS examples, specifying the strongest simplification level reduced the average English sentence length from [21.9 words](results/clts/fleurs-n50/summary.md) to [19.4 words](results/clts/fleurs-n50-level3/summary.md). The Flesch–Kincaid grade fell from 11.58 to 10.24. These scores describe the first drafts. The same model generated and judged them, and its near-perfect ratings tell us little about reader comprehension.

**What happened when the source contained instructions?** In [20 prompt-injection tests](results/injection/v1/summary.md), three first drafts followed an embedded instruction to switch languages. The language check caught all three and revision corrected them before speech. The suite covers a limited set of attacks.

### Why does the voice provider matter?

[Dicta](https://huggingface.co/dicta-il/dictabert-large-char-menaked) adds vowels using sentence context. [RenikudPlus](https://huggingface.co/notmax123/RenikudPlus) checks Dicta word by word, settles the words where they disagree and predicts which syllable to emphasize, like **SEH** in *SEH-fer*. The app [sends stress marks only to Gemini](configs/app.yaml) because the same marks had opposite effects on the two voices.

| Hebrew speech preparation | [Gemini](results/hebrew_speech/v2-gemini-audio/audio.md) | [Gemini, fresh clips](results/hebrew_speech/v2-gemini-fresh/audio.md) | [OpenAI fallback](results/hebrew_speech/v2/audio.md) |
| --- | ---: | ---: | ---: |
| No preparation | 13.5% | 11.5% | 21.9% |
| Dicta alone | 11.5% | — | 19.8% |
| RenikudPlus alone | 11.5% | — | 20.8% |
| Dicta + RenikudPlus | 11.5% | 12.5% | **17.7%** |
| Dicta + RenikudPlus with stress marks | **7.3%** | **9.4%** | 33.3% |

Each percentage is the **word error rate** when a speech recognizer transcribed 20 clips per condition. Lower is better. The second Gemini run used freshly generated audio for three conditions. Each run covered the same 10 sentences, each once as plain text and once already vowelled. The same condition varied by up to 2 points between the two Gemini runs; only the gain from stress marks was larger than that in both runs. A transcript can spell *sapar* and *sefer* identically, so a listener still needs to check pronunciation.

**Latency.** With the models loaded, preparing a plain sentence for the voice takes about 0.9 s of CPU time ([details](docs/evaluation.md#hebrew-speech)). End-to-end time to first audio remains unmeasured.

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
- **Separate display text from speech text.** The [voice layer](src/linguasimple/voice/replies.py) passes a `ValidatedOutput` to the [speech preparer](src/linguasimple/speech_prep/). It returns `SpeakableText` with separate versions for the screen and the voice. Hebrew speech can spell out dates, choose the masculine or feminine form of each number (Hebrew numbers agree with the gender of the noun they count) and add vowels without changing what the user reads.

[Hebrew processing examples](docs/hebrew-speech.md) · [Validation rules and code map](docs/development.md)

## Quick start

From the repository root, use Python 3.12+, [uv](https://docs.astral.sh/uv/) and an OpenAI API key. Copy [.env.example](.env.example) to `.env` and set `OPENAI_API_KEY`. Gemini and ElevenLabs keys enable the preferred Hebrew and English voices. OpenAI provides both fallbacks.

**Try the English example** — Copy this command as written. The Hebrew text is the Asunción sentence from the example above, and the command asks for a simplified English translation. Omit `--level 3` to compare the default result. Generated wording can vary.

```bash
uv run linguasimple translate -d he-en --level 3 "מאז הקמת אסונסיון ב-1537, הצליחה פרגוואי לשמור על חלק ניכר מאופיה ומזהותה המקוריים."
```

**Voice console** — Use your microphone and speakers without a LiveKit server. The agent loads its Hebrew models at startup, even for English, so the first run downloads about 2.2 GB. For an English-only conversation, try “Simplify this in English. The application must be submitted prior to the deadline.” Then say “Read it again more slowly.”

```bash
uv sync --extra voice --extra morph --extra g2p
uv run linguasimple voice console
```

**Browser** — Set `LIVEKIT_URL`, `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` for a LiveKit project or local server. After installing the voice dependencies, run these in separate terminals and open [localhost:7860](http://127.0.0.1:7860).

```bash
uv run linguasimple voice dev
uv run linguasimple ui
```

## Development and privacy

Run `uv run pytest` for the offline suite. [CI](.github/workflows/ci.yml) also checks formatting, linting and types with Ruff and Pyright. The [development guide](docs/development.md) covers live tests, configuration and optional local speech recognition.

The default pipeline sends audio and text to configured API providers. Conversation state lasts for the voice session. Cached responses, transcripts and audio can persist locally in `.cache/`. Keep credentials in the ignored `.env` file.
