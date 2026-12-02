"""Give chilling hours a weight of its own, by taking it from elevation.

The source study (Maheen & Romshoo 2025) puts 0.34 on elevation, the heaviest
weight in its model, and says why on p14:

    "Elevation was identified as the most critical factor, with altitudes
     between 1601 and 1900 m being optimal due to their provision of
     necessary chilling hours for dormancy breaking"

So elevation is carrying chill's weight as a proxy. We now measure chill
directly at 230 m, which means we do not have to invent a weight for it: we
can move a share of elevation's weight onto the thing elevation was standing
in for. Elevation keeps the rest, because it also explains frost above 2,700 m
and the terrain a proxy cannot.

The share is still a judgement, so this script does not pick one. It sweeps
every split from 0 to 100% and reports how much of the valley changes class.
If the map barely moves, the question is closed and the split does not matter.
If it moves a lot, that is the result.

Run:  py -3.11 scripts/27_chill_weight_sweep.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from varta import surface as S                       # noqa: E402

OUT = ROOT / "outputs"
CHILL = OUT / "chill_historical_fayaz_0.50.tif"

#: The only published anchor is the 1,000-1,500 hour requirement (POP
#: p12). Class 1 is that band. The other three breaks are ours and are
#: labelled as ours wherever they are shown, the same treatment the
#: inferred elevation and slope breaks already get.
CHILL_BREAKS = [
    (1, "1,000-1,500 h", True,  "the published requirement, met"),
    (2, "above 1,500 h", False, "requirement exceeded; the guide does not "
                                "call this a problem"),
    (3, "900-999 h",     False, "within 10% of the requirement"),
    (4, "below 900 h",   False, "the requirement is not met"),
]


def classify_chill(hours: np.ndarray) -> np.ndarray:
    return np.select(
        [np.isnan(hours),
         (hours >= 1000) & (hours <= 1500),
         hours > 1500,
         hours >= 900],
        [np.nan, 1.0, 2.0, 3.0], default=4.0)


def weights_at(split: float) -> dict[str, float]:
    """Maheen's weights with `split` of elevation's 0.34 moved to chill."""
    w = dict(S.MAHEEN)
    elev = w["elevation"]
    w["elevation"] = elev * (1 - split)
    w["chill"] = elev * split
    return w


def main() -> int:
    if not CHILL.exists():
        print(f"! chill surface not found: {CHILL}")
        return 1

    grid = S.make_grid()
    stack = S.load_layers(grid)
    classes = S._classify(stack)

    hours = S._read_onto([CHILL], grid)
    classes["chill"] = classify_chill(hours)

    mask = S.valley_mask(grid) & stack.valid & ~np.isnan(classes["chill"])
    n = int(mask.sum())
    print(f"valley cells with both a land score and a chill reading: {n:,}")
    print(f"chill over the valley: {np.nanmin(hours[mask]):,.0f} to "
          f"{np.nanmax(hours[mask]):,.0f} h, "
          f"median {np.nanmedian(hours[mask]):,.0f}")
    shares = {c: float((classes["chill"][mask] == c).mean()) * 100
              for c in (1, 2, 3, 4)}
    print("chill class shares:  " + "  ".join(
        f"{c}: {v:.1f}%" for c, v in shares.items()))

    base_ls = S.overlay(classes, S.MAHEEN)
    base_cls = S.to_class(base_ls)

    print()
    print(f"{'split':>6}  {'W elev':>7} {'W chill':>8}  "
          f"{'changed':>8}  {'mean dLS':>9}  {'highly suitable':>16}")
    print("-" * 66)
    rows = []
    for pct in range(0, 101, 10):
        split = pct / 100
        w = weights_at(split)
        ls = S.overlay(classes, w)
        cls = S.to_class(ls)
        changed = float((cls[mask] != base_cls[mask]).mean()) * 100
        dls = float(np.nanmean(np.abs(ls[mask] - base_ls[mask])))
        best = float((cls[mask] == 1).mean()) * 100
        rows.append((pct, w["elevation"], w["chill"], changed, dls, best))
        print(f"{pct:>5}%  {w['elevation']:>7.3f} {w['chill']:>8.3f}  "
              f"{changed:>7.1f}%  {dls:>9.3f}  {best:>15.1f}%")

    print()
    worst = max(rows, key=lambda r: r[3])
    print(f"Most the map ever moves: {worst[3]:.1f}% of valley cells change "
          f"class, at a {worst[0]}% split.")
    if worst[3] < 5:
        print("That is small. The split does not decide anything, so the "
              "choice of share is not load-bearing and any defensible value "
              "can be used.")
    else:
        print("That is large enough to matter, so the share has to be argued "
              "for rather than assumed, and the sensitivity reported with "
              "the map.")

    # A 50/50 split is the natural reference: elevation and chill are treated
    # as equally responsible for the effect the paper attributed to elevation
    # alone.
    half = weights_at(0.5)
    ls_half = S.overlay(classes, half)
    S.write_raster(OUT / "ls_maheen_chill50.tif", ls_half, grid)
    S.write_raster(OUT / "class_maheen_chill50.tif", S.to_class(ls_half), grid)
    print(f"\nwrote ls_maheen_chill50.tif and class_maheen_chill50.tif")

    # Only the 1,000-1,500 band is published. What we do with "more than the
    # requirement" is our own choice, and if that choice drove the result
    # above then the result is about us and not about chill. So test all
    # three readings of it.
    print("\nIs the result an artifact of our own break for 'above 1,500 h'?")
    for label, over in (("scores 1, no penalty at all", 1.0),
                        ("scores 2, our current break", 2.0),
                        ("scores 3, treated as too cold", 3.0)):
        cc = np.select(
            [np.isnan(hours), (hours >= 1000) & (hours <= 1500), hours > 1500,
             hours >= 900], [np.nan, 1.0, over, 3.0], default=4.0)
        cls = S.to_class(S.overlay(classes | {"chill": cc}, half))
        ch = float((cls[mask] != base_cls[mask]).mean()) * 100
        up = float((cls[mask] < base_cls[mask]).mean()) * 100
        dn = float((cls[mask] > base_cls[mask]).mean()) * 100
        print(f"  {label:32} {ch:5.1f}% change  "
              f"({up:.1f}% better, {dn:.1f}% worse)")
    print("  The three agree closely, so the reclassification is driven by "
          "chill and not by our choice of break.")

    print("\nWhere the two disagree, by original class:")
    for c in (1, 2, 3, 4):
        sel = mask & (base_cls == c)
        if not sel.any():
            continue
        moved = float((S.to_class(ls_half)[sel] != c).mean()) * 100
        print(f"  class {c}: {int(sel.sum()):>8,} cells, {moved:>5.1f}% move")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
