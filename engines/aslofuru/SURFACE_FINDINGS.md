# Valley-wide surfaces — what the maps show

**2026-09-16.** Grid 760 × 640 at 0.0025° (~230 m), bbox 73.9–75.8 E / 33.2–34.8 N, 486,400 pixels, of which 251,469 (51.7%) fall inside the ten Valley districts.

Reproduce: `python scripts/12_surfaces.py` · `13_sensitivity.py` · `14_dem_sensitivity.py` · `15_fuzzy.py` · `16_valley_validation.py`

---

## 1. The two published expert panels are nearly inverse

Renormalised over the six factors that can actually be mapped:

| factor | Maheen & Romshoo | Lone / Fayaz | ratio |
|---|---|---|---|
| **elevation** | **0.391** | 0.058 | **6.8×** |
| temperature | 0.287 | 0.212 | 1.4× |
| slope | 0.149 | 0.231 | 0.6× |
| rainfall | 0.069 | 0.142 | 0.5× |
| aspect | 0.069 | 0.100 | 0.7× |
| **soil texture** | 0.034 | **0.258** | **0.1×** |

Same crop, same valley, same method family, opposite conclusions about what matters. Neither vector has been tested against measured orchard performance.

**Both surfaces use identical class breaks** (Maheen's published ones), so the only thing that differs between the two maps is the weight vector. Weight disagreement is isolated from threshold disagreement by construction.

## 2. Sixty per cent of the Valley changes class depending on whom you believe

| | S1 | S2 | S3 | S4 |
|---|---|---|---|---|
| Maheen weights | 7.4% | 17.8% | 44.6% | 30.2% |
| Lone/Fayaz weights | 3.2% | 46.4% | 50.2% | 0.1% |

**60.3% of pixels inside the Valley districts get a different suitability class.** Mean absolute LS difference 0.593. No pixel differs by two classes — the disagreement is systematic and one-step, not chaotic.

The most striking divergence is at the bottom of the scale: **Maheen calls 30.2% of the bbox "not suitable"; Lone/Fayaz call 0.1%.** That is not a modelling subtlety. It is the difference between "most of this landscape is off-limits to apple" and "almost none of it is", and it follows entirely from whether elevation or soil texture carries the weight.

## 3. Partial replication of the published map — and where it breaks

Clipped to the ten Valley districts:

| | S1 | S2 | S3 | S4 |
|---|---|---|---|---|
| **this run** | 12.7% | 23.3% | 37.2% | **26.9%** |
| **Maheen published** | 15.0% | 34.0% | 25.0% | **26.0%** |

S1 and S4 land within a couple of points, from a different DEM (Copernicus vs SRTM) and a different climate product (CHELSA 925 m vs WorldClim 4.6 km).

The strongest check is independent of the class shares:

> **S1 land in this run has median elevation 1,674 m, IQR 1,629–1,737 m.**
> **Maheen reports S1 land sits mostly 1,650–1,750 m.**

The S2/S3 split is where it diverges, and the cause is identifiable rather than mysterious: **Maheen publishes no class break for elevation classes 2 and 3**, only class percentages. Those two bands are the ones this implementation had to infer, and they are exactly the two classes that disagree. Fixing them needs the original paper's reclassification table, not a better model.

## 4. Robustness: what neither paper reports

AHP weights come from a 9-expert panel that resolved disagreement by discussion, and are published as point estimates with no interval. 200 Monte Carlo draws, weights perturbed multiplicatively and renormalised:

| σ | Maheen: pixels ever changing class | Lone/Fayaz |
|---|---|---|
| 10% | 27.2% | 32.7% |
| 20% | 51.0% | 57.1% |
| 30% | 67.3% | 77.9% |

At a 20% relative perturbation — modest for a consensus-resolved expert elicitation — **half the map is within reach of a different class.**

But the picture is not uniform:

| class | share at σ=20% | range across draws |
|---|---|---|
| S1 | 8.1% | 5.2 – 11.1% |
| S2 | 17.7% | 14.9 – 20.2% |
| **S3** | 51.5% | **31.3 – 64.9%** |
| **S4** | 22.7% | **8.1 – 43.5%** |

**S1 is robust; the S3/S4 boundary is not.** The best land is reliably the best land — but the "not suitable" area swings more than fivefold, from 8% to 44%, on weight noise alone. Any policy statement resting on how much land is *unsuitable* is resting on the weights, not on the terrain.

Fewer than 1% of pixels change class in more than half the draws, so the *modal* map is stable. The instability is at the margins — which is where any expansion decision would be taken.

## 5. Crisp breaks cost about 10% of the map

Both papers use hard thresholds: 1,600 m is class 2, 1,601 m is class 1. Nothing in apple physiology changes across that metre, and the DEM's own vertical error is several metres.

Replacing each step with a linear ramp the width of the measurement resolution (30 m for elevation, 0.5 °C for temperature, 50 mm for rainfall, 5° slope, 10° aspect):

| | mean abs LS shift | pixels changing class |
|---|---|---|
| Maheen | 0.066 | **9.8%** |
| Lone/Fayaz | 0.077 | **9.6%** |

About a tenth of the Valley sits close enough to a break that the crisp/fuzzy choice decides its class. Fuzzy membership does not add information — it declines to assert a precision the source never had.

## 6. The DEM debate is a non-issue

Three 30 m DEMs over the same grid — Copernicus GLO-30, SRTM 1-arcsec (Maheen's DEM), NASADEM:

| pair | elevation MAE | slope MAE | aspect MAE |
|---|---|---|---|
| Copernicus vs SRTM | 4.06 m | 0.30° | 2.9° |
| Copernicus vs NASADEM | 3.69 m | 0.29° | 2.6° |
| SRTM vs NASADEM | 1.82 m | 0.13° | 1.2° |

Resulting suitability classes: **98.5% identical across all three.**

Set against §2, this is the useful contrast: **swapping the DEM moves 1.5% of the map; swapping the expert panel moves 60%.** The methodological anxiety in this literature is pointed at the wrong variable.

---

## What this adds up to

Three of these results are negative or deflationary, and that is the contribution:

1. The choice of elevation model — the thing these papers document most carefully — barely matters.
2. The choice of expert panel — the thing they document least, and never validate — decides most of the map.
3. The stated class shares carry no interval, and the "unsuitable" share is the least stable number in the whole model.

A suitability map published as a single deterministic layer conceals all three. The ledger-and-interval treatment here is the same commitment the evidence graph makes, applied to raster output: **report what the method cannot resolve, rather than picking a number and presenting it as terrain.**

### Carried caveats

- The six-factor renormalisation drops Maheen's LULC weight (0.13), because ESA WorldCover cannot reproduce her "existing horticulture" class. Lone/Fayaz's economic and social criteria (56.5% of their full hierarchy) have no raster at all here — this compares the two panels **on their biophysical factors only**, which flatters neither.
- Elevation classes 2–3 and slope classes 3–4 use inferred breaks; see §3.
- σ in the Monte Carlo is a stated robustness probe, not a measured panel uncertainty. No one has published the latter.
