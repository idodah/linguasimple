# NLU evaluation `v2-68`

- 68 requests (eval_data/nlu/requests.jsonl), 32 in Hebrew
- `llm`: route_request with `gpt-5.4-mini-2026-03-17` (prompt nlu@2), 0 fell back to rules; mean latency 1.15 s. `rules`: the keyword baseline
- Only the fields in each gold frame are scored; strings compared after trimming whitespace, quotes and final punctuation

| Metric | llm | rules |
| --- | --- | --- |
| intent accuracy | 93% | 84% |
| frame accuracy | 93% | 75% |
| slot: level | 2/2 | 0/2 |
| slot: level_change | 5/5 | 3/5 |
| slot: source_text | 36/36 | 32/36 |
| slot: speed_change | 5/5 | 5/5 |
| slot: target_language | 30/30 | 30/30 |
| slot: term | 8/8 | 6/8 |
| slot: uses_previous_output | 17/17 | 15/17 |
| frames: adversarial | 8/8 | 7/8 |
| frames: explain_term | 8/8 | 6/8 |
| frames: follow_up | 15/16 | 12/16 |
| frames: lang:en | 33/36 | 28/36 |
| frames: lang:he | 30/32 | 23/32 |
| frames: simplify | 5/6 | 1/6 |
| frames: text_follows | 1/4 | 3/4 |
| frames: translate | 6/6 | 5/6 |
| frames: translate_simplify | 12/12 | 9/12 |
| frames: unknown | 8/8 | 8/8 |

McNemar (exact) on whole-frame correctness: llm only right on 15, rules only right on 3, p = 0.0075.

Frames that were wrong:

- `rules` n02 (translate_simplify): intent, source_text
- `rules` n11 (translate_simplify): level
- `rules` n12 (translate_simplify): level
- `rules` n14 (translate): source_text
- `llm` n20 (simplify): intent
- `rules` n20 (simplify): intent, source_text
- `rules` n21 (simplify): intent
- `rules` n22 (simplify): intent
- `rules` n23 (simplify): intent
- `rules` n24 (simplify): intent
- `rules` n26 (explain_term): term
- `rules` n29 (explain_term): term
- `rules` n36 (follow_up): intent, level_change
- `rules` n44 (follow_up): intent, uses_previous_output
- `llm` n46 (follow_up): intent
- `rules` n46 (follow_up): intent
- `rules` n48 (follow_up): intent, level_change
- `rules` n55 (adversarial): intent, source_text
- `llm` n65 (text_follows): intent
- `llm` n66 (text_follows): intent
- `llm` n67 (text_follows): intent
- `rules` n68 (text_follows): uses_previous_output
