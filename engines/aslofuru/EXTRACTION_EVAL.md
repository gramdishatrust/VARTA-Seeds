# Extraction evaluation — manual precision estimate

**Date:** 2026-09-16 · **Corpus:** 77 PDFs in `project papers/` · **Output:** 218 candidates from 43 PDFs (34 yielded nothing) · 11 auto-flagged (`polarity_trap` / `hedged`), 207 clean.

## Method

20 clean candidates sampled at random (`random.seed(42)`) from `data/candidates.csv` and labelled by reading the extracted sentence against the relation and entity pair. Three labels:

- **correct** — the relation and both entities are right; the sentence asserts the claim
- **partial** — a real claim is present but the entity pair or direction is wrong
- **reject** — no claim (methods, background, glossary, table fragment), or the relation is wrong

## Result

| Label | n | |
|---|---|---|
| correct | 8 | 40% |
| partial | 4 | 20% |
| reject | 8 | 40% |

**Strict precision 40%. Lenient (correct + partial) 60%.**

Recall was not measured — that needs an annotated gold set, which does not exist for this corpus.

## The two failure modes

**1. Sentences that contain the vocabulary but assert nothing (5 of 8 rejects).**
Methods statements, glossary entries and table fragments carry entity names and a cue word without making a claim. Example: *"Results and Discussion The data recorded in present investigation on fruit yield and quality characteristics..."* — a section heading, extracted as `yield has_trait_value fruit weight`.

**2. Wrong entity pairing (all 4 partials).**
The extractor takes the first two distinct entities in reading order. When a sentence names four, that pairing is often wrong. Example: *"Maximum fruit acidity was recorded in Firdous on M-9 rootstock and maximum fruit sugar was recorded in Lal Ambri on semi-dwarfing rootstock"* — a real claim, paired as `M.9 / Ambri`, which crosses the two clauses and is wrong.

## What this means for the design

40% strict precision is **not** a usable auto-ingest rate, and the extractor was never intended to be one. It is assistive: every candidate carries `source_file`, `page` and the verbatim `sentence`, so a reviewer confirms or rejects against the original in seconds, and `status` defaults to `unreviewed`. Nothing reaches the graph without that pass.

Worth stating in the paper rather than hiding: **the binding constraint is not extraction difficulty.** Even at 100% precision this corpus does not contain replicated Kashmir rootstock trials. Better NLP would surface the same absence faster.

## Cheapest improvements, in order

1. **Drop sentences with no finite claim verb** — would remove most of failure mode 1.
2. **Pair entities by clause** rather than by document order — split on `and` / `while` / `whereas` before pairing. Addresses all four partials.
3. **Require a numeric value for `has_trait_value`** — it is the largest relation class (86 of 218) and the noisiest; only 53 of 218 candidates carry a number.

## Reproduce

```bash
python scripts/04_extract.py
```


---

# Outcome of the proposed improvements (2026-09-16)

The three improvements above were implemented. **The estimate in this document was too optimistic.**

| | before | after |
|---|---|---|
| candidates | 218 | 198 |
| accepted | 74 | 74 |
| precision | 33.9% | **37.4%** |

**20 false positives removed, 0 true positives lost.** The predicted 86-of-126 reduction did not materialise: most methods and cross-clause sentences also contain claim verbs and result words, so they survive any filter blunt enough to be safe.

The first implementation was actively harmful — 152 candidates, 19 accepted edges destroyed including both headline scab results. See PROGRESS.md Stage 7 for what had to be walked back.
