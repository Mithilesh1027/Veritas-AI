"""Temporal relevance: exponential half-life decay on evidence age.

    t_i = 2 ** ( - age_days / H )

* ``age_days = max(0, (reference - published_at) / 1 day)`` where ``reference`` is the
  claim's ``reference_date`` if given, else the analysis ``as_of`` time.  Evidence dated
  *after* the reference gets age 0 (no penalty for being newer).
* ``H`` (half-life, days) comes from the claim: an explicit ``half_life_days``, else the
  config value for its ``temporal_sensitivity`` (``static`` => no decay, t_i = 1).
* Undated evidence under a time-sensitive claim follows ``Config.undated_policy``:
  ``exclude`` (default - we cannot establish whether it is current) or ``full_weight``.

Half-lives are *policy* parameters: they encode how fast a claim's truth value can change,
which no model can infer from the text alone.  They are printed in every report.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Tuple

from .config import Config
from .schema import Claim, TemporalInfo


def resolve_half_life(claim: Claim, cfg: Config) -> Tuple[str, Optional[float], bool]:
    """(sensitivity, half_life_days or None, sensitivity_was_defaulted)."""
    defaulted = claim.temporal_sensitivity is None
    sens = claim.temporal_sensitivity or cfg.default_temporal_sensitivity
    if claim.half_life_days is not None:
        return sens, float(claim.half_life_days), defaulted
    return sens, cfg.half_life_days[sens], defaulted


def temporal_weight(published_at: Optional[datetime], claim: Claim, cfg: Config, as_of: datetime) -> TemporalInfo:
    sens, half_life, _ = resolve_half_life(claim, cfg)
    if half_life is None:
        return TemporalInfo(sens, None, None, 1.0, "static claim: no temporal decay (t = 1)")
    if half_life <= 0:
        raise ValueError("half_life_days must be > 0")
    if published_at is None:
        if cfg.undated_policy == "exclude":
            return TemporalInfo(sens, half_life, None, None,
                                "undated evidence for a time-sensitive claim: excluded (undated_policy=exclude)")
        return TemporalInfo(sens, half_life, None, 1.0,
                            "undated evidence: full weight (undated_policy=full_weight)")
    reference = claim.reference_date or as_of
    # Database timestamps may be naive while fetched source dates include an offset.
    # Treat naive values as UTC so subtraction is consistent and deterministic.
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    else:
        reference = reference.astimezone(timezone.utc)
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    else:
        published_at = published_at.astimezone(timezone.utc)
    age_days = max(0.0, (reference - published_at).total_seconds() / 86400.0)
    weight = 2.0 ** (-age_days / half_life)
    return TemporalInfo(sens, half_life, age_days, weight,
                        f"t = 2^(-{age_days:.2f}/{half_life:g}) = {weight:.4f}")
