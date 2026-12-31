"""Evidence normalization: URL canonicalization, source metadata, publication-date extraction."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.services.claim_detection.extractors import extract_dates
from app.services.search.base import RawResult

_TRACKING = {"fbclid", "gclid", "ref", "ref_src", "mc_cid", "mc_eid", "igshid", "ocid", "cmpid", "source", "spm"}
_SOCIAL = {"twitter.com", "x.com", "facebook.com", "m.facebook.com", "instagram.com", "reddit.com", "youtube.com",
           "youtu.be", "t.me", "tiktok.com", "threads.net", "quora.com", "medium.com", "linkedin.com", "whatsapp.com"}
_FACTCHECK = {"snopes.com", "politifact.com", "factcheck.org", "fullfact.org", "boomlive.in", "altnews.in", "factly.in",
              "newschecker.in", "factcheck.afp.com", "vishvasnews.com", "leadstories.com"}
_GOV_SUFFIX = (".gov", ".gov.in", ".nic.in", ".mil", ".gov.uk", ".gov.au", ".gc.ca", ".europa.eu")


def canonical_url(url: str | None) -> str | None:
    if not url:
        return None
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return None
    if p.scheme.lower() not in ("http", "https") or not p.hostname:
        return None
    host = p.hostname.lower().removeprefix("www.")
    port = f":{p.port}" if p.port and p.port not in (80, 443) else ""
    q = sorted((k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith("utm_") and k.lower() not in _TRACKING)
    path = p.path.rstrip("/") or ""
    return urlunsplit(("https" if p.scheme.lower() == "https" else "http", host + port, path, urlencode(q), ""))


def domain_of(url: str | None, hostname: str | None) -> str | None:
    host = None
    if url:
        try:
            host = urlsplit(url).hostname
        except ValueError:
            host = None
    host = host or hostname
    return host.lower().removeprefix("www.") if host else None


def domain_category(domain: str | None, kind: str) -> str:
    if kind == "FACT_CHECK" or (domain in _FACTCHECK):
        return "FACT_CHECKER"
    if not domain:
        return "UNKNOWN"
    if domain in _SOCIAL or any(domain.endswith("." + s) for s in _SOCIAL):
        return "SOCIAL"
    if domain.endswith(_GOV_SUFFIX) or domain in {s.lstrip(".") for s in _GOV_SUFFIX}:
        return "GOVERNMENT"
    return "UNKNOWN"


def source_type(category: str, kind: str) -> tuple[str, str]:
    """Coarse, documented heuristic. Finer classification arrives with source analysis (Step 14)."""
    if category == "GOVERNMENT":
        return "PRIMARY", "government domain (primary only for statements about that body itself)"
    if category == "SOCIAL":
        return "USER_GENERATED", "social or user-publishing platform"
    if category == "FACT_CHECKER" or kind == "FACT_CHECK":
        return "SECONDARY", "fact-check publication"
    if kind == "NEWS":
        return "SECONDARY", "returned by a news search"
    return "UNKNOWN", "web result with no further source information"


_URL_DATE = re.compile(r"/((?:19|20)\d{2})/(\d{1,2})(?:/(\d{1,2}))?(?=/|$|[-.])")


def _parse_iso(raw: str) -> tuple[datetime, str] | None:
    s = raw.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    has_time = bool(re.search(r"[T ]\d{2}:\d{2}", s)) and not re.search(r"T00:00(:00)?(\+00:00)?$", s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc), "DATETIME" if has_time else "DAY"


def extract_publication_date(raw: RawResult, now: datetime | None = None) -> tuple[datetime | None, str | None, str | None]:
    """Return (date, precision, source). Source says where it came from: PROVIDER, URL or SNIPPET (inferred)."""
    now = now or datetime.now(timezone.utc)
    limit = now + timedelta(days=1)
    if raw.published_raw:
        got = _parse_iso(raw.published_raw)
        if got:
            return got[0], got[1], "PROVIDER"
    if raw.url:
        m = _URL_DATE.search(urlsplit(raw.url).path)
        if m:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3)) if m.group(3) else None
            if 1 <= mo <= 12 and (d is None or 1 <= d <= 31):
                try:
                    dt = datetime(y, mo, d or 1, tzinfo=timezone.utc)
                    if dt <= limit:
                        return dt, "DAY" if d else "MONTH", "URL"
                except ValueError:
                    pass
    for d in extract_dates(f"{raw.title}. {raw.snippet}"):
        iso = d["iso"]
        if d["kind"] == "FULL" and iso:
            dt = datetime.fromisoformat(iso).replace(tzinfo=timezone.utc)
            prec = "DAY"
        elif d["kind"] == "MONTH_YEAR" and iso:
            dt = datetime.fromisoformat(iso + "-01").replace(tzinfo=timezone.utc)
            prec = "MONTH"
        else:
            continue
        if dt <= limit:
            return dt, prec, "SNIPPET"
    return None, None, None


@dataclass
class NormalizedEvidence:
    key: str
    kind: str
    provider: str
    is_demo: bool
    title: str
    url: str | None
    canonical_url: str | None
    domain: str | None
    publisher: str | None
    snippet: str
    published_at: datetime | None
    date_precision: str | None
    date_source: str | None
    domain_category: str
    source_type: str
    source_type_basis: str
    matched_queries: list[dict[str, str]] = field(default_factory=list)
    factcheck: dict[str, Any] | None = None
    provider_extra: dict[str, Any] = field(default_factory=dict)
    duplicate_of: str | None = None  # key of the earlier item this one resembles
    duplicate_similarity: float | None = None
    duplicate_reason: str | None = None


def normalize_result(raw: RawResult, query_id: str, mode: str, now: datetime | None = None) -> NormalizedEvidence | None:
    title = raw.title.strip()
    if not title:
        return None
    canon = canonical_url(raw.url)
    if raw.url and not canon:
        return None  # a URL that is not plain http(s) is dropped rather than shown
    domain = domain_of(canon, raw.hostname)
    demo_id = raw.extra.get("demo_id")
    key = canon or (f"demo:{demo_id}" if demo_id else f"{raw.provider}:{title.lower()}")
    when, prec, src = extract_publication_date(raw, now)
    cat = domain_category(domain, raw.result_kind)
    stype, basis = source_type(cat, raw.result_kind)
    fc = None
    if raw.result_kind == "FACT_CHECK":
        fc = {"claim_reviewed": raw.extra.get("claim_reviewed"), "claimant": raw.extra.get("claimant"),
              "rating": raw.extra.get("rating"), "language": raw.extra.get("language")}
    return NormalizedEvidence(
        key=key, kind=raw.result_kind, provider=raw.provider, is_demo=raw.is_demo, title=title, url=canon,
        canonical_url=canon, domain=domain, publisher=(raw.publisher or None), snippet=raw.snippet.strip(),
        published_at=when, date_precision=prec, date_source=src, domain_category=cat, source_type=stype,
        source_type_basis=basis, matched_queries=[{"query_id": query_id, "mode": mode}], factcheck=fc,
        provider_extra={k: v for k, v in raw.extra.items() if k != "demo_id"})
