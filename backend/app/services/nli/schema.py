"""Data contracts for Phase 4 (Evidence Analysis).

Input contract
--------------
Phase 4 consumes one ``Claim`` and a list of ``EvidenceItem`` objects (whatever
earlier phases retrieved).  ``load_input`` accepts this JSON shape::

    {
      "claim":    {"claim_id": "...", "text": "...",
                   "reference_date": "2026-01-01",          # optional, ISO-8601
                   "temporal_sensitivity": "static|slow|fast",  # optional
                   "half_life_days": 90},                    # optional override
      "evidence": [{"evidence_id": "...", "text": "...",
                    "source_url": "...", "source_name": "...",
                    "published_at": "2025-12-01",            # optional, ISO-8601
                    "source_type": "news|fact_check|...",    # optional, informational
                    "cites": ["<url or evidence_id>"],       # optional, for independence
                    "claim_review": {"claim_reviewed": "...", # optional (ClaimReview)
                                     "rating_text": "False",
                                     "publisher": "...", "url": "..."}}]
    }

Keys beginning with ``_`` are ignored.  Naive datetimes are interpreted as UTC.
Map your Phase 1-3 output onto this shape; nothing else is required.
"""
from __future__ import annotations

import dataclasses
import enum
import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Tuple

TEMPORAL_SENSITIVITIES = ("static", "slow", "fast")


class Stance(str, enum.Enum):
    SUPPORTS = "SUPPORTS"
    REFUTES = "REFUTES"
    NEUTRAL = "NEUTRAL"
    IRRELEVANT = "IRRELEVANT"


class Verdict(str, enum.Enum):
    SUPPORTED = "SUPPORTED"
    REFUTED = "REFUTED"
    CONFLICTING = "CONFLICTING"
    NOT_ENOUGH_INFO = "NOT_ENOUGH_INFO"


