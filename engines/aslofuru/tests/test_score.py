import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from varta import kg, score
from varta.ontology import Edge, EvidenceGrade, Provenance, RelationType
from varta.score import Verdict


@pytest.fixture(scope="module")
def edges():
    return kg.load_edges()


def mk(subject, relation, obj, grade, held=True, region="Kashmir"):
    """Defaults to LOCAL evidence. Tests that care about transfer pass region
    explicitly -- see the transfer section at the bottom of this file."""
    return Edge(subject, relation, obj,
                Provenance("Src et al. 2020", grade, held, region=region),
                value="")


def test_no_scorable_evidence_returns_none_not_zero():
    """A system that says 0.0 looks like a measurement. It must say 'none'."""
    rec = score.score_candidate([], "M.9 rootstock")
    assert rec.verdict is Verdict.NO_EVIDENCE
    assert rec.score is None


def test_weak_claims_are_surfaced_not_scored():
    e = mk("M.9 rootstock", RelationType.SUSCEPTIBLE_TO, "woolly aphid",
           EvidenceGrade.X, held=False)
    rec = score.score_candidate([e], "M.9 rootstock")
    assert rec.contributions == []
    assert e in rec.withheld
    assert rec.verdict is Verdict.NO_EVIDENCE


def test_confounded_claims_are_excluded_and_flagged():
    e = mk("M.9 rootstock", RelationType.CONFOUNDED_WITH, "high density",
           EvidenceGrade.C)
    rec = score.score_candidate([e], "M.9 rootstock")
    assert rec.contributions == []
    assert e in rec.confounded


def test_positive_and_negative_produce_conflict():
    good = mk("Gala", RelationType.PERFORMS_WELL_IN, "Qaimoh", EvidenceGrade.B)
    bad = mk("Gala", RelationType.SUSCEPTIBLE_TO, "scab", EvidenceGrade.B)
    rec = score.score_candidate([good, bad], "Gala")
    assert rec.verdict is Verdict.CONFLICTED
    assert rec.score == pytest.approx(0.0)


def test_grade_a_outweighs_grade_c():
    strong = mk("Gala", RelationType.PERFORMS_WELL_IN, "Qaimoh", EvidenceGrade.A)
    weak = mk("Gala", RelationType.SUSCEPTIBLE_TO, "scab", EvidenceGrade.C)
    rec = score.score_candidate([strong, weak], "Gala")
    assert rec.score > 0


def test_evidence_mass_exposes_thin_support():
    """score +1.00 off a single C edge must not look like a strong result."""
    rec = score.score_candidate(
        [mk("Gala", RelationType.PERFORMS_WELL_IN, "Qaimoh", EvidenceGrade.C)], "Gala")
    assert rec.score == pytest.approx(1.0)
    assert rec.evidence_mass == pytest.approx(0.35)


def test_susceptibility_survives_a_site_filter():
    """Pest susceptibility belongs to the plant, not the site."""
    e = mk("M.9", RelationType.SUSCEPTIBLE_TO, "woolly aphid", EvidenceGrade.B)
    rec = score.score_candidate([e], "M.9", site="Qaimoh")
    assert rec.verdict is Verdict.CONTRAINDICATED


# --- against the real graph ------------------------------------------------

def test_no_rootstock_is_recommendable_from_current_evidence(edges):
    """The paper's headline. If this ever fails, real rootstock evidence has
    arrived and the claim in the manuscript must be re-checked."""
    rootstocks = ["M.9 rootstock", "M.26 rootstock", "M.27 rootstock",
                  "MM.106 rootstock", "MM.111 rootstock", "B.9 rootstock"]
    verdicts = score.coverage(edges, rootstocks)
    assert set(verdicts.values()) == {Verdict.NO_EVIDENCE}


def test_cultivars_are_supported_but_thinly(edges):
    for c in ["Redlum Gala", "Red Velox", "Super Chief"]:
        rec = score.score_candidate(edges, c)
        assert rec.verdict is Verdict.SUPPORTED
        assert rec.evidence_mass <= 1.2, "single-study support only"


# --- valence and direction (added after two scoring bugs) ------------------

