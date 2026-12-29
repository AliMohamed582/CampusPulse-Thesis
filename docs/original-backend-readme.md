# PostgreSQL RAG backend

This is the separate PostgreSQL/pgvector service implemented in `app.main`.
It is not the lightweight snapshot API used by the Streamlit dashboard.

## Local setup

Install the package dependencies from the repository root:

```powershell
pip install -e ".[test,nlp,research]"
Copy-Item .env.example .env
```

Edit `.env` locally and provide a unique `POSTGRES_PASSWORD`, a distinct
`API_KEY`, and `ADMIN_KEY`. Generate secrets locally; do not put real values in
source files or share the populated `.env`. Leave live collection disabled
unless the separate source approval and deployment requirements have been met.

With Docker Engine running:

```powershell
docker compose up --build -d api
```

Compose starts PostgreSQL, runs the migration service, then starts the API.
The browser/API dashboard is at `http://127.0.0.1:8000`, and OpenAPI
documentation is at `http://127.0.0.1:8000/docs`. The service is configured for
loopback access; do not expose it publicly without authentication, TLS, and
deployment hardening.

For local Python execution, configure PostgreSQL connection variables in the
process environment, apply migrations with `python -m app.migrate`, then run
`uvicorn app.main:app --host 127.0.0.1 --port 8000`.

The synthetic fixture referenced by `python -m app.seed` is not distributed in
this privacy-safe copy. Do not run the seed command unless an authorized,
reviewed fixture has been supplied separately.

## Configuration and live operation

The PostgreSQL service uses `app/settings.py`, `app/db.py`, the numbered SQL
migrations, and disabled-by-default source contracts in `config/`. `compose.live.yaml`
adds the optional local embedding model, indexer, and scheduler. Live collection
requires approved source URLs and actor contracts, valid credentials, a privacy
review workflow, and an operational deployment. Follow
[live deployment and validation](12-live-deployment.md); source visibility
alone is not authorization.

## Testing

The scripts in `tests/` are smoke tests, not a self-contained unit suite. They
require a prepared authorized snapshot and, for PostgreSQL checks, a disposable
PostgreSQL/pgvector database. Never point them at production or include their
data, logs, or generated results in a commit. See the top-level README for
their prerequisites.
