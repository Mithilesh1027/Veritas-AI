"""Documented heuristic scores. Every score comes with the list of reasons that produced it."""
import re

from app.schemas.claims import ScoreExplained, Span
from app.services.claim_detection import lexicon as lx

CHECKABLE_THRESHOLD = 0.45


def _has(text: str, words: tuple[str, ...]) -> list[str]:
    low = f" {text.lower()} "
    return [w for w in words if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", low)]


def score_checkability(text: str, spans: list[Span]) -> ScoreExplained:
    """checkability = clamp(0.10 + sum(feature weights), 0, 1)

    +0.25 number/amount/percent   +0.10 date   +0.10 location   +0.20 named entity or generic actor
    +0.20 factual/action verb     -0.35 opinion marker   -0.10 hedge   -0.50 question   -0.30 fewer than 4 words
    This is a transparent rule score, not a trained model.
    """
    score, why = 0.10, ["base 0.10"]
    kinds = {s.type for s in spans}

    def add(cond: bool, w: float, label: str) -> None:
        nonlocal score
        if cond:
            score += w
            why.append(f"{w:+.2f} {label}")

    add(bool(kinds & {"AMOUNT", "PERCENT", "QUANTITY"}), 0.25, "contains a number, amount or percentage")
    add("DATE" in kinds, 0.10, "contains a date")
    add("LOCATION" in kinds, 0.10, "names a location")
    add(bool(kinds & {"PERSON", "ORGANIZATION", "MISC"}), 0.20, "names a person, organisation or actor")
    words = re.findall(r"[a-zA-Z']+", text.lower())
    add(any(w in lx.VERBS for w in words) or any(p in text.lower() for p in lx.FUTURE_PHRASES), 0.20, "contains a factual action verb")
    op = _has(text, lx.OPINION_MARKERS)
    add(bool(op), -0.35, f"opinion marker ({', '.join(op)})")
    hg = _has(text, lx.HEDGES)
    add(bool(hg), -0.10, f"hedge ({', '.join(hg)})")
    add(text.strip().endswith("?") or (bool(words) and words[0] in lx.QUESTION_STARTS and text.strip().endswith("?")), -0.50, "question")
    add(len(words) < 4, -0.30, "fewer than 4 words")
    return ScoreExplained(value=round(max(0.0, min(1.0, score)), 2), reasons=why)


def score_importance(check: float, spans: list[Span], sentence_index: int, single_input: bool) -> ScoreExplained:
    """importance = 0.50*checkability + 0.20*min(numbers+dates,3)/3 + 0.15*min(entities,3)/3 + 0.15*position

    position = 1.0 for the first sentence (or a directly submitted claim), 0.6 for sentences 2-3, else 0.3.
    """
    nd = sum(1 for s in spans if s.type in {"AMOUNT", "PERCENT", "QUANTITY", "DATE"})
    ent = sum(1 for s in spans if s.type in {"PERSON", "ORGANIZATION", "MISC", "LOCATION"})
    pos = 1.0 if single_input or sentence_index == 0 else 0.6 if sentence_index <= 2 else 0.3
    parts = [0.5 * check, 0.2 * min(nd, 3) / 3, 0.15 * min(ent, 3) / 3, 0.15 * pos]
    return ScoreExplained(value=round(sum(parts), 2), reasons=[
        f"{parts[0]:.2f} from checkability {check:.2f}", f"{parts[1]:.2f} from {nd} number/date mention(s)",
        f"{parts[2]:.2f} from {ent} entity/location mention(s)", f"{parts[3]:.2f} from sentence position",
    ])


def classify_claim_type(text: str, spans: list[Span]) -> str:
    """Lexicon vote: the type with the most keyword hits wins; ties resolved by list order."""
    best, best_n = None, 0
    for ctype, words in lx.TYPE_LEXICON:
        n = len(_has(text, words))
        if n > best_n:
            best, best_n = ctype, n
    if best:
        return best
    kinds = {s.type for s in spans}
    if "PERCENT" in kinds:
        return "STATISTIC"
    words = re.findall(r"[a-z']+", text.lower())
    if any(lx.VERBS.get(w) in lx.EVENT_VERBS for w in words):
        return "EVENT"
    if "PERSON" in kinds:
        return "PERSON"
    if "ORGANIZATION" in kinds:
        return "ORGANIZATION"
    return "OTHER"