def test_comparative_claim_does_not_support_the_loser():
    """'MM.106 had higher TSS than M.9' must not score FOR M.9. This inverted
    the sign and pushed M.9 to +0.91 before it was caught."""
    e = mk("MM.106", RelationType.PERFORMS_WELL_IN, "higher TSS than M.9",
           EvidenceGrade.B)
    rec = score.score_candidate([e], "M.9")
    assert rec.contributions == []
    assert e in rec.comparative
    assert rec.verdict is Verdict.NO_EVIDENCE


def test_comparative_claim_still_scores_for_its_own_subject():
    e = mk("MM.106", RelationType.PERFORMS_WELL_IN, "higher TSS than M.9",
           EvidenceGrade.B)
    assert score.score_candidate([e], "MM.106").verdict is Verdict.SUPPORTED


def test_rootstock_suffix_is_tolerated():
    """Seed triples say 'M.9 rootstock'; extracted edges say 'M.9'."""
    e = mk("M.9 rootstock", RelationType.SUSCEPTIBLE_TO, "woolly aphid",
           EvidenceGrade.B)
    assert score.score_candidate([e], "M.9").verdict is Verdict.CONTRAINDICATED


def test_trait_values_are_reported_but_not_scored():
    """A measured value has no inherent direction -- scoring it as positive
    inflated every candidate that had ever been measured."""
    e = mk("M.9", RelationType.HAS_TRAIT_VALUE, "lower yield efficiency than G.935",
           EvidenceGrade.B)
    rec = score.score_candidate([e], "M.9")
    assert rec.contributions == []
    assert e in rec.informational
    assert rec.verdict is Verdict.NO_EVIDENCE


def test_suitability_is_also_directionless():
    e = mk("Karewa", RelationType.SUITABILITY_OF, "64.3 percent unsuitable",
           EvidenceGrade.C)
    assert e in score.score_candidate([e], "Karewa").informational


# --- merged graph ----------------------------------------------------------

@pytest.fixture(scope="module")
def merged():
    return kg.load_all()


def test_review_added_real_rootstock_evidence(merged):
    """The seed graph could not speak to any rootstock. After the review pass
    it can. If this fails, the reviewed edges did not load."""
    assert len(merged) > len(kg.load_edges())
    verdicts = score.coverage(merged, ["M.9", "MM.106", "M.26", "G.11"])
    assert Verdict.NO_EVIDENCE not in verdicts.values()


def test_at_least_one_grade_a_edge_exists(merged):
    """Marini 2020 / NC-140 is the only multi-site multi-year source."""
    assert any(e.provenance.grade is EvidenceGrade.A for e in merged)


def test_every_extracted_edge_has_a_held_source(merged):
    for e in merged:
        if e.provenance.grade is EvidenceGrade.A:
            assert e.provenance.source_held


# --- region transfer (added Stage 10) --------------------------------------

def test_unstated_region_is_not_treated_as_local():
    """Absence of a stated region is not evidence the work was done here.
    Defaulting it to local is the exact substitution this project exposes."""
    for region in ("", "not stated", "unknown"):
        e = mk("Gala", RelationType.RESISTANT_TO, "scab", EvidenceGrade.B,
               region=region)
        assert not e.provenance.is_local
        assert score.score_candidate([e], "Gala").verdict is Verdict.TRANSFERRED_ONLY


def test_foreign_evidence_alone_gives_transferred_only():
    e = mk("MM.106", RelationType.RESISTANT_TO, "root rot", EvidenceGrade.A,
           region="USA")
    rec = score.score_candidate([e], "MM.106")
    assert rec.verdict is Verdict.TRANSFERRED_ONLY
    assert rec.score is None            # nothing local to normalise
    assert rec.transferred_mass == 1.0


def test_transferred_evidence_never_moves_the_local_score():
    """A grade-A US result must not outweigh a grade-C Kashmir one. It is
    reported, in full, in its own channel."""
    local = mk("M.9", RelationType.SUSCEPTIBLE_TO, "woolly aphid",
               EvidenceGrade.C, region="Kashmir")
    foreign = mk("M.9", RelationType.RESISTANT_TO, "fire blight",
                 EvidenceGrade.A, region="USA")
    rec = score.score_candidate([local, foreign], "M.9")
    assert rec.verdict is Verdict.CONTRAINDICATED
    assert rec.score == pytest.approx(-1.0)
    assert len(rec.transferred) == 1


