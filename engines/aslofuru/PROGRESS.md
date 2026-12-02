# VARTA-Seeds — build progress

**As of 2026-09-16.** Python 3.11, 122 tests passing, no manuscript drafted.

```
varta/
  varta/ontology.py    entity + relation types, evidence grades, provenance
  varta/kg.py          load / build / validate / query the graph
  varta/score.py       interpretable MCDA over the graph
  varta/extract.py     rule-based candidate extraction from PDFs
  varta/site.py        raster sampling + Maheen AHP weighted overlay
  varta/match.py       joins site suitability to plant evidence
  varta/surface.py     valley-wide overlay, disagreement, Monte Carlo, fuzzy
  scripts/01..16       ... · surfaces · sensitivity · DEM compare · fuzzy · validation
  tests/               122 tests
  data/edges.csv           31 graded seed edges
  data/edges_extracted.csv 74 reviewed extracted edges
  data/candidates.csv      198 candidates, ALL reviewed
  data/review_ledger.csv   content-keyed review decisions (survive re-extraction)
  EXTRACTION_EVAL.md   manual precision measurement
  SURFACE_FINDINGS.md  valley-wide raster results
  outputs/             5 GeoTIFFs: 2 LS surfaces, 2 class maps, disagreement
```

Run: `python scripts/02_validate_kg.py` · `03_score_demo.py` · `04_extract.py` · `05_review_rootstocks.py` · `06_rescore.py` · `python -m pytest tests/ -q`

---

## Stage 1 — Ontology and provenance ✅

10 entity types, 11 relation types, 5 evidence grades (A–D plus X for "source not held").

The load-bearing decision: **grades D and X carry weight 0.00.** Press reporting and second-hand citations can be shown to a grower but can never move a score. `Provenance.validate()` refuses a grade of A or B when the source is not held, so trial-grade evidence cannot be claimed second-hand. Tests lock both.

## Stage 2 — Knowledge graph ✅

The 31 flat triples in `files/literature_triples.csv` migrated into graded, provenanced edges.

**50 nodes, 31 edges. A=0, B=4, C=8, D=6, X=13 — only 12 of 31 (39%) are scorable.** 12 of the cited sources are not in the folder.

Three problems the audit surfaced:

1. **"Bashir and Ganai et al. 2023" is unverified.** Its graft-take figures (94.25 / 91.49 / 85.63) do not match Rabi et al. 2014, the only graft-take paper held (95.55 / 88.88 / 86.66, and no M.27 tested). So it is a genuinely missing source, not a mislabelled file.
2. **The Mushtaq → Maheen & Romshoo citation error** is corrected on 2 edges and recorded in a `correction` column rather than silently overwritten.
3. **Rehman's rootstock rows are now typed `confounded_with`.** Rootstock is perfectly confounded with planting density in that design — one rootstock per density — so no rootstock effect is separable. A test fails if anyone converts them back into a recommendation.

## Stage 3 — Interpretable MCDA ✅

Scores a candidate against a site and returns the full ledger: what contributed, what was excluded as confounded, and what circulates but is too weak to score.

**Result on the seed graph: all 8 rootstocks returned `NO_EVIDENCE`.** Only the 3 cultivars scored, each on a single grade-B edge.

> ⚠ **Superseded by Stage 5.** That result held for the 31 seed triples only. After the review pass, 7 of 10 rootstocks have a verdict. Do not quote the numbers in this section as current.

`M.9` is the worked example of what the system is for — 1 claim excluded as confounded, 2 claims shown but unscored (the 91.49% graft take and the woolly-aphid susceptibility, both from unheld sources). A grower asking about M.9 learns *what circulates and why none of it is strong enough to act on*.

Two choices, both test-locked:
- No scorable evidence returns `None`, never `0.0` — a zero reads as a measurement.
- `evidence_mass` is reported beside the score, so `+1.00` off one C-grade edge cannot pass as strong support.

## Stage 4 — Extraction ✅ (assistive, not automatic)

Rule-based: a gazetteer of ~60 canonical entities with surface variants, 7 relation cue patterns, plus polarity-trap and hedge flags. Every candidate carries source file, page and the verbatim sentence.

**218 candidates from 43 of 77 PDFs. 34 PDFs yielded nothing. 53 carry a numeric value. 11 auto-flagged.**

