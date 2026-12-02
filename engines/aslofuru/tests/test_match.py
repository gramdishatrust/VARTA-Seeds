import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from varta import kg, match, site
from varta.match import Advice
from varta.ontology import Edge, EvidenceGrade, Provenance, RelationType


def ctx(**kw):
    base = dict(lat=34.0, lon=74.9, name="test", elevation_m=1700, slope_deg=5,
                aspect_deg=90, mean_annual_temp_c=12.0, annual_rainfall_mm=1000,
                lulc_code=40, lulc_label="cropland",
                clay_pct=25, sand_pct=60, silt_pct=15)
    return site.SiteContext(**{**base, **kw})


def edge(rel, grade=EvidenceGrade.B, subj="Ambri", obj="apple scab",
         region="Kashmir"):
    return Edge(subj, rel, obj,
                Provenance("Src 2020", grade, True, region=region))


GOOD, BAD = ctx(), ctx(elevation_m=3000, slope_deg=40, mean_annual_temp_c=3.0,
                       annual_rainfall_mm=400, lulc_code=70, lulc_label="snow")


def test_good_site_plus_support_says_plant():
    r = match.match([edge(RelationType.RESISTANT_TO)], "Ambri", GOOD)
    assert r.advice is Advice.PLANT


def test_good_site_but_contraindicated_blames_the_cultivar():
    """The headline case: the land is fine, the plant is the problem."""
    r = match.match([edge(RelationType.SUSCEPTIBLE_TO)], "Ambri", GOOD)
    assert r.advice is Advice.AVOID_PLANT


def test_bad_site_blames_the_site_even_with_good_evidence():
    r = match.match([edge(RelationType.RESISTANT_TO)], "Ambri", BAD)
    assert r.advice is Advice.AVOID_SITE


def test_both_bad_is_reported_as_both():
    r = match.match([edge(RelationType.SUSCEPTIBLE_TO)], "Ambri", BAD)
    assert r.advice is Advice.AVOID_BOTH


def test_no_evidence_on_a_good_site_refuses_to_advise():
    r = match.match([], "M.27", GOOD)
    assert r.advice is Advice.UNKNOWN_PLANT


def test_unevaluable_site_refuses_to_advise():
    r = match.match([edge(RelationType.RESISTANT_TO)], "Ambri",
                    site.SiteContext(lat=0, lon=0))
    assert r.advice is Advice.UNKNOWN_SITE


def test_site_and_evidence_are_never_collapsed_into_one_number():
    """Both halves must stay separately inspectable -- a single blended score
    would hide which half a problem came from."""
    r = match.match([edge(RelationType.SUSCEPTIBLE_TO)], "Ambri", GOOD)
    assert r.suitability.score is not None and r.evidence.score is not None
    assert not hasattr(r, "combined_score")
    out = r.explain()
    assert "SITE" in out and "PLANT" in out


def test_explain_surfaces_inferred_thresholds():
    r = match.match([], "Ambri", ctx(slope_deg=25))
    assert "inferred" in r.explain()


@pytest.mark.skipif(not (site.DATA / "dem").exists(), reason="no rasters")
def test_real_graph_ambri_is_avoid_cultivar_on_a_good_site():
    """Against the real graph and real rasters: the Kashmir heritage cultivar
    is contraindicated on scab even where the land scores highly suitable."""
    real = site.sample_site(33.6900, 75.0100, "Kadder (approx.)")
    r = match.match(kg.load_all(), "Ambri", real)
    assert r.suitability.label in ("highly suitable", "suitable")
    assert r.advice is Advice.AVOID_PLANT


def test_foreign_only_evidence_refuses_a_local_recommendation():
    """MM.106 is the real case: ten Kashmir-measured trait values, but every
    directional claim about it comes from Swat or an unstated region."""
    r = match.match([edge(RelationType.RESISTANT_TO, subj="MM.106", region="USA")], "MM.106", GOOD)
    assert r.advice is Advice.TRANSFERRED_ONLY


def test_bad_site_still_wins_over_transferred_evidence():
    r = match.match([edge(RelationType.RESISTANT_TO, subj="MM.106", region="USA")], "MM.106", BAD)
    assert r.advice is Advice.AVOID_SITE
