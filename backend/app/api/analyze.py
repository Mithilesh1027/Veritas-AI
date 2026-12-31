
import logging
import time
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models import AnalysisRun, Article, Claim, ClaimEntity
from app.schemas.claims import (
    AnalysisOut,
    ArticleUrlRequest,
    ArticleRequest,
    ClaimList,
    ClaimOut,
    ClaimRequest,
    EntityOut,
    SentenceOut,
)
from app.services.claim_detection.service import (
    PIPELINE_VERSION,
    ClaimExtractionService,
    InputTooLong,
)
from app.services.claim_detection.text import content_hash, normalize_text
from app.services.article_fetch import ArticleFetchError, fetch_article
from app.services.image_ocr import InvalidImage, MAX_IMAGE_BYTES, OcrUnavailable, extract_text
from app.services.ml import classifier

log = logging.getLogger("veritas.analyze")
router = APIRouter(prefix="/api", tags=["analysis"])
_service = ClaimExtractionService()


def claim_out(c: Claim) -> ClaimOut:
    return ClaimOut(
        claim_id=c.id,
        analysis_id=c.analysis_id,
        ordinal=c.ordinal,
        text=c.text,
        source_sentence=c.source_sentence,
        sentence_index=c.sentence_index,
        derivation=c.derivation,
        attribution=c.attribution,
        unresolved_reference=c.unresolved_reference,
        claim_type=c.claim_type,
        checkability=c.checkability,
        importance=c.importance,
        score_breakdown=c.score_breakdown,
        entities=[
            EntityOut(
                text=e.text,
                entity_type=e.entity_type,
                title=e.title,
            )
            for e in c.entities
        ],
        numbers=c.numbers,
        dates=c.dates,
        locations=c.locations,
        canonical=c.canonical,
    )


def analysis_out(run: AnalysisRun) -> AnalysisOut:
    return AnalysisOut(
        analysis_id=run.id,
        mode=run.mode,
        status=run.status,
        created_at=run.created_at,
        data_mode=run.data_mode,
        pipeline_version=run.pipeline_version,
        duration_ms=run.duration_ms,
        ml_signal=run.ml_signal,
        sentence_count=len(run.sentences),
        claim_count=len(run.claims),
        claims=[claim_out(c) for c in run.claims],
        sentences=[SentenceOut(**s) for s in run.sentences],
        warnings=run.warnings,
    )


def _run(
    db: Session,
    mode: str,
    text: str,
    headline: str | None,
    article: Article | None,
    direct_claim: bool = False,
) -> AnalysisRun:
    started = time.perf_counter()

    try:
        result = _service.extract(
            text,
            headline,
            direct_claim=direct_claim,
        )
    except InputTooLong as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    run = AnalysisRun(
        mode=mode,
        article_id=article.id if article else None,
        input_text=result.normalized_text,
        pipeline_version=PIPELINE_VERSION,
        data_mode=get_settings().data_mode,
        ml_signal=classifier.predict(result.normalized_text),
        sentences=[
            {
                "index": sentence.index,
                "text": sentence.text,
                "is_headline": sentence.is_headline,
                "checkability": sentence.checkability,
                "is_claim": sentence.is_claim,
                "signals": sentence.signals,
            }
            for sentence in result.sentences
        ],
        warnings=result.warnings,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )

    for extracted in result.claims:
        claim = Claim(
            status="EXTRACTED",
            ordinal=extracted.ordinal,
            text=extracted.text,
            source_sentence=extracted.source_sentence,
            sentence_index=extracted.sentence_index,
            derivation=extracted.derivation,
            attribution=extracted.attribution,
            unresolved_reference=extracted.unresolved_reference,
            claim_type=extracted.claim_type,
            checkability=extracted.checkability,
            importance=extracted.importance,
            score_breakdown=extracted.score_breakdown,
            numbers=extracted.numbers,
            dates=extracted.dates,
            locations=extracted.locations,
            canonical=extracted.canonical,
            entities=[
                ClaimEntity(
                    text=entity["text"],
                    entity_type=entity["entity_type"],
                    title=entity.get("title"),
                )
                for entity in extracted.entities
            ],
        )
        run.claims.append(claim)

    try:
        db.add(run)
        db.commit()
        db.refresh(run)
    except Exception:
        db.rollback()
        log.exception("Failed to save analysis; mode=%s", mode)
        raise

    log.info(
        "analysis %s mode=%s sentences=%d claims=%d",
        run.id,
        mode,
        len(run.sentences),
        len(run.claims),
    )

    return run