**Measured precision: 40% strict, 60% lenient** (20 candidates sampled `seed=42` and labelled by hand — see `EXTRACTION_EVAL.md`). Two failure modes: sentences carrying the vocabulary but asserting nothing, and wrong entity pairing across clauses.

Four defects found and fixed during the build, three by tests:
- self-pairs (`apple scab / apple scab`) — 71 of the first 362 candidates
- `resistance breakdown ... 100 percent mortality` extracted as `resistant_to` — now flagged
- bare `aspect` matching the ordinary English noun
- `NUMERIC` never matching `94.25 %`, because `\b` cannot hold between `%` and a space (numeric capture rose 41 → 53)

## Stage 5 — Review pass, and a corrected headline ⚠️

All 44 rootstock candidates reviewed by hand against the source pages (`scripts/05_review_rootstocks.py` holds the decision table and the reason for every call).

**26 accepted, 18 rejected (59%). Grades A=1, B=17, C=8. Region: Kashmir 11, USA 6, Swat 5, other 4.**

### This overturns the earlier finding

The seed graph said no rootstock was recommendable. That was true **of the 31 seed triples** — and the seed set was badly incomplete. The corpus already held rootstock evidence that had never been entered:

| | seed only | after review |
|---|---|---|
| edges | 31 | 57 |
| scorable | 12 (39%) | 38 (67%) |
| grade A | 0 | 1 |
| rootstocks with a verdict | 0 of 10 | 7 of 10 |

The grade-A edge is **Marini 2020 (NC-140)** — multi-site, multi-year, and it measures the rootstock × site interaction rather than assuming it. Eleven accepted edges are Kashmir-measured, including MM.106 vs M.9 yields of 16.55/20.19 vs 13.79/18.65 kg/tree.

**Also resolved:** the unverified "Bashir and Ganai 2023" graft-take figures are now superseded by Rabi et al. 2014, which is held and checkable — MM.106 95.55%, M.26 89.77%, M.9 88.88%, MM.111 86.66%, crab 75.10%. The old edges stay in the graph, still graded X, so the discrepancy is visible rather than erased.

### Two scoring bugs the review exposed

1. **Comparative claims credited to the loser.** Subject matching was a substring test, so "MM.106 had higher TSS than M.9" scored *for* M.9. It pushed M.9 to **+0.91** on 14 edges, nine of which said a rival beat it. Now matched on subject only, with a separate `comparative` channel so the grower still sees them.
2. **Trait values scored as positive.** `has_trait_value` has no inherent direction — "lower yield efficiency than G.935" was worth **+0.35**. Trait values and suitability claims are now `informational`: reported with their numbers, never scored.

After both fixes M.9 reads **CONFLICTED, +0.00** on two C-grade edges — one favourable yield claim, one susceptibility warning from the SKUAST-K Package of Practices — with three measured values and nine comparative claims shown but unscored. That is what the evidence actually supports.

## Stage 6 — Remaining 174 candidates reviewed ✅

Every candidate in the corpus has now been read against its source page. Decisions and reasons: `scripts/07_review_rest.py`.

**48 accepted, 126 rejected (28%).** Combined with Stage 5: **74 of 218 accepted overall (34%)**.

| | seed | + rootstocks | + rest |
|---|---|---|---|
| edges | 31 | 57 | **105** |
| nodes | 50 | 83 | **145** |
| scorable | 12 (39%) | 38 (67%) | **84 (80%)** |
| grades | A0 B4 C8 D6 X13 | A1 B21 C16 D6 X13 | **A1 B38 C45 D8 X13** |

### Why rejection is so high, precisely

| n | reason |
|---|---|
| 44 | entity pairing wrong — crosses clauses, or "Lal Ambri" matched as "Ambri" |
| 42 | methods, background or aim — no claim asserted |
| 26 | duplicate sentence (a paper filed twice, or repeated in a summary) |
| 7 | not apple (pear, plum, peach, chilli, saffron, citrus) |
| 6 | subject rootstock or cultivar not named in the sentence |
| 1 | hedged or speculative |

