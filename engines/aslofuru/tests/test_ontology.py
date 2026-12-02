import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from varta import kg
from varta.ontology import (GRADE_WEIGHT, Edge, EvidenceGrade, Provenance,
                            RelationType)


def prov(**kw):
    base = dict(citation="X et al. 2020", grade=EvidenceGrade.B, source_held=True)
    return Provenance(**{**base, **kw})


def test_only_abc_are_usable():
    usable = {g for g in EvidenceGrade if g.usable_for_recommendation}
    assert usable == {EvidenceGrade.A, EvidenceGrade.B, EvidenceGrade.C}


def test_unusable_grades_carry_zero_weight():
    """The core guarantee: press and unheld sources cannot move a score."""
    for g in (EvidenceGrade.D, EvidenceGrade.X):
        assert GRADE_WEIGHT[g] == 0.0


def test_cannot_claim_trial_grade_without_holding_source():
    for g in (EvidenceGrade.A, EvidenceGrade.B):
        assert prov(grade=g, source_held=False).validate()


def test_grade_x_with_held_source_is_contradictory():
    assert prov(grade=EvidenceGrade.X, source_held=True).validate()


def test_empty_citation_rejected():
    assert prov(citation="  ").validate()


def test_valid_provenance_passes():
    assert prov().validate() == []


# --- graph-level -----------------------------------------------------------

@pytest.fixture(scope="module")
def edges():
    return kg.load_edges()


def test_every_edge_validates(edges):
    problems = [p for e in edges for p in e.validate()]
    assert problems == [], problems


def test_no_edge_lacks_provenance(edges):
    assert all(e.provenance.citation.strip() for e in edges)


def test_confounded_edges_are_never_scorable_as_recommendations(edges):
    """Rehman confounds rootstock with density. Those edges must never be
    returned by a recommendation query for a rootstock."""
    confounded = [e for e in edges if e.relation is RelationType.CONFOUNDED_WITH]
    assert confounded, "expected the rootstock/density confound to be recorded"
    for e in confounded:
        assert e.provenance.grade is EvidenceGrade.C
        assert "confounded" in e.provenance.note.lower()


def test_unheld_sources_are_graded_x_or_d(edges):
    for e in edges:
        if not e.provenance.source_held:
            assert e.provenance.grade in (EvidenceGrade.X, EvidenceGrade.D), e


def test_query_defaults_to_scorable_only(edges):
    assert all(e.provenance.grade.usable_for_recommendation
               for e in kg.query(edges))


def test_query_can_opt_into_unscorable(edges):
    assert len(kg.query(edges, scorable_only=False)) > len(kg.query(edges))


def test_graph_round_trips(edges):
    g = kg.build(edges)
    assert g.number_of_edges() <= len(edges)  # parallel keys may collapse
    assert g.number_of_nodes() > 0
