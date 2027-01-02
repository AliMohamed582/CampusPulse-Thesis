# CampusPulse Thesis Project

CampusPulse is a bilingual (Arabic/English) research project for preparing and
analyzing university social-media discussions. It includes data-cleaning and
classification workflows, a Streamlit analytics dashboard, and two FastAPI
retrieval paths: a local snapshot API and a PostgreSQL/pgvector backend.

The repository contains project code and methodology, not Facebook source data
or a prepared corpus. The analyses are descriptive: social-media discussion
does not establish who saw a post, enrollment outcomes, or causal effects.
Pattern-based redaction is not a guarantee of anonymity.

## Components

- **Analysis notebooks:** Facebook data cleaning; post topic classification;
  comment topic classification; comment sentiment analysis; comment clustering.
- **Preparation scripts:** `process_facebook_datasets.py` cleans authorized raw
  exports; `prepare.py` joins approved classification/sentiment results and
  source metadata into the dashboard snapshot.
- **Dashboard:** `app.py` and `core.py` implement the Streamlit analytics,
  response-planning interface, and the **Ask the evidence (RAG)** page. The
  assistant uses the local snapshot API and displays numbered source/date
  citations without source excerpts or record identifiers.
- **Snapshot RAG:** `app.snapshot_api` provides a local, no-database extractive
  evidence API used by the dashboard. Lexical retrieval works without model
  downloads. Hybrid retrieval and optional local drafts use separately
  downloaded GGUF models.
- **PostgreSQL RAG backend:** `app.main` provides the separate PostgreSQL +
  pgvector API, with ingestion, privacy review, hybrid retrieval, and
  operational/live-collection modules.

## Project structure

```text
app/                 FastAPI services, retrieval, ingestion, local models, static UI
config/              Disabled source definitions and example contracts
data/                Privacy and data-handling notes; no research data
docs/                Architecture, collection, NLP/RAG, and deployment notes
migrations/          PostgreSQL schema migrations
notebooks/           Five data preparation and analysis notebooks
tests/               Snapshot, hybrid, and PostgreSQL smoke scripts
app.py, core.py       Streamlit dashboard and analytics
prepare.py            Builds the local dashboard snapshot from authorized inputs
process_facebook_datasets.py
                     Cleans raw Facebook exports into local intermediate files
requirements-*.txt    Snapshot/dashboard and optional local-model dependencies
pyproject.toml         PostgreSQL backend dependencies and optional extras
```

## Installation

Use Python 3.11 or newer (3.12 is a good choice). From this directory, create
and activate a virtual environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-snapshot.txt
```

The analysis notebooks install or check their additional analysis dependencies
in their setup cells. Initial package and Hugging Face model downloads require
internet access; inference runs locally. Select the same Python environment as
the VS Code Jupyter kernel. Model identifiers/revisions and analysis parameters
are recorded in the notebooks.

For the separate PostgreSQL backend, install its package and optional extras
instead (in the same or a separate virtual environment):

```powershell
pip install -e ".[test,nlp,research]"
```

## Authorized data and reproducible analysis

No raw exports, cleaned/classified tables, sentiment or cluster results, or
dashboard snapshots are included. Obtain the necessary dataset through the
researcher's approved, authorized process and keep it in a restricted local
workspace. Do not copy private data into a Git working tree for publication.
See [data handling](data/README.md), [collection notes](docs/03-collection.md),
and [NLP/RAG methodology](docs/04-nlp-rag.md).

The workflow is:

1. Place authorized `GIU_*.json` exports in a restricted local working copy.
   `process_facebook_datasets.py` reads these files from its project directory
   and generates cleaned/pilot CSV files and a processing report. These outputs
   are ignored by Git.
2. Run `notebooks/facebook_data_cleaning.ipynb`, then the post-topic,
   comment-topic, and comment-sentiment notebooks with the appropriate
   authorized input CSVs. Run comment clustering when required. The notebooks
   preserve their configured model, taxonomy, thresholds, and processing logic.
3. Provide `prepare.py` with a private folder or ZIP containing the six raw
   post/comment JSON exports, `classified_posts.csv`, and
   `sentiment_comments.csv`:

   ```powershell
   python prepare.py "C:\private\authorized-campus-data"
   ```

   This writes `campuspulse_data.csv` in the current directory. Keep that file
   local; `.gitignore` excludes it and other CSV outputs.

The comment-topic and clustering results are separate analysis outputs and are
not consumed by the dashboard preparation script. Notebook code and markdown
are preserved. The dashboard notebook retains its aggregate preparation count;
outputs that could expose record-level information were removed. No private
data is needed to read the methodology; authorized researchers can regenerate
results by supplying appropriately approved inputs.

## Run the Streamlit dashboard and snapshot RAG API

Generate the private `campuspulse_data.csv` as described above. Start the
snapshot API in one PowerShell terminal:

```powershell
Set-Location "C:\path\to\CampusPulse-Thesis-git"
$env:CAMPUSPULSE_DATA = (Resolve-Path "C:\private\authorized-campus-data\campuspulse_data.csv").Path
$env:CAMPUSPULSE_RAG_URL = "http://127.0.0.1:8765/ask"
.\.venv\Scripts\python.exe -m uvicorn app.snapshot_api:app --host 127.0.0.1 --port 8765
```

Leave the API terminal running. In a second PowerShell terminal, point the
dashboard to the same authorized snapshot and start Streamlit:

```powershell
Set-Location "C:\path\to\CampusPulse-Thesis-git"
$env:CAMPUSPULSE_DATA = (Resolve-Path "C:\private\authorized-campus-data\campuspulse_data.csv").Path
$env:CAMPUSPULSE_RAG_URL = "http://127.0.0.1:8765/ask"
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Open `http://localhost:8501` and select **Ask the evidence (RAG)** in the
sidebar. The direct page URL is `http://localhost:8501/rag_page`. Keep both
services bound to loopback; the snapshot API has no public authentication.
Use only approved data and do not expose this service to a network.

