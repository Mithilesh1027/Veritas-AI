"""11. Skeptic verification agent: adversarially challenges a verdict before it is trusted.

Rule-based checks run offline. Plug in an LLM via `llm_challenger(ctx) -> list[Objection]`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, List, Mapping, Optional, Sequence

from .conflicts import EvidenceConflict
from .copy_detection import CopyMatch
from .independence import IndependenceReport
from .models import Claim, Evidence, Severity, Source, Stance, ensure_utc, utcnow


@dataclass(frozen=True)
class Objection:
    code: str
    severity: Severity
    message: str


@dataclass
class SkepticContext:
    claim: Claim
    evidence: Sequence[Evidence]
    sources: Mapping[str, Source]
    independence: Optional[IndependenceReport] = None
    conflicts: Sequence[EvidenceConflict] = ()
    copies: Sequence[CopyMatch] = ()
    verdict_flips: int = 0
    now: datetime = field(default_factory=utcnow)
    max_age_days: int = 365


@dataclass
class SkepticReport:
    claim_id: str
    outcome: str                       # uphold | downgrade | needs_review
    objections: List[Objection]
    adjusted_confidence: float

    @property
    def codes(self) -> List[str]:
        return [o.code for o in self.objections]


_ABSOLUTE = re.compile(r"\b(always|never|everyone|nobody|all|none|100%|proven|guaranteed|every)\b", re.I)
_DECIDED = {"true", "false", "supported", "refuted", "mostly_true", "mostly_false"}


def no_evidence(c: SkepticContext):
    if not c.evidence:
        yield Objection("no_evidence", Severity.HIGH, "Verdict has no evidence behind it.")


def thin_independence(c: SkepticContext):
    if not c.evidence:
        return
    eff = c.independence.effective_sources if c.independence else len({e.source_id for e in c.evidence})
    if eff < 2:
        sev = Severity.HIGH if c.claim.verdict in _DECIDED else Severity.MEDIUM
        yield Objection("single_origin", sev, f"Only {eff} independent source group(s) back this claim.")


def copied_evidence(c: SkepticContext):
    if c.copies:
        yield Objection("copied_evidence", Severity.MEDIUM,
                        f"{len(c.copies)} evidence item(s) are copies of other items, inflating apparent support.")


def no_primary_source(c: SkepticContext):
    if c.evidence and not any((c.sources.get(e.source_id) or Source("")).kind == "primary" for e in c.evidence):
        yield Objection("no_primary_source", Severity.MEDIUM, "No primary source among the evidence.")


def unresolved_conflicts(c: SkepticContext):
    if c.conflicts:
        worst = max(x.severity for x in c.conflicts)
        yield Objection("unresolved_conflict", Severity.HIGH if worst >= Severity.HIGH else Severity.MEDIUM,
                        f"{len(c.conflicts)} unresolved evidence conflict(s).")


def one_sided(c: SkepticContext):
    stances = {e.stance for e in c.evidence if e.stance != Stance.NEUTRAL}
    if len(stances) == 1 and len(c.evidence) < 3:
        yield Objection("one_sided", Severity.LOW, "Few items, all pointing the same direction; no counter-search recorded.")


def stale_evidence(c: SkepticContext):
    dated = [ensure_utc(e.published_at) for e in c.evidence if e.published_at]
    if dated and ensure_utc(c.now) - max(dated) > timedelta(days=c.max_age_days):
        yield Objection("stale_evidence", Severity.LOW, f"Newest evidence is older than {c.max_age_days} days.")


def verdict_instability(c: SkepticContext):
    if c.verdict_flips >= 2:
        yield Objection("verdict_instability", Severity.MEDIUM, f"Verdict has flipped {c.verdict_flips} times.")


def absolutist_claim(c: SkepticContext):
    if _ABSOLUTE.search(c.claim.text):
        yield Objection("absolutist_claim", Severity.LOW, "Claim uses absolute wording; a single counterexample refutes it.")


DEFAULT_CHECKS = (no_evidence, thin_independence, copied_evidence, no_primary_source,
                  unresolved_conflicts, one_sided, stale_evidence, verdict_instability, absolutist_claim)
_PENALTY = {Severity.LOW: 0.95, Severity.MEDIUM: 0.8, Severity.HIGH: 0.5, Severity.CRITICAL: 0.3}


class SkepticAgent:
    def __init__(self, checks: Sequence[Callable] = DEFAULT_CHECKS,
                 llm_challenger: Optional[Callable[[SkepticContext], Sequence[Objection]]] = None) -> None:
        self.checks, self.llm = list(checks), llm_challenger

    def review(self, ctx: SkepticContext) -> SkepticReport:
        objs: List[Objection] = [o for chk in self.checks for o in chk(ctx)]
        if self.llm:
            try:
                objs += list(self.llm(ctx))
            except Exception as exc:  # LLM failure must not hide rule-based findings
                objs.append(Objection("llm_challenger_failed", Severity.LOW, f"LLM challenger unavailable: {exc!r}"))
        worst = max((o.severity for o in objs), default=None)
        if worst is not None and worst >= Severity.HIGH:
            outcome = "needs_review"
        elif worst is not None and worst >= Severity.MEDIUM:
            outcome = "downgrade"
        else:
            outcome = "uphold"
        conf = ctx.claim.confidence
        for o in objs:
            conf *= _PENALTY[o.severity]
        return SkepticReport(ctx.claim.id, outcome, objs, round(conf, 4))
