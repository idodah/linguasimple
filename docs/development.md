# Running and developing LinguaSimple

Start with the [quick start](../README.md#quick-start). Install all optional dependencies with `uv sync --all-extras` to run the full evaluation suite.

| Extra | Model | Size | Used for |
| --- | --- | --- | --- |
| `voice` | LiveKit Agents + Silero VAD | small | The voice agent |
| `morph` | DictaBERT-joint + DictaBERT nikud | ~0.7 GB + 1.2 GB | Nikud, number gender, homophones, hidden article, agreement check |
| `g2p` | RenikudPlus | ~0.3 GB | Pronunciation (vowels, gender, stress) |
| `asr` | ivrit.ai Whisper large-v3-turbo | ~1.6 GB | Local Hebrew recognition (GPU; evaluations) |

## Voice sessions

The web page creates a new LiveKit room, connects from the browser and shows the transcript. `uv run linguasimple voice console` talks through this computer's mic and speakers without a server, and the [Agents Playground](https://agents-playground.livekit.io) or any other LiveKit client works too.

### Example requests

Say or type a request in English or Hebrew, with the text in the same turn or in the next one:

- "Translate this into simple Hebrew: …"
- "What does anticoagulant mean?"
- "תקריא שוב לאט יותר" (“Read it again more slowly.”)

Follow-ups reuse the last answer: "make it simpler", "read it slower", "say it again", "translate the previous answer into English". Re-reading never calls the LLM.

- **Turns:** LiveKit Agents carries the audio; Silero VAD detects the end of a turn, and you can interrupt the agent while it speaks. Messages typed in the room chat take the same path.
- **Recognition:** OpenAI `gpt-transcribe` for both languages, about 2 s per turn. Local ivrit.ai had similar clean Hebrew word error rates but took close to a minute per turn on a laptop CPU; with a GPU, set `asr.live_hebrew: ivrit`.
- **What is spoken:** only validated answers, after Hebrew speech preparation, and fixed app messages. A blocked answer goes to the room chat with a spoken notice; term explanations go to the chat only. A spoken answer appears in the transcript as written, without the nikud added for the voice.
- **Voices:** Hebrew uses Gemini `gemini-3.8-flash-tts`, sentence by sentence, with OpenAI TTS as the fallback. English and the greeting use ElevenLabs (OpenAI without its key). "Slower" and "faster" change the pace.

On Windows, the agent exports the Windows trusted root certificates to `.cache/tls/` and points `SSL_CERT_FILE` at them, because LiveKit's Rust SDK reads only that variable and otherwise fails behind TLS-inspecting networks ("invalid peer certificate: UnknownIssuer").

See [voice/agent.py](../src/linguasimple/voice/agent.py) (wiring), [voice/replies.py](../src/linguasimple/voice/replies.py) (speak-or-chat rules), [conversation.py](../src/linguasimple/conversation.py) (requests and follow-ups).

## Validation and revision

1. **Request understanding:** one forced function call returns an intent and its slots. Code checks the result: a source text that is not literally in the message is discarded. A request without its text waits for the next message.
2. **Simplification:** one call writes the simplified translation directly in the target language.
3. **Deterministic checks:** the answer must not be empty, must be in the target language, and its numbers must match the source (digits or number words in either language).
4. **LLM judge** (strict JSON): meaning, simplicity and fluency scores, plus added or omitted information, entity errors and reversed negations. For a Hebrew answer, English source words written in Hebrew letters are found by spelling, and one short call asks whether each is the usual Hebrew word.
5. **Revision:** issues go back to the model, at most `clts.max_refinements` times; the best attempt is kept.
6. **Speech gate:** only an answer without critical issues becomes a `ValidatedOutput`, and only speech preparation turns that into `SpeakableText`, which carries separate display and speech text.

| Severity | Examples | Effect |
| --- | --- | --- |
| critical | wrong language, number not in source, reversed negation | Triggers revision and blocks speech if it remains |
| error | number missing, added or omitted information, meaning ≤ 2/5 | Triggers revision but remains eligible for speech |
| warning | low simplicity or fluency, very long output, Hebrew agreement | Shown only |

**Explaining a term** is one model call that answers in 1–3 plain sentences, using the last answer as context. It is shown as text and never spoken, because it did not pass validation.

## Simplification

Cross-lingual simplification uses the **direct** approach: one model call translates and simplifies at once ("simplify the following text in Hebrew/English"). Two helper tasks reuse the same prompts when you ask only to translate, or only to simplify without translating.

Prompts are in [configs/prompts/clts.yaml](../configs/prompts/clts.yaml). The source is delimited and marked as data (a defense against prompt injection), the model returns JSON, and an optional level (light, moderate, strong) is used when you ask for a simpler answer.

## Development

```bash
uv run pytest                                      # 465 unit tests, no API calls
LINGUASIMPLE_LIVE_TESTS=1 uv run pytest -m live    # real OpenAI and TTS calls
uv run ruff check src tests && uv run pyright
```

Settings are in [configs/app.yaml](../configs/app.yaml) (model snapshots, local model revisions, voices, fallbacks); put local credentials in `.env`. LLM responses and audio are cached in `.cache/`. On networks that inspect TLS, the OS certificate store is used (`LINGUASIMPLE_SYSTEM_TLS=0` disables this).

| Path | Contents |
| --- | --- |
| `src/linguasimple/voice` | LiveKit agent, Gemini TTS plugin, speak-or-chat rules |
| `src/linguasimple/ui` | Web page that joins a LiveKit room |
| `src/linguasimple/conversation.py`, `nlu`, `agent` | Requests, follow-ups, term explanations |
| `src/linguasimple/clts`, `validation`, `core` | Simplification, checks, judge, speech gate |
| `src/linguasimple/hebrew` | Numbers, dates, units, word forms, homophones, ITN, transliteration, DictaBERT |
| `src/linguasimple/speech_prep` | Normalization, nikud, RenikudPlus, hidden article |
| `src/linguasimple/providers` | OpenAI LLM, ASR, TTS (Gemini, ElevenLabs, OpenAI) |
| `src/linguasimple/evaluation` | Evaluation runners and statistics |
