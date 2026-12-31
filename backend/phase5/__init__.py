"""Phase 5: Advanced Misinformation Intelligence. Entry point: IntelligenceService."""
from .alerts import Alert, AlertManager, LogSink
from .clustering import NarrativeClusterer
from .conflicts import ConflictDetector, EvidenceConflict
from .copy_detection import CopyDetector, CopyMatch
from .evidence_graph import EvidenceGraph, Relation
from .history import ClaimHistory
from .independence import IndependenceAnalyzer, IndependenceReport
from .models import Claim, Evidence, Item, Severity, Source, Stance
from .monitor import BackgroundMonitor
from .reviewer import Dashboard, ReviewQueue, make_server
from .service import Analysis, IntelligenceService
from .skeptic import Objection, SkepticAgent, SkepticContext
from .timeline import ClaimTimeline
from .watchlist import Watchlist, WatchlistManager

__all__ = [n for n in dir() if not n.startswith("_")]