Two of these are cheap to fix and would lift acceptance materially: clause-level pairing (44) and a claim-verb filter (42). The 26 duplicates are a corpus problem, not an extractor problem — `s41324-025-00611-6Fayaz....pdf` is byte-identical to the Maheen & Romshoo file, and Rehman is filed three times.

### What the graph can now say about cultivars

The scab picture is the most decision-relevant thing in the corpus, and it is unambiguous:

- **Ambri — CONTRAINDICATED, −1.00**, on two grade-B edges. Susceptible to all four races (0), (1), (2), (1,2), and confirmed susceptible by challenge inoculation. The Kashmir heritage cultivar is the one with no scab defence.
- **Maharaji (White Dotted Red) — SUPPORTED, +1.00.** Scab-resistant, Kashmir-adapted, and barely discussed.
- **Red Delicious — CONTRAINDICATED, −1.00** on three C-grade edges, while carrying the corpus's best measured yield (Camspur, 2.66 kg/tree, yield efficiency 1.03 kg/cm²). It dominates the Kashmir belt, and the same paper names that dominance as the reason the pathogen adapted.

A cultivar can be simultaneously the best yielder on record and contraindicated on disease. The ledger shows both; a single score would not.

### One error of mine, caught by the ledger

I first entered the CITH Priame scab-resistance edge with subject `Ambri`, because the hybrid is `Prima × Ambri`. That credited Ambri with resistance it does not have — the resistance comes from Prima. Ambri went from **CONFLICTED −0.55** to its correct **CONTRAINDICATED −1.00** once the subject was fixed to `CITH Priame`. The correction is recorded in the edge note, because a nursery selling "CITH Ambri" lines could make exactly this slip.

## Stage 7 — The two extractor fixes, and what they actually bought ⚠️

`EXTRACTION_EVAL.md` predicted that clause-level pairing and a claim-verb filter would address 86 of 126 rejections. **They did not.**

**Result: 218 → 198 candidates. 20 false positives removed, 0 true positives lost. Precision 33.9% → 37.4%.**

A real improvement, but a fraction of the predicted one. Most methods-flavoured and cross-clause sentences also contain claim verbs and result words, so they survive any filter blunt enough to be safe.

### The first attempt was much worse than no change at all

Written as specified, the two filters cut the corpus to 152 candidates and **destroyed 19 accepted edges**, including the two best findings in the whole project — `Ambri susceptible_to apple scab` and `Maharaji resistant_to apple scab`. Both were killed by the methods filter, because their source sentence frames the study *and* states the finding in one breath:

> "the current study explores the transcriptome profiling of ... 'Prima', 'Florina', and 'White Dotted Red' ... being scab-resistant, and 'Red Delicious', 'Ambri', and 'Vista Bella' being susceptible"

A precision filter that deletes your best evidence is not an improvement. Three corrections followed:

1. **`followed by` and `and maximum/minimum` are not clause boundaries.** They continue one comparative claim. Splitting there destroyed the comparison that carried the numbers.
2. **Section headings are stripped, not rejected.** "Results and Discussion Phosphorous Comparing the leaf phosphorous content ... significantly higher" is a result behind a running head.
3. **A methods sentence is dropped only if it reports nothing** — no number and no result word.

Plus a fallback: when contrastive splitting leaves one entity per clause ("Red Chief yielded 17.53 **whereas** Super Chief yielded 15.60"), the whole sentence is used and flagged `cross_clause`, rather than the comparison being discarded.

### Two more regex bugs, both caught by tests

- `STRUCTURAL` used `\s*\d`, which cannot match across `Fig. 4` — a word boundary does not hold between `g` and `.`. Figure captions were never being filtered.
- `CLAIM_VERB` had `seem(?:s|ed)`, requiring a suffix, so bare "seem to be the major reasons" never matched and dropped a grade-C edge.

### Review survives re-extraction

Review decisions were keyed by row index, so re-running the extractor would have silently reattached 218 hand-made judgements to the wrong sentences. `08_freeze_review_ledger.py` rekeys them to a hash of `(file, page, sentence)` and `09_reapply_review.py` re-applies them, reporting **lost accepts** — previously accepted claims the new extractor no longer emits. That number is the only honest way to see whether a precision gain was paid for in recall. It is now **0**.

