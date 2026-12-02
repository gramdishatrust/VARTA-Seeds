import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from varta import site, surface as S

needs_data = pytest.mark.skipif(not (site.DATA / "dem").exists(),
                                reason="raster stack not present")


# --- weights ---------------------------------------------------------------

def test_both_weight_vectors_normalise():
    for w in (S.MAHEEN, S.LONE):
        assert sum(w.values()) == pytest.approx(1.0)
        assert set(w) == set(S.FACTORS)


def test_the_two_panels_disagree_most_on_elevation_and_texture():
    """The premise of the disagreement map. If this ever stops holding, the
    comparison has lost its point and the write-up must be re-checked."""
    assert S.MAHEEN["elevation"] / S.LONE["elevation"] > 5
    assert S.LONE["soil_texture"] / S.MAHEEN["soil_texture"] > 5


# --- overlay arithmetic ----------------------------------------------------

def _classes(**kw):
    base = {f: np.array([[1.0]]) for f in S.FACTORS}
    base.update({k: np.array([[v]]) for k, v in kw.items()})
    return base


def test_uniform_class_one_gives_ls_one():
    assert S.overlay(_classes(), S.MAHEEN)[0, 0] == pytest.approx(1.0)


def test_overlay_is_the_weighted_mean():
    cls = _classes(elevation=4.0)
    expected = 1.0 + 3.0 * S.MAHEEN["elevation"]
    assert S.overlay(cls, S.MAHEEN)[0, 0] == pytest.approx(expected)


def test_missing_factor_shrinks_the_denominator():
    """A NaN layer must not be scored as average -- it must drop out and the
    remaining weights renormalise."""
    cls = _classes(elevation=np.nan, temperature=4.0)
    w_rest = 1 - S.MAHEEN["elevation"]
    expected = (1.0 * (w_rest - S.MAHEEN["temperature"])
                + 4.0 * S.MAHEEN["temperature"]) / w_rest
    assert S.overlay(cls, S.MAHEEN)[0, 0] == pytest.approx(expected)


def test_all_missing_gives_nan():
    cls = {f: np.array([[np.nan]]) for f in S.FACTORS}
    assert np.isnan(S.overlay(cls, S.MAHEEN)[0, 0])


def test_class_thresholds_match_the_point_scorer():
    ls = np.array([[1.0, 1.49, 1.5, 2.49, 2.5, 3.49, 3.5, 4.0]])
    assert S.to_class(ls).tolist() == [[1, 1, 2, 2, 3, 3, 4, 4]]


# --- fuzzy -----------------------------------------------------------------

def test_fuzzy_ramp_is_one_inside_and_zero_outside():
    x = np.array([1700.0, 1000.0])
    mu = S._ramp(x, 1601, 1900, 30.0)
    assert mu[0] == pytest.approx(1.0)
    assert mu[1] == pytest.approx(0.0)


def test_fuzzy_softens_the_knife_edge_at_a_break():
    """1600 m and 1601 m must not be a whole class apart when the DEM itself
    has several metres of vertical error."""
    lo = S._fuzzy_score(np.array([1598.0]), [(1601, 1900, 1.0), (1400, 1601, 2.0)], 30.0)
    hi = S._fuzzy_score(np.array([1604.0]), [(1601, 1900, 1.0), (1400, 1601, 2.0)], 30.0)
    assert abs(lo[0] - hi[0]) < 0.5


def test_fuzzy_leaves_values_far_from_a_break_alone():
    v = S._fuzzy_score(np.array([1750.0]), [(1601, 1900, 1.0), (1400, 1601, 2.0)], 30.0)
    assert v[0] == pytest.approx(1.0)


# --- Monte Carlo -----------------------------------------------------------

@needs_data
def test_monte_carlo_is_reproducible():
    grid = S.make_grid(0.02)
    stack = S.load_layers(grid)
    a = S.monte_carlo(stack, S.MAHEEN, sigma=0.2, n=20, seed=1)
    b = S.monte_carlo(stack, S.MAHEEN, sigma=0.2, n=20, seed=1)
    assert a["share_mean"] == b["share_mean"]


@needs_data
def test_larger_sigma_moves_more_pixels():
    grid = S.make_grid(0.02)
    stack = S.load_layers(grid)
    lo = S.monte_carlo(stack, S.MAHEEN, sigma=0.05, n=30, seed=1)
    hi = S.monte_carlo(stack, S.MAHEEN, sigma=0.40, n=30, seed=1)
    assert hi["pixels_ever_flipped"] > lo["pixels_ever_flipped"]


# --- against the real stack ------------------------------------------------

@needs_data
def test_s1_elevation_reproduces_the_published_band():
    """Maheen reports S1 apple land sits mostly 1,650-1,750 m. Reproducing
    that from a different DEM and a different climate product is the one real
    external check available."""
    grid = S.make_grid(0.005)
    stack = S.load_layers(grid)
    mask = S.valley_mask(grid)
    cls = S.to_class(S.overlay(S._classify(stack), S.MAHEEN))
    e = stack.elevation[mask & (cls == 1)]
    assert 1600 < np.median(e) < 1800


@needs_data
def test_the_two_panels_disagree_over_most_of_the_valley():
    grid = S.make_grid(0.01)
    stack = S.load_layers(grid)
    cmp = S.compare(stack, S.MAHEEN, S.LONE, "M", "L")
    d = cmp.disagreement
    assert np.nanmean(d > 0) > 0.4


@needs_data
def test_valley_mask_excludes_the_high_himalaya():
    grid = S.make_grid(0.01)
    stack = S.load_layers(grid)
    mask = S.valley_mask(grid)
    assert 0.3 < mask.mean() < 0.7
    assert np.nanmedian(stack.elevation[mask]) < np.nanmax(stack.elevation)


# --- Dhami (2012), the third weight vector ---------------------------------

def test_dhami_weights_are_the_published_ones():
    assert S.DHAMI_RAW["chilling_hours"] == 35.0
    assert sum(S.DHAMI_RAW.values()) == 100.0


def test_dhami_is_the_only_vector_that_includes_chill():
    assert "chilling_hours" in S.DHAMI_RAW
    for w in (S.MAHEEN_RAW, S.LONE_RAW):
        assert not any("chill" in k for k in w)


def test_most_of_dhami_cannot_be_mapped():
    """Chill is their largest weight and we hold no chill raster. Renormalising
    the rest would redistribute the majority of their model onto factors they
    ranked lower, and call the result theirs."""
    d = S.dhami_mappable()
    assert d["weight_unmappable"] > 0.5
    assert "chilling_hours" in d["unmappable"]
    assert set(d["mappable"]) == {"temperature", "rainfall"}


def test_dhami_has_no_normalised_vector_to_map_with():
    """There must be no S.DHAMI constant -- its existence would invite exactly
    the three-way comparison this refuses to make."""
    assert not hasattr(S, "DHAMI")


def test_every_unmappable_factor_states_why():
    d = S.dhami_mappable()
    for k in d["unmappable"]:
        assert d["why"].get(k), f"{k} dropped without a reason"
