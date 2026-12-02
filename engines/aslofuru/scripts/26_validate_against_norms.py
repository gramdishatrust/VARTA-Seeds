"""Check the model against the official norms, and the norms against each other.

Three separate questions, kept separate because they fail in different ways.

  1. Do the sources agree with each other? Where two documents state the same
     quantity, a disagreement is a fact about the literature, not an error.
  2. Do our hard-coded thresholds match the official ones? site.py uses class
     breaks from a research paper; the POP is a government document written
     for growers. Where they differ, we are answering a different question
     from the one a grower would be given.
  3. Do our computed surfaces fall inside the stated requirement? The chill
     surface is a model output; the requirement is published. Agreement is
     weak evidence the surface is sane. Disagreement is worth explaining.

Nothing here is auto-corrected. A mismatch is reported and left for a human.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from varta import surface as S  # noqa: E402

NORMS = ROOT / "data" / "catalogue" / "agronomy.json"


def load() -> dict:
    return json.loads(NORMS.read_text(encoding="utf-8"))


def fmt(v) -> str:
    if isinstance(v, dict):
        if "min" in v and "max" in v:
            return f"{v['min']} to {v['max']}"
        if "min" in v:
            return f"at least {v['min']}"
        if "max" in v:
            return f"at most {v['max']}"
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def agree(a, b) -> bool:
    return isinstance(a, dict) and isinstance(b, dict) and \
        a.get("min") == b.get("min") and a.get("max") == b.get("max")


def section(title: str) -> None:
    print(f"\n{'=' * 78}\n{title}\n{'=' * 78}")


def cross_source(blob: dict) -> None:
    section("1. DO THE SOURCES AGREE WITH EACH OTHER?")
    by_q: dict[str, list[dict]] = {}
    for n in blob["norms"]:
        by_q.setdefault(n["quantity"], []).append(n)

    for q, norms in sorted(by_q.items()):
        if len(norms) < 2:
            continue
        values = [n["value"] for n in norms]
        same = all(agree(values[0], v) for v in values[1:])
        mark = "AGREE   " if same else "DISAGREE"
        print(f"\n  [{mark}] {q}")
        for n in norms:
            src = Path(n["source_file"]).name
            print(f"      {fmt(n['value']):22} {n['region']:20} "
                  f"{src} p{n['page']}")
            if n.get("note") and not same:
                print(f"        note: {n['note']}")

    singles = [q for q, v in by_q.items() if len(v) == 1]
    print(f"\n  {len(singles)} quantities stated by only one source, so "
          f"uncorroborated:")
    for q in sorted(singles):
        print(f"      {q}")


def against_our_thresholds(blob: dict) -> None:
    section("2. DO OUR MODEL THRESHOLDS MATCH THE OFFICIAL ONES?")
    by_id = {n["id"]: n for n in blob["norms"]}

    print("\n  elevation")
    pop = by_id["elevation.range.pop"]["value"]
    print(f"      POP, the range a grower is told        "
          f"{fmt(pop)} m")
    print(f"      Maheen class 1, used by site.py        1601 to 1900 m")
    print(f"      our apple-belt mask, surface.py        1400 to 2200 m")
    if 1400 < pop["min"]:
        print(f"\n      MISMATCH: our belt mask starts at 1400 m, which is "
              f"{pop['min'] - 1400} m below")
        print(f"      the elevation the POP says apple's chilling "
              f"requirement is met at.")
        print(f"      Belt statistics therefore include ground the official "
              f"document would")
        print(f"      exclude. Either the mask is wrong or it needs saying "
              f"out loud.")

    print("\n  soil pH")
    print(f"      POP floor                              "
          f"{fmt(by_id['soil.ph.floor.pop']['value'])}")
    print(f"      NHB suitable range                     "
          f"{fmt(by_id['soil.ph.range.nhb']['value'])}")
    print(f"      site.py                                reads pH, but pH is "
          f"NOT one of the seven scored factors")
    print(f"      -> a published hard limit that our site score cannot "
          f"currently apply.")

    print("\n  frost, blossom kill temperature")
    kill = by_id["blossom.kill.temperature.pop"]["value"]["max"]
    print(f"      POP                                    {kill} C")
    print(f"      scripts/23_frost_risk.py king bloom,   -2.2 C")
    print(f"      full bloom and petal fall")
    if kill == -2.2:
        print(f"\n      MATCH. The frost model's critical temperatures were "
              f"taken from North")
        print(f"      American extension tables and flagged as not "
              f"Kashmir-measured. This is")
        print(f"      the first J&K government source we hold stating the "
              f"same figure, so that")
        print(f"      caveat can be narrowed for the bloom stages at least.")

    print("\n  pollination temperature")
    print(f"      POP: bee activity restricted below     "
          f"{by_id['bee.activity.restricted.pop']['value']['max']} C")
    print(f"      POP: bee activity inhibited below      "
          f"{by_id['bee.activity.inhibited.pop']['value']['max']} C")
    print(f"      our model                              not modelled at all")
    print(f"      -> a site can meet its chill requirement and still fail "
          f"for want of")
    print(f"         pollinator activity at bloom. We have the daily "
          f"temperature to test this.")


def against_computed(blob: dict) -> None:
    section("3. DO OUR COMPUTED SURFACES FALL INSIDE THE REQUIREMENT?")
    by_id = {n["id"]: n for n in blob["norms"]}
    req = by_id["chill.requirement.pop"]["value"]
    lo, hi = req["min"], req["max"]
    print(f"\n  Official requirement: {lo} to {hi} chilling hours below 7 C")
    print(f"  (POP p12; the NHB document states the same range independently)")

    out = ROOT / "outputs"
    files = [("chill_historical_fayaz_0.50.tif", "2000-2014"),
             ("chill_ssp245_fayaz_0.50.tif", "2045-59 SSP2-4.5"),
             ("chill_ssp585_fayaz_0.50.tif", "2045-59 SSP5-8.5")]
    if not any((out / f).exists() for f, _ in files):
        print("\n  chill rasters not generated -- run scripts/22 first")
        return

    import rasterio
    grid = S.make_grid(0.0025)
    fine = S._read_onto(sorted((ROOT.parent / "data" / "dem").glob("*.tif")),
                        grid)
    belt = S.valley_mask(grid) & (fine >= 1400) & (fine <= 2200)

    verdict_head = "verdict vs the official range"
    print(f"\n  {'period':22} {'belt mean':>12} {verdict_head:>34}")
    print("  " + "-" * 74)
    for fname, label in files:
        p = out / fname
        if not p.exists():
            continue
        with rasterio.open(p) as src:
            arr = src.read(1)
        m = belt & ~np.isnan(arr)
        mean = float(np.nanmean(arr[m]))
        below = float(np.nanmean(arr[m] < lo))
        where = ("above the range" if mean > hi else
                 "below the range" if mean < lo else "inside the range")
        print(f"  {label:22} {mean:9.0f} h {where:>34}")
        print(f"  {'':22} {below:9.0%} of the belt below the {lo} h floor")

    print("\n  Reading: the computed surface sits above the stated "
          "requirement today and")
    print("  falls into it by the 2050s. That is consistent with a valley "
          "that currently")
    print("  grows apple successfully, which is weak but real corroboration "
          "that the")
    print("  surface is not wildly wrong. It is not a substitute for a "
          "thermometer.")


def coverage_of_norms(blob: dict) -> None:
    section("4. WHAT THE OFFICIAL DOCUMENT STATES THAT WE DO NOT USE")
    unused = [
        ("terracing_required_above_gradient_pct",
         "slope is scored, but the 10% terracing rule is not applied"),
        ("soil_ph_minimum", "pH is read but not scored"),
        ("bee_activity_restricted_below_C", "not modelled"),
        ("bee_activity_inhibited_below_C", "not modelled"),
        ("anthocyanin_impaired_above_C", "not modelled"),
        ("pollen_germination_optimum_temp_C", "not modelled"),
        ("crop_load_fruits_per_cm2_TCA",
         "needed for the trees-per-plot output the mentor asked for"),
        ("nursery_tree_specification",
         "the spec a grower can hold a nursery to -- directly relevant to "
         "the counter problem, and unused"),
    ]
    have = {n["quantity"] for n in blob["norms"]}
    for q, why in unused:
        mark = "held" if q in have else "MISSING"
        print(f"  [{mark:7}] {q:44} {why}")

    print(f"\n  planting systems held: "
          f"{len(blob['planting_systems'])}  "
          f"(densities {', '.join(str(p['trees_per_ha']) for p in blob['planting_systems'] if isinstance(p['trees_per_ha'], int))})")
    print(f"  establishment costings held: "
          f"{len(blob['establishment_cost'])}")
    print(f"  irrigation rows held: "
          f"{len(blob['irrigation_requirement']['rows'])} crop stages x 6 "
          f"tree ages")


def main() -> int:
    blob = load()
    n = len(blob["norms"])
    print(f"Loaded {n} norms from {NORMS.name}")
    cross_source(blob)
    against_our_thresholds(blob)
    against_computed(blob)
    coverage_of_norms(blob)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
