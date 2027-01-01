# Veritas AI

Veritas AI is a final year project for reviewing news claims against retrieved evidence. It extracts claims, shows source assessments and explains supported, refuted, conflicting and inconclusive outcomes.

## Quick start

Install Docker Desktop and Node.js with npm. From the repository root in PowerShell, create the backend configuration and start the services.

```powershell
if (!(Test-Path backend/.env)) { Copy-Item .env.example backend/.env }
docker compose up --build -d
cd frontend
npm ci
npm run dev
```

Open [Veritas AI](http://localhost:5173). The API runs at [port 8000](http://127.0.0.1:8000/docs). The default configuration uses fictional demo evidence and requires no API keys. If `backend/.env` already exists, keep it and skip the copy command.

For live search, set `DEMO_MODE=false` and `SEARCH_API_KEY` in `backend/.env`, then restart the backend with `docker compose up -d --force-recreate backend` from the repository root. The search provider is Tavily. Optional Google Fact Check Tools and local model settings are described below.

## Project features

- Extract checkable claims from text, public article URLs and images with OCR.
- Retrieve web sources and discover published fact checks.
- Inspect source excerpts, stance assessments, evidence graphs and timelines.
- Review source groups, save analyst decisions and monitor selected claims.

## How it works

```text
Input → Claim extraction → Source retrieval → Evidence assessment → Review report
```

The frontend uses React and TypeScript. The API uses FastAPI and SQLAlchemy with PostgreSQL. Docker Compose runs the API and database. See [architecture](docs/architecture.md) and [evaluation limits](docs/phase5-evaluation.md).

## Limitations

Veritas AI is a research prototype. Assessments depend on source relevance, availability and the configured models. Inconclusive results require further review. The synthetic checks and optional FEVER benchmark do not establish accuracy on current news.

## Release materials

See the [demo guide](docs/demo-guide.md) for a walkthrough and [release notes](docs/release-notes.md) for the public summary.

Evidence-based claim review prototype. It extracts claims, retrieves sources, and gives a cautious source-based assessment. It does not prove that a claim is true or false.

## Run the demo (no API keys)

Requirements: Python 3.10+, Node.js, and Docker Desktop.

From the project root, start PostgreSQL:

```powershell
docker compose up -d db
```

Copy `.env.example` to `backend/.env` once if that file does not exist (do not overwrite an existing environment file). Backend settings load `.env` from the backend working directory. The example defaults to `DEMO_MODE=true`; no provider keys are needed for demo mode.

In a backend terminal from the project root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Run once for a new, empty database only; do not rerun during normal startup.
alembic upgrade head
uvicorn app.main:app --reload
```

In a second terminal from the project root:

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>.

## Demo checklist

1. Open **Verify a claim** and enter: `The government will provide free electricity to every household from January 2027.`
2. Select **Analyze claim**, then **Find evidence** on the extracted claim.
3. Review the claim assessment, source-by-source stance and rationale, and the query details.
4. Notice the **DEMO DATA** labels. The built-in corpus is fictional, has no source links, and is excluded from claim-level verdict counts. Its claim assessment should be **Inconclusive**.
5. Open **Settings** to confirm the current data mode and provider status.

## Assess real claims

Live retrieval requires `DEMO_MODE=false` and a Tavily Search API key in `SEARCH_API_KEY`. Fact-check lookup uses Google Fact Check Tools when `FACTCHECK_API_KEY` is supplied. Otherwise, Tavily searches a fixed list of established fact-check publishers and labels those pages as discovery results; that search does not provide structured ClaimReview ratings. Search uses source titles and snippets plus structured fact-check ratings when available; it never infers stance from the search query. On an Evidence card, **Fetch full article text** explicitly retrieves and caches one linked public page, then the next assessment can use its extracted text. The Analyze page's URL tab separately extracts claims from a user-supplied public article. Private/local network addresses are blocked. Similarity is a relevance gate, not truth confidence. Short, question-only, or ambiguous excerpts remain neutral/irrelevant. Without locally configured model directories, claim extraction and NLI use rules and transparent text heuristics; see the explainable report and review linked sources before relying on a verdict.

The Image tab accepts PNG, JPEG, and WebP screenshots up to 8 MB. It requires the Tesseract OCR engine on the backend host; install `pytesseract` and Pillow from `backend/requirements.txt`, install the Tesseract executable separately, and set `TESSERACT_CMD` in `backend/.env` only if it is not on `PATH`.

To run the backend with Tesseract bundled in a Linux container, copy `.env.example` to `backend/.env`, then run from the project root:

```powershell
docker compose up --build -d
```

This starts PostgreSQL and the backend on `127.0.0.1:8000`, applies database migrations at backend startup, and includes the English Tesseract engine plus the optional article extractor. Start the frontend separately with `cd frontend; npm run dev`, then open <http://localhost:5173>. To view backend startup and migration logs, run `docker compose logs -f backend`.

For improved main-content extraction from fetched HTML pages, optionally install `backend/requirements-article.txt`. The extractor compares the article container and Schema.org `Article` JSON-LD for BBC, Reuters, AP, The Guardian, and The New York Times, then falls back to Trafilatura and the built-in safe HTML extractor. Publisher templates may change; the general extraction paths provide fallbacks.

Optional local text-classifier inference is available when `ML_MODEL_PATH` points to a local Hugging Face sequence-classification model directory. Install `backend/requirements-models.txt` first. Model loading is local-only and never downloads weights. The model's score is for text triage only; it is not a truth probability and does not affect the evidence verdict.

### Train the optional NLI model

An optional CPU-capable training pipeline fine-tunes Google's Apache-2.0 BERT-Tiny on the FEVER-NLI conversion and fits temperature on a claim-separated calibration portion of its labeled dev split. FEVER is Wikipedia-derived, so these benchmark results do not establish accuracy on current news. The script evaluates a separate held-out dev portion, writes a training manifest and calibration file, and can produce a ready-to-configure local model directory. This step downloads public model and data files and may take a long time on CPU. On a machine with enough free disk and internet access:

```powershell
python -m venv .venv-training
.\.venv-training\Scripts\Activate.ps1
pip install -r ml/requirements-training.txt
python ml/train_fever_nli.py
```

For native backend use, install `backend/requirements-models.txt` into the backend's Python environment, then set `NLI_MODEL_PATH` in `backend/.env` to the generated absolute path (default `ml/models/fever-nli-bert-tiny`) and restart the API. The app applies the generated temperature calibration automatically. The default Docker image stays small and does not include PyTorch/Transformers. FEVER licensing/attribution terms are at <https://fever.ai/download/fever/license.html>; cite Thorne et al., 2018. Dataset conversion source: <https://huggingface.co/datasets/pietrolesci/nli_fever>. Base model card and license: <https://huggingface.co/google/bert_uncased_L-2-H-128_A-2>.

Optional analyst assistance is available through a loopback-only OpenAI-compatible local LLM. Set `LLM_PROVIDER=local`, `LLM_MODEL` to the model ID, and `LLM_BASE_URL` to a local service such as `http://127.0.0.1:1234/v1`. On an Evidence page, use **Ask local AI to review evidence**. Only up to 12 non-demo excerpts (capped at 1,800 characters each) are sent to that loopback service. The generated notes are advisory and never modify or persist as a verdict. Cloud LLM providers are not wired into this feature.

The keys belong in the backend `.env` file and are never returned to the frontend. Do not commit that file.

The optional LLM assistant and ML text classifier remain disabled unless you configure a loopback LLM service or provide a compatible local classifier model. They are not required to run the demo or retrieve current web evidence. The FEVER-trained NLI weights are generated locally by the training instructions above and are intentionally not bundled in the repository.

## Checks

From the project root, the assessment unit tests use the isolated temporary SQLite database created by the test fixture. Leave `TEST_DATABASE_URL` unset; do not point it at a database containing user data.

```powershell
Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
python -B -m pytest -p no:cacheprovider -q tests/backend/test_phase5_evaluation.py tests/backend/test_nli_phase4.py tests/backend/test_evidence_assessment.py tests/backend/test_verdict_evaluation.py
```

Frontend checks:

```powershell
cd frontend
npm test
npm run build
```


## Phase 5: evaluation and submission readiness

Phase 5 adds evidence graphs, timelines, narrative clusters, copy detection, source-independence analysis, conflicts, skeptic review, alerts, watchlists, reviewer queues, and optional feed monitoring. The report, graph, source intelligence, claim history, narrative, alert, analyst, and monitoring pages use saved claims and retrievals. The analyst dashboard stores human review decisions and can synchronize generated skeptic tasks to a persistent reviewer queue (migration `0008_persistent_review_queue`); the Alerts page can persist and acknowledge alert history; and the monitoring page provides a persistent opt-in daily watchlist that checks while the backend is running. Apply migrations with `alembic upgrade head` after updating. The archive's standalone HTTP reviewer server remains disabled; reviewer actions use the application API. The offline synthetic conformance suite checks rules on six artificial cases; it is not a measure of real-world fact-checking accuracy. See `docs/phase5-evaluation.md` and `docs/phase5-integration.md` for limits and operation.
