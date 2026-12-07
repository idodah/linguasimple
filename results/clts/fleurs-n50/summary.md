# CLTS evaluation `fleurs-n50`

- Sources: 50 FLEURS test sentences (≥ 18 English words; seed 13; revision `70bb2e8`), the same sentences in both directions; the human translation is the reference
- Generator and judge: `gpt-5.4-mini-2026-03-17` / `gpt-5.4-mini-2026-03-17`; prompts clts@v1; no level (the instructions as written); max 2 refinements
- Errors (API or parsing): 0

## en-he

Raw strategy output (before refinement):

| Strategy | n | Meaning | Simplicity | Fluency | chrF | Length ratio | Words/sent. | Dep. depth | Number issues | Wrong lang. | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *human translation (not simplified)* | — | — | — | — | — | 1.00 | 17.9 | 2.50 | — | — | — | — |
| composition_st | 50 | 4.90 | 5.00 | 4.98 | 58.4 | 0.99 | 17.4 | 2.41 | 0% | 0% | 2.2 | 799 |
| composition_ts | 50 | 4.90 | 4.98 | 4.94 | 51.5 | 0.87 | 14.9 | 2.21 | 0% | 0% | 2.3 | 842 |
| decomposition_st | 50 | 5.00 | 5.00 | 4.98 | 57.0 | 0.99 | 17.2 | 2.33 | 0% | 0% | 3.0 | 877 |
| decomposition_ts | 50 | 5.00 | 5.00 | 4.96 | 57.7 | 1.03 | 18.3 | 2.45 | 0% | 2% | 3.0 | 923 |
| direct | 50 | 4.98 | 5.00 | 4.98 | 60.4 | 1.05 | 18.6 | 2.60 | 0% | 2% | 2.1 | 717 |

After validation and refinement (what the app delivers):

| Strategy | Revised | Meaning after | Speech blocked | Agreement warnings |
| --- | --- | --- | --- | --- |
| composition_st | 6% | 4.98 | 0% | 6% |
| composition_ts | 14% | 5.00 | 0% | 4% |
| decomposition_st | 0% | 5.00 | 0% | 8% |
| decomposition_ts | 2% | 5.00 | 0% | 4% |
| direct | 6% | 5.00 | 0% | 2% |

Paired difference vs `direct` (same sentences):

| Metric | Strategy | Diff | 95% CI | p (Holm) |
| --- | --- | --- | --- | --- |
| meaning_preservation | composition_ts | -0.08 | -0.18 to +0.00 | 0.540 |
| meaning_preservation | composition_st | -0.08 | -0.24 to +0.02 | 0.915 |
| meaning_preservation | decomposition_ts | +0.02 | +0.00 to +0.06 | 1.000 |
| meaning_preservation | decomposition_st | +0.02 | +0.00 to +0.06 | 1.000 |
| simplicity | composition_ts | -0.02 | -0.06 to +0.00 | 1.000 |
| simplicity | composition_st | +0.00 | +0.00 to +0.00 | 1.000 |
| simplicity | decomposition_ts | +0.00 | +0.00 to +0.00 | 1.000 |
| simplicity | decomposition_st | +0.00 | +0.00 to +0.00 | 1.000 |
| fluency | composition_ts | -0.04 | -0.14 to +0.04 | 1.000 |
| fluency | composition_st | +0.00 | +0.00 to +0.00 | 1.000 |
| fluency | decomposition_ts | -0.02 | -0.08 to +0.04 | 1.000 |
| fluency | decomposition_st | +0.00 | -0.06 to +0.06 | 1.000 |
| chrf | composition_ts | -8.85 | -12.27 to -5.31 | 0.000 |
| chrf | composition_st | -2.00 | -5.03 to +1.01 | 0.211 |
| chrf | decomposition_ts | -2.67 | -5.01 to -0.54 | 0.057 |
| chrf | decomposition_st | -3.40 | -6.28 to -0.35 | 0.058 |
| words_per_sentence | composition_ts | -3.67 | -5.05 to -2.53 | 0.000 |
| words_per_sentence | composition_st | -1.23 | -1.85 to -0.67 | 0.000 |
| words_per_sentence | decomposition_ts | -0.36 | -0.75 to +0.02 | 0.067 |
| words_per_sentence | decomposition_st | -1.45 | -2.23 to -0.76 | 0.000 |

