# VERITAS AI architecture

Current pipeline: input -> claim extraction -> evidence retrieval -> sentence similarity + NLI/fact-check matching -> independent-source aggregation -> explainable verification report.

Principle: Claim -> retrieve evidence -> assess source text -> explain. The current verdict is not produced by a trained ML classifier.

## Provider interfaces (backend/app/services/*)
SearchProvider and FactCheckProvider have demo and live implementations as configured. Provider failures are exposed as explicit unavailable states; no synthetic results are substituted in LIVE mode. Evidence analysis uses transparent lexical similarity/NLI by default and can use trained models from configured local directories.

## Current capabilities and future work
- Implemented: claim extraction, web evidence retrieval, source-level stance assessment, claim-level aggregation, source-independence grouping, temporal policy, fact-check matching, explainable JSON/Markdown reports, demo/live mode, and database-backed claim/retrieval history.
- Implemented in Phase 5: evidence graphs, timelines, narrative clusters, near-copy detection, conflict flags, skeptic review notes, persisted analyst decisions, reviewer task queues and alert history, and opt-in scheduled monitoring of saved claims while the backend is online. These signals do not alter Phase 4 verdicts. See [Phase 5 integration](phase5-integration.md) and [evaluation notes](phase5-evaluation.md).
- Limitations and future work: the optional trained NLI model can be fine-tuned and temperature-calibrated on FEVER-NLI, a Wikipedia-derived benchmark; this does not establish news-domain performance, for which representative labeled news examples and external validation remain necessary. Broaden publisher-specific selectors beyond BBC, Reuters, AP, The Guardian, and The New York Times and maintain them as sites change. OCR is bundled in the optional Docker backend, while native Windows runs still require Tesseract installed on the host. Article extraction also uses Schema.org Article JSON-LD, optional Trafilatura, and a safe built-in fallback. Analyst LLM assistance is available through a loopback-only OpenAI-compatible local service; cloud provider integration is intentionally not included.

## API keys
LIVE search requires a Tavily Search API key (`SEARCH_API_KEY`). Google Fact Check Tools is optional. Without `FACTCHECK_API_KEY`, Tavily searches selected fact-check publishers for reviews and supplies discovery results without structured ratings. No LLM or ML model key is needed for evidence assessment. Local LLM review uses `LLM_PROVIDER=local`, `LLM_MODEL`, and an OpenAI-compatible service bound to loopback; the review does not change verdicts. DEMO mode uses the labelled local corpus without provider keys.

## Implementation status
For this submission, Phases 1–5 are implemented within the limits documented above. The archive's standalone reviewer server remains disabled; task assignment and resolution use the application's persistent queue API, and scheduled monitoring uses the application's database-backed opt-in watchlist.
## Phase 2: claim intelligence pipeline (implemented)
`backend/app/services/claim_detection/`: `text.py` (normalize + sentence split) -> `extractors.py` (dates, amounts,
numbers, locations, entities) -> `detector.py` (checkability, claim type, importance) -> `decomposer.py` (clauses,
attribution, derived facets) -> `normalizer.py` (canonical form) -> `service.py` (orchestration).
Persistence: `articles`, `analysis_runs`, `claims`, `claim_entities` (Alembic revision 0001).

Method notes (rule-based, no trained model):
- Checkability = 0.10 base + 0.20 named actor/place + 0.20 figures/dates + 0.25 factual verb + 0.15 length 6-60 words,
  minus penalties: opinion 0.35, question 0.40, speculation 0.15, first person 0.25, exclamation 0.15, under 4 words 0.30.
  Clamped to [0,1]; a sentence is a claim at >= 0.50. Every claim returns the signals behind its score.
- Importance is an ordering aid (checkability, specificity, prominence, topic), not a truth or harm score.
- Derived claims (CORE/FACET) use templated wording and are labelled. Nothing is inferred beyond the sentence.
- Attribution ("Officials said that X"): X is the claim; the attribution is stored alongside it.
- Limits: English only; the gazetteer covers India plus major countries and cities; entity typing is heuristic
  (unknown capitalized phrases are PROPER_NOUN, never guessed as people); the optional classifier only runs when a local model is configured.

## Phase 3: evidence retrieval (implemented)
`services/search` (SearchProvider, MockSearchProvider, TavilySearchProvider), `services/factcheck`
(FactCheckProvider, Mock, Google Fact Check Tools), `services/evidence` (queries -> normalize -> dedup -> service),
`services/providers.py` (wiring), `api/evidence.py`. Tables: `sources`, `retrieval_runs`, `evidence` (migration 0002).

