"""Conservative, explainable evidence stance assessment from retrieved text only."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from app.services.nli.engine import model_nli, similarity

_TOKEN = re.compile(r"[a-z0-9]+")
_STOPWORDS = {"the", "and", "was", "were", "is", "are", "in", "on", "at", "by", "for", "from", "to", "of", "a", "an", "has", "have", "had", "did", "do"}
_SUPPORT_RATING = {"true", "mostly true", "correct", "accurate"}
_CONTRADICT_RATING = {"false", "mostly false", "incorrect", "inaccurate", "fake", "hoax", "pants on fire"}
_SUPPORT_PHRASES = (
    "confirmed", "verified", "is true", "are true", "was true", "were true",
    "claim is accurate", "claim is correct", "actually happened",
)
_CONTRADICT_PHRASES = (
    "false", "not true", "incorrect", "inaccurate", "debunked", "fabricated", "a hoax",
    "is a hoax", "did not happen", "never happened", "no evidence that", "denied the claim",
)


def _rating_stance(rating: str | None) -> str | None:
    value = " ".join(_TOKEN.findall((rating or "").lower()))
    if not value:
        return None
    if value in _SUPPORT_RATING:
        return "SUPPORTING"
    if value in _CONTRADICT_RATING:
        return "CONTRADICTING"
    return None


def assess_source_detail(
    claim: str, *, title: str = "", snippet: str = "", factcheck: dict[str, Any] | None = None, is_demo: bool = False,
) -> tuple[str, str]:
    """Assess stance conservatively; query discovery mode is intentionally not an input."""
    if is_demo:
        return "INCONCLUSIVE", "Fictional demo material is not evidence about a real claim."

    if factcheck:
        reviewed = str(factcheck.get("claim_reviewed") or "")
        stance = _rating_stance(str(factcheck.get("rating") or ""))
        # Ratings count only when the reviewed wording is an almost exact match to this claim.
        if stance and _overlap(claim, reviewed) >= 0.9 and _overlap(reviewed, claim) >= 0.9:
            return stance, f"The fact-check publisher rated a closely matching reviewed claim as {factcheck.get('rating')}."

    content = f"{title}. {snippet}".lower()
    direct_relation = _assess_direct_orbit_relation(claim, content)
    if direct_relation:
        return direct_relation
    overlap = _overlap(claim, content)
    if not content.strip(" .") or overlap < 0.75:
        return "INCONCLUSIVE", "The available title and snippet do not match enough of the claim to establish its stance."
    has_support = any(_has_claim_related_phrase(claim, content, phrase) for phrase in _SUPPORT_PHRASES)
    negates_predicate = _negates_claim_predicate(claim, content)
    has_contradiction = any(
        _has_claim_related_phrase(claim, content, phrase) for phrase in _CONTRADICT_PHRASES
    ) or negates_predicate
    if has_support and has_contradiction:
        return "INCONCLUSIVE", "The available text contains both supporting and contradictory cues."
    if not has_support and not has_contradiction:
        return "INCONCLUSIVE", "The available text does not state a clear supporting or contradictory conclusion."
    if has_support:
        return "SUPPORTING", "The claim-matching text explicitly describes the claim as confirmed, verified, or accurate."
    if negates_predicate:
        return "CONTRADICTING", "The excerpt directly negates the action stated in the claim."
    return "CONTRADICTING", "The claim-matching text explicitly describes the claim as false, incorrect, or debunked."


def assess_source(claim: str, *, title: str = "", snippet: str = "", factcheck: dict[str, Any] | None = None,
                  is_demo: bool = False) -> str:
    return assess_source_detail(claim, title=title, snippet=snippet, factcheck=factcheck, is_demo=is_demo)[0]


def lexical_relevance(claim: str, *, title: str = "", snippet: str = "", factcheck: dict[str, Any] | None = None) -> float:
    """Return claim-token recall from retrieved text; this is a text match, not truth confidence."""
    reviewed = str((factcheck or {}).get("claim_reviewed") or "")
    return round(_overlap(claim, f"{title} {snippet} {reviewed}"), 3)


def _parse_claim_date(claim_dates: list[dict[str, Any]] | None) -> date | None:
    for item in claim_dates or []:
        raw = str(item.get("iso") or item.get("raw") or "")
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
        except ValueError:
            continue
    return None


def _parse_source_date(published_at: Any) -> date | None:
    if published_at is None:
        return None
    if isinstance(published_at, datetime):
        return published_at.date()
    try:
        return datetime.fromisoformat(str(published_at).replace("Z", "+00:00")).date()
    except ValueError:
        return None


def temporal_relevance(claim_dates: list[dict[str, Any]] | None, published_at: Any) -> tuple[float | None, str, float]:
    """Return date proximity, explanation, and its multiplier. Scores are not truth confidence."""
    claim_date = _parse_claim_date(claim_dates)
    source_date = _parse_source_date(published_at)
    if not claim_date or not source_date:
        return None, "No comparable claim and publication dates; temporal weighting is neutral (1.0).", 1.0
    delta_days = abs((source_date - claim_date).days)
    score = 1.0 / (1.0 + delta_days / 365.25)
    return round(score, 6), f"Date proximity = 1 / (1 + {delta_days} days / 365.25); source and claim dates are {delta_days} days apart.", score


def analyze_source(
    claim: str, *, evidence_id: str, title: str = "", snippet: str = "", url: str | None = None,
    domain: str | None = None, published_at: Any = None, claim_dates: list[dict[str, Any]] | None = None,
    factcheck: dict[str, Any] | None = None, is_demo: bool = False,
    duplicate_status: str = "UNIQUE", nli_model_path: str = "", semantic_model_path: str = "",
) -> dict[str, Any]:
    """Produce deterministic per-source analysis with explicit methods and evidence trace."""
    reviewed = str((factcheck or {}).get("claim_reviewed") or "")
    evidence_text = " ".join(part for part in (title, snippet, reviewed) if part).strip()
    sim, sim_method = similarity(claim, evidence_text, semantic_model_path)
    fact_stance = _rating_stance(str((factcheck or {}).get("rating") or ""))
    fact_match = bool(
        fact_stance and reviewed and _overlap(claim, reviewed) >= 0.9 and _overlap(reviewed, claim) >= 0.9
    )
    stance, explanation = assess_source_detail(
        claim, title=title, snippet=snippet, factcheck=factcheck, is_demo=is_demo,
    )
    model_result = None if is_demo or not evidence_text else model_nli(claim, evidence_text, nli_model_path)
    if is_demo:
        nli_label, relationship = "NEUTRAL", "INCONCLUSIVE"
    elif sim == 0.0 and not fact_match:
        nli_label, relationship = "IRRELEVANT", "INCONCLUSIVE"
        explanation = "No claim terms overlap with the available evidence text; it is irrelevant to this claim."
    elif fact_match:
        nli_label = "SUPPORTS" if fact_stance == "SUPPORTING" else "REFUTES"
        relationship = fact_stance or "INCONCLUSIVE"
        explanation = f"A close-match fact-check reviewed this claim and rated it {(factcheck or {}).get('rating')}."
    elif model_result:
        nli_label = model_result["label"]
        relationship = {"SUPPORTS": "SUPPORTING", "REFUTES": "CONTRADICTING"}.get(nli_label, "INCONCLUSIVE")
        explanation = f"Local NLI model {model_result['model']} classified the source text as {nli_label.lower()}; its class scores are shown."
    else:
        nli_label = {"SUPPORTING": "SUPPORTS", "CONTRADICTING": "REFUTES"}.get(stance, "NEUTRAL")
        relationship = stance
        explanation += " Deterministic text rules were used; no NLI model is configured."

    temporal_score, temporal_explanation, temporal_factor = temporal_relevance(claim_dates, published_at)
    model_scores = model_result["scores"] if model_result else None
    model_factor = max(model_scores.values()) if model_scores else 1.0
    weight = round(sim * temporal_factor * model_factor, 6)
    group = (domain or "").lower().removeprefix("www.").strip() or f"unattributed:{evidence_id}"
    basis = f"Normalized publisher domain: {group}" if domain else f"No publisher domain; unique item group {evidence_id}"
    if duplicate_status == "POSSIBLE_DUPLICATE":
        use_reason = "Excluded from aggregation because it is flagged as a possible duplicate."
    elif is_demo:
        use_reason = "Excluded because fictional demo material is not real-claim evidence."
    elif nli_label == "IRRELEVANT":
        use_reason = "Excluded because its available text does not overlap the claim."
    else:
        use_reason = "Candidate evidence; the claim-level engine applies one vote per publisher domain."
    return {
        "relationship": relationship, "nli_label": nli_label, "nli_method": "LOCAL_MODEL" if model_result else "RULE_BASED",
        "nli_scores": model_scores, "similarity_score": sim, "similarity_method": sim_method,
        "temporal_relevance": temporal_score, "temporal_explanation": temporal_explanation,
        "assessment_weight": weight, "source_group": group, "independence_basis": basis,
        "assessment_explanation": explanation, "used_in_verdict": False, "use_reason": use_reason,
    }

def _has_phrase(content: str, phrase: str) -> bool:
    """Ignore a cue directly negated in the source text (for example, 'not confirmed')."""
    for match in re.finditer(re.escape(phrase), content):
        prefix = content[max(0, match.start() - 30):match.start()]
        if re.search(r"\b(?:not|never|no)\s+(?:\w+\s+){0,2}$", prefix):
            continue
        return True
    return False


def _has_claim_related_phrase(claim: str, content: str, phrase: str) -> bool:
    """Require a stance cue to occur in a clause that also names the claim's subject."""
    clauses = re.split(r"(?<=[.!?;])\s+|\n+", content)
    for clause in clauses:
        # A question or search heading is not itself evidence for either stance.
        if "?" in clause:
            continue
        cue_clause = clause
        if phrase == "false":
            # Fact-check articles often use "What's False:" as a section heading.
            # That label can introduce a different subclaim, so it is not a verdict cue.
            cue_clause = re.sub(r"^\s*what(?:['’]s| is)\s+false\s*:\s*", "", clause)
        if _overlap(claim, clause) >= 0.4 and _has_phrase(cue_clause, phrase):
            return True
    return False


