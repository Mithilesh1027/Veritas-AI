
"""ClaimExtractionService: ingestion -> sentences -> checkability -> decomposition -> attributes -> canonical form."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .decomposer import decompose
from .detector import (
    CHECKABILITY_THRESHOLD,
    checkability,
    classify_claim,
    importance,
)
from .extractors import extract_attributes
from .normalizer import canonicalize
from .text import MAX_CHARS, Sentence, normalize_text, segment_sentences

PIPELINE_VERSION = "claims-rules-0.1"


class InputTooLong(ValueError):
    pass


@dataclass
class SentenceAssessment:
    index: int
    text: str
    is_headline: bool
    checkability: float
    is_claim: bool
    signals: list[dict[str, Any]]


@dataclass
class ExtractedClaim:
    ordinal: int
    text: str
    source_sentence: str
    sentence_index: int
    derivation: str
    attribution: str | None
    unresolved_reference: bool
    claim_type: str
    checkability: float
    importance: float
    score_breakdown: dict[str, Any]
    entities: list[dict[str, Any]]
    numbers: list[dict[str, Any]]
    dates: list[dict[str, Any]]
    locations: list[dict[str, Any]]
    canonical: dict[str, Any]


@dataclass
class ExtractionResult:
    normalized_text: str
    sentences: list[SentenceAssessment] = field(default_factory=list)
    claims: list[ExtractedClaim] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class ClaimExtractionService:
    def extract(
        self,
        text: str,
        headline: str | None = None,
        direct_claim: bool = False,
    ) -> ExtractionResult:
        body = normalize_text(text)
        head = normalize_text(headline) if headline else ""

        if len(body) + len(head) > MAX_CHARS:
            raise InputTooLong(
                f"Input exceeds {MAX_CHARS} characters after normalization."
            )

        result = ExtractionResult(normalized_text=body)
        sentences: list[Sentence] = []

        if head:
            sentences.append(Sentence(0, head, 0, len(head), True))

        sentences += segment_sentences(
            body,
            first_index=len(sentences),
        )

        if not sentences:
            result.warnings.append(
                "No text remained after cleaning the input."
            )
            return result

        seen: set[str] = set()

        for sentence in sentences:
            attrs = extract_attributes(sentence.text)
            chk = checkability(sentence.text, attrs)

            # Direct user-submitted claims bypass the article-extraction
            # threshold. Article text still uses the normal threshold.
            is_claim = (
                direct_claim
                or chk["score"] >= CHECKABILITY_THRESHOLD
            )

            result.sentences.append(
                SentenceAssessment(
                    sentence.index,
                    sentence.text,
                    sentence.is_headline,
                    chk["score"],
                    is_claim,
                    chk["signals"],
                )
            )

            if not is_claim:
                continue

            for draft in decompose(sentence.text):
                key = draft.text.strip().casefold()

                if not key or key in seen:
                    continue

                seen.add(key)
                draft_attrs = extract_attributes(draft.text)
                claim_type, keywords = classify_claim(
                    draft.text,
                    draft_attrs,
                )
                imp = importance(
                    chk["score"],
                    draft_attrs,
                    claim_type,
                    sentence.index,
                    sentence.is_headline,
                )

                result.claims.append(
                    ExtractedClaim(
                        ordinal=len(result.claims) + 1,
                        text=draft.text,
                        source_sentence=sentence.text,
                        sentence_index=sentence.index,
                        derivation=draft.derivation,
                        attribution=draft.attribution,
                        unresolved_reference=draft.unresolved_reference,
                        claim_type=claim_type,
                        checkability=chk["score"],
                        importance=imp["score"],
                        score_breakdown={
                            "checkability_signals": chk["signals"],
                            "importance_components": imp["components"],
                            "type_keywords": keywords,
                            "threshold": CHECKABILITY_THRESHOLD,
                            "direct_claim": direct_claim,
                        },
                        entities=draft_attrs.entities,
                        numbers=draft_attrs.numbers,
                        dates=draft_attrs.dates,
                        locations=draft_attrs.locations,
                        canonical=canonicalize(
                            draft.text,
                            draft_attrs,
                        ),
                    )
                )

        if not result.claims:
            result.warnings.append(
                "No checkable factual claims were detected in this text."
            )

        return result
