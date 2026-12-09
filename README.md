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
| **Local Hebrew ASR** | ivrit.ai Whisper runs on your machine at 21.1% WER on FLEURS Hebrew, statistically tied with the OpenAI API (20.6%) and 9 points ahead of vanilla Whisper. |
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

`uv run linguasimple ui` opens a web app with three tabs.

**Ask in your own words.** Type or say a request in English or Hebrew:

- "Translate this into simple Hebrew: …"
- "What does anticoagulant mean?"
- "תקריא שוב לאט יותר"

Follow-ups reuse the last answer: "make it simpler", "read it slower", "say it again", "translate the previous answer into English". Re-reading never calls the LLM. A short guide at the top of the tab lists everything you can ask.

**Translate & simplify.** Choose the direction and the strategy, then type or record the source text. A validated result is always read aloud.

**Live voice.** A real-time spoken conversation with the voice agent (see [Real-time voice](#real-time-voice-livekit)).

Under each answer, a status line shows whether the checks passed, any issues found, the LLM usage and the voice used.

### Real-time voice (LiveKit)

```bash
uv sync --all-extras                 # includes the voice extra (LiveKit Agents)
uv run linguasimple voice console    # talk through this computer's mic and speakers; no server
uv run linguasimple voice dev        # join rooms on a LiveKit server (set LIVEKIT_* in .env)
```

For `dev`, use a LiveKit Cloud project or a local `livekit-server --dev`. Then join from the **Live voice** tab of `uv run linguasimple ui`: it mints a token for a new room, connects from the browser and shows the transcript. The [Agents Playground](https://agents-playground.livekit.io) or any other LiveKit client works too. The agent takes about a minute to start, because it loads DictaBERT before the first call.

- **Audio, turns and interruptions:** LiveKit Agents handles the audio transport. Silero VAD detects the end of each turn, and you can interrupt the agent while it speaks.
- **Speech recognition:** the OpenAI API (`gpt-transcribe`) for both languages, about 2 s per turn. Local ivrit.ai took close to a minute per short turn on a laptop CPU, so turns queued up and went unanswered; on Hebrew the two are equally accurate in the evaluation. With a GPU, `asr.live_hebrew: ivrit` uses ivrit.ai as the web app does.
- **Replies:** there is no free-form chat model. The agent runs the same logic as Ask in your own words: NLU → CLTS strategy → checks → judge → refinement. All follow-ups work by voice: "תקריא שוב לאט יותר", "make it simpler", "translate the previous answer into English".
- **Speech gate:** only validated output, after Hebrew speech preparation, is spoken; otherwise the agent speaks only fixed app messages. A blocked result is posted to the room chat with a spoken notice. Term explanations also go to the chat and are not read aloud. A spoken answer appears once in the transcript, as written (without the nikud added for the voice). The full help is said only the first time the agent can't tell what you want; after that it asks briefly.
- **TTS:** Hebrew replies use the same Gemini model as the web app, sentence by sentence, with the OpenAI fallback. The greeting and English replies use ElevenLabs (OpenAI without an ElevenLabs key). "Slower" and "faster" change the pace.
- **Typed messages:** messages typed in the room chat go through the same path.

On Windows, the runner exports the Windows trusted root certificates to `.cache/tls/` and sets `SSL_CERT_FILE` to that file. LiveKit's Rust SDK reads only that variable, and otherwise falls back to certifi, which fails behind TLS-inspecting networks with "invalid peer certificate: UnknownIssuer".

The wiring is in [src/linguasimple/voice/agent.py](src/linguasimple/voice/agent.py); the speak-or-chat rules are in [src/linguasimple/voice/replies.py](src/linguasimple/voice/replies.py).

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
| `voice` | LiveKit Agents + Silero VAD | small | Real-time voice conversation |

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
   - **Hebrew homographs:** the judge reads a Hebrew answer with nikud on the dictionary homographs, chosen from the source by the speech dictionary (step 4 of [Speech output](#speech-output)); the answer itself is unchanged. Without it, `gpt-5.4-mini` read a correct "הספר ספר כמה עמודים יש בספר שלו" ("the barber counted…") as "the book counted", scored meaning 2/5, and the revisions ended at הברבר ("the barbarian"). On the 61 saved FLEURS answers with a listed homograph, the judge's scores did not change otherwise (one fluency 5 → 4).
   - **English words written in Hebrew letters:** [hebrew/transliteration.py](src/linguasimple/hebrew/transliteration.py) finds English source words that the Hebrew answer spells out (same consonant skeleton: barber → ברבר; names and words with fewer than four consonants are skipped). For those only, one short call asks the judge model whether the spelling is the usual Hebrew word (פורמט, טמפרטורה) or not (ברבר means "barbarian"); "not" is an error with the meaning and a better word, so the answer is revised. On the saved FLEURS answers it ran on 11% (50 distinct answers, all with normal loanwords such as סטריאוטיפ and קמפינג) and flagged none of them.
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
speech in:  audio → ivrit.ai Whisper (faster-whisper/CTranslate2) → Hebrew transcript → homophone respelling
            → numbers written as numbers → LLM pipeline
speech out: validated Hebrew → normalization → code-switching → DictaBERT nikud (only if not already vocalized)
            → RenikudPlus check (homographs, gender, stress) → homograph dictionary → hidden article
            → stress pairs → Gemini TTS → audio
```

### Speech input

Voice input always transcribes in the spoken language and never translates.

- **Hebrew:** ivrit.ai's Whisper large-v3-turbo fine-tune runs locally through faster-whisper (int8 on CPU, float16 on GPU) with voice activity detection and word timestamps. On a 12-core laptop CPU it runs at about 0.8× real time.
- **English, and Hebrew without the `asr` extra:** OpenAI `gpt-transcribe`. `gpt-4o-mini-transcribe` was rejected: given a spoken "translate this into Hebrew: …" request, it sometimes translated the audio or dropped the instruction.
- **Routing:** the ivrit.ai fine-tune lost Whisper's language detection and labels English speech as Hebrew with 99.9999% confidence. Routing therefore uses the transcript: the Hebrew model runs first, and if the text is mostly Latin script, the audio is transcribed again by the API.
- **Homophones:** Hebrew no longer distinguishes א/ע, ח/כ, כ/ק, ט/ת or ס/ש in speech, so a transcript can spell a word as it sounds but not as it is written: "אני הולך **אים** אחותי" or a real word in the wrong place, "**לא** אמרתי" for "**לו** אמרתי". [hebrew/homophones.py](src/linguasimple/hebrew/homophones.py) generates the respellings of each word (up to two sound-alike letters, plus the listed pair לא/לו in [configs/hebrew/homophones.yaml](configs/hebrew/homophones.yaml)), keeps those that are words DictaBERT knows, and scores each in its sentence with DictaBERT's masked language model. A word is respelled only when another spelling fits the context by at least `asr.homophone_margin` (6.0, log-likelihood) more. The transcript as heard is kept, and the UI shows what was respelled. `asr.hebrew_homophones: off` turns it off; it needs the `morph` extra.
- **Numbers (inverse text normalization):** a recognizer writes what it hears, so a transcript may say "מאה עשרים ושניים שקל" or "בשבע וחצי". [hebrew/itn.py](src/linguasimple/hebrew/itn.py) writes spoken numbers as a Hebrew text would: 11 and above as digits, and any number in a numeric context (percent, money, a time, a date, a unit, a decimal, a range, a phone number). 0–10 otherwise stay words, as in edited Hebrew ("שלושה ילדים", "אחד הדברים", "באר שבע"), and so do מאה and אלף alone ("המאה העשרים" → "המאה ה-20", "אלף תודות"). It reads every gender and construct form (שלוש/שלושה/שלושת, "שתים עשרה"/"שנים עשר") and keeps a prefix with a hyphen (בשלושים → ב-30).

  | Heard | Written |
  | --- | --- |
  | בשבע וחצי בבוקר / ברבע לשמונה | ב-7:30 בבוקר / ב-7:45 |
  | בשלושה באפריל אלפיים עשרים ושש | ב-3 באפריל 2026 |
  | שבעה שקלים ותשעים אגורות / עשרים אחוז | 7.90 ₪ / 20% |
  | עשרים וחמישה אלף / שלושה וחצי מיליון | 25,000 / 3.5 מיליון |
  | אפס חמש ארבע שלוש שתיים אחת… | 054-321… |

  It runs after the homophone step; the recognizer's text is kept and the UI shows what changed. `asr.hebrew_itn: false` turns it off.

### Speech output

Code: [speech_prep/](src/linguasimple/speech_prep/) (`prepare.py` runs the steps; `nikud.py` holds the diacritizers and the explicit-nikud merge; `g2p.py` and `pronunciation.py` wrap RenikudPlus; `checks.py` is the meaning check), [hebrew/units.py](src/linguasimple/hebrew/units.py), and the prompt [configs/prompts/speech_v1.yaml](configs/prompts/speech_v1.yaml). Settings are under `speech_prep.hebrew` in [configs/app.yaml](configs/app.yaml).

The display text is never changed; only `speech_text` carries nikud. Each model runs at most once per answer, and not at all when the text is already fully vocalized.

#### 1. Normalization

Rules, no model, rewrite what the voice reads:

| Case | Example |
| --- | --- |
| Number–noun agreement | "2 טבליות" → "שתי טבליות", "3 ימים" → "שלושה ימים"; ages, years and labels ("קו 18", "חדר 3") use the counting form |
| One, after its noun | "1 ילד ו-1 ילדה" → "ילד אחד וילדה אחת" |
| Definite nouns | "3 הילדים" → "שלושת הילדים", "4 הבנות" → "ארבע הבנות" |
| Ranges | "2-3 ימים" → "שניים עד שלושה ימים", "בין השעות 9-17" → "בין השעות תשע לשבע עשרה", "10%-20%" |
| Halves and fractions | "2.5 ליטר" → "שניים וחצי ליטר", "1.5 ק״מ" → "קילומטר וחצי", "1/2 כוס" / "½ כוס" → "חצי כוס"; other decimals: "37.8" → "שלושים ושבע נקודה שמונה" |
| Money | "99.90 ש״ח" → "תשעים ותשעה שקלים ותשעים אגורות", "$9.99" → "תשעה דולר ותשעים ותשעה סנט" |
| Ordinals | after a noun, agreeing with it: "בקומה ה-4" → "בקומה הרביעית", "המקום ה-2" → "המקום השני", "במאה ה-21" → "במאה העשרים ואחת"; days of the month: "ב-10 בחודש" → "בעשרה בחודש" |
| Dates and times | "12/01/2027 בשעה 9:30" → "שנים עשר בינואר אלפיים עשרים ושבע בשעה תשע וחצי"; ISO dates; "8:00-12:00" → "שמונה עד שתים עשרה"; "בימים א'-ה'" → "בימים ראשון עד חמישי" |
| Phone numbers and codes | digit by digit: "054-1234567" → "אפס חמש ארבע, אחת שתיים שלוש, ארבע חמש, שש שבע", "*2700" → "כוכבית שתיים שבע אפס אפס"; "101" stays a number |
| Negatives | "-5 מעלות" → "מינוס חמש מעלות" |
| Percentages and currencies | "15%" → "חמישה עשר אחוז", "40 ש״ח" → "ארבעים שקלים", "$5" → "חמישה דולר" |
| Units in Latin script | "250 ml" → "מאתיים וחמישים מיליליטר", "37°C" → "שלושים ושבע מעלות צלזיוס" |
| Hebrew acronyms and abbreviations (~55) | "ד״ר" → "דוקטור", "בת״א" → "בתל אביב", "סה״כ" → "סך הכל", "עמ' 12" → "עמוד שתים עשרה", "בשד'" → "בשדרות"; read-as-word acronyms get nikud: "מנכ״ל" → "מַנְכָּל" |
| Latin acronyms | "MRI ו-CT" → "אֶם אָר אַיי וסִי טִי", so the voice keeps its Hebrew accent (`latin_acronyms: keep` disables this) |

**Gender evidence**, first that applies: a label word before the number (גיל, קו, עמוד: counting form); the noun in the curated lexicons (units, currencies, irregular nouns such as שבועות, שנים); with the `morph` extra, the DictaBERT parse (which noun the number counts, and for an ordinal, the noun before it); then the plural suffix (-ות feminine, -ים masculine). For a range the suffix comes before DictaBERT, which misparses "2-3". Without DictaBERT, 1 moves after its noun only for nouns in the lexicons, since an unknown word after a 1 ("קחו 1 בבוקר") may not be what it counts.

**Meaning check:** every Hebrew word outside the rewritten spans (negations included) must still be in the speech text, possibly with the prefix of a number it followed ("ו-1 ילדה" → "וילדה אחת"), and no digit may appear that the display text lacks. If the check fails, the original text is spoken as written.

#### 2. Code-switching

Israelis mix English into Hebrew ("שלחו ב-WhatsApp את הלינק"), and English answers about Israel keep Hebrew terms ("bring your תעודת זהות"). A voice reading the other script mid-sentence may switch accent, misread the word or garble the words around it. The dictionary [configs/hebrew/code_switching.yaml](configs/hebrew/code_switching.yaml) lists 39 English words with a vocalized Hebrew spelling and 22 Hebrew terms with a romanization. [code_switch.py](src/linguasimple/speech_prep/code_switch.py) rewrites them in the speech text only:

| Answer | Rewrite | Default |
| --- | --- | --- |
| Hebrew | A listed English word, with a Hebrew prefix attached by a hyphen, a maqaf or directly, becomes its Hebrew spelling with nikud, and the prefix gets its vowel: "ב-WhatsApp" → "בְּוַוטְסְאַפּ", "ה-app" → "הָאַפּ". Longer entries match first (Google Maps before Google). | Off (`hebrew_answers: keep`) |
| English | A listed Hebrew term becomes its romanization: "ביטוח לאומי" → "Bituakh Leumi". With `romanize_unlisted`, other Hebrew words are romanized from RenikudPlus's reading. | Listed terms on (`english_answers: romanize`), unlisted off |

The defaults follow the [evaluation](#code-switching-in-speech): the Hebrew rewrite did not help the OpenAI voice, and romanizing unlisted words hurt. Latin acronyms are spelled out by normalization (step 1). For speech input, the transcript is not rewritten; ASR scoring counts a listed word as correct in either script (בוואטסאפ = ב-WhatsApp), since both are correct transcriptions. Settings are under `speech_prep.code_switching`.

#### 3. Diacritization (nikud)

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
- **Stress:** `renikud.stress_marks: off | targeted | non_final | all` writes stress as U+05AB (ole). `non_final` marks every word RenikudPlus stresses before the last syllable (סֵ֫פֶר), `targeted` only the stress pairs of step 6. Off by default: `non_final` doubled the OpenAI voice's errors in the evaluation.
- **Explicit nikud is respected.** A fully vocalized text goes to TTS as written. Otherwise the models get plain letters, and the given marks are merged back letter by letter, so a partly vocalized word is completed around them.
- **Letter check:** with the marks removed, the result must equal the input exactly. Only nikud may be added. One repair runs first: models often drop vowel letters (שולחן → שֻׁלְחָן), and `restore_matres` puts each dropped ו/י back with its vowel (שׁוּלְחָן). Any other difference is rejected, and the text is spoken without nikud.
- **DictaBERT tokenizer:** loaded from `tokenizer.json`, because transformers 5's `AutoTokenizer` builds a word-level tokenizer from `vocab.txt`, which turns every word into `[UNK]`.
- **Missing extras degrade the backend with a warning:** `dicta_renikud` → `local` (no `g2p`) or `renikud` (no `morph`); `local` or `renikud` → `llm`.
- **Baseline:** `normalize: false` with `diacritization: off` is the no-preparation baseline used in the evaluation.

</details>

#### 4. Homographs

Hebrew is written without vowels, so ספר can be סֵפֶר (book), סַפָּר (barber) or סָפַר (counted). The nikud models see only the Hebrew, so "הספר שלי חדש" is "my book" to them even when the user said "my barber". The pronunciation dictionary [configs/hebrew/homographs.yaml](configs/hebrew/homographs.yaml) lists 34 such spellings with their readings. After the nikud backend, [homographs.py](src/linguasimple/speech_prep/homographs.py) picks a reading for every listed word, including with a prefix (ו, ש, כש, ה, ב, כ, ל, מ). It uses the first of these that applies:

| Evidence | Example |
| --- | --- |
| Grammar | With the article it is not a verb (הַסֵּפֶר, not הַסָּפַר); before את it is a verb (סָפַר אֶת); before של or after כל it is a noun |
| English source | A cue word of one reading: "My **barber** is new" → הַסַּפָּר. Several cues pair with the occurrences in order: "The **barber** read a **book**" → הַסַּפָּר קָרָא סֵפֶר |
| Hebrew context | A cue word within three words: "הספר נתן לי **תספורת**" → הַסַּפָּר |
| None of these | The backend's reading stays |

**Word forms.** A prefix is split off by rule, but some inflected words begin with the same letters: the infinitive לְסַפֵּר ("to tell") looks like ל + ספר ("to a book"). Such look-alikes have dictionary entries of their own. With DictaBERT, a word it reads as a single verb with no prefix is left to the nikud model, and its verb or non-verb tag is used as evidence after the source and before Hebrew context. A listed prefixed form also takes further prefixes (הֶהָרִים → מֵהֶהָרִים).

The chosen reading replaces the backend's nikud only when the two sound different. Words with nikud in the input are left as written. Forms whose prefix vowel changes are listed in full (הֶחָלָב, הֶעָבָר). Every decision is logged and kept in the report with its evidence. Without a nikud model (`diacritization: off`), the dictionary still vocalizes the listed words. To add a word, add an entry to the YAML; loading checks that every reading has the spelling's letters. Speech recognition is unaffected: a transcript has no nikud, so all readings are spelled the same.

#### 5. The hidden article after ב/כ/ל

The article ה is written as a prefix (הַבַּיִת "the house"), but after ב, כ or ל it merges into the preposition and disappears from the spelling: בבית is בְּבַיִת ("in a house") or בַּבַּיִת ("in the house"), told apart only by the prefix vowel and a dagesh. The nikud models must guess, and they mostly guess "the"; they also produced malformed mixtures (בֶּבַּיִת). [articles.py](src/linguasimple/speech_prep/articles.py) takes every noun that DictaBERT splits as [ו/ש]+ב/כ/ל+noun and uses the first evidence that applies:

| Evidence | Example |
| --- | --- |
| A following adjective agrees | בבית **הגדול** → בַּבַּיִת; בבית **גדול** → בְּבַיִת |
| A following של | בחדר **שלי** → בַּחֶדֶר |
| A construct noun never takes the article | בבית **ספר**, בבית **החולים** → בְּבֵית |
| English source | "in **the** house" / "in **a** house", paired in order with the Hebrew nouns of the same prefix (in/at/into → ב, to/for → ל, like → כ), only when the counts match |
| None of these | The backend's reading stays |

The prefix vowel and the noun's first letter are then rewritten: definite = patah and a dagesh (qamats before א ע ר; no dagesh before ה ח), indefinite = sheva (hiriq before a sheva: בִּמְקָרֵר). Letters never change, and words the homograph dictionary decided are left alone. Setting: `speech_prep.hebrew.hidden_article`.

#### 6. Stress pairs

Some words have the same letters and the same nikud and differ only in stress. The largest group is the feminine singular of hollow verbs (roots with a middle ו/י): בָּאָה is BA-a, "she came", or ba-A, "she is coming"; likewise קמה, שבה, גרה, רצה, שרה, שמה, טסה, עפה, זזה, נחה and מתה. RenikudPlus predicts stress from context, but on these verbs it was right about half the time (19 of 34 in the evaluation), giving most of them one stress whatever the tense. The list is in [configs/hebrew/stress.yaml](configs/hebrew/stress.yaml), and [stress.py](src/linguasimple/speech_prep/stress.py) uses the first evidence that applies:

| Evidence | Example |
| --- | --- |
| Part of speech (listed by_pos) | מנה as a verb is MA-na ("counted"), as a noun ma-NA ("portion") |
| English source | "she **came**" → past, BA-a; "she **is coming**" → present, ba-A |
| Hebrew time words | **אתמול**, שלשום, בעבר, "בשבוע **שעבר**" → past; **עכשיו**, כרגע, מחר, תמיד, "**כל יום**", "בדרך כלל" → present (both kinds: no decision) |
| A coordinated verb | "היא קמה **ושתתה** קפה": שתתה is past, so קמה is too |
| None of these | RenikudPlus's stress stays |

Masculine forms are other verbs (הוּא רָצָה "he wanted", stressed on the last syllable) and are skipped, as are nouns with the same letters (שְׁמָהּ "her name", הַשָּׂרָה "the minister"). Other pairs that differ in stress, such as בִּירָה (BI-ra, beer / bi-RA, capital), are left to RenikudPlus, which read them correctly. Every decision is reported with its evidence. It reaches the voice only as a stress mark, with `renikud.stress_marks: targeted` (or `non_final`/`all`), because nikud has no other way to write stress. The default is `off` until a listening test shows that the TTS follows the marks. Settings: `speech_prep.hebrew.stress`.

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

Hebrew writes up to four proclitics as part of a word (ו "and", ש/כש "that/when", ב כ ל מ, the article ה: וּכְשֶׁהַסֵּפֶר) and inflects nouns and adjectives for number, gender and construct state. One dictionary word therefore appears in many written forms. [hebrew/inflection.py](src/linguasimple/hebrew/inflection.py) maps a written form back to listed forms by rule: it splits the prefixes, undoes plural, feminine and construct endings, and treats ו/י spelling variants as one. It works in one direction only, so דלקות finds דלקת, but דלק ("fuel") does not. Three places use it:

- **Pronunciation:** homograph look-alikes and stacked prefixes (see Speech output, step 4).
- **Explaining a term:** the glossary lookup finds "לתופעות הלוואי" under "תופעת לוואי", "ביופסיות" under "ביופסיה" and "הפניות לרופא" under "הפניה".
- **ASR scoring:** a morpheme error rate and a breakdown of word errors by kind (see the evaluation). A prefix attached by a hyphen ("ב-2024") or written as a separate word ("ש 6", as some FLEURS references do) joins the next word before scoring; before this, a correct "ששישה" against the reference "ש 6" cost two errors.
- **Pronunciation of prefixes:** the hidden article after ב/כ/ל (see Speech output, step 5), and the prefix vowel before transliterated words (בְּוַוטְסְאַפּ).

Transcripts themselves are not rewritten: the language model reads any prefix or spelling variant correctly.

DictaBERT-joint runs locally on CPU (about 0.7 GB, 10–20 s to load, about 0.5 s per text; version pinned). It is used for:

- **Number gender:** the parse knows which noun a number counts, so irregular plurals come out right ("3 מוסדות" → "שלושה", "5 צפרדעים" → "חמש"), and numbers that count nothing ("גיל 65") use the counting form.
- **Agreement check:** subject–verb and noun–adjective mismatches ("הילדים משחק") become warnings. They never trigger a revision, because the evaluation found the flags on real outputs were false alarms.

Without the `morph` extra, everything falls back to rule-based versions. Tests use saved model output ([tests/data/dictabert_samples.json](tests/data/dictabert_samples.json)), so CI needs no model.

### Known limitations

- **Dagesh:** OpenAI follows b/v, k/kh and p/f most of the time, not always (in 22 readings of הַסַּפָּר, "p" was heard 14 times and "f" twice). Full control needs a TTS that takes phonemes.
- **Stress:** standard nikud does not mark stress, so בָּאָה "she came" and "she is coming" are spelled the same. The stress pairs are decided (step 6), but by default they reach the voice unmarked, and whether Gemini or OpenAI follows a stress mark has not been tested by listening. Pairs whose vowels differ (בּוֹקֶר/בּוֹקֵר) are handled.
- **Decimals** other than halves are read with נקודה ("3.2 ק״ג" → "שלוש נקודה שתיים"), not as fractions or grams.
- **Ordinals without ה-** ("יום 3 לטיפול") and Hebrew-letter dates ("א' באדר") are read as written numbers or letters.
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
uv run python -m linguasimple.evaluation.homograph_eval --run v2                      # local models
uv run python -m linguasimple.evaluation.article_eval --run v1                        # local models
uv run python -m linguasimple.evaluation.stress_eval --run v1                         # local models
uv run python -m linguasimple.evaluation.homophone_eval --run v1                      # local models
uv run python -m linguasimple.evaluation.glossary_eval --run v1
uv run python -m linguasimple.evaluation.asr_morph_eval --run results/asr/fleurs-n100-merged
uv run python -m linguasimple.evaluation.normalization_eval --run v1                 # local models
uv run python -m linguasimple.evaluation.code_switch_eval --run v1-openai-he --he-tts fallback  # TTS + ASR APIs
```

The ASR evaluation runs on CPU or on a SLURM GPU cluster; see [cluster/README.md](cluster/README.md).

</details>

### Speech recognition

[Report](results/asr/fleurs-n100-merged/summary.md). FLEURS test (CC-BY-4.0), 100 sentences per language, clean and with white noise. Text is normalized for Hebrew (nikud, punctuation, prefix hyphens and prefix letters written as separate words, number words and gender, and loanwords listed in the code-switching dictionary in either script), so formatting differences don't count as errors.

| WER | ivrit.ai (local) | Whisper large-v3-turbo (local) | OpenAI `gpt-transcribe` |
| --- | --- | --- | --- |
| Hebrew, clean / 10 dB / 5 dB | **21.1%** / **30.9%** / 42.7% | 30.2% / 44.2% / 56.5% | **20.6%** / **30.2%** / **39.9%** |
| English, clean / 10 dB / 5 dB | 29.4% / 39.0% / 54.3% | 5.1% / 8.4% / 12.3% | **4.1%** / **4.9%** / **8.8%** |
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

[Report](results/nlu/v3/summary.md). 68 labelled requests (36 English, 32 Hebrew): translation, simplification, term questions, follow-ups, off-topic requests and small talk, adversarial cases (instructions inside the text to process, code-switching), and instructions whose text comes in the next message.

| | LLM router (prompt nlu@3) | Keyword rules |
| --- | --- | --- |
| Intent accuracy | **97%** | 84% |
| Whole frame correct | **97%** | 75% |
| Hebrew requests | **31/32** | 23/32 |
| Small talk and off-topic (UNKNOWN) | 8/8 | 8/8 |
| Instruction now, text in the next message | **4/4** | 3/4 |
| Source text copied exactly | 32/32 | 28/32 |

McNemar's exact test: the LLM alone is right on 14 requests, the rules alone on none (p < 0.001). The LLM's 2 misses are borderline intents: "put this in plain English" on an English text read as translate-and-simplify, and "translate the answer into simple English" as plain translate. Mean latency is 1.1 s.

Prompt nlu@2 ([report](results/nlu/v2-68/summary.md)) read an instruction without its text ("I want to translate and simplify the following text between English and Hebrew") as UNKNOWN (1/4 such cases, 93% overall), so when a pause split it from the text, the voice agent answered with its help message and the text arrived as a request of its own. nlu@3 keeps the intent with no text, and the session then takes the next message as the text. Prompt nlu@1 ([report](results/nlu/v1/summary.md), 60 requests: 93%) read small talk after an answer ("the weather is nice today", "blah blah") as a request for another version, so the voice agent repeated its last answer. On the 64 requests it scored 91%, missing the two English small-talk cases; nlu@2 asks for an explicit request before choosing a follow-up intent. One run of each prompt.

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

### Text normalization

[Summary](results/normalization/v1/summary.md). [104 sentences](eval_data/normalization/cases.jsonl) with the words a Hebrew speaker would say, in 14 categories: number gender (including irregular plurals such as קירות, ציפורים), 1 after its noun, definite nouns, ranges, decimals and fractions, money, ordinals, dates and times, phone numbers, labels, negatives, large numbers and abbreviations. A sentence is correct only if every word matches, after the app's meaning check. The 55 dev and 49 test sentences were all written before any rule change; the dev misses guided the rules.

| Normalization | Dev correct | Test correct | Test WER |
| --- | --- | --- | --- |
| Before (rules) | 21/55 | 19/49 | 31.2% |
| Before (rules + DictaBERT) | 25/55 | 20/49 | 30.8% |
| Now, rules only | 53/55 | 46/49 | 1.8% |
| Now, rules + DictaBERT (app) | **55/55** | **48/49** | **0.4%** |

- Before, gender agreement was already good with DictaBERT (17/17); what failed was everything around it: ranges, halves, fractions, money, ordinals, phone numbers and abbreviations, 0–33% each. The "before" rows are without the meaning check.
- DictaBERT matters for nouns outside the lexicons: irregular plurals (3 שדות) and 1 with an unlisted noun (1 מנה → מנה אחת). The rules alone miss those 3 test sentences.
- The lexicon now overrides DictaBERT. This was prompted by dev misses (it read ליטר as feminine, and "2-3 ימים" as feminine). The same change fixed three test sentences I had already seen fail (two ranges and "לחדר 3"), so the test score is not fully blind.
- The one test miss: "-2 מעלות" → "מינוס שתי מעלות"; the gold has "שתיים". Both are heard.
- Writing the set also found that the meaning check rejected abbreviations ending in a geresh (עמ', בשד'), so the app would have read them as written. Fixed.

### Homograph readings

[Summary](results/homographs/v2/summary.md). [111 sentences](eval_data/homographs/cases.jsonl) with 130 homograph words, many in pairs whose Hebrew is identical and only the English differs ("My book is new" / "My barber is new"). The 64 dev sentences were written together with the dictionary. The 32 test sentences were written afterwards in new wording, 4 of them Hebrew-only, and did not change the dictionary. The 15 word-form sentences contain inflected look-alikes (לספר "to tell", מספר "from a book", כשהספר, מההרים) and were written before the word-form rules.

| Condition | Dev | Test | Word forms |
| --- | --- | --- | --- |
| Dicta + RenikudPlus | 83% | 83% | 80% |
| + dictionary, Hebrew only | 87% | 93% | 85% |
| + dictionary with the English source (app) | **100%** | **100%** | **100%** |

DictaBERT (rows include it) added one word over the rules alone, for about 0.15 s per answer that contains a dictionary word. Before the word-form rules, the dictionary turned לְסַפֵּר ("to tell") into לְסֵפֶר ("to a book"); now it changes no correct reading to a wrong one. The backend's misses are mostly meanings that only the source can settle: הספר read as "book" for "barber", החלב as milk for fat, האם as "whether" for "the mother", מלך as "king" for "reigned". The rest are article vowels (הַחָלָב for הֶחָלָב). The test set covers only spellings that are in the dictionary, so 100% means its rules and cue words carried over to new sentences, not that every homograph is solved.

### Hidden article after ב/כ/ל

[Summary](results/articles/v1/summary.md). [40 sentences](eval_data/articles/cases.jsonl) with 42 nouns after ב/כ/ל (19 with the article, 23 without, including 6 in construct), many in pairs with the same Hebrew and a different English ("in **the** notebook" / "in **a** notebook"). The 20 dev sentences were written with the rules; the 20 test sentences afterwards, without changing them. A noun is correct when its spoken prefix vowel shows the gold reading.

| Condition | Dev | Test |
| --- | --- | --- |
| Dicta + RenikudPlus | 15/21 | 13/21 |
| + hidden-article rules, Hebrew only | 17/21 | 14/21 |
| + the English source (app) | **21/21** | **21/21** |

The backend read most indefinite nouns as definite ("in a house" → בַּבַּיִת) and produced 6 malformed prefixes (בֶּבַּיִת). Hebrew grammar settles only the nouns followed by an adjective, של or a construct noun; for the rest, only the English says whether it is "the" or "a". The test sentences use the same kinds of phrases as dev, and the source rule needs the English and Hebrew to have the same number of phrases with each prefix, so 100% here does not cover long answers where the translation reorders them.

### Lexical stress

[Summary](results/stress/v1/summary.md). [44 sentences](eval_data/stress/cases.jsonl), each with one target word and its gold stress: 34 hollow verbs (past and present of the same spelling), 4 מנה (verb / noun) and 6 controls with the same letters as a listed word or an unlisted pair (הוּא רָצָה "he wanted", שְׁמָהּ "her name", בִּירָה). The 22 dev sentences were written with the rules; the 22 test sentences afterwards, without changing them.

| Condition | Dev: verbs / מנה / controls | Test: verbs / מנה / controls |
| --- | --- | --- |
| RenikudPlus | 10/17 / 1/2 / 3/3 | 9/17 / 1/2 / 3/3 |
| + stress rules, Hebrew only | 15/17 / 2/2 / 3/3 | 15/17 / 2/2 / 3/3 |
| + the English source (app) | **17/17** / **2/2** / **3/3** | **17/17** / **2/2** / **3/3** |

RenikudPlus is close to chance on the hollow verbs. Without the English, Hebrew evidence decided 27 of the 38 verbs and מנה (time words 17, a coordinated verb 6, part of speech 4), all correctly; the four remaining errors were RenikudPlus's in sentences with no time word or second verb ("היא שבה הביתה אחרי שלוש שנים"), which only the English settles. With `stress_marks: targeted`, the mark was on the gold syllable of all 38 decided words and on no other word. This measures the text, not the audio: whether a voice follows the mark needs a listening test (ASR does not hear stress), and Gemini, the main Hebrew voice, was over its quota. The sentences are short and many have a time word, so real answers will reach the "None of these" row more often.

### Homophones in transcripts

[Summary](results/homophones/v1/summary.md). [54 cases](eval_data/homophones/cases.jsonl): a transcript with one homophone error (a real word in the wrong place, "**לא** אמרתי" for "**לו**", or a non-word spelled as it sounds, "אים") and its correct version, which must not change. The margin was chosen on dev as the lowest with no false change and the most fixes; test was run once with it.

| Margin 6 | Real words fixed | Non-words fixed | Correct transcripts changed |
| --- | --- | --- | --- |
| Dev (18 / 10 / 28) | 15 | 10 | 0 |
| Test (16 / 10 / 26) | 10 | 10 | 0 |

On FLEURS (the saved transcripts above, 891 with noise), homophone errors are rare: 11, 11 and 37 of about 1,500 word substitutions for ivrit.ai, OpenAI and Whisper on clean audio. On clean audio the step lowered Whisper's WER by 0.7 points and ivrit.ai's by 0.06; OpenAI's rose by 0.06 (with noise: −0.6 to −0.7, −0.05 to −0.1, and 0 to −0.1). Most of its changes there do not touch a reference word, and some of those are new errors. It takes 0.8 s per transcript (median, CPU; 90th percentile 1.9 s), which adds to the voice reply's latency. The misses are real words where both spellings fit the sentence (קול/כל, תל/טל, סר/שר): the language model has no audio and prefers the more frequent word.

### Glossary lookup with word forms

[Summary](results/glossary/v1/summary.md). [81 queries](eval_data/glossary/lookups.jsonl): inflected forms that should find an entry, and look-alikes that should find nothing (דלתות, מינוי, כרובית).

| Lookup | Dev (41 / 15 look-alikes) | Test (17 / 8 look-alikes) |
| --- | --- | --- |
| Before (prefixes, raw substrings) | 14 found, 1 false match | 10 found, 0 false matches |
| With word forms | **41**, 0 | **16**, 0 |

The dev queries were written together with the rules. The test queries were written afterwards; one rule (inflected terms inside a longer query) was added after seeing a test miss. The remaining miss, "ההתוויות", names a two-word term with one word.

### Hebrew ASR errors and morphology

[Report](results/asr/fleurs-n100-merged/morphology.md), rescored from the saved FLEURS transcripts. The morpheme error rate splits prefixes with DictaBERT, so a missed ב costs one unit, not a whole word. The spelling-tolerant WER counts words that differ only in ו/י as correct; it is an upper bound, since ו/י can be a real difference (אותו / את).

| Clean audio | WER | Morpheme ER | Spelling-tolerant WER | Word errors: prefix / ו/י spelling / inflection |
| --- | --- | --- | --- | --- |
| ivrit.ai | 21.1% | 18.8% | 18.8% | 9% / 9% / 1% |
| OpenAI `gpt-transcribe` | 20.6% | 18.7% | 18.3% | 9% / 10% / 2% |
| Whisper large-v3-turbo | 30.2% | 26.7% | 26.6% | 8% / 10% / 1% |

About a fifth of the word errors are a prefix or ו/י spelling, not a wrong word; the ranking of the systems does not change. Most of the rest are other words (39–51%) and deleted words (22–32%).

### Code-switching in speech

[Summary](results/code_switching/v1-openai-he/summary.md), with the [clips](results/code_switching/v1-openai-he/audio/). [31 answers](eval_data/code_switching/cases.jsonl) (19 Hebrew with English words, 12 English with Hebrew terms; 6 with unlisted words) go through the speech gate, speech preparation with and without the dictionary, TTS, and back through `gpt-transcribe`. A target counts as heard if the transcript has any accepted spelling in either script; target CER is against the closest accepted spelling. This measures intelligibility to a recognizer, not accent or naturalness.

| Answer (voice) | Condition | Listed heard | Listed CER | Unlisted CER | Other words heard |
| --- | --- | --- | --- | --- | --- |
| English (ElevenLabs) | As written | 8/11 | 5% | 6% | 99% |
| | Romanized | 8/11 | 5% | 34% | 100% |
| Hebrew (OpenAI fallback) | As written | 15/19 | 9% | 13% | 83% |
| | Transliterated | 13/19 | 15% | 13% | 83% |

- **English:** in full-length sentences ElevenLabs already reads Hebrew script well ("Kupat Holim Maccabi", "Teudat Zehut"). Romanization fixed some words ("arnona" was heard as "Arnone" without it) and hurt others, so listed terms are a wash. Romanizing unlisted words from RenikudPlus hurt clearly ("משכנתא" → "Mash canter", "כרטיס מגנטי" → "cartes magnétiques"), so it is off.
- **Hebrew:** the OpenAI voice is unstable with or without the rewrite: some clips drift into another language in both conditions (transcribed as Maltese). The transliteration cost two words, so it is off by default. Gemini, the primary Hebrew voice, is not measured yet (its free-tier quota ran out); run with `--he-tts primary`.
- The recognizer often writes loanwords in Hebrew script (וואטסאפ, מיטינג) or translates them (team → הצוות, password → סיסמאות). Accepted spellings cover the first; the second counts as missed.
- Single clips per condition: differences of one or two words are within the voices' run-to-run variation.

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