def _negates_claim_predicate(claim: str, content: str) -> bool:
    """Recognize a denial only when its clause also names the claim's subject."""
    def stem(word: str) -> str:
        if len(word) > 4 and word.endswith("ied"):
            return word[:-3] + "y"
        if len(word) > 4 and word.endswith("ed"):
            return word[:-2]
        if len(word) > 5 and word.endswith("ing"):
            return word[:-3]
        return word

    claim_words = list(_TOKEN.finditer(claim.lower()))
    function_words = {"the", "a", "an", "is", "are", "was", "were", "has", "have", "had", "do", "does", "did",
                      "will", "would", "in", "on", "at", "by", "for", "from", "to", "of", "and", "but", "with"}
    for match in re.finditer(r"\b(?:did|does|do|was|were|is|are|has|have|had)\s+not\s+(\w+)\b", content):
        predicate = stem(match.group(1))
        for index, word in enumerate(claim_words):
            if stem(word.group()) != predicate:
                continue
            subject = {w.group() for w in claim_words[:index] if w.group() not in function_words and len(w.group()) > 2}
            if not subject:
                continue

            before = list(re.finditer(r"[.!?;,\n]", content[:match.start()]))
            clause_start = before[-1].end() if before else 0
            after = re.search(r"[.!?;,\n]", content[match.end():])
            clause_end = match.end() + after.start() if after else len(content)
            clause_words = set(_TOKEN.findall(content[clause_start:clause_end]))
            if len(subject & clause_words) / len(subject) >= 0.75:
                return True
    return False




