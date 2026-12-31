"""Shared plain-data models. Adapt your Phase 1-4 objects to these (or duck-type them)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, IntEnum
from typing import Optional, Tuple


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


class Stance(str, Enum):
    SUPPORTS = "supports"
    REFUTES = "refutes"
    NEUTRAL = "neutral"


class Severity(IntEnum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


@dataclass(frozen=True)
class Source:
    id: str
    domain: str = ""
    name: str = ""
    owner: str = ""          # parent company / publisher group
    kind: str = "secondary"  # primary | secondary | social | unknown


@dataclass
class Claim:
    id: str
    text: str
    created_at: datetime = field(default_factory=utcnow)
    verdict: str = "unverified"
    confidence: float = 0.0


@dataclass
class Evidence:
    id: str
    claim_id: str
    source_id: str
    text: str
    stance: Stance = Stance.NEUTRAL
    published_at: Optional[datetime] = None
    url: str = ""
    cites: Tuple[str, ...] = ()  # ids of evidence or sources this item cites


@dataclass
class Item:
    """A raw observation from a feed (post, article, ...) before it is a claim/evidence."""
    id: str
    text: str
    source_id: str = ""
    claim_id: str = ""
    published_at: Optional[datetime] = None
    url: str = ""
