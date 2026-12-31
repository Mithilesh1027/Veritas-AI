import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from datetime import datetime, timedelta, timezone

from fastapi.responses import PlainTextResponse

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models import Claim, Evidence, MonitoringWatch, RetrievalRun, Source
from app.schemas.evidence import (ClaimEvidenceOut, Counts, EvidenceArticleTextOut, EvidenceOut,
                                  FactCheckStatus, QueryOut, RetrievalOut)
from app.services.article_fetch import ArticleFetchError, fetch_article
from app.services.evidence import RetrievalService
from app.services.nli import (Claim as AnalysisClaim, ClaimReview, Config as AnalysisConfig,
                               EvidenceAnalyzer, EvidenceItem as AnalysisEvidenceItem,
                               HFNLIBackend, LexicalNLIBackend, LexicalTfidfBackend,
                               SentenceTransformerBackend, Stance, Verdict)
from app.services.evidence.queries import ClaimInput
from app.services.providers import ProviderBundle, get_providers
from app.services.phase5_adapter import build_intelligence_snapshot

log = logging.getLogger("veritas.evidence")
router = APIRouter(prefix="/api/claims", tags=["evidence"])


def _claim_input(c: Claim) -> ClaimInput:
    return ClaimInput(text=c.text, claim_type=c.claim_type, canonical=c.canonical,
                      entities=[{"text": e.text, "entity_type": e.entity_type} for e in c.entities],
                      locations=c.locations, dates=c.dates, numbers=c.numbers)


_FAST_TIME_CUES = re.compile(r"\b(today|currently|current|right now|latest|this week|this month|this year|price|weather|forecast|ongoing|breaking)\b", re.I)
_SLOW_TIME_CUES = re.compile(r"\b(\d{4}|january|february|march|april|may|june|july|august|september|october|november|december|will|upcoming|recent)\b", re.I)


def _temporal_sensitivity(claim_text: str) -> str:
    """Transparent claim-text policy: fast cues -> 30d, dated/forward cues -> 365d, otherwise static."""
    if _FAST_TIME_CUES.search(claim_text):
        return "fast"
    if _SLOW_TIME_CUES.search(claim_text):
        return "slow"
    return "static"


def _claim_reference_date(claim_dates: list[dict] | None) -> datetime | None:
    """Use an extracted claim date as the temporal reference when its ISO value is known."""
    for item in claim_dates or []:
        raw = str(item.get("iso") or "").strip()
        if not raw:
            continue
        if re.fullmatch(r"\d{4}", raw):
            raw += "-01-01"
        elif re.fullmatch(r"\d{4}-\d{2}", raw):
            raw += "-01"
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    return None


@lru_cache(maxsize=8)
def _analyzer(nli_model_path: str, semantic_model_path: str) -> EvidenceAnalyzer:
    """Load only explicitly configured local model directories; never fetch a model."""
    nli = LexicalNLIBackend()
    similarity = LexicalTfidfBackend()
    if nli_model_path and Path(nli_model_path).is_dir():
        try:
            calibration_path = Path(nli_model_path) / "calibration.json"
            calibration = json.loads(calibration_path.read_text(encoding="utf-8")) \
                if calibration_path.is_file() else {}
            temp_entry = calibration.get("nli_temperature", {})
            nli = HFNLIBackend.from_pretrained(
                nli_model_path, temperature=float(temp_entry.get("value", 1.0)),
                calibrated=bool(temp_entry.get("value")),
            )
        except Exception as exc:
            log.warning("Configured local NLI model unavailable; using formula baseline (%s)", type(exc).__name__)
    if semantic_model_path and Path(semantic_model_path).is_dir():
        try:
            similarity = SentenceTransformerBackend(semantic_model_path)
        except Exception as exc:
            log.warning("Configured local semantic model unavailable; using TF-IDF baseline (%s)", type(exc).__name__)
    return EvidenceAnalyzer(similarity, nli, AnalysisConfig())


