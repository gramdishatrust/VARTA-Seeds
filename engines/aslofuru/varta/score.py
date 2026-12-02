"""Interpretable MCDA scoring over the evidence graph.

Two commitments make this different from a recommender that a nursery could
also produce:

1. **Every point is traceable.** A score is never a number on its own; it is
   returned with the exact edges that produced it and what each contributed.
2. **Absence of evidence is reported, not hidden.** Claims that exist in the
   graph but are too weak to score (grade D or X) are surfaced in their own
   channel. That is the disclosure a grower cannot get at the counter, and it
   is the point of the system.

A candidate with no scorable evidence returns a verdict of NO_EVIDENCE. It
does not return a middling score. Refusing to answer is a valid output.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .ontology import Edge, EvidenceGrade, RelationType


class Verdict(str, Enum):
    SUPPORTED = "supported"          # local scorable evidence, net positive
    CONTRAINDICATED = "contraindicated"   # local scorable evidence, net negative
    CONFLICTED = "conflicted"        # local scorable evidence on both sides
    NO_EVIDENCE = "no_evidence"      # nothing scorable applies
    #: Scorable evidence exists, but none of it was measured in Kashmir. This
    #: is a distinct answer from "supported": it says the claim rests entirely
    #: on transfer from another climate, which the grower should be told.
    TRANSFERRED_ONLY = "transferred_only"


#: Relations that speak for a candidate, and against it.
#:
#: HAS_TRAIT_VALUE and SUITABILITY_OF are deliberately in NEITHER set. A
#: measured trait has no inherent direction -- "M.9 has lower yield efficiency
#: than G.935" and "M.9 has the highest yield efficiency" are the same
#: relation pointing opposite ways, and the extractor does not recover which.
#: Scoring them as positive inflated every candidate that had been measured at
#: all. They are reported with their numbers and left unscored, which is the
#: honest treatment: informative, but not a verdict.
POSITIVE = {RelationType.PERFORMS_WELL_IN, RelationType.RESISTANT_TO}
NEGATIVE = {RelationType.SUSCEPTIBLE_TO, RelationType.GAP}
INFORMATIONAL = {RelationType.HAS_TRAIT_VALUE, RelationType.SUITABILITY_OF,
                 RelationType.DEPENDS_ON, RelationType.REQUIRES}


@dataclass
class Contribution:
    edge: Edge
    direction: int          # +1 or -1
    weight: float           # from the evidence grade

    @property
    def signed(self) -> float:
        return self.direction * self.weight

    def explain(self) -> str:
        p = self.edge.provenance
        sign = "+" if self.direction > 0 else "-"
        return (f"{sign}{self.weight:.2f}  {self.edge.subject} "
                f"{self.edge.relation.value} {self.edge.object}  "
                f"[{p.grade.value}] {p.citation}")


@dataclass
class Recommendation:
    """A score plus the full ledger behind it."""

    candidate: str
    site: str
    contributions: list[Contribution] = field(default_factory=list)
    withheld: list[Edge] = field(default_factory=list)   # D/X, shown not scored
    confounded: list[Edge] = field(default_factory=list)
    comparative: list[Edge] = field(default_factory=list)  # about a RIVAL
    informational: list[Edge] = field(default_factory=list)  # measured, no valence

    @property
    def local(self) -> list[Contribution]:
        return [c for c in self.contributions if c.edge.provenance.is_local]

    @property
    def transferred(self) -> list[Contribution]:
        """Real evidence, measured somewhere else. Reported separately rather
        than discounted by an invented constant."""
        return [c for c in self.contributions if not c.edge.provenance.is_local]

    @property
    def raw(self) -> float:
        return sum(c.signed for c in self.local)

    @property
    def evidence_mass(self) -> float:
        """Local weight available, regardless of direction. Low mass means a
        confident-looking score rests on almost nothing."""
        return sum(c.weight for c in self.local)

    @property
    def transferred_mass(self) -> float:
        return sum(c.weight for c in self.transferred)

    @property
    def score(self) -> float | None:
        """Normalised to [-1, 1]. None when there is nothing to normalise."""
        if self.evidence_mass == 0:
            return None
        return self.raw / self.evidence_mass

    @property
    def verdict(self) -> Verdict:
        if not self.contributions:
            return Verdict.NO_EVIDENCE
        if not self.local:
            return Verdict.TRANSFERRED_ONLY
        pos = any(c.direction > 0 for c in self.local)
        neg = any(c.direction < 0 for c in self.local)
        if pos and neg:
            return Verdict.CONFLICTED
        return Verdict.SUPPORTED if pos else Verdict.CONTRAINDICATED

    def explain(self) -> str:
        head = f"{self.candidate} @ {self.site}: {self.verdict.value.upper()}"
        if self.score is None:
            lines = [head, "  score: none -- no scorable evidence applies."]
        else:
            lines = [head,
                     f"  score {self.score:+.2f}  "
                     f"(evidence mass {self.evidence_mass:.2f} from "
                     f"{len(self.contributions)} edge(s))"]
        for c in self.local:
            lines.append("    " + c.explain())
        if self.transferred:
            lines.append(f"  {len(self.transferred)} claim(s) measured OUTSIDE "
                         f"Kashmir -- not scored (mass {self.transferred_mass:.2f}):")
            for c in self.transferred:
                where = c.edge.provenance.region or "region not stated"
                lines.append(f"    >  {c.explain().strip()}  <{where}>")
        if self.informational:
            lines.append(f"  {len(self.informational)} measured value(s) -- reported, "
                         "not scored (a trait value carries no direction):")
            for e in self.informational:
                v = f"  = {e.value}" if e.value else ""
                lines.append(f"    i  {e.subject} {e.relation.value} {e.object}"
                             f"  [{e.provenance.grade.value}]{v}")
        if self.confounded:
            lines.append(f"  {len(self.confounded)} confounded claim(s) excluded:")
            for e in self.confounded:
                lines.append(f"    !  {e.subject} -> {e.object}  [{e.provenance.citation}]")
        if self.comparative:
            lines.append(f"  {len(self.comparative)} comparative claim(s) where this "
                         "candidate is the point of reference, not the subject:")
            for e in self.comparative:
                lines.append(f"    ~  {e.subject} {e.relation.value} {e.object}  "
                             f"[{e.provenance.grade.value}]")
        if self.withheld:
            lines.append(f"  {len(self.withheld)} claim(s) circulate but are not "
                         "well enough evidenced to score:")
            for e in self.withheld:
                p = e.provenance
                held = "source not held" if not p.source_held else "weak source"
                lines.append(f"    ?  {e.subject} {e.relation.value} {e.object}  "
                             f"[{p.grade.value}, {held}] {p.citation}")
        return "\n".join(lines)


def _is_subject(edge: Edge, term: str) -> bool:
    """Exact subject match, tolerating the ' rootstock' suffix used in the
    seed triples ('M.9 rootstock' vs the canonical 'M.9')."""
    s = edge.subject.lower().removesuffix(" rootstock").strip()
    return s == term.lower().removesuffix(" rootstock").strip()


def _mentions(edge: Edge, term: str) -> bool:
    t = term.lower()
    return t in edge.subject.lower() or t in edge.object.lower()


def score_candidate(edges: list[Edge], candidate: str, site: str = "") -> Recommendation:
    """Score one cultivar, rootstock or stion against an optional site term.

    `site` filters to edges that also mention the site; an empty site scores
    the candidate everywhere, which is weaker and the caller should say so.
    """
    rec = Recommendation(candidate=candidate, site=site or "any site")

    for e in edges:
        if not _is_subject(e, candidate):
            # An edge whose OBJECT mentions the candidate is a comparative
            # claim about something else -- "MM.106 had higher TSS than M.9"
            # is evidence against M.9, not for it. Counting those as support
            # inverted the sign and inflated the score. They are collected
            # separately so a grower still sees them.
            if _mentions(e, candidate) and e.provenance.grade.usable_for_recommendation:
                rec.comparative.append(e)
            continue
        if site and not (_mentions(e, site) or e.relation in NEGATIVE):
            # Susceptibility travels with the plant, not the site, so it is
            # not filtered out by a site mismatch.
            continue

        if e.relation is RelationType.CONFOUNDED_WITH:
            rec.confounded.append(e)
            continue
        if not e.provenance.grade.usable_for_recommendation:
            rec.withheld.append(e)
            continue

        if e.relation in POSITIVE:
            direction = 1
        elif e.relation in NEGATIVE:
            direction = -1
        else:
            rec.informational.append(e)
            continue  # relation carries no valence
        rec.contributions.append(Contribution(e, direction, e.weight))

    return rec


def coverage(edges: list[Edge], candidates: list[str]) -> dict[str, Verdict]:
    """How many candidates the system can actually speak to. This is the
    honest headline for the paper: if most come back NO_EVIDENCE, that is the
    finding, not a bug."""
    return {c: score_candidate(edges, c).verdict for c in candidates}
