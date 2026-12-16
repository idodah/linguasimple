# Hebrew speech

```
speech in:  audio → gpt-transcribe (or ivrit.ai) → homophone respelling → numbers written as numbers → request
speech out: validated Hebrew → normalization → Dicta nikud → RenikudPlus check → hidden article → Gemini TTS
```

## Speech input

The recognizer transcribes in the spoken language. Both corrections retain the original transcript and log changes.

- **Homophones** ([hebrew/homophones.py](../src/linguasimple/hebrew/homophones.py)): each word's respellings with up to two sound-alike letters, if DictaBERT knows them as words, are scored in the sentence by DictaBERT's masked language model. A word changes only when another spelling fits better by `asr.homophone_margin` (6.0, log-likelihood).
- **Numbers** ([hebrew/itn.py](../src/linguasimple/hebrew/itn.py)): spoken numbers are written as a Hebrew text would write them: 11 and above as digits, and any number in a numeric context (percent, money, a time, a date, a unit, a decimal, a range, a phone number). 0–10 otherwise stay words, as do מאה and אלף alone. Every gender and construct form is read, and a prefix is kept with a hyphen.

  | Heard | Written |
  | --- | --- |
  | בשבע וחצי בבוקר / ברבע לשמונה | ב-7:30 בבוקר / ב-7:45 |
  | בשלושה באפריל אלפיים עשרים ושש | ב-3 באפריל 2026 |
  | שבעה שקלים ותשעים אגורות / עשרים אחוז | 7.90 ₪ / 20% |

## Speech output

Speech preparation ([speech_prep/](../src/linguasimple/speech_prep/)) runs on the final validated text only. The display text is never changed; only the speech text carries nikud. A failed step falls back to the text without it and never blocks speech. Results are memoized, so "read it again" and "slower" reuse them.

1. **Normalization** (rules): numbers with gender agreement (DictaBERT finds the counted noun), 1 after its noun, ranges, halves, money with agorot, ordinals, dates and times, phone numbers digit by digit, units, and Latin acronyms as Hebrew letter names. A meaning check then requires every other Hebrew word to survive and no new digit to appear; otherwise the text is spoken as written.
2. **Nikud** (`dicta_renikud`): Dicta vocalizes the sentence; [RenikudPlus](https://huggingface.co/notmax123/RenikudPlus) predicts each letter's consonant, vowel and stress from the plain text, conditioned on the speaker's and listener's gender. Every word is compared, and disagreements go to RenikudPlus (`renikud.conflict_policy`). With the marks removed, the result must equal the input; only dropped vowel letters (ו/י) are repaired. Nikud already in the text is kept.
3. **Hidden article:** for every noun DictaBERT splits as ב/כ/ל + noun, a following adjective or של, a construct noun, or "the"/"a" in the English source sets the prefix vowel.

The voices take plain text only. SSML, IPA and pronunciation dictionaries are unused. Contextual nikud and expanded numbers guide pronunciation. OpenAI is the Hebrew fallback because it follows nikud; ElevenLabs eleven_v3 often ignored it.