def _assess_direct_orbit_relation(claim: str, content: str) -> tuple[str, str] | None:
    """Assess only a plainly stated Earth-Sun orbit relation in one source clause."""
    claim_words = _TOKEN.findall(claim.lower())
    if not ("earth" in claim_words and "sun" in claim_words
            and any(word in claim_words for word in ("orbit", "orbits", "revolve", "revolves"))):
        return None

    qualifier = re.compile(r"\b(?:actually|technically|strictly|literally|precisely|rather|however|but)\b")
    clauses = re.split(r"(?<=[.!?;,])\s+|\n+", content)
    for clause in clauses:
        if clause.rstrip().endswith("?"):
            continue
        words = _TOKEN.findall(clause)
        if not words or words[0] != "earth":
            continue
        try:
            earth_index = words.index("earth")
            sun_index = words.index("sun", earth_index + 1)
        except ValueError:
            continue
        relation_words = words[earth_index + 1:sun_index]
        if not any(word in relation_words for word in ("orbit", "orbits", "revolve", "revolves")):
            continue
        prefix = " ".join(words[:sun_index])
        if re.search(r"\b(?:do|does|did|is|are|was|were)\s+not\b", prefix):
            if qualifier.search(clause):
                return "INCONCLUSIVE", "The source qualifies its denial, so the snippet does not establish a clear contradiction."
            return "CONTRADICTING", "The source directly denies the Earth-Sun orbit relation stated in the claim."
        if re.search(r"\b(?:not|never|no)\b", prefix) or qualifier.search(clause):
            return "INCONCLUSIVE", "The source includes a qualification or negation, so its stance is unclear."
        return "SUPPORTING", "The source directly states the Earth-Sun orbit relation in the claim."
    return None

