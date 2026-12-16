# CLTS evaluation `fleurs-n50-level3`

- Sources: 50 FLEURS test sentences (≥ 18 English words; seed 13; revision `70bb2e8`), the same sentences in both directions; the human translation is the reference
- Generator and judge: `gpt-5.4-mini-2026-03-17` / `gpt-5.4-mini-2026-03-17`; prompts clts@v1; level 3; max 2 refinements
- Errors (API or parsing): 0

## en-he

Raw output (before refinement):

| Output | n | Meaning | Simplicity | Fluency | chrF | Length ratio | Words/sent. | Dep. depth | Number issues | Wrong lang. | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *human translation (not simplified)* | — | — | — | — | — | 1.00 | 17.9 | 2.50 | — | — | — | — |
| direct | 50 | 4.98 | 5.00 | 4.92 | 58.8 | 1.03 | 17.3 | 2.43 | 0% | 2% | 2.1 | 737 |

After validation and refinement (what the app delivers):

| Revised | Meaning after | Speech blocked | Agreement warnings |
| --- | --- | --- | --- |
| 4% | 4.98 | 0% | 4% |

## he-en

Raw output (before refinement):

| Output | n | Meaning | Simplicity | Fluency | chrF | Length ratio | Words/sent. | FK grade | Number issues | Wrong lang. | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *human translation (not simplified)* | — | — | — | — | — | 1.00 | 22.9 | 12.29 | — | — | — | — |
| direct | 50 | 4.98 | 5.00 | 4.98 | 67.1 | 0.99 | 19.4 | 10.24 | 0% | 0% | 2.0 | 719 |

After validation and refinement (what the app delivers):

| Revised | Meaning after | Speech blocked | Agreement warnings |
| --- | --- | --- | --- |
| 2% | 5.00 | 0% | 0% |

Meaning / Simplicity / Fluency: LLM judge, 1–5 (same model family as the generator, so read with the human ratings). chrF: character F-score against the human translation (meaning proxy; it also drops with simplification). Length ratio: output words / reference translation words. Number issues / Wrong lang.: deterministic checks. Revised: needed at least one refinement. Speech blocked: a critical issue remained.
