"""Rule-based claim decomposition.

A sentence is split only when its main clause can be parsed (a lexicon verb and an object) and at least
one separable facet is found: a currency amount modifying the object, a trailing location, a
"that/which will ..." outcome clause, or a trailing date. Otherwise the sentence is left whole.
Facet sentences are template-generated from spans found in the source text; nothing is added.
"""
import re
from dataclasses import dataclass, field

from app.services.claim_detection import extractors as ex
from app.services.claim_detection import lexicon as lx
from app.services.claim_detection.normalizer import parse_svo, strip_determiner

_OUTCOME = re.compile(r",?\s*\b(?:that|which)\s+(?P<modal>will|would|is expected to|are expected to|is set to|is projected to)\s+(?P<vp>.+)$", re.I)
_PREP_AFTER_AMOUNT = {"for", "to", "in", "on", "under", "towards", "by", "from", "across", "as", "at", "with", "of", "and", "or"}
_AMOUNT_LEAD = re.compile(r"(?:\b(?:worth|costing|valued at|estimated at)\s+)$", re.I)
_TRAIL_DATE_PREP = re.compile(r"\s+(?:in|by|from|during|starting|beginning|before|after|on)\s+$", re.I)
_TRAIL_LOC_PREP = re.compile(r"\s+(?:in|at)\s+$", re.I)


@dataclass
class Atom:
    text: str
    facet: str
    hint: dict = field(default_factory=dict)


def _peel_trailing(text: str) -> tuple[str, list[tuple[str, str, str]]]:
    """Remove trailing 'in <place>' / '<prep> <date>' phrases. Returns (core, [(kind, prep, value)])."""
    peeled: list[tuple[str, str, str]] = []
    core = text.rstrip(" .")
    for _ in range(3):
        dates = ex.extract_dates(core)
        last = dates[-1] if dates else None
        if last and last.end == len(core) and (m := _TRAIL_DATE_PREP.search(core[: last.start].rstrip() + " ")):
            peeled.append(("DATE", m.group(0).strip().lower(), last.text))
            core = text_before(core, last.start, m)
            continue
        locs = ex.extract_locations(core)
        lastl = locs[-1] if locs else None
        if lastl and lastl.end == len(core) and (m := _TRAIL_LOC_PREP.search(core[: lastl.start].rstrip() + " ")):
            peeled.append(("LOCATION", "in", lastl.text))
            core = text_before(core, lastl.start, m)
            continue
        break
    return core, peeled


def text_before(core: str, span_start: int, prep_match: re.Match[str]) -> str:
    head = core[:span_start].rstrip()
    return head[: len(head) - len(prep_match.group(0).rstrip())].rstrip()


def _strip_amount(head: str) -> tuple[str, ex.Span | None]:
    """Remove a currency amount that modifies a noun ('a ₹20,000 crore project' -> 'a project')."""
    for a in ex.extract_amounts_and_numbers(head):
        if a.type != "AMOUNT":
            continue
        after = head[a.end:].strip().split(None, 1)
        before = head[: a.start]
        lead = _AMOUNT_LEAD.search(before)
        if after and after[0].lower().strip(".,") not in _PREP_AFTER_AMOUNT:  # amount modifies the next noun
            new = (before + head[a.end:]).strip()
        elif lead and not after:  # trailing 'worth ₹X'
            new = before[: lead.start()].rstrip()
        else:
            continue
        return re.sub(r"\s{2,}", " ", new), a
    return head, None


def decompose(sentence: str) -> tuple[list[Atom], str | None]:
    """Return (atoms, reason). One atom with facet WHOLE means the sentence was not split."""
    s = sentence.strip().rstrip(".!? ")
    outcome_modal = outcome_vp = None
    head = s
    if m := _OUTCOME.search(s):
        head, outcome_modal, outcome_vp = s[: m.start()].rstrip(" ,"), m.group("modal").lower(), m.group("vp").strip()

    outcome_dates: list[tuple[str, str, str]] = []
    if outcome_vp:
        outcome_vp, outcome_dates = _peel_trailing(outcome_vp)

    head, head_peeled = _peel_trailing(head)
    head, amount = _strip_amount(head)

    subj, pred, obj, _mod, _neg = parse_svo(head)
    if not (subj and pred and obj):
        return [Atom(sentence.strip(), "WHOLE")], "main clause could not be parsed; sentence kept whole"

    obj_h = obj
    atoms = [Atom(f"{head}.", "CORE")]
    if amount:
        atoms.append(Atom(f"The {obj_h} cost is {amount.text}.", "AMOUNT", {"subject": obj_h, "predicate": "cost", "object": None}))
    for kind, prep, val in head_peeled:
        if kind == "LOCATION":
            atoms.append(Atom(f"The {obj_h} is in {val}.", "LOCATION", {"subject": obj_h, "predicate": "located_in", "object": val}))
        else:
            atoms.append(Atom(f"{head} {prep} {val}.", "TEMPORAL"))
    if outcome_vp:
        first, _, rest = outcome_vp.partition(" ")
        hint = {"subject": obj_h, "predicate": first.lower(), "object": rest or None, "modality": "FUTURE"}
        atoms.append(Atom(f"The {obj_h} {outcome_modal} {outcome_vp}.", "OUTCOME", hint))
        for _k, prep, val in outcome_dates:
            atoms.append(Atom(f"The {obj_h} {outcome_modal} {outcome_vp} {prep} {val}.", "TEMPORAL", hint))
    if len(atoms) == 1:
        return [Atom(sentence.strip(), "WHOLE")], "no separable facets found"
    return atoms, None