An accepted edge is a judgement about the *sentence*, not about the extractor's auto-pair, so when clause splitting moved a pair (8 cases) the hand-written subject stands and the move is recorded in the edge note.

## Stage 8 — Rasters wired in ✅

`varta/site.py` samples the 3.7 GB stack at a point and runs Maheen & Romshoo's weighted overlay, LS = Σ Wi·Xi, with their published weights (elevation 0.34, temperature 0.25, slope 0.13, LULC 0.13, rainfall 0.06, aspect 0.06, soil texture 0.03; λmax 7.30, CI 0.050, CR 0.0379).

Layers: Copernicus GLO-30 (elevation, plus slope and aspect by Horn's method), CHELSA bio1/bio12, ESA WorldCover, SoilGrids texture and pH.

### Three honesty constraints, all test-locked

1. **Inferred thresholds are labelled.** The paper publishes class breaks for temperature, rainfall and aspect, but for slope classes 3–4 and elevation classes 2–3 it reports only class *percentages*. Those gaps are filled with explicit assumptions and every result prints `*inferred break*` against them. A reader can tell Maheen's numbers from mine.
2. **A missing layer shrinks the evaluated weight; it is never scored as average.** Defaulting a missing factor to the middle would launder absence into evidence. Results print the share of AHP weight actually evaluated.
3. **The inputs are deliberately not the paper's.** Maheen used SRTM and WorldClim at ~4.6 km; this uses Copernicus and CHELSA at ~925 m. The climate layer carries the second-highest weight and was the paper's least resolved input, so the substitution is the point — and it means disagreement with the published map is partly a data difference.

Two of Maheen's own definitions could not be applied cleanly, and are recorded rather than smoothed over:

- **LULC.** Maheen's class 1 is "existing horticulture", which WorldCover cannot separate from other tree cover. An orchard pixel therefore cannot score 1 here; the best a tree-covered pixel reaches is 3.
- **Aspect.** The paper's own listing places "north" in both class 2 and class 4. Both cannot hold. North is treated as class 4, consistent with the stated reason (insufficient sunlight).

### A data bug worth reporting

**SoilGrids declares no nodata value and uses 0 instead** — 4.3% of the pH tile. Unhandled, SKUAST-K Shalimar came back with pH 0.0 and clay/sand/silt 0.0%, which the texture triangle happily classified as a valid soil and scored as *highly suitable*. A fabricated class, weighted and folded into the total, with nothing on screen to show it was invented. Now caught, and the factor reports as not evaluated.

## Stage 9 — Site and evidence joined, not blended ✅

`varta/match.py` answers the two questions separately and says which one decided the advice:

| | question | source |
|---|---|---|
| site | can apple grow here at all? | rasters |
| plant | what is known about *this* cultivar? | the graph |

Blending them into one score would be the easy move and the wrong one. The working example:

```
Ambri @ Kadder, Kulgam
ADVICE: AVOID -- CULTIVAR
SITE    LS 1.22 -> highly suitable
PLANT   contraindicated -1.00 (evidence mass 1.20)
        -0.60  susceptible to all four scab races (0),(1),(2),(1,2)   [B]
        -0.60  susceptible, challenge inoculation                     [B]
```

The land is excellent. The cultivar is the problem. A single blended number would have averaged those into something unremarkable, and the grower would never learn which half to act on — whether to change plot or change plant. `Maharaji` on the same pixel returns **PLANT**.

## Stage 10 — Region transfer made explicit ⚠️

Until now the scorer treated a rootstock result from Swat or New York exactly like one measured in Shopian. That is the same silent substitution the paper is about, sitting inside the tool meant to expose it.

`Provenance.region` is now populated for all 123 edges, and evidence splits into two channels:

- **local** — measured in Kashmir (47 edges). Only these produce a score.
- **transferred** — real evidence measured elsewhere (58 edges, incl. 31 seed triples that never recorded a region). Reported in full, with the region named, but never scored.

**No transfer penalty constant is applied anywhere.** Any such multiplier would be invented, and inventing one is what the rest of this codebase exists to avoid. The two channels are shown separately and the reader decides.

An unstated region is **not** treated as local — absence of a stated region is not evidence that the work was done here. A new verdict, `TRANSFERRED_ONLY`, marks a candidate that has scorable evidence, none of it local.

### What this does to the results

| | before | after |
|---|---|---|
| rootstocks with a local verdict | 7 of 10 | **1 of 10** |
| rootstocks `transferred_only` | — | **6** |
| cultivars with a local verdict | 8 of 11 | **7 of 11** |

**MM.106 is the case that makes the argument.** It carries **ten Kashmir-measured trait values** — yields of 16.55/20.19 kg/tree against M.9's 13.79/18.65, leaf P, K and Mg, graft take, TSS, plant height. And **not one directional claim measured in Kashmir**. The only two valenced edges are the root-rot caveat from Swat and a fruit-set claim with no stated region.

So the Kashmir data says *how much* MM.106 yields, and says nothing about *whether to plant it*. The directional advice circulating locally is imported. The system now says so instead of laundering it:

```
MM.106 @ Kadder, Kulgam
ADVICE: CANNOT ADVISE LOCALLY -- EVIDENCE IS ALL FROM ELSEWHERE
SITE    LS 1.22 -> highly suitable
PLANT   transferred_only
        > -0.60  susceptible to root rot ... only where root rot is absent  [B] <Swat, Pakistan>
        > +0.35  highest fruit set, yield and productivity               [C] <not stated>
```

That is a harder, more useful answer than a confident recommendation, and it is the one the evidence supports.

## Stage 11 — Valley-wide surfaces ✅

Full write-up: **`SURFACE_FINDINGS.md`**. Headlines:

- **The two published expert panels are nearly inverse.** Maheen puts 0.391 of the biophysical weight on elevation and 0.034 on soil texture; Lone/Fayaz put 0.058 and 0.258. Both surfaces were run with *identical* class breaks, so weight disagreement is isolated from threshold disagreement by construction.
- **60.3% of the Valley changes suitability class** depending on which panel you believe. Maheen calls 30.2% of the bbox "not suitable"; Lone/Fayaz call 0.1%.
- **Partial replication achieved.** Clipped to the ten Valley districts: S1 12.7% vs published 15.0%, S4 26.9% vs 26.0%. The strongest check is independent of shares — S1 land here has median elevation **1,674 m, IQR 1,629–1,737 m**, against Maheen's published **1,650–1,750 m**, from a different DEM and a different climate product. Where it diverges (S2/S3) is exactly where this implementation had to **infer** the class breaks the paper never published.
- **Monte Carlo, 200 draws, σ=20%: half the map is within reach of a different class.** S1 is robust (5.2–11.1%); the S4 share swings **8.1–43.5%**. Any claim about how much land is *unsuitable* rests on the weights, not the terrain. Neither paper reports an interval.
- **Fuzzy vs crisp: ~10% of pixels change class.** 1,600 m and 1,601 m are a whole class apart under published breaks, on a DEM with several metres of vertical error.
- **The DEM debate is a non-issue.** Copernicus, SRTM and NASADEM agree on **98.5%** of classes; elevation MAE 4 m, slope MAE 0.3°. Swapping the DEM moves 1.5% of the map; swapping the expert panel moves 60%.

Five GeoTIFFs in `outputs/`. Three of the six results are deflationary, and that is the contribution: the variable this literature documents most carefully barely matters, and the one it never validates decides the map.

---

## What this means

The system works and the ledger is the product, not the number. Two findings, and the second corrects the first:

1. **The evidence base is thin and unevenly distributed.** 67% of the graph is scorable after review, but exactly one edge is grade A, and the strongest rootstock claims come from the USA and Pakistan rather than Kashmir.
2. **The information was already in the corpus and had not been entered.** The seed graph's confident "no rootstock evidence" was an artefact of an incomplete hand-built triple set. That is itself the paper's argument in miniature — an authoritative-looking recommendation resting on whatever happened to be typed in, with no way for the reader to tell. The difference here is that the ledger makes it visible.

Three bugs in this stage alone produced *plausible, confident, wrong* scores. Every one was caught by looking at the ledger rather than the number.

## Not done

- **174 of 218 candidates still unreviewed** — the non-rootstock ones (cultivars, sites, stresses, suitability factors). Same review pass needed.
- **No chill.** Blocked on the SKUAST-K daily series.
- **No nursery-counter data.** The paper's own subject. Primary collection, not a download.
