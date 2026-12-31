"""Fact-check matching.

An evidence item carrying a structured ``claim_review`` (schema.org/ClaimReview-style:
``claim_reviewed`` + ``rating_text``) is matched to the claim being verified:

    match_similarity = cosine(claim, claim_reviewed)        (same similarity backend)
    matched          = match_similarity >= tau_match

A matched review is converted into a stance via ``Config.rating_map`` (exact normalised
phrase lookup).  Ratings absent from the map become NEUTRAL with an "unmapped rating" note
- they are never guessed.  A matched review enters the decision as a one-hot stance
distribution (a published human verdict, not a model probability) with weight equal to its
temporal weight; the match similarity is a gate, as relevance is for text evidence.  An
unmatched review is analysed as ordinary text evidence (never double-counted).
"""
from __future__ import annotations

import re
from typing import Optional, Tuple

from .config import Config
from .schema import EvidenceItem, FactCheckMatch, Stance
from .similarity import SimilarityBackend


def normalize_rating(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", text.lower())).strip()


def map_rating(rating_text: str, cfg: Config) -> Tuple[Stance, str]:
    key = normalize_rating(rating_text)
    if key in cfg.rating_map:
        return cfg.rating_map[key], f"rating {rating_text!r} -> {cfg.rating_map[key].value}"
    return Stance.NEUTRAL, f"unmapped rating {rating_text!r}: treated as NEUTRAL (not guessed)"


def match_factcheck(claim_text: str, item: EvidenceItem, sim: SimilarityBackend,
                    tau_match: float, cfg: Config) -> Optional[FactCheckMatch]:
    cr = item.claim_review
    if cr is None:
        return None
    s = float(sim.similarity(claim_text, [cr.claim_reviewed])[0])
    stance, note = map_rating(cr.rating_text, cfg)
    matched = s >= tau_match
    if not matched:
        note = (f"claim_reviewed does not match the claim (similarity {s:.3f} < {tau_match:.3f}); "
                f"analysed as ordinary text evidence")
    return FactCheckMatch(evidence_id=item.evidence_id, publisher=cr.publisher or item.source_name,
                          url=cr.url or item.source_url, claim_reviewed=cr.claim_reviewed,
                          rating_text=cr.rating_text, mapped_stance=stance, match_similarity=s,
                          threshold=tau_match, matched=matched, note=note)