The evidence assistant inherits the selected Facebook
sources, and lets you choose a date range within the dashboard's current period.
Supported count questions are calculated across matching records; unsupported
numerical questions return an insufficient-evidence message instead of an
excerpt-based estimate. The dashboard notebook preserves its earlier source
code in `app_legacy.py` and cannot overwrite the maintained `app.py`.

Lexical retrieval is the default and needs no AI weights. Optional hybrid
retrieval and local draft generation need `pip install -r requirements-local-models.txt`
and separately obtained model files. The application verifies the pinned
model checksums in `app/bge_gguf.py` and `app/local_generation.py`.

| Use | Pinned artifact | Local setting |
|---|---|---|
| Hybrid dense retrieval | `gpustack/bge-m3-GGUF`, revision `2d48f1737679ad900d5c26c5aad5410e9c70fdca`, `bge-m3-Q4_K_M.gguf`; SHA-256 is enforced by `app/bge_gguf.py` | `BGE_GGUF_PATH` |
| Optional generated drafts | `Qwen/Qwen2.5-1.5B-Instruct-GGUF`, revision `91cad51170dc346986eccefdc2dd33a9da36ead9`, Q4_K_M GGUF; SHA-256 is enforced by `app/local_generation.py` | `CAMPUSPULSE_LOCAL_MODEL` |

After obtaining authorized model files from their model repositories, configure
the embedding path and build a private index:

```powershell
$env:BGE_GGUF_PATH = "C:\private\models\bge-m3-Q4_K_M.gguf"
$env:CAMPUSPULSE_SEMANTIC_INDEX = "C:\private\campuspulse-semantic-index.npz"
python -m app.semantic_index --output "$env:CAMPUSPULSE_SEMANTIC_INDEX"
```

Set `CAMPUSPULSE_LOCAL_MODEL` to the local Qwen file to enable optional drafts.
Model weights and the semantic index are deliberately excluded; never commit
weights or an index derived from private research records.

## Run the PostgreSQL RAG backend

The PostgreSQL service is separate from the snapshot API. Copy the environment
template, then set a unique local database password and distinct, randomly
generated `API_KEY` and `ADMIN_KEY` values in `.env`. Do not reuse real
credentials or commit `.env`.

```powershell
Copy-Item .env.example .env
# Edit .env locally and set POSTGRES_PASSWORD, API_KEY, and ADMIN_KEY.
docker compose up --build -d api
```

Compose starts PostgreSQL and applies migrations before the API. The API and
its browser dashboard are available at `http://127.0.0.1:8000`; interactive API
docs are at `/docs`. Keep this demonstration loopback-only. Live collection is
disabled by default and requires separately authorized source setup, credentials,
and operational review; see [live deployment](docs/12-live-deployment.md).

The synthetic seed fixture referenced by `app.seed` is not bundled, so do not
run that command expecting sample records. The repository does not include a
database backup or pre-populated database.

## Tests and checks

The repository provides standalone smoke scripts rather than a data-free
unit-test suite:

- `python tests/smoke_snapshot.py` requires the snapshot API and the exact
  authorized snapshot expected by that script.
- `python tests/smoke_hybrid.py` also requires the matching local semantic
  index and embedding model.
- `python tests/semantic_pg_smoke.py` requires a disposable PostgreSQL/pgvector
  database and the prepared snapshot.

Run these only in an approved local environment with disposable test services.
They exercise configured system behavior; they are not model-quality or
research-validity evaluations. Smoke-test output is limited to case status and
aggregate metadata; it does not print retrieved text excerpts. For a syntax-only
check that needs no data:

```powershell
python -m compileall -q app app.py core.py prepare.py process_facebook_datasets.py sentiment_analysis.py rag_client.py
```

## Privacy and publication

The GitHub-ready copy excludes raw Facebook data, derived CSVs, private notebook
outputs, environment files containing credentials, virtual environments,
database files/backups, temporary files, and downloaded model weights. Example
configuration contains blank secret fields. `.gitignore` is defense in depth;
review any newly added files and notebook outputs before committing. Keep
research data and generated indexes in access-controlled storage and follow the
applicable consent, authorization, and retention requirements.
