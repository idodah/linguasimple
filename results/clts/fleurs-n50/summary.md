# CLTS evaluation `fleurs-n50`

- Sources: 50 FLEURS test sentences (≥ 18 English words; seed 13; revision `70bb2e8`), the same sentences in both directions; the human translation is the reference
- Generator and judge: `gpt-5.4-mini-2026-03-17` / `gpt-5.4-mini-2026-03-17`; prompts clts@v1; no level (the instructions as written); max 2 refinements
- Errors (API or parsing): 0

## en-he

Raw output (before refinement):

| Output | n | Meaning | Simplicity | Fluency | chrF | Length ratio | Words/sent. | Dep. depth | Number issues | Wrong lang. | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *human translation (not simplified)* | — | — | — | — | — | 1.00 | 17.9 | 2.50 | — | — | — | — |
| direct | 50 | 4.98 | 5.00 | 4.98 | 60.4 | 1.05 | 18.6 | 2.60 | 0% | 2% | 2.1 | 717 |

After validation and refinement (what the app delivers):

| Revised | Meaning after | Speech blocked | Agreement warnings |
| --- | --- | --- | --- |
| 6% | 5.00 | 0% | 2% |

## he-en

Raw output (before refinement):

| Output | n | Meaning | Simplicity | Fluency | chrF | Length ratio | Words/sent. | FK grade | Number issues | Wrong lang. | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *human translation (not simplified)* | — | — | — | — | — | 1.00 | 22.9 | 12.29 | — | — | — | — |
| direct | 50 | 5.00 | 5.00 | 4.98 | 70.7 | 1.00 | 21.9 | 11.58 | 0% | 0% | 2.0 | 680 |

After validation and refinement (what the app delivers):

| Revised | Meaning after | Speech blocked | Agreement warnings |
| --- | --- | --- | --- |
| 0% | 5.00 | 0% | 0% |

Meaning / Simplicity / Fluency: LLM judge, 1–5 (same model family as the generator, so read with the human ratings). chrF: character F-score against the human translation (meaning proxy; it also drops with simplification). Length ratio: output words / reference translation words. Number issues / Wrong lang.: deterministic checks. Revised: needed at least one refinement. Speech blocked: a critical issue remained.