@router.post("/analyze/claim", response_model=AnalysisOut)
def analyze_claim(
    req: ClaimRequest,
    db: Session = Depends(get_db),
) -> AnalysisOut:
    claim_text = normalize_text(req.claim)
    if not claim_text:
        raise HTTPException(
            status_code=422,
            detail="Please enter a claim to analyze.",
        )

    return analysis_out(
        _run(
            db=db,
            mode="CLAIM",
            text=claim_text,
            headline=None,
            article=None,
            direct_claim=True,
        )
    )


@router.post("/analyze/article", response_model=AnalysisOut)
def analyze_article(
    req: ArticleRequest,
    db: Session = Depends(get_db),
) -> AnalysisOut:
    return _analyze_article_content(
        db,
        text=req.text,
        headline=req.headline,
        source_url=str(req.source_url) if req.source_url else None,
        published_at=req.published_at,
        mode="ARTICLE",
    )


def _analyze_article_content(
    db: Session,
    *,
    text: str,
    headline: str | None,
    source_url: str | None,
    mode: str,
    published_at: datetime | None = None,
) -> AnalysisOut:
    body = normalize_text(text)
    digest = content_hash((headline or "").strip() + "\n" + body)

    try:
        article = db.scalar(
            select(Article).where(Article.content_hash == digest)
        )

        if article is None:
            article = Article(
                content_hash=digest,
                headline=headline,
                text=body,
                source_url=source_url,
                published_at=published_at,
            )
            db.add(article)
            db.flush()

        return analysis_out(
            _run(
                db=db,
                mode=mode,
                text=body,
                headline=headline,
                article=article,
            )
        )
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        log.exception("Failed to analyze article")
        raise


@router.post("/analyze/url", response_model=AnalysisOut)
def analyze_url(
    req: ArticleUrlRequest,
    db: Session = Depends(get_db),
) -> AnalysisOut:
    try:
        article = fetch_article(str(req.url))
    except ArticleFetchError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _analyze_article_content(
        db,
        text=article.text,
        headline=article.title or None,
        source_url=article.url,
        mode="URL",
    )


@router.post("/analyze/image", response_model=AnalysisOut)
async def analyze_image(
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> AnalysisOut:
    if image.content_type and image.content_type not in {
        "image/png", "image/jpeg", "image/webp", "application/octet-stream"
    }:
        raise HTTPException(status_code=415, detail="Upload a PNG, JPEG, or WebP image.")
    payload = await image.read(MAX_IMAGE_BYTES + 1)
    await image.close()
    if len(payload) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="The image exceeds the 8 MB upload limit.")
    if not payload:
        raise HTTPException(status_code=422, detail="The uploaded image is empty.")
    try:
        extracted = extract_text(payload, get_settings().tesseract_cmd or None)
    except InvalidImage as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except OcrUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not extracted:
        raise HTTPException(status_code=422, detail="No readable text was found in the image.")
    return _analyze_article_content(
        db,
        text=extracted,
        headline="Text extracted from image",
        source_url=None,
        mode="IMAGE",
    )


@router.get("/analysis/{analysis_id}", response_model=AnalysisOut)
def get_analysis(
    analysis_id: str,
    db: Session = Depends(get_db),
) -> AnalysisOut:
    run = db.get(AnalysisRun, analysis_id)

    if run is None:
        raise HTTPException(
            status_code=404,
            detail="Analysis not found.",
        )

    return analysis_out(run)


@router.get("/claims", response_model=ClaimList)
def list_claims(
    limit: int = 50,
    offset: int = 0,
    claim_type: str | None = None,
    db: Session = Depends(get_db),
) -> ClaimList:
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    query = select(Claim)

    if claim_type:
        query = query.where(
            Claim.claim_type == claim_type.upper()
        )

    total = (
        db.scalar(
            select(func.count()).select_from(query.subquery())
        )
        or 0
    )

    claims = db.scalars(
        query.order_by(Claim.created_at.desc(), Claim.ordinal)
        .limit(limit)
        .offset(offset)
    ).all()

    return ClaimList(
        total=total,
        items=[claim_out(claim) for claim in claims],
    )


@router.get("/claims/{claim_id}", response_model=ClaimOut)
def get_claim(
    claim_id: str,
    db: Session = Depends(get_db),
) -> ClaimOut:
    claim = db.get(Claim, claim_id)

    if claim is None:
        raise HTTPException(
            status_code=404,
            detail="Claim not found.",
        )

    return claim_out(claim)