- URL analysis: the Analyze page can fetch a user-supplied public HTTP(S) HTML/plain-text page to extract claims. Private/local addresses, nonstandard ports, oversized responses, and non-article content types are rejected. Evidence cards also let an analyst explicitly fetch a selected public source body; the extracted text is cached on that evidence row and used in subsequent Phase 4/5 analysis. Fetching is user-triggered, capped at 4 MB downloaded and 200,000 extracted characters, and unavailable for demo or URL-less sources.
- Image analysis: PNG/JPEG/WebP screenshots can be processed by local Tesseract OCR. The optional Docker backend bundles English Tesseract; native Windows/Python runs require the engine and Python bindings on the host. Upload size and pixel dimensions are capped, and images are not persisted.
- DEMO mode: a fixed fictional corpus (`app/data/demo_evidence.json`). Every item is flagged `is_demo`, has no URL, and is
  labelled "DEMO DATA – NOT LIVE EVIDENCE". The mock only does lexical overlap matching and never generates text.
- LIVE mode (DEMO_MODE=false + Tavily `SEARCH_API_KEY`): real providers only. A failure becomes an explicit state
  (AUTH, QUOTA_EXCEEDED, TIMEOUT, UNAVAILABLE, BAD_RESPONSE, NOT_CONFIGURED) stored on the retrieval run; there is no fallback to demo data.
  Run status: COMPLETED (everything worked), PARTIAL (some searches or the fact-check lookup failed), FAILED (nothing succeeded).
  After a QUOTA_EXCEEDED/AUTH error the remaining searches are skipped instead of repeated.
- Queries per claim: 2 SUPPORT (claim wording, key terms), 3 SKEPTIC (key terms + "false" / "fact check" / "denied clarification"),
  1 OFFICIAL (`site:gov.in`, only for Indian government/economic topics), plus one fact-check database lookup.
- A result's `retrieved_via` records which query surfaced it and never determines stance. Search retrieval initially uses provider snippets; a user can then explicitly fetch and cache readable text for selected linked sources. Phase 4 uses sentence-level
  cosine similarity and NLI (details below), or a matched structured fact-check rating. Fictional demo sources are
  excluded from verdict aggregation. Assessments are computed from saved retrieval rows when requested; evidence records
  remain unchanged. Similarity is a relevance gate, never truth confidence.
- Normalization: tracking parameters, `www.` and fragments stripped from URLs; non-http(s) URLs dropped. Domain category
  (GOVERNMENT / SOCIAL / FACT_CHECKER / UNKNOWN) and a coarse source type (PRIMARY / SECONDARY / USER_GENERATED / UNKNOWN)
  with the stated basis. Publication date comes from the provider, else the URL path, else the text (labelled "inferred");
  relative ages ("2 days ago") and year-only mentions are ignored; future dates from URL/text are rejected.
- Dedup: same page found by several queries is merged. Near-copies (title Jaccard >= 0.85 or snippet >= 0.80) are kept but
  flagged POSSIBLE_DUPLICATE with a pointer to the earlier item. Phase 4 additionally groups by publisher, citations, and
  near-duplicate text before aggregation.
- Provider adapters have automated tests using mocked HTTP responses. Live availability depends on provider configuration, quotas, and connectivity.

## Phase 4: explainable evidence analysis (implemented)

Retrieved title/snippet content, or a user-fetched cached article body, is split into sentence candidates and compared with the claim using cosine similarity. The default is TF-IDF over normalized content tokens; an explicitly configured local sentence-transformer directory enables dense embedding cosine. Relevant candidates are classified with a transparent lexical NLI formula by default; a local Hugging Face NLI model can be enabled with local model files. Both backends and their outputs are named in every report. The lexical NLI fallback is a heuristic, not a trained model or calibrated probability.

Each item receives SUPPORTS, REFUTES, NEUTRAL, or IRRELEVANT; question-only titles and fictional demo items cannot support a verdict. Structured fact-check records are matched by claim similarity and only exact configured ratings are mapped. Temporal weights use t = 2^(-age/half-life), with static claims receiving weight 1, slow claims a 365-day half-life, fast claims a 30-day half-life, and undated time-sensitive evidence excluded. These are explicit policies shown in the report.

Same-publisher, cited, or near-duplicate evidence is grouped. Each group contributes at most its maximum temporal weight; group stance probabilities are weighted means. Support/refute/neutral masses feed a Jeffreys-prior Beta posterior; the report prints the calculation, threshold, evidence IDs, exact excerpts, links, groups, excluded items, warnings, and leave-one-group-out stability. Confidence is emitted only when the decision rule reaches its threshold, and is labelled as a posterior under the stated model rather than a calibrated real-world truth probability. No retrieved record is modified; report endpoints calculate from saved retrieval data at request time.

Limitations: source text is limited to provider titles/snippets until an analyst explicitly fetches an individual linked page. Publisher-specific extraction currently covers BBC, Reuters, AP, The Guardian, and The New York Times; other sites use Schema.org JSON-LD, optional Trafilatura, and a generic fallback. Selectors may need maintenance after redesigns. Independence cannot find uncited paraphrases of a shared source; lexical fallback misses semantic paraphrases. The app can load an explicitly configured local text classifier for triage. `ml/train_fever_nli.py` provides optional NLI fine-tuning and calibration; its generated model is not bundled, and FEVER is a Wikipedia-domain benchmark rather than news-domain validation.
