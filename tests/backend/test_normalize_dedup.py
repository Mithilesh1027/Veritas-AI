from datetime import datetime, timezone

from app.services.evidence.dedup import dedupe
from app.services.evidence.normalize import (canonical_url, domain_category, extract_publication_date, normalize_result,
                                             source_type)
from app.services.search.base import RawResult

NOW = datetime(2026, 10, 7, tzinfo=timezone.utc)


def raw(**kw):
    base = dict(title="Title", url="https://example.com/a", snippet="", published_raw=None, publisher=None, hostname=None,
                result_kind="NEWS", provider="t", is_demo=False)
    base.update(kw)
    return RawResult(**base)


def test_canonical_url():
    assert canonical_url("HTTPS://www.Example.com/Story/?utm_source=x&b=2&a=1&fbclid=z#frag") == "https://example.com/Story?a=1&b=2"
    assert canonical_url("https://example.com/") == "https://example.com"
    assert canonical_url("javascript:alert(1)") is None and canonical_url("ftp://x.org/f") is None and canonical_url(None) is None


def test_domain_categories_and_source_types():
    assert domain_category("moef.gov.in", "WEB") == "GOVERNMENT" and domain_category("pib.nic.in", "WEB") == "GOVERNMENT"
    assert domain_category("x.com", "WEB") == "SOCIAL" and domain_category("snopes.com", "WEB") == "FACT_CHECKER"
    assert domain_category("randomblog.net", "FACT_CHECK") == "FACT_CHECKER"
    assert source_type("GOVERNMENT", "WEB")[0] == "PRIMARY" and source_type("SOCIAL", "WEB")[0] == "USER_GENERATED"
    assert source_type("UNKNOWN", "NEWS")[0] == "SECONDARY" and source_type("UNKNOWN", "WEB")[0] == "UNKNOWN"


def test_date_from_provider_variants():
    d, p, s = extract_publication_date(raw(published_raw="2026-01-15T14:30:00"), NOW)
    assert (d.isoformat(), p, s) == ("2026-01-15T14:30:00+00:00", "DATETIME", "PROVIDER")
    d, p, s = extract_publication_date(raw(published_raw="2026-09-05T00:00:00Z"), NOW)
    assert (d.date().isoformat(), p, s) == ("2026-09-05", "DAY", "PROVIDER")
    assert extract_publication_date(raw(published_raw="2 days ago"), NOW)[2] is None  # relative ages are not parsed


def test_date_from_url_then_snippet_and_labelled_as_inferred():
    d, p, s = extract_publication_date(raw(url="https://news.example.com/2026/09/29/story"), NOW)
    assert (d.date().isoformat(), p, s) == ("2026-09-29", "DAY", "URL")
    d, p, s = extract_publication_date(raw(snippet="Officials met on 15 March 2026 to discuss it."), NOW)
    assert (d.date().isoformat(), p, s) == ("2026-03-15", "DAY", "SNIPPET")
    d, p, s = extract_publication_date(raw(snippet="Talks in March 2026 continue."), NOW)
    assert (p, s) == ("MONTH", "SNIPPET")


def test_future_snippet_and_year_only_dates_are_ignored():
    assert extract_publication_date(raw(snippet="The scheme starts on 1 January 2030."), NOW) == (None, None, None)
    assert extract_publication_date(raw(snippet="Jobs by 2027."), NOW) == (None, None, None)
    assert extract_publication_date(raw(), NOW) == (None, None, None)


def test_normalize_result_rejects_unsafe_url_and_empty_title():
    assert normalize_result(raw(url="javascript:alert(1)"), "q1", "SUPPORT") is None
    assert normalize_result(raw(title="  "), "q1", "SUPPORT") is None
    n = normalize_result(raw(url="https://www.gov.in/x?utm_medium=a", publisher="PIB"), "q2", "SKEPTIC")
    assert n.domain == "gov.in" and n.url == "https://gov.in/x" and n.source_type == "PRIMARY"
    assert n.matched_queries == [{"query_id": "q2", "mode": "SKEPTIC"}]


def ev(url, title, snippet="", kind="NEWS", q="q1"):
    return normalize_result(raw(url=url, title=title, snippet=snippet, result_kind=kind), q, "SUPPORT")


def test_same_page_found_by_two_queries_is_merged():
    items = dedupe([ev("https://a.com/s?utm_source=1", "Story", q="q1"), ev("https://www.a.com/s", "Story", q="q3")])
    assert len(items) == 1 and {m["query_id"] for m in items[0].matched_queries} == {"q1", "q3"}


def test_syndicated_copy_is_flagged_not_dropped():
    s = "The government launched a railway project in Maharashtra, officials said, creating thousands of new jobs by 2027."
    items = dedupe([ev("https://a.com/1", "Govt launches Maharashtra railway project", s),
                    ev("https://b.com/2", "Govt launches Maharashtra railway project - B News", s)])
    assert len(items) == 2 and items[0].duplicate_of is None
    assert items[1].duplicate_of == items[0].key and items[1].duplicate_similarity >= 0.8


def test_different_stories_are_not_duplicates():
    items = dedupe([ev("https://a.com/1", "Railway project launched in Maharashtra", "Officials said the project will create jobs."),
                    ev("https://b.com/2", "Power ministry denies free electricity claim", "A spokesperson denied the reports on Tuesday.")])
    assert all(i.duplicate_of is None for i in items)


def test_factchecks_are_not_compared_with_news():
    t = "Free electricity for every household from January 2027"
    items = dedupe([ev("https://a.com/1", t, t), ev("https://f.com/1", t, t, kind="FACT_CHECK")])
    assert all(i.duplicate_of is None for i in items)