def _phase4_report(run: RetrievalRun, claim_text: str, claim_dates: list[dict] | None = None):
    settings = get_settings()
    evidence_items = []
    for e in run.evidence:
        fc = e.factcheck or {}
        reviewed = str(fc.get("claim_reviewed") or "").strip()
        rating = str(fc.get("rating") or "").strip()
        review = (ClaimReview(claim_reviewed=reviewed, rating_text=rating, publisher=e.publisher, url=e.url)
                  if e.kind == "FACT_CHECK" and reviewed and rating else None)
        cites = [e.duplicate_of_id] if e.duplicate_of_id else []
        evidence_text = getattr(e, "article_text", None) or " ".join(part for part in (e.title, e.snippet) if part)
        evidence_items.append(AnalysisEvidenceItem(
            evidence_id=e.id, text=evidence_text,
            source_url=e.url, source_name=e.publisher or e.domain, published_at=e.published_at,
            source_type="fact_check" if e.kind == "FACT_CHECK" else e.source_type.lower(),
            cites=cites, claim_review=review, is_demo=e.is_demo))
    claim = AnalysisClaim(claim_id=run.claim_id, text=claim_text,
                          reference_date=_claim_reference_date(claim_dates),
                          temporal_sensitivity=_temporal_sensitivity(claim_text))
    report = _analyzer(settings.nli_model_path, settings.semantic_model_path).analyze(claim, evidence_items)
    return report


