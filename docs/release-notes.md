# Veritas AI initial release

This release introduces a local application for reviewing checkable news claims with source evidence.

## Included

- Claim extraction from text, public URLs and images when OCR is available.
- Live Tavily search and optional Google Fact Check Tools lookup. Without Google, Tavily can discover reviews from selected publishers.
- Source assessments, evidence graphs, source grouping, timelines and reports.
- Saved claims, analyst reviews, alerts and opt-in monitoring.
- Docker Compose setup and a fictional demo mode without API keys.

## Known limits

Evidence assessments depend on retrieved text and source coverage. Fact-check discovery through Tavily does not supply structured ratings. Local language models and classifiers require separate configuration. The prototype has not been validated as a definitive detector of false news. See [evaluation notes](phase5-evaluation.md).

## Run locally

Follow the [quick start](../README.md#quick-start) and [demo guide](demo-guide.md).
