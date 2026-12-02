"""Candidate-edge extraction from the paper corpus.

This is deliberately *assistive*, not automatic. Every candidate it emits
carries the source PDF, the page number and the verbatim sentence it came
from, so a human can confirm or reject it against the original in seconds.
Nothing reaches the graph without that confirmation -- which is what lets the
graph honestly claim that every edge has provenance.

The extractor is rule-based: a gazetteer of the entities that actually occur
in Kashmir apple work, plus relation cue patterns. That choice is a finding in
itself -- the vocabulary is small and closed enough that pattern matching
reaches most of what is there, and the bottleneck is that the *evidence* is
thin, not that the extraction is hard.
"""

from __future__ import annotations

import csv
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .ontology import EntityType, RelationType

# --- Gazetteer -------------------------------------------------------------
# Surface forms -> (canonical label, entity type). Order matters: longer forms
# are matched first so "MM.106" does not get eaten by "M.1".

GAZETTEER: dict[str, tuple[str, EntityType]] = {}


def _add(canonical: str, etype: EntityType, *surface_forms: str) -> None:
    GAZETTEER[canonical.lower()] = (canonical, etype)
    for s in surface_forms:
        GAZETTEER[s.lower()] = (canonical, etype)


# Rootstocks -- the Malling, Malling-Merton, Budagovsky, Geneva and CITH series
_add("MM.111", EntityType.ROOTSTOCK, "MM 111", "MM-111", "MM111")
_add("MM.106", EntityType.ROOTSTOCK, "MM 106", "MM-106", "MM106", "EMLA-106", "EMLA 106")
_add("M.9", EntityType.ROOTSTOCK, "M 9", "M-9", "M9", "M.9 T337", "EMLA-9")
_add("M.26", EntityType.ROOTSTOCK, "M 26", "M-26", "M26", "EMLA-26")
_add("M.27", EntityType.ROOTSTOCK, "M 27", "M-27", "M27")
_add("M.7", EntityType.ROOTSTOCK, "M 7", "M-7", "M7")
_add("M.4", EntityType.ROOTSTOCK, "M 4", "M-4")
_add("B.9", EntityType.ROOTSTOCK, "B 9", "B-9", "Bud.9", "Budagovsky 9")
_add("G.11", EntityType.ROOTSTOCK, "G 11", "G-11", "Geneva 11")
_add("G.41", EntityType.ROOTSTOCK, "G 41", "G-41", "Geneva 41")
_add("Geneva series", EntityType.ROOTSTOCK, "Geneva-series", "Geneva rootstock")
_add("Crab apple seedling", EntityType.ROOTSTOCK, "crab apple", "seedling rootstock")
_add("CITH-ARS", EntityType.ROOTSTOCK, "CITH ARS", "CITH-Apple Rootstock")

# Cultivars
_add("Redlum Gala", EntityType.CULTIVAR, "Red Lum Gala")
_add("Royal Gala", EntityType.CULTIVAR)
_add("Mondial Gala", EntityType.CULTIVAR)
_add("Gala Must", EntityType.CULTIVAR)
_add("Red Velox", EntityType.CULTIVAR)
_add("Super Chief", EntityType.CULTIVAR)
_add("Red Delicious", EntityType.CULTIVAR)
_add("Golden Delicious", EntityType.CULTIVAR)
_add("Ambri", EntityType.CULTIVAR, "Kashmiri Ambri")
_add("Maharaji", EntityType.CULTIVAR)
_add("American Trel", EntityType.CULTIVAR, "American Trell")
_add("Spartan", EntityType.CULTIVAR)
_add("Fuji", EntityType.CULTIVAR)
_add("Granny Smith", EntityType.CULTIVAR)

# Sites and zones
_add("Shalimar", EntityType.SITE, "SKUAST-K Shalimar")
_add("Pahnoo", EntityType.SITE, "AARC Pahnoo", "Pahnoo Shopian")
_add("Kulgam", EntityType.SITE)
_add("Qaimoh", EntityType.ZONE, "Qaimoh zone")
_add("Kadder", EntityType.ZONE, "Kadder zone")
_add("Manzgam", EntityType.ZONE, "Manzgam zone")
_add("Bhaderwah", EntityType.SITE)
_add("Karewa", EntityType.ZONE, "karewa formations", "karewas")

