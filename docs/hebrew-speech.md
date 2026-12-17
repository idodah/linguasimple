# Hebrew speech

## Hebrew in one minute

This page assumes no Hebrew. Five facts explain most of the problems below.

- **No vowels in everyday text.** Hebrew is written right to left, mostly with consonants. Vowel marks (*nikud*) exist but are left out, so one written word can have several readings.
- **Small words attach to the next word.** *in* (ב), *to* (ל), *like* (כ), *the* (ה) and *and* (ו) are single letters written as prefixes. After *in*, *to* and *like*, the word *the* is not written at all; only the prefix's vowel changes (the "hidden article").
- **Numbers have gender.** *Three* has a masculine and a feminine form, chosen by the noun being counted, and many numbers also change before a noun.
- **Some letters sound alike.** Pairs such as ט/ת (both *t*) and כ/ח (both *kh*) sound the same, so speech recognition can pick the wrong spelling.
- **Acronyms use a special mark.** Hebrew acronyms put a double-quote-like mark (*gershayim*, ״) before the last letter and are read as words.

## Why a voice needs help

Hebrew readers usually infer missing vowels from context. A speech synthesizer has to make that choice aloud. For example, the written form בבית can mean *in a house* or *in the house*. The first vowel changes from *be* to *ba*. The pipeline uses clues from the Hebrew sentence and the English source to choose the reading.

```
speech in:  audio → gpt-transcribe (or ivrit.ai) → homophone respelling → numbers written as numbers → request
speech out: validated Hebrew → normalization → Dicta nikud → RenikudPlus check → hidden article → Gemini TTS
```

## Speech input

The recognizer transcribes in the spoken language. Both corrections retain the original transcript and log changes.

- **Homophones** ([hebrew/homophones.py](../src/linguasimple/hebrew/homophones.py)): each word's respellings with up to two sound-alike letters, if DictaBERT knows them as words, are scored in the sentence by DictaBERT's masked language model. A word changes only when another spelling fits better by `asr.homophone_margin` (6.0, log-likelihood).
- **Numbers** ([hebrew/itn.py](../src/linguasimple/hebrew/itn.py)): spoken numbers are written as a Hebrew text would write them: 11 and above as digits, and any number in a numeric context (percent, money, a time, a date, a unit, a decimal, a range, a phone number). 0–10 otherwise stay words, as do מאה (*hundred*) and אלף (*thousand*) alone. Every gender and construct form (the form a number takes before a noun) is read, and a prefix is kept with a hyphen, for example ב-7 (*at 7*).

  | English meaning | Heard in Hebrew (as words) | Written by the app |
  | --- | --- | --- |
  | At half past seven in the morning / at a quarter to eight | בשבע וחצי בבוקר / ברבע לשמונה | ב-7:30 בבוקר / ב-7:45 |
  | On April 3, 2026 | בשלושה באפריל אלפיים עשרים ושש | ב-3 באפריל 2026 |
  | Seven shekels and ninety agorot / twenty percent | שבעה שקלים ותשעים אגורות / עשרים אחוז | 7.90 ₪ / 20% |

## Speech output

Speech preparation ([speech_prep/](../src/linguasimple/speech_prep/)) runs on the final validated text only. The display text is never changed; only the speech text carries nikud. A failed step falls back to the text without it and never blocks speech. Results are memoized, so "read it again" and "slower" reuse them.

1. **Normalization** (rules): numbers with gender agreement (DictaBERT finds the counted noun), 1 after its noun, ranges, halves, money with agorot, ordinals, dates and times, phone numbers digit by digit, units, and Latin acronyms such as MRI as Hebrew letter names. A meaning check then requires every other Hebrew word to survive and no new digit to appear; otherwise the text is spoken as written.
2. **Nikud** (`dicta_renikud`): Dicta vocalizes the sentence; [RenikudPlus](https://huggingface.co/notmax123/RenikudPlus) predicts each letter's consonant, vowel and stress from the plain text, conditioned on the speaker's and listener's gender. Every word is compared, and disagreements go to RenikudPlus (`renikud.conflict_policy`). With the marks removed, the result must equal the input; only dropped vowel letters (ו and י, consonants that can also stand for a vowel) are repaired. Nikud already in the text is kept. RenikudPlus also marks stress (U+05AB) on words not stressed on the last syllable; only the Gemini voice is sent these marks, since they lowered its WER and raised OpenAI's ([evaluation](evaluation.md#stress-marks-gemini-vs-openai)).
3. **Hidden article:** for every noun DictaBERT splits as *in*/*like*/*to* (ב/כ/ל) + noun, the app decides between *in a house* (*be-*) and *in the house* (*ba-*). Clues are a following adjective, the word *of* (של), a noun in construct form (Hebrew's way of saying *X of Y*), or "the"/"a" in the English source.

The voices take plain text only. SSML, IPA and pronunciation dictionaries are unused. Contextual nikud and expanded numbers guide pronunciation. OpenAI is the Hebrew fallback because it follows nikud; ElevenLabs eleven_v3 often ignored it.
