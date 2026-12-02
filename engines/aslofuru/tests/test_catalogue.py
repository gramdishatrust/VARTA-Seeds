"""The catalogue's guarantee is provenance. These tests defend that."""
from __future__ import annotations

import pytest

from varta import catalogue as C


@pytest.fixture(scope="module")
def rs():
    return C.rootstocks()


@pytest.fixture(scope="module")
def cv():
    return C.cultivars()


def test_files_load_in_strict_mode(rs, cv):
    """Strict mode is the default and must stay passing on real data."""
    assert rs and cv


def test_no_populated_field_lacks_evidence(rs, cv):
    for r in rs + cv:
        assert r.unsourced() == [], f"{r.id} has unsourced fields"


def test_every_evidence_entry_names_a_real_field(rs, cv):
    """An evidence entry claiming a field that does not exist is a typo, and
    a silent one -- it would leave the real field unguarded."""
    for r in rs + cv:
        for e in r.evidence:
            for f in e.fields:
                assert r.get(f) is not None or any(
                    p.startswith(f + ".") for p in C._leaf_paths(r.data)), (
                    f"{r.id}: evidence cites '{f}', which is empty or absent")


def test_evidence_carries_the_four_required_facts(rs, cv):
    for r in rs + cv:
        for e in r.evidence:
            assert e.source_file, f"{r.id}: evidence with no source file"
            assert e.region, f"{r.id}: evidence with no study region"
            assert e.grade in {"A", "B", "C", "D", "X"}, \
                f"{r.id}: bad grade {e.grade!r}"
            assert e.quote, f"{r.id}: evidence with no quote"


def test_grade_a_or_b_requires_holding_the_source(rs, cv):
    """Same rule as the knowledge graph: you cannot claim trial-strength
    evidence from a paper you have not read."""
    for r in rs + cv:
        for e in r.evidence:
            if e.grade in {"A", "B"}:
                assert e.source_held, (
                    f"{r.id}: grade {e.grade} from an unheld source "
                    f"({e.source_file})")


def test_region_classification_is_narrow(rs):
    """Only Kashmir counts as local. Uttarakhand must not leak in."""
    paron = C.resolve(rs, "Paron")
    assert paron is not None
    assert all(not e.is_local for e in paron.evidence)


def test_alias_resolution_survives_nursery_spelling(rs, cv):
    for spelling in ("MM-106", "MM106", "mm 106", "EMLA-106"):
        assert C.resolve(rs, spelling).id == "MM.106"
    for spelling in ("Redlum Gala", "gala redlum", "Redlum"):
        assert C.resolve(cv, spelling).id == "Gala.Redlum"


def test_unknown_is_null_not_a_default(cv):
    """Absent knowledge must read as unknown. A catalogue that invents a
    plausible default is the thing this project argues against."""
    gala = C.resolve(cv, "Gala Redlum")
    assert gala.get("chill_requirement_hours") is None
    assert gala.get("reaction.scab") is None


def test_contradiction_is_kept_not_resolved(rs):
    """Two sources disagree on MM.106 and woolly aphid. The catalogue must
    surface that rather than silently pick one."""
    mm106 = C.resolve(rs, "MM.106")
    assert "reaction.woolly_aphid" in mm106.conflicts()
    assert len(mm106.sources_for("reaction.woolly_aphid")) == 2


def test_strict_loader_rejects_an_unsourced_field(tmp_path, monkeypatch):
    import json
    bad = {"schema_version": "0.1", "records": [{
        "id": "X", "preferred_name": "X", "aliases": [],
        "vigour_class": "dwarf", "evidence": []}]}
    (tmp_path / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
    monkeypatch.setattr(C, "DATA", tmp_path)
    with pytest.raises(C.CatalogueError):
        C.load("bad")
    assert C.load("bad", strict=False)[0].unsourced() == ["vigour_class"]


def test_parent_evidence_covers_child_fields(rs):
    """A source stating a range as one thing vouches for both ends of it."""
    m9 = C.resolve(rs, "M.9")
    assert m9.sources_for("tree_size_pct_of_standard.min")
    assert m9.sources_for("tree_size_pct_of_standard.max")


# --- the traditional Kashmir varieties --------------------------------------

def test_the_traditional_kashmir_varieties_are_present():
    """The catalogue was built from the POP, which is the High Density Apple
    package and covers only modern commercial varieties. A Kashmir tool
    without Ambri in it has a hole where its heritage variety should be."""
    recs = C.load("cultivars", strict=True)
    for n in ("Ambri", "Maharaji", "Lal Ambri", "Sunhari", "Razakwari",
              "Hazratbali", "American Trel"):
        assert C.resolve(recs, n), f"{n} missing"


def test_ambri_and_maharaji_disagree_on_scab_and_both_are_sourced():
    """The two indigenous varieties differ on the one disease anybody has
    screened them for, which is the whole reason to hold them separately."""
    recs = C.load("cultivars", strict=True)
    ambri = C.resolve(recs, "Ambri")
    maha = C.resolve(recs, "Maharaji")
    assert ambri.get("reaction.scab") == "susceptible"
    assert maha.get("reaction.scab") == "resistant"
    for rec in (ambri, maha):
        assert rec.sources_for("reaction.scab"), f"{rec.id} cites nothing"
        assert rec.get("origin") and rec.sources_for("origin")


def test_american_trel_season_is_left_unrecorded_rather_than_inferred():
    """Wani's late-season list reads "American, Ambri, Sunhari, Kitheheme
    Trel". Reading the bare "American" as American Trel is an inference, and
    an inference is not a citation."""
    recs = C.load("cultivars", strict=True)
    rec = C.resolve(recs, "American Trel")
    assert rec.get("season") is None


def test_the_mislabelled_source_file_carries_its_warning_everywhere():
    """One file is named for Srivastava 2016 and contains a different paper.
    Every claim taken from it must travel with that warning, or the next
    reader inherits the wrong citation."""
    recs = C.load("cultivars", strict=True)
    for rec in recs:
        for e in rec.evidence:
            if "srivastava" in e.source_file.lower():
                assert "FILENAME IS WRONG" in e.note, (
                    f"{rec.id}: a claim from the mislabelled file lost its "
                    "warning")
