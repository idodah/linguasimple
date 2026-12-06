# CLTS evaluation `fleurs-n50-level3`

- Sources: 50 FLEURS test sentences (≥ 18 English words; seed 13; revision `70bb2e8`), the same sentences in both directions; the human translation is the reference
- Generator and judge: `gpt-5.4-mini-2026-03-17` / `gpt-5.4-mini-2026-03-17`; prompts thesis@v1; level 3; max 2 refinements
- Errors (API or parsing): 0

## en-he

Raw strategy output (before refinement):

| Strategy | n | Meaning | Simplicity | Fluency | chrF | Length ratio | Words/sent. | Dep. depth | Number issues | Wrong lang. | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *human translation (not simplified)* | — | — | — | — | — | 1.00 | 17.9 | 2.50 | — | — | — | — |
| composition_st | 50 | 4.96 | 5.00 | 4.98 | 53.6 | 0.99 | 12.9 | 2.10 | 0% | 2% | 2.1 | 811 |
| composition_ts | 50 | 4.88 | 5.00 | 5.00 | 51.9 | 0.94 | 11.1 | 1.95 | 0% | 0% | 2.5 | 947 |
| decomposition_st | 50 | 4.84 | 5.00 | 4.98 | 54.4 | 0.99 | 13.2 | 2.10 | 0% | 0% | 3.4 | 1069 |
| decomposition_ts | 50 | 4.96 | 4.98 | 5.00 | 56.0 | 1.03 | 13.9 | 2.21 | 0% | 2% | 3.1 | 998 |
| direct | 50 | 4.98 | 5.00 | 4.92 | 58.8 | 1.03 | 17.3 | 2.43 | 0% | 2% | 2.1 | 737 |

After validation and refinement (what the app delivers):

| Strategy | Revised | Meaning after | Speech blocked | Agreement warnings |
| --- | --- | --- | --- | --- |
| composition_st | 8% | 5.00 | 0% | 6% |
| composition_ts | 18% | 5.00 | 0% | 4% |
| decomposition_st | 16% | 4.98 | 0% | 10% |
| decomposition_ts | 6% | 4.98 | 0% | 4% |
| direct | 4% | 4.98 | 0% | 4% |

Paired difference vs `direct` (same sentences):

| Metric | Strategy | Diff | 95% CI | p (Holm) |
| --- | --- | --- | --- | --- |
| meaning_preservation | composition_ts | -0.10 | -0.18 to -0.02 | 0.051 |
| meaning_preservation | composition_st | -0.02 | -0.06 to +0.00 | 1.000 |
| meaning_preservation | decomposition_ts | -0.02 | -0.08 to +0.04 | 1.000 |
| meaning_preservation | decomposition_st | -0.14 | -0.24 to -0.06 | 0.000 |
| simplicity | composition_ts | +0.00 | +0.00 to +0.00 | 1.000 |
| simplicity | composition_st | +0.00 | +0.00 to +0.00 | 1.000 |
| simplicity | decomposition_ts | -0.02 | -0.06 to +0.00 | 1.000 |
| simplicity | decomposition_st | +0.00 | +0.00 to +0.00 | 1.000 |
| fluency | composition_ts | +0.08 | +0.00 to +0.18 | 0.352 |
| fluency | composition_st | +0.06 | +0.00 to +0.12 | 0.352 |
| fluency | decomposition_ts | +0.08 | +0.00 to +0.18 | 0.352 |
| fluency | decomposition_st | +0.06 | -0.02 to +0.18 | 0.352 |
| chrf | composition_ts | -6.88 | -10.93 to -2.89 | 0.006 |
| chrf | composition_st | -5.22 | -8.96 to -1.80 | 0.004 |
| chrf | decomposition_ts | -2.80 | -4.83 to -0.71 | 0.016 |
| chrf | decomposition_st | -4.43 | -8.18 to -0.92 | 0.016 |
| words_per_sentence | composition_ts | -6.25 | -7.91 to -4.57 | 0.000 |
| words_per_sentence | composition_st | -4.47 | -6.03 to -2.97 | 0.000 |
| words_per_sentence | decomposition_ts | -3.42 | -5.01 to -1.92 | 0.000 |
| words_per_sentence | decomposition_st | -4.13 | -5.67 to -2.67 | 0.000 |