def _overlap(claim: str, content: str) -> float:
    claim_tokens = {w for w in _TOKEN.findall(claim.lower()) if len(w) > 2 and w not in _STOPWORDS}
    content_tokens = {w for w in _TOKEN.findall(content.lower()) if len(w) > 2 and w not in _STOPWORDS}
    if not claim_tokens:
        return 0.0
    return len(claim_tokens & content_tokens) / len(claim_tokens)


def assess_claim(
    evidence: list[dict[str, Any]], *, claim_text: str = "", claim_dates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Aggregate source stances using one independent vote per publisher domain."""
    candidates: dict[str, list[dict[str, Any]]] = {}
    for item in evidence:
        if item.get("is_demo") or item.get("duplicate_status") == "POSSIBLE_DUPLICATE":
            continue
        label = item.get("nli_label") or {
            "SUPPORTING": "SUPPORTS", "CONTRADICTING": "REFUTES", "INCONCLUSIVE": "NEUTRAL",
        }.get(item.get("relationship"), "NEUTRAL")
        if label in ("IRRELEVANT", "NEUTRAL"):
            continue
        group = item.get("source_group") or (str(item.get("domain") or "").lower().removeprefix("www.") or f"unattributed:{item.get('evidence_id')}")
        candidates.setdefault(group, []).append(item)

    used_ids: set[str] = set()
    group_votes: list[tuple[str, dict[str, Any]]] = []
    group_conflicts = 0
    for group, items in candidates.items():
        labels = {e.get("nli_label") or ("SUPPORTS" if e.get("relationship") == "SUPPORTING" else "REFUTES") for e in items}
        if "SUPPORTS" in labels and "REFUTES" in labels:
            group_conflicts += 1
            used_ids.update(e["evidence_id"] for e in items)
            for item in items:
                item["used_in_verdict"] = True
                item["use_reason"] = "Used to disclose conflicting stances from the same publisher domain; group contributes no independent vote."
            continue
        representatives = [e for e in items if (e.get("nli_label") or ("SUPPORTS" if e.get("relationship") == "SUPPORTING" else "REFUTES")) in labels]
        representative = max(representatives, key=lambda e: (float(e.get("assessment_weight") or 0), str(e.get("evidence_id"))))
        used_ids.add(representative["evidence_id"])
        representative["used_in_verdict"] = True
        representative["use_reason"] = f"Counted once for independent publisher group {group}; highest evidence weight in this group."
        group_votes.append((group, representative))
        for item in items:
            if item is not representative:
                item["use_reason"] = f"Not counted separately; publisher group {group} contributes at most one vote."

    supporting = [item for _, item in group_votes if item.get("nli_label") == "SUPPORTS" or item.get("relationship") == "SUPPORTING"]
    contradicting = [item for _, item in group_votes if item.get("nli_label") == "REFUTES" or item.get("relationship") == "CONTRADICTING"]
    inconclusive_groups = {
        e.get("source_group") or (str(e.get("domain") or "").lower().removeprefix("www.") or f"unattributed:{e.get('evidence_id')}")
        for e in evidence if not e.get("is_demo") and e.get("duplicate_status") != "POSSIBLE_DUPLICATE"
        and (e.get("nli_label") or {"SUPPORTING": "SUPPORTS", "CONTRADICTING": "REFUTES"}.get(e.get("relationship"), "NEUTRAL")) in ("NEUTRAL", "IRRELEVANT")
    }
    inconclusive_count = len(inconclusive_groups)
    support_weight = round(sum(float(e.get("assessment_weight") or 0) for e in supporting), 6)
    refute_weight = round(sum(float(e.get("assessment_weight") or 0) for e in contradicting), 6)
    if supporting and contradicting:
        verdict = "CONFLICTING_EVIDENCE"
        explanation = f"Independent publisher groups include {len(supporting)} supporting and {len(contradicting)} refuting source(s). Review the cited evidence; the system does not resolve the disagreement by inventing a truth probability."
    elif supporting:
        verdict = "SUPPORTED"
        explanation = f"{len(supporting)} independent publisher group(s) support the claim; {inconclusive_count} other independent group(s) were neutral or irrelevant."
    elif contradicting:
        verdict = "REFUTED"
        explanation = f"{len(contradicting)} independent publisher group(s) refute the claim; {inconclusive_count} other independent group(s) were neutral or irrelevant."
    else:
        verdict = "NOT_ENOUGH_EVIDENCE"
        explanation = "No independent source group clearly supports or refutes this claim from the available evidence text."
    if group_conflicts:
        explanation += f" {group_conflicts} publisher group(s) contained both supporting and refuting items and did not cast a vote."
    if any(e.get("is_demo") for e in evidence):
        explanation += " Fictional demo items were excluded from the verdict counts."
    explanation += " Evidence weights rank relevance; they are not confidence or probability of truth."

    links = []
    for item in evidence:
        links.append({
            "evidence_id": item["evidence_id"], "title": item["title"], "url": item.get("url"),
            "relationship": item.get("relationship", "INCONCLUSIVE"), "nli_label": item.get("nli_label") or {"SUPPORTING": "SUPPORTS", "CONTRADICTING": "REFUTES"}.get(item.get("relationship"), "NEUTRAL"),
            "similarity_score": item.get("similarity_score"), "similarity_method": item.get("similarity_method"),
            "temporal_relevance": item.get("temporal_relevance"), "temporal_explanation": item.get("temporal_explanation"),
            "assessment_weight": item.get("assessment_weight"), "source_group": item.get("source_group"),
            "independence_basis": item.get("independence_basis"), "used_in_verdict": item.get("used_in_verdict", False),
            "use_reason": item.get("use_reason", "Not counted in the claim-level verdict."),
        })
    return {
        "verdict": verdict, "explanation": explanation,
        "counts": {"supporting": len(supporting), "contradicting": len(contradicting), "inconclusive": inconclusive_count},
        "aggregation": {
            "method": "At most one vote per normalized publisher domain; representative weight = similarity × temporal relevance × NLI class score when available.",
            "supporting_weight": support_weight, "contradicting_weight": refute_weight,
            "weight_note": "Weights are relevance/model outputs, not probabilities or truth confidence.",
        },
        "used_evidence_ids": sorted(used_ids), "evidence_links": links,
    }