# Stresses
_add("collar rot", EntityType.STRESS, "crown rot")
_add("root rot", EntityType.STRESS)
_add("woolly aphid", EntityType.STRESS, "wooly aphid", "woolly apple aphid")
_add("apple scab", EntityType.STRESS, "scab", "Venturia inaequalis")
_add("fire blight", EntityType.STRESS)
_add("frost", EntityType.STRESS, "spring frost", "frost injury")
_add("hail", EntityType.STRESS)

# Traits and factors
_add("graft take", EntityType.TRAIT, "graft take success", "graft-take", "bud take")
_add("yield", EntityType.TRAIT, "fruit yield", "yield per tree")
_add("TCSA", EntityType.TRAIT, "trunk cross sectional area", "trunk cross-sectional area")
_add("TSS", EntityType.TRAIT, "total soluble solids")
_add("fruit weight", EntityType.TRAIT, "average fruit weight")
_add("chilling requirement", EntityType.FACTOR, "chill requirement", "chilling hours",
     "chill units", "chill portions")
_add("growing degree days", EntityType.FACTOR, "GDD", "heat units")
_add("soil pH", EntityType.FACTOR, "soil reaction")
_add("slope", EntityType.FACTOR)
# NOTE: bare "aspect" is deliberately NOT a surface form. It matched the
# ordinary English noun ("in this aspect") far more often than terrain aspect.
_add("slope aspect", EntityType.FACTOR, "terrain aspect", "aspect of slope",
     "northern aspect", "southern aspect", "north-facing", "south-facing")
_add("altitude", EntityType.FACTOR, "elevation")
_add("planting density", EntityType.PRACTICE, "plant density", "tree density")

# --- Relation cues ---------------------------------------------------------
# Each pattern is searched inside a sentence that already contains >= 2
# gazetteer hits. Patterns are intentionally conservative.

CUES: list[tuple[RelationType, re.Pattern[str]]] = [
    (RelationType.SUSCEPTIBLE_TO, re.compile(
        r"\b(susceptib\w+|prone|vulnerab\w+|sensitiv\w+|affected by|attacked by)\b", re.I)),
    (RelationType.RESISTANT_TO, re.compile(
        r"\b(resistan\w+|toleran\w+|immune|unaffected)\b", re.I)),
    (RelationType.PERFORMS_WELL_IN, re.compile(
        r"\b(performed best|best perform\w*|highest yield|superior|out[- ]?yield\w*|"
        r"recorded the (maximum|highest)|most suitable)\b", re.I)),
    (RelationType.REQUIRES, re.compile(
        r"\b(requir\w+|need\w*|demand\w*|necessary for)\b", re.I)),
    (RelationType.HAS_TRAIT_VALUE, re.compile(
        r"\b(recorded|registered|showed|was found to be|mean of|average of)\b", re.I)),
    (RelationType.DEPENDS_ON, re.compile(
        r"\b(depend\w+ on|influenc\w+ by|governed by|determined by|correlat\w+ with)\b", re.I)),
    (RelationType.SUITABILITY_OF, re.compile(
        r"\b(suitab\w+|unsuitab\w+|S1|S2|S3|highly suitable|marginally suitable)\b", re.I)),
]

#: Phrases that invert or destroy the polarity of a cue. "Complete resistance
#: breakdown in MM 106 ... 100 percent mortality" contains the word
#: "resistance" but asserts the opposite. Sentences matching this are flagged
#: rather than silently emitted with the wrong sign.
POLARITY_TRAP = re.compile(
    r"\b(breakdown|break down|broke down|loss of|lack of|no longer|failed to|"
    r"not (?:resistan|toleran|suitab)\w*|mortality|succumb\w*|overcome)\b", re.I)

#: Hedges that mark a claim as proposed rather than observed.
HEDGE = re.compile(
    r"\b(may|might|could|suggest\w*|appear\w*|seem\w*|likely|possibly|"
    r"presumab\w*|is expected to|further research)\b", re.I)

