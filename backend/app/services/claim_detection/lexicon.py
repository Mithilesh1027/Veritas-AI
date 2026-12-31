"""Verb lexicon shared by claim detection and decomposition."""

_BASES = """announce launch approve sign unveil inaugurate open close ban reject confirm deny say report claim plan orbit
allocate sanction propose introduce pass amend order arrest kill injure win defeat lose score register record
increase decrease rise fall cut raise hike cancel postpone resign appoint elect sue fine charge seize recover
offer provide create build construct start begin complete finish expand invest spend cost pay receive award
publish release issue ratify implement suspend revoke extend grant name host hold meet visit cross reach exceed
decline grow add employ hire fire dismiss shut halt stop deploy discover find show warn urge state allege
tell commission fund hand notify scrap withdraw table clear reveal disclose acquire buy sell merge collapse
crash hit destroy damage die cause spread infect vaccinate approve inspect audit investigate charge convict
acquit sentence elect nominate""".split()

_IRREGULAR = {
    "said": "say", "won": "win", "lost": "lose", "rose": "rise", "fell": "fall", "began": "begin", "built": "build",
    "held": "hold", "met": "meet", "paid": "pay", "spent": "spend", "sold": "sell", "bought": "buy", "found": "find",
    "told": "tell", "hit": "hit", "cut": "cut", "shut": "shut", "grew": "grow", "led": "lead", "made": "make",
    "gave": "give", "took": "take", "sent": "send", "set": "set", "put": "put", "ran": "run", "got": "get",
    "died": "die", "showed": "show", "thought": "think", "brought": "bring", "left": "leave",
}


def _forms(base: str) -> set[str]:
    f = {base + "s", base + "ed"}
    if base.endswith("e"):
        f |= {base + "d"}
        f.discard(base + "ed")
    if base.endswith("y") and base[-2:-1] not in "aeiou":
        f |= {base[:-1] + "ies", base[:-1] + "ied"}
    if base.endswith(("s", "sh", "ch", "x")):
        f.add(base + "es")
    return f


BASES = set(_BASES) | set(_IRREGULAR.values())
# Forms that can begin a finite verb group on their own (past tense / 3rd person present).
FINITE_FORMS: set[str] = set(_IRREGULAR) | {"worth", "valued"}
for _b in _BASES:
    FINITE_FORMS |= _forms(_b)
FINITE_FORMS -= {"hits", "sets", "puts"}  # too ambiguous with nouns

AUX = {"will", "would", "shall", "should", "can", "could", "may", "might", "must", "has", "have", "had",
       "is", "are", "was", "were", "does", "do", "did", "be", "been", "being"}
MODALS = {"will", "would", "shall", "should", "can", "could", "may", "might", "must", "to"}
ADVERBS = {"not", "also", "now", "already", "soon", "reportedly", "officially", "formally", "then", "still", "just"}
DETERMINERS = {"the", "a", "an", "this", "that", "these", "those", "its", "their", "his", "her", "our", "my",
               "your", "new", "more", "no", "any", "some", "each", "every", "proposed", "planned", "recent"}
PREPOSITIONS = {"in", "at", "on", "for", "from", "to", "by", "with", "under", "across", "near", "during",
                "over", "between", "among", "within", "into", "through", "since", "until", "after", "before", "as"}
REPORTING = {"said", "says", "claimed", "claims", "stated", "states", "alleged", "alleges", "reported", "reports"}
