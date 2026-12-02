# Aslofuru

Aslofuru (अस्लोफ़ुरू / اصل و فروع) is the engine for grafted perennial fruit
trees. It answers one question at a named plot: which cultivar, which
rootstock, and on what evidence.

An apple tree is two plants joined together. The cultivar on top decides the
fruit. The rootstock below decides how big the tree grows, how soon it bears
and how many trees fit on the land. A grower buys both halves at once at a
nursery counter and cannot tell one rootstock from another by looking at it. A
wrong choice shows up only after four or five years, and the orchard is then
kept for about thirty. The seller knows which rootstock it is; the buyer does
not. That gap is what this is for.

## Two halves, kept apart

The land side is measurement. The plant side is reading. They are scored
separately on purpose.

**The site half** samples eight raster layers at one coordinate — elevation,
slope, aspect, mean temperature, rainfall, land cover, soil texture, soil pH —
puts each in a class from 1 (best) to 4 (worst), and combines them as
`LS = sum(Wi*Xi) / sum(Wi)` over the factors that could actually be read. If a
layer is missing at that point the divisor shrinks with it, so a gap is not
quietly treated as good.

Winter chill and soil acidity are not in that score. They are hard limits and
they run on their own. A weighted score lets good factors cancel bad ones,
which is what a weighted score is for, but if a variety needs a thousand
chilling hours and the land gives six hundred then no amount of good soil
fixes it. Mixing the two would let the score hide a failure. So the two run
separately and the answer always names which of them decided.

**The plant half** is a graph of claims taken out of the growing guide, the
research papers, the scheme reports and the pest register. Every edge carries
the document it came from and a grade. Grades D and X are worth 0.00: weak and
second-hand sources can be shown to a grower but must never move a score.
`Provenance.validate()` refuses a grade of A or B when the source is not held,
so trial-grade evidence cannot be claimed second-hand.

The two verdicts are then put together, and both have to be good before the
answer is *plant*. Where the record is silent the answer says the record is
silent. It is never turned into a recommendation.

## Layout

```
varta/
  ontology.py    entity and relation types, evidence grades, provenance
  kg.py          load, validate and query the graph
  score.py       interpretable MCDA over the graph
  catalogue.py   descriptor sheets, provenance per field
  extract.py     rule-based candidate extraction from the PDFs
  site.py        raster sampling and the weighted overlay
  match.py       joins the site verdict to the plant verdict
  surface.py     valley-wide surfaces, disagreement, Monte Carlo, fuzzy
  alerts.py      seven weather rules, consecutive days merged into spells
  reactions.py   how a recorded disease reaction is read
  web/           the local portal, the offline map, the source snapshots
scripts/         01..29, meant to be run in order; to_brapi.py writes the catalogue
tests/           194 tests
data/            the graded edges, the review ledger, the BrAPI catalogue
deploy/          notes and config for putting the portal on a server
```

`PROGRESS.md` is the build log, stage by stage, with what each stage broke.
`EXTRACTION_EVAL.md` is the manual precision measurement on the extractor.
`SURFACE_FINDINGS.md` is what the valley-wide rasters came out as.
`ALERTS.md` is the seven weather rules and where their thresholds come from.

## Running it

Python 3.11. `deploy/requirements.txt` pins what the engine itself needs —
numpy, rasterio, networkx. On top of that, `extract.py` and `web/snapshot.py`
want pymupdf, `surface.py` wants geopandas, and the numbered scripts pull in
shapely (17), xarray (19, 21, 22, 23) and matplotlib (24). Tests need pytest.

```
python -m pytest tests/ -q
python scripts/02_validate_kg.py
python -m varta.web.app          # then http://127.0.0.1:8000
```

The portal binds 127.0.0.1. The map is a pre-built SVG rather than a slippy
map, so there is no tile server to call on every pan. `--lan` opens it to the
network instead and prints a line saying so on startup, because it breaks that
commitment. The one part that does go out is `alerts.py`, which reads
Open-Meteo for the forecast and for the archive of a past date.

## The data it needs, and does not carry

The raster stack is about 2.9 GB and is not in this repository. `site.py`
looks for it two directories above the package:

```
<parent>/data/dem/              Copernicus DEM GLO-30
<parent>/data/climate_chelsa/   CHELSA V2.1 bio1, bio12
<parent>/data/lulc/             ESA WorldCover v200
<parent>/data/soil/             SoilGrids 2020, 0-5 cm
<parent>/data/boundaries/gazetteer.json
```

Set the folders up so that path resolves, or change `DATA` at the top of
`varta/site.py`. `deploy/fetch_data.sh` is what we use to pull the layers.

The generated surfaces are not here either — the six chill rasters, the two LS
surfaces, the class maps, the disagreement layer and the frost-risk layers.
Rebuild them with scripts 12, 21, 22 and 23.

## Standards

The catalogue is written out as BrAPI v2.1 (`/germplasm`, `/variables`) so a
government portal, a nursery system or a breeding database can read it as it
stands. Field names follow FAO/Bioversity MCPD v2.1. Pests and diseases carry
EPPO codes where a code exists; four are reported as uncoded rather than
guessed. UPOV character numbers are left blank because we do not hold TG/14 or
TG/163.

## Rough edges

- The `DATA` path is hard-coded relative to the package. It should be an
  environment variable.
- Six disease rows are graded X. The file on disk named
  `2016_screeningofrootstocks_srivastava.pdf` is in fact a different paper —
  the filename lies. The rows are kept, marked source-not-held, given weight
  zero, and a reprint has been asked for.
- Rootstock and planting density are perfectly confounded in the yield records:
  one rootstock per density. Those rows are typed `confounded_with`, and a test
  fails if anyone converts them back into a recommendation.
- Nothing comes back from the grower. We answer, they plant or walk away, and
  we never learn what happened.