## he-en

Raw strategy output (before refinement):

| Strategy | n | Meaning | Simplicity | Fluency | chrF | Length ratio | Words/sent. | FK grade | Number issues | Wrong lang. | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *human translation (not simplified)* | — | — | — | — | — | 1.00 | 22.9 | 12.29 | — | — | — | — |
| composition_st | 50 | 4.96 | 5.00 | 5.00 | 63.1 | 0.97 | 20.8 | 11.11 | 0% | 0% | 2.2 | 811 |
| composition_ts | 50 | 5.00 | 5.00 | 5.00 | 58.1 | 0.86 | 18.8 | 10.67 | 0% | 0% | 2.1 | 764 |
| decomposition_st | 50 | 5.00 | 4.98 | 4.96 | 67.2 | 1.03 | 22.4 | 11.61 | 0% | 0% | 3.0 | 911 |
| decomposition_ts | 50 | 4.96 | 4.98 | 4.98 | 61.3 | 0.93 | 20.1 | 10.83 | 0% | 0% | 3.0 | 898 |
| direct | 50 | 5.00 | 5.00 | 4.98 | 70.7 | 1.00 | 21.9 | 11.58 | 0% | 0% | 2.0 | 680 |

After validation and refinement (what the app delivers):

| Strategy | Revised | Meaning after | Speech blocked | Agreement warnings |
| --- | --- | --- | --- | --- |
| composition_st | 8% | 5.00 | 0% | 0% |
| composition_ts | 4% | 5.00 | 0% | 0% |
| decomposition_st | 0% | 5.00 | 0% | 0% |
| decomposition_ts | 2% | 4.98 | 0% | 0% |
| direct | 0% | 5.00 | 0% | 0% |

Paired difference vs `direct` (same sentences):

| Metric | Strategy | Diff | 95% CI | p (Holm) |
| --- | --- | --- | --- | --- |
| meaning_preservation | composition_ts | +0.00 | +0.00 to +0.00 | 1.000 |
| meaning_preservation | composition_st | -0.04 | -0.10 to +0.00 | 1.000 |
| meaning_preservation | decomposition_ts | -0.04 | -0.10 to +0.00 | 1.000 |
| meaning_preservation | decomposition_st | +0.00 | +0.00 to +0.00 | 1.000 |
| simplicity | composition_ts | +0.00 | +0.00 to +0.00 | 1.000 |
| simplicity | composition_st | +0.00 | +0.00 to +0.00 | 1.000 |
| simplicity | decomposition_ts | -0.02 | -0.06 to +0.00 | 1.000 |
| simplicity | decomposition_st | -0.02 | -0.06 to +0.00 | 1.000 |
| fluency | composition_ts | +0.02 | +0.00 to +0.06 | 1.000 |
| fluency | composition_st | +0.02 | +0.00 to +0.06 | 1.000 |
| fluency | decomposition_ts | +0.00 | +0.00 to +0.00 | 1.000 |
| fluency | decomposition_st | -0.02 | -0.12 to +0.06 | 1.000 |
| chrf | composition_ts | -12.62 | -15.45 to -9.99 | 0.000 |
| chrf | composition_st | -7.63 | -10.23 to -5.24 | 0.000 |
| chrf | decomposition_ts | -9.39 | -12.37 to -6.60 | 0.000 |
| chrf | decomposition_st | -3.53 | -5.66 to -1.31 | 0.003 |
| words_per_sentence | composition_ts | -3.04 | -4.51 to -1.49 | 0.004 |
| words_per_sentence | composition_st | -1.07 | -2.14 to -0.19 | 0.020 |
| words_per_sentence | decomposition_ts | -1.79 | -2.93 to -0.73 | 0.006 |
| words_per_sentence | decomposition_st | +0.53 | +0.02 to +1.08 | 0.044 |

Meaning / Simplicity / Fluency: LLM judge, 1–5 (same model family as the generator, so read with the human ratings). chrF: character F-score against the human translation (meaning proxy; it also drops with simplification). Length ratio: output words / reference translation words. Number issues / Wrong lang.: deterministic checks. Revised: needed at least one refinement. Speech blocked: a critical issue remained.
