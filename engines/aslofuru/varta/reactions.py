"""How a recorded disease reaction is read, and which the weather drives.

This was written inside the web portal, where it was first needed. The alert
engine needs exactly the same reading of the same fields, and two copies of a
rule like this drift apart, so it now lives here and both import it.

Nothing in this module decides anything about a plant. It only answers two
questions about the catalogue's own words:

  * does this reaction mean the plant resists the disease, or that it does not
  * does this disease's record name rain among the conditions that favour it
"""
from __future__ import annotations

import re


#: The catalogue records a reaction under a short key on the plant, and the
#: disease under its full name. This maps one to the other where the two
#: differ; everything else is the name lowercased with underscores.
REACTION_KEY = {
    "Apple scab": "scab", "Powdery mildew": "powdery_mildew",
    "Collar rot": "collar_rot", "White root rot": "white_root_rot",
    "Woolly apple aphid": "woolly_aphid", "Fire blight": "fire_blight",
    "Crown gall": "crown_gall", "Crown rot": "crown_rot",
    "Alternaria leaf blotch": "alternaria_blotch",
    "Marssonina leaf blotch": "marssonina_blotch",
}

#: A reaction is recorded in the source's own words. "free from" and
#: "immune" mean resistant just as surely as "resistant" does, and reading
#: only for the word "resist" filed MM 106 -- recorded as free from woolly
#: aphid -- as susceptible to it.
RESISTANT_WORDS = ("resist", "free from", "immune", "tolerant", "not affected")
SUSCEPTIBLE_WORDS = ("suscept", "prone", "affected", "attacked")


def is_resistant(value: str) -> bool:
    v = value.lower()
    if any(w in v for w in SUSCEPTIBLE_WORDS) and "not " not in v:
        return False
    return any(w in v for w in RESISTANT_WORDS)


def reaction_key(d) -> str:
    return REACTION_KEY.get(d.preferred_name,
                            d.preferred_name.lower().replace(" ", "_"))


#: Words in a disease record's favourable conditions that mean liquid water on
#: the leaf, which is what a rain forecast can actually warn about.
RAIN_WORDS = re.compile(r"\b(rain|leaf wetness|free water)\b", re.I)

#: Powdery mildew matches "free water" only because its record says high
#: humidity *but not* free water. Reading it as rain-driven would invert what
#: the source says, so it is excluded by hand.
RAIN_EXCLUDE = {"powdery.mildew"}


def rain_driven(diseases) -> dict:
    """reaction key -> (disease name, the condition in its own words).

    Derived from the records rather than listed by hand, so a disease added to
    the catalogue comes into these tests on its own. Alternaria leaf blotch is
    absent not by exclusion but because its record gives mite feeding, not
    rain, as the favourable condition -- tying it to rainfall would be our
    invention rather than the source's claim.
    """
    out = {}
    for d in diseases:
        cond = d.get("favourable_conditions") or ""
        if d.id in RAIN_EXCLUDE or not RAIN_WORDS.search(cond):
            continue
        out[reaction_key(d)] = (d.preferred_name, cond)
    return out
