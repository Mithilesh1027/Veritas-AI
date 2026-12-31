"""Phase 4 - Evidence Analysis: stance, independence, temporal relevance, fact-check
matching and an explainable, evidence-based verdict."""
__version__ = "0.1.0"

from .config import Config
from .nli import HFNLIBackend, LexicalNLIBackend, NLIBackend
from .pipeline import EvidenceAnalyzer
from .schema import (Claim, ClaimReview, EvidenceItem, Stance, Verdict, VerificationReport,
                     load_input)
from .similarity import LexicalTfidfBackend, SentenceTransformerBackend, SimilarityBackend

__all__ = [
    "Claim", "ClaimReview", "Config", "EvidenceAnalyzer", "EvidenceItem", "HFNLIBackend",
    "LexicalNLIBackend", "LexicalTfidfBackend", "NLIBackend", "SentenceTransformerBackend",
    "SimilarityBackend", "Stance", "Verdict", "VerificationReport", "load_input",
]