## he-en

Raw strategy output (before refinement):

| Strategy | n | Meaning | Simplicity | Fluency | chrF | Length ratio | Words/sent. | FK grade | Number issues | Wrong lang. | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *human translation (not simplified)* | — | — | — | — | — | 1.00 | 22.9 | 12.29 | — | — | — | — |
| composition_st | 50 | 5.00 | 5.00 | 5.00 | 62.6 | 0.97 | 15.8 | 9.13 | 0% | 0% | 2.0 | 795 |
| composition_ts | 50 | 4.98 | 5.00 | 4.96 | 57.2 | 0.91 | 13.6 | 7.79 | 0% | 0% | 2.0 | 779 |
| decomposition_st | 50 | 5.00 | 5.00 | 4.98 | 64.1 | 1.00 | 16.9 | 9.52 | 0% | 0% | 3.1 | 991 |
| decomposition_ts | 50 | 4.94 | 5.00 | 5.00 | 59.0 | 0.92 | 15.8 | 8.97 | 0% | 0% | 3.1 | 975 |
| direct | 50 | 4.98 | 5.00 | 4.98 | 67.1 | 0.99 | 19.4 | 10.24 | 0% | 0% | 2.0 | 719 |

After validation and refinement (what the app delivers):

| Strategy | Revised | Meaning after | Speech blocked | Agreement warnings |
| --- | --- | --- | --- | --- |
| composition_st | 2% | 5.00 | 0% | 0% |
| composition_ts | 2% | 5.00 | 0% | 0% |
| decomposition_st | 4% | 5.00 | 0% | 0% |
| decomposition_ts | 4% | 4.98 | 0% | 0% |
| direct | 2% | 5.00 | 0% | 0% |

Paired difference vs `direct` (same sentences):

| Metric | Strategy | Diff | 95% CI | p (Holm) |
| --- | --- | --- | --- | --- |
| meaning_preservation | composition_ts | +0.00 | +0.00 to +0.00 | 1.000 |
| meaning_preservation | composition_st | +0.02 | +0.00 to +0.06 | 1.000 |
| meaning_preservation | decomposition_ts | -0.04 | -0.10 to +0.00 | 1.000 |
| meaning_preservation | decomposition_st | +0.02 | +0.00 to +0.06 | 1.000 |
| simplicity | composition_ts | +0.00 | +0.00 to +0.00 | 1.000 |
| simplicity | composition_st | +0.00 | +0.00 to +0.00 | 1.000 |
| simplicity | decomposition_ts | +0.00 | +0.00 to +0.00 | 1.000 |
| simplicity | decomposition_st | +0.00 | +0.00 to +0.00 | 1.000 |
| fluency | composition_ts | -0.02 | -0.06 to +0.00 | 1.000 |
| fluency | composition_st | +0.02 | +0.00 to +0.06 | 1.000 |
| fluency | decomposition_ts | +0.02 | +0.00 to +0.06 | 1.000 |
| fluency | decomposition_st | +0.00 | -0.06 to +0.06 | 1.000 |
| chrf | composition_ts | -9.87 | -12.93 to -7.00 | 0.000 |
| chrf | composition_st | -4.43 | -6.63 to -2.41 | 0.000 |
| chrf | decomposition_ts | -8.05 | -10.91 to -5.53 | 0.000 |
| chrf | decomposition_st | -2.93 | -5.17 to -0.80 | 0.008 |
| words_per_sentence | composition_ts | -5.83 | -7.91 to -3.95 | 0.000 |
| words_per_sentence | composition_st | -3.63 | -5.78 to -1.78 | 0.000 |
| words_per_sentence | decomposition_ts | -3.62 | -5.59 to -1.71 | 0.000 |
| words_per_sentence | decomposition_st | -2.52 | -4.54 to -0.86 | 0.000 |

Meaning / Simplicity / Fluency: LLM judge, 1–5 (same model family as the generator, so read with the human ratings). chrF: character F-score against the human translation (meaning proxy; it also drops with simplification). Length ratio: output words / reference translation words. Number issues / Wrong lang.: deterministic checks. Revised: needed at least one refinement. Speech blocked: a critical issue remained.
