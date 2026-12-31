from __future__ import annotations

from app.services.search.base import RawResult, SearchOptions
from app.services.search.mock import load_corpus, match_entries

from .base import FactCheckProvider


class MockFactCheckProvider(FactCheckProvider):
    name = "mock-demo-factcheck"
    is_demo = True

    def search_fact_checks(self, claim_text: str, options: SearchOptions | None = None) -> list[RawResult]:
        o = options or SearchOptions()
        entries = [{**f, "title": f["claim_reviewed"], "snippet": f["claim_reviewed"]} for f in load_corpus()["fact_checks"]]
        out = []
        for e in match_entries(claim_text, entries)[: o.max_results]:
            out.append(RawResult(
                title=e["title"] if e["title"] != e["claim_reviewed"] else e["claim_reviewed"], url=None,
                snippet=f"Claim reviewed: {e['claim_reviewed']}", published_raw=e["published"],
                publisher=e["publisher"], hostname=e["domain"], result_kind="FACT_CHECK", provider=self.name,
                is_demo=True, extra={"demo_id": e["id"], "claim_reviewed": e["claim_reviewed"],
                                     "claimant": e["claimant"], "rating": e["rating"]}))
        return out
