"""Per-evidence stance classification: SUPPORTS / REFUTES / NEUTRAL / IRRELEVANT.

Algorithm (all numbers come from the backends, none are invented here)
1. Split the evidence text into sentences (with character offsets); optionally add
   adjacent-sentence windows so cross-sentence references are not lost.
2. sim_s = cosine(claim, candidate_s) from the similarity backend.
3. Keep the ``top_k`` candidates by sim; a candidate is *eligible* if sim_s >= tau_rel.
4. No eligible candidate  ->  IRRELEVANT (excluded from the decision).
5. Run NLI on eligible candidates: (p_ent, p_con, p_neu) = NLI(premise=s, hypothesis=claim).
6. Select the candidate with the most decisive NLI output, max(p_ent, p_con)
   (ties: higher similarity, then earlier position).  Similarity is deliberately NOT
   multiplied in: a cosine shrinks as a sentence gets longer regardless of whether it
   entails the claim, so it would penalise long-but-conclusive sentences.  Relevance is a
   *gate* (steps 3-4) and a tie-break, never a strength.
7. Stance = argmax(p_ent, p_con, p_neu) of the selected candidate; ties between the
   largest values resolve to NEUTRAL (never claim a side without a strict margin).
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

import numpy as np

from .config import Config
from .nli import NLIBackend
from .schema import EvidenceAnalysis, EvidenceItem, SentenceScore, Stance, text_sha256
from .similarity import SimilarityBackend
from .text_utils import registered_domain, split_sentences


def build_candidates(text: str, use_windows: bool) -> List[Tuple[str, int, int, str]]:
    """(candidate_text, start, end, kind) - sentences, then adjacent-pair windows."""
    sents = split_sentences(text)
    # Question-only search titles do not establish their presupposition.
    declarative = [(s, a, b) for s, a, b in sents if not s.rstrip().endswith("?")]
    cands = [(s, a, b, "sentence") for s, a, b in declarative]
    if use_windows and len(declarative) >= 2:
        for (s1, a1, _), (s2, _, b2) in zip(declarative, declarative[1:]):
            cands.append((text[a1:b2], a1, b2, "window"))
    return cands


def clip01(x: float) -> float:
    return float(min(1.0, max(0.0, x)))


def stance_from_probs(p_ent: float, p_con: float, p_neu: float) -> Stance:
    top = max(p_ent, p_con, p_neu)
    if p_neu >= top or p_ent == p_con:
        return Stance.NEUTRAL
    return Stance.SUPPORTS if p_ent > p_con else Stance.REFUTES


def base_analysis(item: EvidenceItem, cfg: Config) -> EvidenceAnalysis:
    domain = registered_domain(item.source_url)
    return EvidenceAnalysis(
        evidence_id=item.evidence_id, text=item.text, text_sha256=text_sha256(item.text),
        source_name=item.source_name, source_url=item.source_url, domain=domain,
        published_at=item.published_at,
        is_fact_check_source=bool(domain and domain in cfg.factcheck_domains) or item.source_type == "fact_check",
        path="nli", stance=Stance.IRRELEVANT, relevance=None, best_similarity=None)


def analyze_text_evidence(claim_text: str, item: EvidenceItem, candidates: Sequence[Tuple[str, int, int, str]],
                          sim: SimilarityBackend, nli: NLIBackend, tau_rel: float, cfg: Config) -> EvidenceAnalysis:
    a = base_analysis(item, cfg)
    sims = np.asarray(sim.similarity(claim_text, [c[0] for c in candidates]), dtype=float)
    scored = [SentenceScore(text=c[0], start=c[1], end=c[2], kind=c[3], similarity=float(s), eligible=False)
              for c, s in zip(candidates, sims)]
    a.considered = scored
    if not scored:
        a.stance = Stance.IRRELEVANT
        a.exclusion_reason = "IRRELEVANT: evidence contains no analysable text"
        return a

    order = sorted(range(len(scored)), key=lambda i: (-scored[i].similarity, i))
    a.best_similarity = scored[order[0]].similarity
    eligible = [i for i in order[:cfg.top_k_sentences] if scored[i].similarity >= tau_rel]
    if not eligible:
        a.stance = Stance.IRRELEVANT
        a.exclusion_reason = (f"IRRELEVANT: best sentence similarity {a.best_similarity:.3f} "
                              f"< relevance threshold {tau_rel:.3f}")
        return a

    probs = nli.predict([scored[i].text for i in eligible], claim_text)
    for i, p in zip(eligible, probs):
        s = scored[i]
        s.eligible = True
        s.p_entail, s.p_contradict, s.p_neutral = float(p[0]), float(p[1]), float(p[2])

    def key(i: int):
        s = scored[i]
        return (max(s.p_entail, s.p_contradict), s.similarity, -i)

    best = max(eligible, key=key)
    sel = scored[best]
    sel.selected = True
    a.excerpt, a.excerpt_start, a.excerpt_end = sel.text, sel.start, sel.end
    a.relevance = clip01(sel.similarity)
    a.p_entail, a.p_contradict, a.p_neutral = sel.p_entail, sel.p_contradict, sel.p_neutral
    a.stance = stance_from_probs(sel.p_entail, sel.p_contradict, sel.p_neutral)
    return a