def test_transferred_claims_are_shown_with_their_region():
    e = mk("MM.106", RelationType.SUSCEPTIBLE_TO, "root rot", EvidenceGrade.B,
           region="Swat, Pakistan")
    out = score.score_candidate([e], "MM.106").explain()
    assert "OUTSIDE" in out and "Swat, Pakistan" in out


def test_real_graph_has_both_local_and_transferred_edges(edges):
    assert any(e.provenance.is_local for e in edges)
    assert any(not e.provenance.is_local for e in edges)


# --- audit-recovered edges (Sept 2026 corpus audit) ------------------------

def test_a_second_grade_a_source_exists(merged):
    """Marini 2006 (NC-140, 20 sites, 10 seasons) joined Marini 2020."""
    a = {e.provenance.citation for e in merged
         if e.provenance.grade is EvidenceGrade.A}
    assert len(a) >= 2, f"expected two grade-A sources, got {a}"


def test_previously_unevidenced_rootstocks_now_have_evidence(merged):
    """MM.111 and M.7 returned NO_EVIDENCE before the audit."""
    for r in ("MM.111", "M.7"):
        assert score.score_candidate(merged, r).verdict is not Verdict.NO_EVIDENCE


def test_the_headline_survives_the_audit(merged):
    """Adding Marini 2006 and Chauhan 2026 did NOT create a second locally
    evidenced rootstock -- both were measured outside Kashmir. If this ever
    fails, genuinely local rootstock evidence has arrived and the manuscript
    claim must be rewritten."""
    rootstocks = ["M.9", "M.26", "M.27", "MM.106", "MM.111", "M.7", "B.9",
                  "G.11", "G.41", "Geneva series", "Crab apple seedling"]
    local = [r for r in rootstocks
             if score.score_candidate(merged, r).verdict
             in (Verdict.SUPPORTED, Verdict.CONTRAINDICATED, Verdict.CONFLICTED)]
    assert local == ["M.9"], local


def test_chauhan_is_recorded_as_himachal_not_kashmir(merged):
    """The paper is from Solan, HP at 1,279 m. Filing it as Kashmir would be
    exactly the silent transfer this project exists to expose."""
    ch = [e for e in merged if "Chauhan2026" in e.provenance.citation]
    assert ch, "Chauhan edges missing"
    for e in ch:
        assert e.provenance.region == "Himachal Pradesh"
        assert not e.provenance.is_local


def test_the_plos_one_citation_was_recovered(merged):
    """It was graded D as 'unciteable as written' while sitting in the corpus
    as file.pdf."""
    plos = [e for e in merged if e.provenance.citation == "PLOS One study"]
    assert plos
    for e in plos:
        assert e.provenance.source_held
        assert e.provenance.grade is EvidenceGrade.C
        assert "Sahu" in e.provenance.note


def test_sahu_is_recorded_as_himachal_not_kashmir(merged):
    """Sahu et al. analyse Himachal Pradesh districts. Filing it as 'Himalaya'
    blurred a real distinction; filing it as Kashmir would be worse."""
    sahu = [e for e in merged if e.source_file == "file.pdf"]
    assert len(sahu) >= 4
    for e in sahu:
        assert e.provenance.region == "Himachal Pradesh"
        assert not e.provenance.is_local


def test_the_unattributed_chill_range_is_still_unscored(merged):
    """Sahu gives a sourced 1,000-1,500 h figure, but the old unattributed
    '800 to 1600' edge is NOT quietly upgraded -- it stays grade D and the
    sourced claim is added alongside it."""
    old = [e for e in merged
           if e.provenance.citation == "general pomology literature"]
    assert old and all(e.provenance.grade is EvidenceGrade.D for e in old)
    new = [e for e in merged if e.source_file == "file.pdf"
           and "1,000-1,500" in e.object]
    assert new, "sourced chill figure missing"