def retrieval_out(run: RetrievalRun, claim_text: str, claim_dates: list[dict] | None = None) -> RetrievalOut:
    ids = {e.id: e for e in run.evidence}
    report = _phase4_report(run, claim_text, claim_dates)
    analysis_by_id = {a.evidence_id: a for a in report.evidence}
    groups_by_id = {member: cluster for cluster in report.clusters for member in cluster.members}
    cluster_reasons = {cluster.cluster_id: cluster.reasons for cluster in report.clusters}
    nli_method = report.run["nli_backend"]["name"]
    similarity_method = report.run["similarity_backend"]["name"]
    ev = []
    for e in run.evidence:
        a = analysis_by_id[e.id]
        duplicate_status = "POSSIBLE_DUPLICATE" if e.duplicate_of_id in ids else "UNIQUE"
        relationship = {Stance.SUPPORTS: "SUPPORTING", Stance.REFUTES: "CONTRADICTING"}.get(a.stance, "INCONCLUSIVE")
        if e.is_demo:
            explanation = "Fictional demo material is excluded from the analysis and verdict."
        elif a.excerpt:
            rationale = (f"{a.stance.value} based on the selected excerpt: {a.excerpt!r}. "
                         f"Similarity {a.best_similarity:.3f} passed the relevance gate; "
                         f"the NLI probabilities and temporal weight are shown below.")
            explanation = rationale if a.used else f"{rationale} Not included in the verdict: {a.exclusion_reason}."
        elif a.path == "factcheck" and a.used:
            explanation = f"{a.stance.value} based on a matched structured fact-check rating. {'; '.join(a.notes)}"
        else:
            explanation = a.exclusion_reason or "The available content does not establish a relevant stance."
        cluster = groups_by_id.get(e.id)
        cluster_id = a.cluster_id or "excluded"
        independence_basis = "; ".join(cluster_reasons.get(cluster_id, [])) if cluster else "No grouping link detected; treated as an independent source."
        reason = (f"Used in {cluster_id} aggregation with temporal weight {a.weight:.4f}." if a.used
                  else a.exclusion_reason or "Not included in the claim-level verdict.")
        ev.append(EvidenceOut(
            evidence_id=e.id, claim_id=getattr(e, "claim_id", run.claim_id), kind=e.kind,
            provider=e.provider, is_demo=e.is_demo, title=e.title, url=e.url,
            domain=e.domain, publisher=e.publisher, snippet=e.snippet,
            article_text_saved=getattr(e, "article_text", None) is not None,
            article_fetched_at=getattr(e, "article_fetched_at", None),
            published_at=e.published_at,
            date_precision=e.date_precision, date_source=e.date_source, domain_category=e.domain_category,
            source_type=e.source_type, source_type_basis=e.source_type_basis, relationship=relationship,
            assessment_explanation=explanation, nli_label=a.stance.value, nli_method=nli_method,
            nli_scores=({"supports": a.p_entail, "refutes": a.p_contradict, "neutral": a.p_neutral}
                        if a.p_entail is not None else None),
            similarity_score=a.best_similarity, similarity_method=similarity_method,
            temporal_relevance=a.temporal.weight if a.temporal else None,
            temporal_explanation=a.temporal.note if a.temporal else "No temporal analysis available.",
            assessment_weight=a.weight, source_group=cluster_id, independence_basis=independence_basis,
            used_in_verdict=a.used, use_reason=reason, relevance=a.relevance,
            retrieved_via=e.retrieved_via, duplicate_status=duplicate_status,
            duplicate_of=e.duplicate_of_id, duplicate_similarity=e.duplicate_similarity,
            duplicate_reason=e.duplicate_reason, factcheck=e.factcheck, retrieved_at=e.retrieved_at))
    dups = sum(1 for item in ev if item.duplicate_status == "POSSIBLE_DUPLICATE")
    supports = sum(item.used_in_verdict and item.relationship == "SUPPORTING" for item in ev)
    contradicts = sum(item.used_in_verdict and item.relationship == "CONTRADICTING" for item in ev)
    countable_sources = sum(not item.is_demo for item in ev)
    inconclusive = countable_sources - supports - contradicts
    verdict_map = {Verdict.SUPPORTED: "SUPPORTED", Verdict.REFUTED: "REFUTED",
                   Verdict.CONFLICTING: "CONFLICTING_EVIDENCE", Verdict.NOT_ENOUGH_INFO: "NOT_ENOUGH_EVIDENCE"}
    decision = report.verdict
    explanation = (f"{decision.verdict.value.replace('_', ' ').title()}. "
                   f"Aggregation used {decision.independent_clusters_used} independent source cluster(s): "
                   f"support mass S={decision.support_mass:.3f}, refute mass R={decision.refute_mass:.3f}, "
                   f"neutral mass N={decision.neutral_mass:.3f}. " +
                   (decision.rule_trace[-1] if decision.rule_trace else "No decisive evidence was available."))
    summary = {
        "verdict": verdict_map[decision.verdict], "explanation": explanation,
        "counts": {"supporting": supports, "contradicting": contradicts, "inconclusive": inconclusive},
        "aggregation": {"support_mass": decision.support_mass, "refute_mass": decision.refute_mass,
                        "neutral_mass": decision.neutral_mass, "alpha": decision.alpha, "beta": decision.beta,
                        "posterior_support_probability": decision.posterior_support_probability,
                        "posterior_refute_probability": decision.posterior_refute_probability,
                        "decision_probability": decision.decision_probability,
                        "confidence": decision.confidence, "confidence_definition": decision.confidence_definition,
                        "effective_independent_sources": decision.effective_independent_sources,
                        "independent_clusters_used": decision.independent_clusters_used,
                        "rule_trace": decision.rule_trace, "warnings": report.warnings},
        "used_evidence_ids": [item.evidence_id for item in ev if item.used_in_verdict],
        "evidence_links": [{"evidence_id": item.evidence_id, "title": item.title, "url": item.url,
                            "relationship": item.relationship, "nli_label": item.nli_label,
                            "similarity_score": item.similarity_score, "similarity_method": item.similarity_method,
                            "temporal_relevance": item.temporal_relevance,
                            "temporal_explanation": item.temporal_explanation,
                            "assessment_weight": item.assessment_weight, "source_group": item.source_group,
                            "independence_basis": item.independence_basis,
                            "used_in_verdict": item.used_in_verdict, "use_reason": item.use_reason} for item in ev],
    }
    return RetrievalOut(
        retrieval_id=run.id, claim_id=run.claim_id, claim_text=claim_text, status=run.status, data_mode=run.data_mode,
        search_provider=run.search_provider, factcheck_provider=run.factcheck_provider,
        queries=[QueryOut(**q) for q in run.queries], factcheck=FactCheckStatus(**run.factcheck), notices=run.notices,
        counts=Counts(total=len(ev), unique=len(ev) - dups, possible_duplicates=dups,
                      fact_checks=sum(1 for item in ev if item.kind == "FACT_CHECK"),
                      with_date=sum(1 for item in ev if item.published_at)),
        evidence=ev, claim_assessment=summary, duration_ms=run.duration_ms, created_at=run.created_at)

