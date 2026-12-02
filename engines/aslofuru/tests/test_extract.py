import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from varta import extract
from varta.extract import HEDGE, POLARITY_TRAP, find_entities
from varta.ontology import EntityType


def names(text):
    return [n for n, _, _ in find_entities(text)]


def test_longer_rootstock_forms_win():
    """MM.106 must not be shredded into M.1 / M.106 fragments."""
    assert names("Trees on MM 106 and M 9 rootstock") == ["MM.106", "M.9"]


def test_surface_variants_normalise():
    for variant in ("MM-106", "MM106", "EMLA-106", "MM 106"):
        assert names(f"grafted on {variant} stock") == ["MM.106"]


def test_word_boundaries_respected():
    """M9 inside a token must not match."""
    assert "M.9" not in names("sample AM9X was discarded")


def test_bare_aspect_is_not_an_entity():
    """It matched the ordinary English noun far more often than terrain."""
    assert names("there needs to be further research in this aspect") == []


def test_terrain_aspect_still_matches():
    assert "slope aspect" in names("the northern aspect of the ridge")


def test_polarity_trap_catches_resistance_breakdown():
    s = ("It was considered as complete resistance breakdown in MM 106, MM 111 "
         "which might led them to their 100 percent mortality")
    assert POLARITY_TRAP.search(s)


def test_hedge_catches_speculation():
    assert HEDGE.search("this may suggest a tolerance effect")


def test_plain_assertion_is_not_flagged():
    s = "Fuji is susceptible to apple scab disease."
    assert not POLARITY_TRAP.search(s) and not HEDGE.search(s)


def test_numeric_capture():
    found = [m.group(0) for m in extract.NUMERIC.finditer(
        "graft take was 94.25 % and growth 122.65 cm over 800 hours")]
    assert "94.25 %" in found and "122.65 cm" in found and "800 hours" in found


def test_entity_types_are_assigned():
    types = {n: t for n, t, _ in find_entities("M.9 rootstock showed woolly aphid damage in Qaimoh")}
    assert types["M.9"] is EntityType.ROOTSTOCK
    assert types["woolly aphid"] is EntityType.STRESS
    assert types["Qaimoh"] is EntityType.ZONE


def test_candidate_defaults_to_unreviewed():
    """Nothing may enter the graph without a human pass."""
    c = extract.Candidate("f.pdf", 1, "M.9", "rootstock", "scab", "stress",
                          "susceptible_to", "", "sentence")
    assert c.status == "unreviewed"


def test_extracted_candidates_all_carry_provenance():
    path = Path(__file__).resolve().parents[1] / "data" / "candidates.csv"
    if not path.exists():
        return
    import csv
    with path.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert rows
    for r in rows:
        assert r["source_file"] and int(r["page"]) >= 1 and r["sentence"].strip()
        assert r["entity_a"] != r["entity_b"], "self-pair leaked through"


# --- clause and claim filters (added when the two fixes went in) -----------

def test_contrastive_conjunctions_split_clauses():
    assert len(extract.CLAUSE_SPLIT.split(
        "Red Chief yielded 17.53 whereas Super Chief yielded 15.60")) == 2


def test_followed_by_does_not_split():
    """'MM.106 highest ... followed by M.26' is ONE comparative claim.
    Splitting there destroyed 19 accepted edges on the first attempt."""
    s = "graft take was 95.55% in MM.106 followed by 89.77% in M.26"
    assert len(extract.CLAUSE_SPLIT.split(s)) == 1


def test_and_minimum_does_not_split():
    s = "maximum plant height on MM-106 and minimum on dwarfing rootstock M-9"
    assert len(extract.CLAUSE_SPLIT.split(s)) == 1


def test_section_heading_is_stripped_not_rejected():
    """'Results and Discussion Phosphorous Comparing ...' carries a real
    result behind a running head."""
    s = "Results and Discussion Phosphorous Comparing the leaf content"
    assert extract.HEADING_PREFIX.sub("", s).startswith("Phosphorous")


def test_figure_caption_is_structural():
    assert extract.STRUCTURAL.search("Fig. 4 Various thematic layers used")
    assert not extract.STRUCTURAL.search("Figures showed a clear increase")


def test_methods_sentence_with_a_result_is_kept():
    """A sentence may frame the study AND state the finding. Dropping those
    cost the two best scab results in the corpus."""
    s = ("the current study explores six genotypes, Prima and Florina being "
         "scab-resistant and Ambri being susceptible")
    assert extract.METHODS_TRAP.search(s)
    assert extract.RESULT_WORD.search(s)  # -> kept by extract_pdf


def test_pure_methods_sentence_has_no_result_marker():
    s = "Samples were collected in order to prepare the experimental material"
    assert extract.METHODS_TRAP.search(s)
    assert not (extract.RESULT_WORD.search(s) or extract.NUMERIC.search(s))


def test_claim_verbs_cover_the_common_result_forms():
    for v in ["demonstrated higher", "determine the", "played a crucial",
              "have been developed", "improves resistance", "seem to be"]:
        assert extract.CLAIM_VERB.search(v), v