#: FIX 1 -- clause splitting.
#: The extractor used to pair the first two distinct entities anywhere in the
#: sentence. In "maximum fruit acidity was recorded in Firdous on M-9 ... and
#: maximum fruit sugar was recorded in Lal Ambri on semi-dwarfing rootstock"
#: that pairs across the two clauses and produces a relation nobody asserted.
#: 44 of 126 rejections in the full review were this failure. Entities are now
#: paired only within a clause.
#: "followed by" and "and maximum/minimum" are NOT clause boundaries -- they
#: continue one comparative claim ("MM.106 highest ... and minimum on M.9"),
#: and splitting there destroyed the comparison. Only genuine contrastive
#: conjunctions split.
CLAUSE_SPLIT = re.compile(
    r"\s*(?:;|,?\s+(?:whereas|while as|but|although|however)\b)\s*", re.I)

#: FIX 2 -- reject sentences that describe the work rather than assert a result.
#: 42 further rejections were methods, aims and section headings that happened
#: to contain a cue word ("yield was recorded annually" is a protocol, not a
#: finding).
METHODS_TRAP = re.compile(
    r"\b(present (?:study|investigation)|this study|the study (?:was|aims)|"
    r"was undertaken|were undertaken|was carried out|were carried out|"
    r"conducted (?:a |an )?(?:study|experiment)|materials and methods|"
    r"in order to|aims? to|we tried to|focus(?:es|ed) on|objective of|"
    r"experimental material|sample preparation|were (?:used|collected|"
    r"selected|inoculated|counted|procured|assessed for)|"
    r"additional index words|"
    r"proposed study|current study explores)\b", re.I)

#: Leading section headings are STRIPPED, not used to reject: "Results and
#: Discussion Phosphorous Comparing the leaf phosphorous content ...
#: significantly higher" is a real result sitting behind a running head.
HEADING_PREFIX = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\s+)?"
    r"(?:Results and Discussion|Materials and Methods|Results|Discussion|"
    r"Introduction|Abstract|Conclusions?)\b[\s:.-]*", re.I)

#: Figure and table captions assert no result of their own.
STRUCTURAL = re.compile(r"^\s*(?:Fig|Figure|Table|Panel|Plate)\b[.\s]*\d", re.I)

#: Words that mark an actual finding. A methods-flavoured sentence that also
#: reports one of these (or a number) is a result, not a protocol.
RESULT_WORD = re.compile(
    r"\b(highest|lowest|maximum|minimum|significant\w*|superior|best|"
    r"resistant|susceptib\w+|tolerant|greater|higher|lower|increase\w*|"
    r"reduc\w+|did not|were not)\b", re.I)

#: A sentence must assert something. Cue words alone are not enough.
CLAIM_VERB = re.compile(
    r"\b(was|were|is|are|had|has|have|been|showed|shows|recorded|registered|"
    r"exhibited|produced|obtained|observed|found|resulted|gave|ranged|"
    r"differed|performed|yielded|reached|possess(?:es|ed)?|display(?:s|ed)?|"
    r"demonstrat(?:e|es|ed)|determin(?:e|es|ed)|play(?:s|ed)|improv(?:es|ed)|"
    r"reveal(?:s|ed)|indicat(?:e|es|ed)|report(?:s|ed)|confirm(?:s|ed)|"
    r"contain(?:s|ed)?|seem(?:s|ed)?|remain(?:s|ed)?|limit(?:s|ed)?)\b", re.I)

#: Numbers with units -- captured verbatim so a reviewer can check the figure.
# "%" takes no trailing \b -- a word boundary cannot hold between "%" and a
# space, so "94.25 %" was silently missed. Alternatives are ordered
# longest-first so "mm" is not consumed by "m".
NUMERIC = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:%|(?:per ?cent|portions?|hours?|units?|kg/tree|"
    r"t/ha|per ha|kg|cm|mm|°C|m)\b)", re.I)

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")


@dataclass
class Candidate:
    source_file: str
    page: int
    entity_a: str
    entity_a_type: str
    entity_b: str
    entity_b_type: str
    relation: str
    numbers: str
    sentence: str
    flags: str = ""              # polarity_trap | hedged
    status: str = "unreviewed"   # -> accepted | rejected
    reviewer_note: str = ""


