# NLU evaluation `v2`

- 64 requests (eval_data/nlu/requests.jsonl), 30 in Hebrew
- `llm`: route_request with `gpt-5.4-mini-2026-03-17` (prompt nlu@2), 0 fell back to rules; mean latency 1.08 s. `rules`: the keyword baseline
- Only the fields in each gold frame are scored; strings compared after trimming whitespace, quotes and final punctuation

| Metric | llm | rules |
| --- | --- | --- |
| intent accuracy | 97% | 83% |
| frame accuracy | 97% | 75% |
| slot: level | 2/2 | 0/2 |
| slot: level_change | 5/5 | 3/5 |
| slot: source_text | 32/32 | 28/32 |
| slot: speed_change | 5/5 | 5/5 |
| slot: target_language | 28/28 | 28/28 |
| slot: term | 8/8 | 6/8 |
| slot: uses_previous_output | 16/16 | 15/16 |
| frames: adversarial | 8/8 | 7/8 |
| frames: explain_term | 8/8 | 6/8 |
| frames: follow_up | 15/16 | 12/16 |
| frames: lang:en | 33/34 | 26/34 |
| frames: lang:he | 29/30 | 22/30 |
| frames: simplify | 5/6 | 1/6 |
| frames: translate | 6/6 | 5/6 |
| frames: translate_simplify | 12/12 | 9/12 |
| frames: unknown | 8/8 | 8/8 |

McNemar (exact) on whole-frame correctness: llm only right on 14, rules only right on 0, p = 0.0001.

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
