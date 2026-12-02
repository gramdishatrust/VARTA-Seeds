# Running the tool

```bash
cd varta
python -m varta.web.app
```

Then open **http://127.0.0.1:8000**. It opens your browser automatically.

To use a different port: `python -m varta.web.app 8080`

## What it needs

Python 3.11 with `rasterio` and `networkx`, and the `data/` folder with the
raster stack. Nothing else — the server is written against the Python standard
library, so there is no web framework to install and no build step.

If `data/dem/` is missing the app still runs; every site reads as *"could not
read this location"* and only the evidence half works.

## What it does

Pick a location three ways — **District → Tehsil → Village** dropdowns, a
**search box** over every name, or by **clicking a district on the map** — or
type coordinates directly. Then it reports:

- **the land** — elevation, slope, temperature, rainfall, land cover, soil pH,
  and the suitability class from the published AHP weighted overlay
- **each cultivar and rootstock** — what the evidence actually supports here,
  in plain words rather than a score
- **the full ledger** behind any row, on click, with the citation, the evidence
  grade, and where the study was done

## Where the locations come from

`data/boundaries/gazetteer.json`, built by `scripts/17_build_gazetteer.py`
from two sources:

- **GADM 4.1 admin-2** for the district polygons, so district names match the
  rest of the project.
- **GeoNames** for tehsils and settlements as points. GADM's level 3 for J&K
  is unusable — every unit is literally named `n.a.(7)`.

Coverage: **13 apple districts, 125 tehsils, 6,285 villages.** Membership is
decided by point-in-polygon against the district polygons, not by GeoNames'
own admin codes, which are unreliable here.

91% of villages attach to their tehsil by an official admin code. The
remaining 9% are attached to the nearest tehsil in the same district and are
**marked with an asterisk** in the dropdown, with a note when selected. That
distinction is not cosmetic — a proximity guess is not an administrative fact.

## Why the map has no basemap

A slippy map needs a tile server, which means an outbound request for every
pan and zoom, and that would break the promise below. The map is drawn as
plain SVG from the district polygons already on disk. It is enough to point at
a district and see where a village sits; it is not a substitute for a real
basemap, and it does not pretend to be.

## The three design commitments, kept

- **No registration.** There is no account, no login, no form.
- **Nothing leaves the machine.** The server binds to `127.0.0.1` and there is
  no outbound request anywhere in `app.py`. Orchard coordinates are typed,
  used, and discarded.
- **Every recommendation is inspectable.** Click any row and you see the exact
  claims behind it, graded, with the source named.

## Reading the answers

| What it says | What it means |
|---|---|
| **Evidence supports this here** | The land suits apple and the Kashmir-measured evidence is favourable |
| **The land is fine — this plant is the problem** | Change the planting material, not the plot |
| **This land is the problem** | Whatever you plant, the site scores poorly |
| **Only evidence from outside Kashmir** | Real studies exist, all from a different climate |
| **Nobody has measured this** | No scorable evidence in 45 sources |

The last two are the honest answers, not failures. A tool that fills those
gaps with confident-sounding guesses is doing what the nursery counter already
does.

## Known limits, visible in the UI

- Most preset locations are **approximate town centres**, labelled as such. For
  a real orchard, type its own coordinates.
- Some suitability thresholds were **not published** by the source study; ours
  are stated in `site.py` and flagged under the land card.
- **No chill layer.** Chill accumulation needs daily temperature records we do
  not have, so nothing here reflects chilling-hour decline.
- **Untested with actual users.** No grower, nursery operator or extension
  officer has used this yet.
