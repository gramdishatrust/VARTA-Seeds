import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from varta import site

HAS_RASTERS = (site.DATA / "dem").exists()
needs_data = pytest.mark.skipif(not HAS_RASTERS, reason="raster stack not present")


# --- classification rules (no data needed) ---------------------------------

def test_weights_are_the_published_ones_and_sum_to_one():
    assert sum(site.WEIGHTS.values()) == pytest.approx(1.0)
    assert site.WEIGHTS["elevation"] == 0.34
    assert site.WEIGHTS["temperature"] == 0.25


def test_stated_thresholds_are_marked_stated():
    assert site._cls_elevation(1700) == (1, True)     # published optimum
    assert site._cls_elevation(2800) == (4, True)     # published frost limit
    assert site._cls_temperature(12.0) == (1, True)
    assert site._cls_temperature(5.0) == (4, True)
    assert site._cls_slope(5) == (1, True)
    assert site._cls_rainfall(1000) == (1, True)


def test_unstated_thresholds_are_marked_inferred():
    """The paper gives only class percentages for these, no breaks. The code
    must not present its own guess as the paper's."""
    assert site._cls_elevation(2000)[1] is False
    assert site._cls_slope(25)[1] is False
    assert site._cls_slope(40)[1] is False


def test_missing_value_never_invents_a_class():
    for fn in (site._cls_elevation, site._cls_temperature, site._cls_slope,
               site._cls_rainfall, site._cls_aspect):
        assert fn(None)[0] is None


def test_east_aspect_is_best_and_north_is_worst():
    assert site._cls_aspect(90)[0] == 1
    assert site._cls_aspect(0)[0] == 4
    assert site._cls_aspect(350)[0] == 4


def test_texture_triangle_known_points():
    assert site._usda_texture(50, 20, 30) == "clay"
    assert site._usda_texture(15, 40, 45) == "loam"
    assert site._usda_texture(25, 60, 15) == "sandy clay loam"


# --- scoring ---------------------------------------------------------------

def _ctx(**kw):
    base = dict(lat=34.0, lon=74.9, elevation_m=1700, slope_deg=5,
                aspect_deg=90, mean_annual_temp_c=12.0,
                annual_rainfall_mm=1000, lulc_code=40,
                clay_pct=25, sand_pct=60, silt_pct=15)
    return site.SiteContext(**{**base, "lulc_label": "cropland", **kw})


def test_ideal_site_scores_highly_suitable():
    s = site.score_site(_ctx())
    assert s.label == "highly suitable"
    assert s.weight_evaluated == pytest.approx(1.0)


def test_missing_factor_is_excluded_not_defaulted():
    """A missing layer must shrink the evaluated weight, never be scored as
    if it were average -- that would launder absence into evidence."""
    s = site.score_site(_ctx(elevation_m=None))
    assert "elevation" in s.missing_factors
    assert "elevation" not in s.classes
    assert s.weight_evaluated == pytest.approx(1.0 - 0.34)


def test_score_is_none_when_nothing_can_be_evaluated():
    s = site.score_site(site.SiteContext(lat=0, lon=0))
    assert s.score is None and s.label == "unscored"


def test_inferred_factors_are_reported_in_every_result():
    s = site.score_site(_ctx(slope_deg=25))
    assert "slope" in s.inferred_factors
    assert "*inferred break*" in s.explain()


def test_explain_names_unevaluated_factors():
    assert "NOT EVALUATED" in site.score_site(_ctx(clay_pct=None)).explain()


# --- against the real rasters ---------------------------------------------

@needs_data
def test_bhaderwah_elevation_matches_the_published_value():
    """Devi (2021) Table 1 gives SKJAB-01 at Bhaderwah as 1,751 m. This is the
    one published altitude with a precise coordinate in the corpus."""
    ctx = site.sample_site(32.9833, 75.7167)
    assert ctx.elevation_m is not None
    assert 1500 < ctx.elevation_m < 1900


@needs_data
def test_slope_is_plausible_and_aspect_is_a_bearing():
    ctx = site.sample_site(34.1333, 74.8833)
    assert 0 <= ctx.slope_deg <= 90
    assert 0 <= ctx.aspect_deg < 360


@needs_data
def test_soilgrids_zero_is_treated_as_nodata():
    """SoilGrids declares no nodata and uses 0. A pH of 0.0 is impossible and,
    unhandled, it silently produced a fabricated texture class."""
    ctx = site.sample_site(34.1333, 74.8833)
    assert ctx.soil_ph is None or 3.0 < ctx.soil_ph < 10.0


@needs_data
def test_valley_sites_read_within_the_apple_belt():
    for lat, lon in [(34.1333, 74.8833), (33.6900, 75.0100)]:
        ctx = site.sample_site(lat, lon)
        assert 1400 < ctx.elevation_m < 2200
        assert 5 < ctx.mean_annual_temp_c < 20
        assert 500 < ctx.annual_rainfall_mm < 2500


# --- chilling hours as a weighted factor ------------------------------------

def test_chill_weight_is_taken_from_elevation_not_invented():
    """Maheen & Romshoo justify elevation's weight BY chilling (p14), so
    elevation is a proxy for it. Measuring chill directly means moving a
    share of that weight, not asserting a new one."""
    a, b = site.WEIGHTS, site.WEIGHTS_CHILL
    assert round(sum(a.values()), 6) == 1.0
    assert round(sum(b.values()), 6) == 1.0, (
        "adding a weight must not inflate the total past 1")
    assert b["elevation"] + b["chill"] == pytest.approx(a["elevation"]), (
        "chill's weight must come out of elevation's, not from nowhere")
    for f in a:
        if f != "elevation":
            assert b[f] == a[f], f"{f} should be untouched"


def test_the_published_baseline_is_unchanged_by_default():
    """The reproducible baseline has to stay reproducible: scoring without an
    explicit weight vector must still be the paper's own model."""
    ctx = site.sample_site(33.69, 75.01)
    su = site.score_site(ctx)
    assert "chill" not in su.classes
    assert su.weights == site.WEIGHTS


def test_only_the_published_chill_band_is_treated_as_published():
    """1,000-1,500 h is the one figure the POP gives. The rest is ours and
    must be reported as ours."""
    assert site._cls_chill(1200) == (1, True)
    for hours in (1600, 950, 400):
        cls, stated = site._cls_chill(hours)
        assert not stated, f"{hours} h uses a break we chose"
    assert site._cls_chill(None) == (None, True)


def test_the_cautious_of_two_lapse_rates_is_what_gets_scored():
    """The two published rates differ by about 35 hours. Scoring the lower
    one errs toward crediting a site with less chill than it may have."""
    ctx = site.sample_site(33.69, 75.01)
    assert ctx.chill_hours is not None
    assert ctx.chill_hours <= ctx.chill_hours_high
