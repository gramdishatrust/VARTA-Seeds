"""Ontology for the VARTA-Seeds knowledge graph.

The paper's claim is about *information asymmetry*: a grower at a nursery
counter cannot tell a well-evidenced recommendation from a sales pitch.
So the graph's job is not merely to store claims -- it is to store, for every
claim, how well it is evidenced and whether we verified the source ourselves.
Every edge therefore carries provenance. An edge without provenance is invalid
by construction (see EvidenceGrade and Edge.validate).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class EntityType(str, Enum):
    CULTIVAR = "cultivar"
    ROOTSTOCK = "rootstock"
    STION = "stion"          # a (cultivar, rootstock) pair -- reified
    SITE = "site"            # named place with coordinates
    ZONE = "zone"            # altitude band / agro-ecological zone
    TRAIT = "trait"          # yield, TCSA, graft take, fruit quality
    STRESS = "stress"        # collar rot, woolly aphid, scab race, frost
    FACTOR = "factor"        # suitability criterion (slope, pH, chill)
    ACTOR = "actor"          # nursery, commission agent, platform, agency
    PRACTICE = "practice"    # planting density, training system, spray


class RelationType(str, Enum):
    PERFORMS_WELL_IN = "performs_well_in"
    HAS_TRAIT_VALUE = "has_trait_value"
    SUSCEPTIBLE_TO = "susceptible_to"
    RESISTANT_TO = "resistant_to"
    REQUIRES = "requires"
    CONFOUNDED_WITH = "confounded_with"   # design artefact, NOT evidence
    SUITABILITY_OF = "suitability_of"
    DEPENDS_ON = "depends_on"
    CAPTURES_VALUE_FROM = "captures_value_from"
    GAP = "gap"                            # absence of evidence, asserted
    GRAFTED_ON = "grafted_on"              # cultivar -> rootstock, builds STION


class EvidenceGrade(str, Enum):
    """How much weight a claim can carry. Ordered A (best) to D, plus X."""

    A = "A"  # multi-site, multi-year, replicated, peer-reviewed
    B = "B"  # single peer-reviewed field or nursery trial
    C = "C"  # peer-reviewed but modelled/derived, or confounded design
    D = "D"  # grey literature, press, or unattributed assertion
    X = "X"  # source NOT held by us -- cited second-hand, unverified

    @property
    def usable_for_recommendation(self) -> bool:
        """D and X claims may be displayed, never scored."""
        return self in (EvidenceGrade.A, EvidenceGrade.B, EvidenceGrade.C)


#: Weight each grade contributes in the MCDA layer. D and X are zero by
#: design -- they can inform a grower but must not move a score.
GRADE_WEIGHT: dict[EvidenceGrade, float] = {
    EvidenceGrade.A: 1.00,
    EvidenceGrade.B: 0.60,
    EvidenceGrade.C: 0.35,
    EvidenceGrade.D: 0.00,
    EvidenceGrade.X: 0.00,
}


#: Regions whose results apply to Kashmir without transfer. Kept deliberately
#: narrow: a rootstock result from Swat or New York is real evidence, but it
#: was measured under a different chill regime, pathogen spectrum and soil.
#: No numeric "transfer penalty" is applied anywhere in this codebase, because
#: any such constant would be invented. Local and transferred evidence are
#: reported as separate channels instead, and the reader decides.
LOCAL_REGIONS = {"kashmir"}


@dataclass(frozen=True)
class Provenance:
    """Where a claim came from, and whether we read the source ourselves."""

    citation: str
    grade: EvidenceGrade
    source_held: bool           # is the PDF actually in project papers/?
    note: str = ""
    correction: str = ""        # set when we fixed a mis-citation
    region: str = ""            # where the study was actually carried out

    @property
    def is_local(self) -> bool:
        """True only when the evidence was measured in Kashmir.

        An unknown region is NOT treated as local. Absence of a stated region
        is not evidence that the work was done here, and defaulting it to
        local would be the exact substitution this project exists to expose.
        """
        return self.region.strip().lower() in LOCAL_REGIONS

    def validate(self) -> list[str]:
        errs = []
        if not self.citation.strip():
            errs.append("empty citation")
        if self.source_held and self.grade is EvidenceGrade.X:
            errs.append("grade X but source_held=True -- contradiction")
        if not self.source_held and self.grade in (EvidenceGrade.A, EvidenceGrade.B):
            errs.append(
                f"'{self.citation}': graded {self.grade.value} but we do not "
                "hold the source; cannot claim trial-grade evidence second-hand"
            )
        return errs


@dataclass
class Entity:
    id: str
    type: EntityType
    label: str
    attrs: dict = field(default_factory=dict)


@dataclass
class Edge:
    subject: str
    relation: RelationType
    object: str
    provenance: Provenance
    value: str = ""             # the measured quantity, verbatim, if any
    #: Where in the source this came from. Reviewed edges carry all three;
    #: the hand-entered seed triples carry none, and the UI says so rather
    #: than pretending a page reference exists.
    source_file: str = ""
    evidence_page: int = 0
    evidence_sentence: str = ""

    def validate(self) -> list[str]:
        errs = [f"{self.subject} -{self.relation.value}-> {self.object}: {e}"
                for e in self.provenance.validate()]
        if not self.subject or not self.object:
            errs.append(f"edge with empty endpoint: {self!r}")
        return errs

    @property
    def weight(self) -> float:
        return GRADE_WEIGHT[self.provenance.grade]