def _source(db: Session, domain: str | None, name: str | None, category: str) -> str | None:
    if not domain:
        return None
    s = db.scalar(select(Source).where(Source.domain == domain))
    if not s:
        s = Source(domain=domain, display_name=name, domain_category=category)
        db.add(s)
        db.flush()
    elif name and not s.display_name:
        s.display_name = name
    return s.id


@router.post("/{claim_id}/retrieve", response_model=RetrievalOut)
def retrieve_evidence(claim_id: str, db: Session = Depends(get_db), providers: ProviderBundle = Depends(get_providers)) -> RetrievalOut:
    claim = db.get(Claim, claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    s = get_settings()
    result = RetrievalService(providers.search, providers.factcheck, max_queries=s.max_queries_per_claim,
                              results_per_query=s.search_results_per_query, language=s.search_language).retrieve(_claim_input(claim))
    run = RetrievalRun(
        claim_id=claim.id, status=result.status, data_mode=result.data_mode, search_provider=result.search_provider,
        factcheck_provider=result.factcheck_provider, factcheck=result.factcheck, notices=result.notices,
        duration_ms=result.duration_ms,
        queries=[{"id": l.query.id, "text": l.query.text, "mode": l.query.mode, "method": l.query.method,
                  "purpose": l.query.purpose, "domain": l.query.domain, "status": l.status,
                  "result_count": l.result_count, "error_kind": l.error_kind, "error_message": l.error_message}
                 for l in result.queries])
    db.add(run)
    db.flush()
    by_key: dict[str, Evidence] = {}
    for pos, n in enumerate(result.evidence):
        ev = Evidence(
            run_id=run.id, claim_id=claim.id, source_id=_source(db, n.domain, n.publisher, n.domain_category),
            position=pos, item_key=n.key[:2200], kind=n.kind, provider=n.provider, is_demo=n.is_demo, title=n.title,
            url=n.url, domain=n.domain, publisher=n.publisher, snippet=n.snippet, published_at=n.published_at,
            date_precision=n.date_precision, date_source=n.date_source, domain_category=n.domain_category,
            source_type=n.source_type, source_type_basis=n.source_type_basis, retrieved_via=n.matched_queries,
            duplicate_of_id=by_key[n.duplicate_of].id if n.duplicate_of in by_key else None,
            duplicate_similarity=n.duplicate_similarity, duplicate_reason=n.duplicate_reason, factcheck=n.factcheck,
            provider_extra=n.provider_extra)
        db.add(ev)
        db.flush()
        by_key[n.key] = ev
    db.commit()
    db.refresh(run)
    watch = db.get(MonitoringWatch, claim.id)
    if watch:
        checked_at = datetime.now(timezone.utc)
        watch.last_checked_at = checked_at
        watch.last_run_id = run.id
        watch.last_error = "; ".join(result.notices[:2]) if result.status == "FAILED" else None
        watch.next_check_at = checked_at + timedelta(minutes=watch.interval_minutes)
        db.commit()
    log.info("retrieval %s claim=%s status=%s mode=%s evidence=%d", run.id, claim.id, run.status, run.data_mode, len(run.evidence))
    return retrieval_out(run, claim.text, claim.dates)


@router.get("/{claim_id}/evidence", response_model=ClaimEvidenceOut)
def get_evidence(claim_id: str, run_id: str | None = None, db: Session = Depends(get_db)) -> ClaimEvidenceOut:
    claim = db.get(Claim, claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    q = select(RetrievalRun).where(RetrievalRun.claim_id == claim_id)
    count = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    run = db.get(RetrievalRun, run_id) if run_id else db.scalar(q.order_by(RetrievalRun.created_at.desc()).limit(1))
    if run_id and (not run or run.claim_id != claim_id):
        raise HTTPException(status_code=404, detail="Retrieval run not found for this claim.")
    return ClaimEvidenceOut(claim_id=claim.id, claim_text=claim.text, run_count=count,
                            retrieval=retrieval_out(run, claim.text, claim.dates) if run else None)


@router.post("/{claim_id}/evidence/{evidence_id}/article-text", response_model=EvidenceArticleTextOut)
def fetch_evidence_article_text(claim_id: str, evidence_id: str, db: Session = Depends(get_db)) -> EvidenceArticleTextOut:
    """Fetch and cache readable text from one selected public source URL."""
    claim = db.get(Claim, claim_id)
    item = db.get(Evidence, evidence_id)
    if not claim or not item or item.claim_id != claim_id:
        raise HTTPException(status_code=404, detail="Evidence source not found for this claim.")
    if item.is_demo:
        raise HTTPException(status_code=400, detail="Demo evidence has no live source page to fetch.")
    if not item.url:
        raise HTTPException(status_code=400, detail="This evidence item has no source URL.")
    if item.article_text is None:
        try:
            fetched = fetch_article(item.url)
        except ArticleFetchError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        item.article_text = fetched.text
        item.article_title = fetched.title or None
        item.article_fetched_url = fetched.url
        item.article_fetched_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(item)
    return EvidenceArticleTextOut(
        evidence_id=item.id, title=item.article_title or item.title,
        url=item.url, fetched_url=item.article_fetched_url or item.url,
        text=item.article_text, fetched_at=item.article_fetched_at,
    )



def _report_run(claim_id: str, run_id: str | None, db: Session) -> tuple[Claim, RetrievalRun]:
    claim = db.get(Claim, claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    q = select(RetrievalRun).where(RetrievalRun.claim_id == claim_id)
    run = db.get(RetrievalRun, run_id) if run_id else db.scalar(q.order_by(RetrievalRun.created_at.desc()).limit(1))
    if not run or run.claim_id != claim_id:
        raise HTTPException(status_code=404, detail="Retrieval run not found for this claim.")
    return claim, run


@router.get("/{claim_id}/verification-report.json")
def verification_report_json(claim_id: str, run_id: str | None = None, db: Session = Depends(get_db)):
    claim, run = _report_run(claim_id, run_id, db)
    return _phase4_report(run, claim.text, claim.dates).to_dict()


@router.get("/{claim_id}/verification-report.md", response_class=PlainTextResponse)
def verification_report_markdown(claim_id: str, run_id: str | None = None, db: Session = Depends(get_db)):
    claim, run = _report_run(claim_id, run_id, db)
    content = _phase4_report(run, claim.text, claim.dates).to_markdown()
    return PlainTextResponse(content, headers={"Content-Disposition": f'attachment; filename="veritas-{claim.id}-{run.id}.md"'})


@router.get("/{claim_id}/intelligence")
def phase5_intelligence(claim_id: str, run_id: str | None = None, db: Session = Depends(get_db)):
    """Return a read-only Phase 5 snapshot for a saved retrieval run."""
    claim, run = _report_run(claim_id, run_id, db)
    return build_intelligence_snapshot(claim, run)


@router.get("/{claim_id}/history")
def claim_retrieval_history(claim_id: str, db: Session = Depends(get_db)):
    """List saved retrieval assessments for a claim without changing stored records."""
    claim = db.get(Claim, claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    runs = db.scalars(select(RetrievalRun).where(RetrievalRun.claim_id == claim_id)
                       .order_by(RetrievalRun.created_at.desc())).all()
    history = []
    for run in runs:
        report = _phase4_report(run, claim.text, claim.dates)
        history.append({
            "retrieval_id": run.id, "created_at": run.created_at, "status": run.status,
            "data_mode": run.data_mode, "search_provider": run.search_provider,
            "evidence_count": len(run.evidence), "used_evidence_ids": [e.evidence_id for e in report.evidence if e.used],
            "verdict": report.verdict.verdict.value,
            "support_mass": report.verdict.support_mass, "refute_mass": report.verdict.refute_mass,
        })
    return {"claim_id": claim.id, "claim_text": claim.text, "count": len(history), "items": history}