# --------------------------------------------------------------------------- inputs
def parse_dt(value: Any) -> Optional[datetime]:
    """Parse an ISO-8601 string/datetime into an aware UTC datetime (naive => UTC)."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        s = str(value).strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass
class Claim:
    claim_id: str
    text: str
    reference_date: Optional[datetime] = None
    temporal_sensitivity: Optional[str] = None  # None => config default (flagged in report)
    half_life_days: Optional[float] = None

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Claim":
        return cls(
            claim_id=str(d.get("claim_id", "claim-1")),
            text=str(d["text"]),
            reference_date=parse_dt(d.get("reference_date")),
            temporal_sensitivity=d.get("temporal_sensitivity"),
            half_life_days=(float(d["half_life_days"]) if d.get("half_life_days") is not None else None),
        )


@dataclass
class ClaimReview:
    """schema.org/ClaimReview-style structured fact-check."""
    claim_reviewed: str
    rating_text: str
    publisher: Optional[str] = None
    url: Optional[str] = None

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "ClaimReview":
        return cls(
            claim_reviewed=str(d["claim_reviewed"]),
            rating_text=str(d["rating_text"]),
            publisher=d.get("publisher"),
            url=d.get("url"),
        )


@dataclass
class EvidenceItem:
    evidence_id: str
    text: str
    source_url: Optional[str] = None
    source_name: Optional[str] = None
    published_at: Optional[datetime] = None
    source_type: Optional[str] = None
    cites: List[str] = field(default_factory=list)
    claim_review: Optional[ClaimReview] = None
    retrieval_score: Optional[float] = None  # carried from earlier phases; NOT used in scoring
    is_demo: bool = False  # fictional demo material is always excluded from the verdict

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "EvidenceItem":
        cr = d.get("claim_review")
        return cls(
            evidence_id=str(d["evidence_id"]),
            text=str(d["text"]),
            source_url=d.get("source_url"),
            source_name=d.get("source_name"),
            published_at=parse_dt(d.get("published_at")),
            source_type=d.get("source_type"),
            cites=[str(x) for x in d.get("cites", [])],
            claim_review=ClaimReview.from_dict(cr) if cr else None,
            retrieval_score=d.get("retrieval_score"),
            is_demo=bool(d.get("is_demo", False)),
        )


def validate_inputs(claim: Claim, evidence: List[EvidenceItem]) -> None:
    if not claim.text.strip():
        raise ValueError("claim.text is empty")
    if claim.temporal_sensitivity is not None and claim.temporal_sensitivity not in TEMPORAL_SENSITIVITIES:
        raise ValueError(f"claim.temporal_sensitivity must be one of {TEMPORAL_SENSITIVITIES}")
    seen = set()
    for e in evidence:
        if not e.text.strip():
            raise ValueError(f"evidence {e.evidence_id!r} has empty text")
        if e.evidence_id in seen:
            raise ValueError(f"duplicate evidence_id {e.evidence_id!r}")
        seen.add(e.evidence_id)


def load_input(obj: Any) -> Tuple[Claim, List[EvidenceItem]]:
    """Accept a dict or a path to a JSON file; return (claim, evidence)."""
    if isinstance(obj, (str, bytes)) or hasattr(obj, "__fspath__"):
        with open(obj, "r", encoding="utf-8") as fh:
            obj = json.load(fh)
    claim = Claim.from_dict({k: v for k, v in obj["claim"].items() if not k.startswith("_")})
    evidence = [EvidenceItem.from_dict({k: v for k, v in e.items() if not k.startswith("_")})
                for e in obj.get("evidence", [])]
    validate_inputs(claim, evidence)
    return claim, evidence


# --------------------------------------------------------------------------- outputs
@dataclass
class SentenceScore:
    text: str
    start: int
    end: int
    kind: str                       # "sentence" | "window"
    similarity: float               # raw backend similarity to the claim
    eligible: bool                  # similarity >= relevance threshold AND in top-k
    p_entail: Optional[float] = None
    p_contradict: Optional[float] = None
    p_neutral: Optional[float] = None
    selected: bool = False


@dataclass
class TemporalInfo:
    sensitivity: str
    half_life_days: Optional[float]
    age_days: Optional[float]
    weight: Optional[float]         # None => excluded (undated under a time-sensitive claim)
    note: str = ""


@dataclass
class EvidenceAnalysis:
    evidence_id: str
    text: str
    text_sha256: str
    source_name: Optional[str]
    source_url: Optional[str]
    domain: Optional[str]
    published_at: Optional[datetime]
    is_fact_check_source: bool
    path: str                       # "nli" | "factcheck"
    stance: Stance
    relevance: Optional[float]      # r_i: similarity of the selected sentence (or match similarity); a gate, not a weight
    best_similarity: Optional[float]
    excerpt: Optional[str] = None   # the exact text span the stance is based on
    excerpt_start: Optional[int] = None
    excerpt_end: Optional[int] = None
    considered: List[SentenceScore] = field(default_factory=list)
    p_entail: Optional[float] = None
    p_contradict: Optional[float] = None
    p_neutral: Optional[float] = None
    temporal: Optional[TemporalInfo] = None
    cluster_id: Optional[str] = None
    weight: float = 0.0             # w_i = t_i (temporal weight) for used items, else 0
    used: bool = False
    exclusion_reason: Optional[str] = None
    cluster_share: float = 0.0      # W_c * w_i / sum_cluster(w)
    contrib_support: float = 0.0
    contrib_refute: float = 0.0
    contrib_neutral: float = 0.0
    notes: List[str] = field(default_factory=list)


@dataclass
class ClusterInfo:
    cluster_id: str
    members: List[str]
    reasons: List[str]
    weight: float                   # W_c = max_i w_i
    p_entail: float
    p_contradict: float
    p_neutral: float
    mass_support: float
    mass_refute: float
    mass_neutral: float


@dataclass
class FactCheckMatch:
    evidence_id: str
    publisher: Optional[str]
    url: Optional[str]
    claim_reviewed: str
    rating_text: str
    mapped_stance: Optional[Stance]
    match_similarity: float
    threshold: float
    matched: bool
    note: str = ""


@dataclass
class DecisionResult:
    verdict: Verdict
    confidence: Optional[float]
    confidence_definition: str
    support_mass: float
    refute_mass: float
    neutral_mass: float
    alpha: float
    beta: float
    posterior_support_probability: float
    posterior_refute_probability: float
    credible_level: float
    credible_low: float
    credible_high: float
    decision_probability: float
    independent_clusters_used: int
    effective_independent_sources: float = 0.0   # N_eff = sum_c W_c ("fully current independent sources")
    rule_trace: List[str] = field(default_factory=list)
    leave_one_cluster_out: List[Dict[str, Any]] = field(default_factory=list)
    stable_under_leave_one_cluster_out: bool = True


@dataclass
class VerificationReport:
    claim: Claim
    run: Dict[str, Any]
    verdict: DecisionResult
    evidence: List[EvidenceAnalysis]
    clusters: List[ClusterInfo]
    fact_checks: List[FactCheckMatch]
    warnings: List[str]
    calculation_trace: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return to_jsonable(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False, sort_keys=False)

    def to_markdown(self) -> str:
        from .report import render_markdown
        return render_markdown(self)


# --------------------------------------------------------------------------- helpers
def to_jsonable(obj: Any) -> Any:
    """Recursively convert dataclasses/enums/datetimes/numpy scalars to JSON types."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_jsonable(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, enum.Enum):
        return obj.value
    if isinstance(obj, datetime):
        return obj.astimezone(timezone.utc).isoformat()
    if isinstance(obj, Mapping):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, (set, frozenset)):
        return sorted(to_jsonable(v) for v in obj)
    if hasattr(obj, "item") and callable(obj.item) and not isinstance(obj, (str, bytes)):
        try:
            return to_jsonable(obj.item())
        except Exception:  # pragma: no cover
            pass
    if isinstance(obj, float):
        if math.isnan(obj):
            return None
        if math.isinf(obj):
            return "inf" if obj > 0 else "-inf"
    return obj


def canonical_hash(obj: Any) -> str:
    payload = json.dumps(to_jsonable(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