def find_entities(text: str) -> list[tuple[str, EntityType, int]]:
    """Longest-match-first scan. Returns (canonical, type, position)."""
    hits: list[tuple[str, EntityType, int]] = []
    taken: list[tuple[int, int]] = []
    for surface in sorted(GAZETTEER, key=len, reverse=True):
        for m in re.finditer(r"(?<!\w)" + re.escape(surface) + r"(?!\w)", text, re.I):
            span = (m.start(), m.end())
            if any(s < span[1] and span[0] < e for s, e in taken):
                continue
            taken.append(span)
            canonical, etype = GAZETTEER[surface]
            hits.append((canonical, etype, m.start()))
    return sorted(hits, key=lambda h: h[2])


def extract_pdf(path: Path) -> list[Candidate]:
    import pymupdf

    out: list[Candidate] = []
    try:
        doc = pymupdf.open(path)
    except Exception as exc:                      # unreadable / encrypted
        print(f"  ! cannot open {path.name}: {exc}")
        return out

    for pno, page in enumerate(doc, start=1):
        text = page.get_text().replace("\n", " ")
        if len(text.strip()) < 50:
            continue
        for sent in SENT_SPLIT.split(text):
            sent = HEADING_PREFIX.sub("", " ".join(sent.split()))
            if not 40 <= len(sent) <= 600:
                continue
            if STRUCTURAL.search(sent):
                continue
            if not CLAIM_VERB.search(sent):
                continue
            # FIX 2: drop protocol/aim sentences -- but only when they report
            # nothing. A sentence may frame the study AND state the finding
            # ("the current study explores ... Prima, Florina and White Dotted
            # Red being scab-resistant, and Red Delicious, Ambri ... being
            # susceptible"). Dropping those cost 19 real edges on the first
            # attempt, including the two best scab results in the corpus.
            has_result = bool(RESULT_WORD.search(sent) or NUMERIC.search(sent))
            if METHODS_TRAP.search(sent) and not has_result:
                continue

            rel = next((r.value for r, pat in CUES if pat.search(sent)), "")
            if not rel:
                continue
            flags = []
            if POLARITY_TRAP.search(sent):
                flags.append("polarity_trap")
            if HEDGE.search(sent):
                flags.append("hedged")

            # FIX 1: pair entities within a clause, never across one.
            def pairs_in(span: str) -> list[tuple]:
                ents = find_entities(span)
                # The same entity repeated is not a relation. Keep the first
                # occurrence of each canonical label, in reading order.
                seen: set[str] = set()
                return [e for e in ents if not (e[0] in seen or seen.add(e[0]))]

            spans = [(c, "") for c in CLAUSE_SPLIT.split(sent)
                     if c and len(c) >= 20 and len(pairs_in(c)) >= 2]
            if not spans:
                # A contrastive sentence can name one entity per clause
                # ("Red Chief yielded 17.53 whereas Super Chief 15.60"). Both
                # clauses then have a single entity and clause-only pairing
                # discards the comparison entirely. Fall back to the whole
                # sentence and flag that the pair may span a clause boundary.
                if len(pairs_in(sent)) >= 2:
                    spans = [(sent, "cross_clause")]

            for span, extra in spans:
                ents = pairs_in(span)
                nums = "; ".join(dict.fromkeys(
                    m.group(0) for m in NUMERIC.finditer(span)))
                a, b = ents[0], ents[1]
                out.append(Candidate(
                    source_file=path.name, page=pno,
                    entity_a=a[0], entity_a_type=a[1].value,
                    entity_b=b[0], entity_b_type=b[1].value,
                    relation=rel, numbers=nums, sentence=sent,
                    flags="|".join([f for f in flags + [extra] if f]),
                ))
    doc.close()
    return out


def write_candidates(cands: list[Candidate], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(asdict(cands[0]).keys())
                           if cands else [f.name for f in Candidate.__dataclass_fields__.values()])
        w.writeheader()
        for c in cands:
            w.writerow(asdict(c))
