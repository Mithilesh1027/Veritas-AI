from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.evidence import claim_retrieval_history
from app.api.intelligence import narratives
from app.db.session import Base
from app.models import AnalysisRun, Claim, RetrievalRun


def _database():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine


def _claim(db, text, ordinal=1):
    analysis = AnalysisRun(mode="CLAIM", input_text=text, pipeline_version="test", data_mode="DEMO",
                           ml_signal={}, sentences=[], warnings=[], duration_ms=0)
    db.add(analysis)
    db.flush()
    claim = Claim(analysis_id=analysis.id, ordinal=ordinal, text=text, source_sentence=text,
                  sentence_index=0, derivation="SENTENCE", unresolved_reference=False,
                  claim_type="OTHER", checkability=0.5, importance=0.5, score_breakdown={},
                  numbers=[], dates=[], locations=[], canonical={})
    db.add(claim)
    db.flush()
    return claim


def test_claim_history_lists_assessments_without_writing_rows():
    engine = _database()
    try:
        with Session(engine) as db:
            claim = _claim(db, "The Earth orbits the Sun.")
            run = RetrievalRun(claim_id=claim.id, status="COMPLETED", data_mode="DEMO",
                               search_provider="mock", factcheck_provider="mock", queries=[],
                               factcheck={}, notices=[], duration_ms=0)
            db.add(run)
            db.commit()
            result = claim_retrieval_history(claim.id, db)
            assert result["count"] == 1
            assert result["items"][0]["retrieval_id"] == run.id
            assert result["items"][0]["verdict"] == "NOT_ENOUGH_INFO"
            assert not db.new and not db.dirty and not db.deleted
    finally:
        engine.dispose()


def test_narrative_endpoint_groups_saved_claims_and_is_read_only():
    engine = _database()
    try:
        with Session(engine) as db:
            _claim(db, "The bridge opens next spring.", 1)
            _claim(db, "The bridge opens in spring next year.", 2)
            _claim(db, "Water boils at 100 degrees Celsius.", 3)
            db.commit()
            result = narratives(200, db)
            assert result["claim_count"] == 3
            assert result["algorithm"].endswith("0.35.")
            assert result["clusters"]
            assert not db.new and not db.dirty and not db.deleted
    finally:
        engine.dispose()
