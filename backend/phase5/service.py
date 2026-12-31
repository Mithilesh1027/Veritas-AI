"""Facade that wires every Phase 5 module together. Existing phases call into this; nothing here
replaces them. Each component is injectable and usable on its own."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .alerts import AlertManager
from .clustering import NarrativeClusterer
from .conflicts import ConflictDetector, EvidenceConflict
from .copy_detection import CopyDetector, CopyMatch
from .evidence_graph import EvidenceGraph
from .history import ClaimHistory
from .independence import IndependenceAnalyzer, IndependenceReport
from .models import Claim, Evidence, Item, Severity, Source
from .monitor import BackgroundMonitor, Feed
from .reviewer import Dashboard, ReviewQueue, ReviewTask
from .skeptic import SkepticAgent, SkepticContext, SkepticReport
from .timeline import ClaimTimeline
from .watchlist import WatchlistManager


@dataclass
class Analysis:
    claim_id: str
    copies: List[CopyMatch]
    independence: IndependenceReport
    conflicts: List[EvidenceConflict]
    skeptic: SkepticReport


class IntelligenceService:
    def __init__(self, *, graph=None, timeline=None, history=None, clusterer=None, copier=None,
                 independence=None, conflicts=None, watchlists=None, alerts=None, reviews=None,
                 skeptic=None) -> None:
        self.graph = graph or EvidenceGraph()
        self.timeline = timeline or ClaimTimeline()
        self.history = history or ClaimHistory()
        self.clusterer = clusterer or NarrativeClusterer()
        self.copier = copier or CopyDetector()
        self.independence = independence or IndependenceAnalyzer()
        self.conflicts = conflicts or ConflictDetector()
        self.watchlists = watchlists or WatchlistManager()
        self.alerts = alerts or AlertManager()
        self.reviews = reviews or ReviewQueue()
        self.skeptic = skeptic or SkepticAgent()
        self.dashboard = Dashboard(self.reviews, self.alerts, self.clusterer, self.history)
        self.sources: Dict[str, Source] = {}
        self.claims: Dict[str, Claim] = {}
        self.evidence: Dict[str, List[Evidence]] = {}
        self.reviews.add_listener(self._on_review_resolved)

    # -- ingestion ----------------------------------------------------
    def add_source(self, source: Source) -> None:
        self.sources[source.id] = source
        self.graph.add_source(source)

    def add_claim(self, claim: Claim) -> str:
        self.claims[claim.id] = claim
        self.evidence.setdefault(claim.id, [])
        self.graph.add_claim(claim)
        cluster = self.clusterer.add(claim.id, claim.text)
        self.timeline.record(claim.id, "first_seen", ts=claim.created_at, cluster=cluster)
        self.history.record(claim, note="created", ts=claim.created_at)
        return cluster

    def add_evidence(self, ev: Evidence) -> None:
        self.evidence.setdefault(ev.claim_id, []).append(ev)
        self.graph.add_evidence(ev)
        self.timeline.record(ev.claim_id, "evidence_added", ts=ev.published_at,
                             evidence_id=ev.id, source_id=ev.source_id, stance=ev.stance.value)

    def set_verdict(self, claim_id: str, verdict: str, confidence: float, actor: str = "system",
                    note: str = "") -> None:
        claim = self.claims[claim_id]
        old = claim.verdict
        claim.verdict, claim.confidence = verdict, confidence
        self.history.record(claim, [e.id for e in self.evidence[claim_id]], actor, note)
        if old != verdict:
            self.timeline.record(claim_id, "verdict_changed", old=old, new=verdict, actor=actor)
            if old != "unverified":
                self._alert("verdict_changed", f"{claim_id}: {old} -> {verdict}", Severity.MEDIUM, claim_id)

    # -- analysis -----------------------------------------------------
    def analyze(self, claim_id: str) -> Analysis:
        claim, evs = self.claims[claim_id], self.evidence.get(claim_id, [])
        copies = self.copier.detect(evs)
        for m in copies:
            self.graph.add_copy(m.copy_id, m.original_id)
        indep = self.independence.analyze(self.sources, evs, copies)
        conflicts = self.conflicts.detect(evs, self.sources, indep)
        report = self.skeptic.review(SkepticContext(
            claim, evs, self.sources, indep, conflicts, copies, self.history.flip_count(claim_id)))
        for c in conflicts:
            self.timeline.record(claim_id, "conflict_detected", conflict_kind=c.kind, severity=c.severity.name)
        high = [c for c in conflicts if c.severity >= Severity.HIGH]
        if high:
            self._alert("evidence_conflict", f"{claim_id}: {high[0].detail}", Severity.HIGH, claim_id)
        if report.outcome == "needs_review":
            self.reviews.enqueue(claim_id, "skeptic: " + ",".join(report.codes),
                                 priority=70 + 10 * len(high))
        elif report.outcome == "downgrade":
            self.reviews.enqueue(claim_id, "skeptic: " + ",".join(report.codes), priority=40)
        return Analysis(claim_id, copies, indep, conflicts, report)

    # -- monitoring ---------------------------------------------------
    def process_item(self, item: Item) -> None:
        cluster = self.clusterer.match(item.text)
        if item.claim_id in self.claims:
            self.timeline.record(item.claim_id, "sighting", ts=item.published_at,
                                 item_id=item.id, source_id=item.source_id)
        for m in self.watchlists.match(item, cluster):
            self._alert("watchlist_hit", f"[{m.watchlist_id}] {', '.join(m.reasons)} (item {item.id})",
                        m.severity, item.claim_id or None, watchlist_id=m.watchlist_id)

    def make_monitor(self, feeds: List[Feed], interval: float = 60.0) -> BackgroundMonitor:
        return BackgroundMonitor(feeds, self.process_item, interval)

    # -- internals ----------------------------------------------------
    def _alert(self, kind, msg, sev, claim_id=None, watchlist_id=None):
        a = self.alerts.raise_alert(kind, msg, sev, claim_id, watchlist_id)
        if a and claim_id in self.claims:
            self.timeline.record(claim_id, "alert_raised", alert_id=a.id, alert_kind=kind)
        return a

    def _on_review_resolved(self, task: ReviewTask) -> None:
        self.timeline.record(task.claim_id, "review_resolved", decision=task.decision, by=task.assignee)
        if task.decision == "override" and task.claim_id in self.claims:
            c = self.claims[task.claim_id]
            self.set_verdict(task.claim_id, task.new_verdict, c.confidence, actor=task.assignee,
                             note=f"review {task.id}: {task.notes}")
