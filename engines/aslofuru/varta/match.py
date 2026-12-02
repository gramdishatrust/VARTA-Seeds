"""Match a cultivar or rootstock to a site.

The two halves of the system answer different questions and are kept apart on
purpose:

  site layer   "can apple grow here at all?"   -- biophysical, from rasters
  evidence     "what is known about THIS plant?" -- from the graph

Multiplying them into a single number would be the easy move and the wrong
one. A site can be highly suitable for apple while the cultivar you were sold
is contraindicated on disease; a cultivar can be well evidenced while the
plot is too steep. Those are different problems with different remedies, and a
grower needs to see which one they have. So `MatchReport` reports both, and
the combined verdict is conjunctive and explicit about which half decided it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .ontology import Edge
from .score import Recommendation, Verdict, score_candidate
from .site import SiteContext, SiteSuitability, score_site


class Advice(str, Enum):
    PLANT = "plant"                    # site works, evidence supports
    AVOID_SITE = "avoid -- site"       # the land is the problem
    AVOID_PLANT = "avoid -- cultivar"  # the plant is the problem
    AVOID_BOTH = "avoid -- both"
    UNKNOWN_PLANT = "cannot advise -- no evidence on this plant"
    #: Evidence exists but none of it was measured in Kashmir. Distinct from
    #: both "plant" and "no evidence": the grower is being offered advice
    #: imported from another climate, and should be told that plainly.
    TRANSFERRED_ONLY = "cannot advise locally -- evidence is all from elsewhere"
    UNKNOWN_SITE = "cannot advise -- site could not be evaluated"
    MIXED = "mixed -- read the ledger"


@dataclass
class MatchReport:
    candidate: str
    evidence: Recommendation
    suitability: SiteSuitability

    @property
    def advice(self) -> Advice:
        site_ok = self.suitability.score is not None and self.suitability.score < 2.5
        site_known = self.suitability.score is not None
        v = self.evidence.verdict

        if not site_known:
            return Advice.UNKNOWN_SITE
        if v is Verdict.NO_EVIDENCE:
            return Advice.UNKNOWN_PLANT if site_ok else Advice.AVOID_SITE
        if v is Verdict.TRANSFERRED_ONLY:
            return Advice.TRANSFERRED_ONLY if site_ok else Advice.AVOID_SITE
        if v is Verdict.CONTRAINDICATED:
            return Advice.AVOID_PLANT if site_ok else Advice.AVOID_BOTH
        if v is Verdict.CONFLICTED:
            return Advice.MIXED if site_ok else Advice.AVOID_SITE
        return Advice.PLANT if site_ok else Advice.AVOID_SITE

    def explain(self) -> str:
        site = self.suitability
        lines = [
            "=" * 68,
            f"{self.candidate}  @  {site.site.name or 'site'}",
            "=" * 68,
            f"ADVICE: {self.advice.value.upper()}",
            "",
            f"SITE    LS {site.score:.2f} -> {site.label}"
            if site.score is not None else "SITE    unscored",
        ]
        if site.missing_factors:
            lines.append(f"        not evaluated: {', '.join(site.missing_factors)} "
                         f"({1 - site.weight_evaluated:.0%} of AHP weight)")
        if site.inferred_factors:
            lines.append(f"        thresholds inferred, not published: "
                         f"{', '.join(site.inferred_factors)}")
        lines.append("")
        lines.append(f"PLANT   {self.evidence.verdict.value}"
                     + ("" if self.evidence.score is None
                        else f"  {self.evidence.score:+.2f} "
                             f"(evidence mass {self.evidence.evidence_mass:.2f})"))
        body = self.evidence.explain().split("\n", 1)
        if len(body) > 1:
            lines += ["        " + ln.strip() for ln in body[1].split("\n")
                      if ln.strip()]
        return "\n".join(lines)


def match(edges: list[Edge], candidate: str, ctx: SiteContext) -> MatchReport:
    return MatchReport(
        candidate=candidate,
        evidence=score_candidate(edges, candidate),
        suitability=score_site(ctx),
    )
