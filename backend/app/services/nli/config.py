"""Configuration with explicit provenance for every tunable parameter.

Nothing here is a hidden constant: every value is either

* ``policy``                   - a deliberate decision rule the operator can change
                                 (e.g. how sure we must be before issuing a verdict), or
* ``default (uncalibrated)``   - a starting value that should be replaced by a value
                                 fitted on labelled data (see ``calibration.py``), or
* ``calibrated: ...``          - fitted on labelled data; method and n are recorded.

The report prints this provenance next to every threshold, and warns while any
threshold that influences a verdict is still uncalibrated.
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, Mapping, Optional

from .schema import Stance

# Domains of well-known fact-checking organisations (used only to *flag* a source as a
# fact-checker in the report; verdict extraction requires structured ``claim_review``).
# Edit freely - this is a registry, not a scoring input.
DEFAULT_FACTCHECK_DOMAINS: FrozenSet[str] = frozenset({
    "snopes.com", "politifact.com", "factcheck.org", "fullfact.org", "factcheck.afp.com",
    "altnews.in", "boomlive.in", "factly.in", "newschecker.in", "vishvasnews.com",
    "thequint.com", "leadstories.com", "checkyourfact.com", "africacheck.org",
})

# Normalised rating phrase -> stance.  Only exact (normalised) phrases are mapped;
# anything else is treated as NEUTRAL and flagged "unmapped rating" - never guessed.
DEFAULT_RATING_MAP: Dict[str, Stance] = {
    # claim judged accurate
    "true": Stance.SUPPORTS, "mostly true": Stance.SUPPORTS, "correct": Stance.SUPPORTS,
    "accurate": Stance.SUPPORTS, "verified": Stance.SUPPORTS, "mostly accurate": Stance.SUPPORTS,
    # claim judged inaccurate
    "false": Stance.REFUTES, "mostly false": Stance.REFUTES, "pants on fire": Stance.REFUTES,
    "fake": Stance.REFUTES, "incorrect": Stance.REFUTES, "inaccurate": Stance.REFUTES,
    "fabricated": Stance.REFUTES, "debunked": Stance.REFUTES, "mostly incorrect": Stance.REFUTES,
    # mixed / undetermined: does not clearly support or refute
    "half true": Stance.NEUTRAL, "partly false": Stance.NEUTRAL, "partly true": Stance.NEUTRAL,
    "mixture": Stance.NEUTRAL, "mixed": Stance.NEUTRAL, "misleading": Stance.NEUTRAL,
    "missing context": Stance.NEUTRAL, "needs context": Stance.NEUTRAL, "unproven": Stance.NEUTRAL,
    "unverified": Stance.NEUTRAL, "unsupported": Stance.NEUTRAL, "outdated": Stance.NEUTRAL,
}

DEFAULT_PROVENANCE: Dict[str, str] = {
    "relevance_threshold": "backend default (uncalibrated)",
    "duplicate_containment_threshold": "default (uncalibrated)",
    "factcheck_match_threshold": "backend default (uncalibrated)",
    "top_k_sentences": "policy",
    "use_sentence_windows": "policy",
    "shingle_size": "policy",
    "half_life_days": "policy",
    "default_temporal_sensitivity": "policy",
    "undated_policy": "policy",
    "prior_alpha": "policy (Jeffreys prior)",
    "prior_beta": "policy (Jeffreys prior)",
    "decision_probability": "policy",
    "credible_level": "policy",
    "evidence_unit": "policy",
    "min_effective_sources": "policy (two-source rule)",
}

# Parameters whose value changes which evidence is used or what the verdict is.
VERDICT_AFFECTING_THRESHOLDS = (
    "relevance_threshold", "duplicate_containment_threshold", "factcheck_match_threshold",
)


@dataclass(frozen=True)
class Config:
    # --- relevance / sentence selection
    relevance_threshold: Optional[float] = None          # tau_rel; None => backend default
    top_k_sentences: int = 3                             # NLI is run on the k most similar candidates
    use_sentence_windows: bool = True                    # also score adjacent-sentence pairs
    # --- source independence
    duplicate_containment_threshold: float = 0.5         # tau_dup on word-shingle containment
    shingle_size: int = 5
    # --- fact-check matching
    factcheck_match_threshold: Optional[float] = None    # tau_match; None => backend default
    factcheck_domains: FrozenSet[str] = DEFAULT_FACTCHECK_DOMAINS
    rating_map: Mapping[str, Stance] = field(default_factory=lambda: dict(DEFAULT_RATING_MAP))
    # --- temporal relevance: half-life in days per claim sensitivity (None => no decay)
    half_life_days: Mapping[str, Optional[float]] = field(
        default_factory=lambda: {"static": None, "slow": 365.0, "fast": 30.0})
    default_temporal_sensitivity: str = "slow"
    undated_policy: str = "exclude"                      # "exclude" | "full_weight" (time-sensitive claims only)
    # --- decision engine (Beta-Bernoulli posterior over the supporting share)
    prior_alpha: float = 0.5
    prior_beta: float = 0.5
    decision_probability: float = 0.90                   # P(theta>0.5) (or <0.5) needed for a verdict
    credible_level: float = 0.95                         # reported interval only; not used in the rule
    evidence_unit: float = 1.0                           # mass on EACH side needed to call CONFLICTING
    min_effective_sources: float = 2.0                   # warn when N_eff = sum_c W_c is below this
    provenance: Mapping[str, str] = field(default_factory=lambda: dict(DEFAULT_PROVENANCE))

    def __post_init__(self) -> None:
        if self.undated_policy not in ("exclude", "full_weight"):
            raise ValueError("undated_policy must be 'exclude' or 'full_weight'")
        if self.default_temporal_sensitivity not in self.half_life_days:
            raise ValueError("default_temporal_sensitivity missing from half_life_days")
        if not (0.5 < self.decision_probability < 1.0):
            raise ValueError("decision_probability must be in (0.5, 1)")
        if self.prior_alpha <= 0 or self.prior_beta <= 0:
            raise ValueError("Beta prior parameters must be > 0")

    def with_calibration(self, calibration: Mapping[str, Mapping[str, Any]]) -> "Config":
        """Apply a calibration artifact (see calibration.py) and record its provenance."""
        updates: Dict[str, Any] = {}
        prov = dict(self.provenance)
        for name, entry in calibration.items():
            if name == "nli_temperature":      # belongs to the NLI backend, not Config
                continue
            if name not in {f.name for f in dataclasses.fields(self)}:
                raise KeyError(f"calibration refers to unknown parameter {name!r}")
            updates[name] = entry["value"]
            prov[name] = f"calibrated: {entry.get('method', '?')}, n={entry.get('n', '?')}"
        return dataclasses.replace(self, provenance=prov, **updates)

    @classmethod
    def from_calibration_file(cls, path: str, base: Optional["Config"] = None) -> "Config":
        with open(path, "r", encoding="utf-8") as fh:
            return (base or cls()).with_calibration(json.load(fh))

    def as_report_dict(self, resolved: Mapping[str, Any]) -> Dict[str, Any]:
        """Parameters (with resolved backend defaults) and their provenance, for the report."""
        out: Dict[str, Any] = {}
        for name, prov in self.provenance.items():
            value = resolved.get(name, getattr(self, name))
            if isinstance(value, Mapping):
                value = {k: ("none" if v is None else v) for k, v in value.items()}
            out[name] = {"value": value, "provenance": prov}
        return out
