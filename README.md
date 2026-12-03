# Hugging Face AI Models Analytics & ELT Pipeline

An end-to-end, production-ready ELT (Extract, Load, Transform) data engineering pipeline and asynchronous REST API that extracts, tracks, models, and serves analytical metrics for 3.2M+ machine learning models hosted on the Hugging Face Hub.

The architecture extracts repository metadata from the Hugging Face API using streaming generators, stages it directly into PostgreSQL via high-throughput binary protocols (`COPY`), tracks metric evolution using dbt Slowly Changing Dimensions (SCD Type 2), materializes analytical star schemas and marts, orchestrates execution graphs using Dagster Software-Defined Assets, and serves consumers via an asynchronous FastAPI microservice (with a zero-dependency static HTML/CSS/JS dashboard preview included in `all_in_one_web/`).

---

## Analytics Dashboard (Power BI)

An interactive Power BI report built directly on top of the dbt analytical marts (`mart_author_leaderboard`, `mart_pipeline_overview`, `mart_license_distribution`, `mart_tag_popularity`, and `fct_model_metrics`), showcasing ecosystem scale, multi-year download trends (2022–2026), author rankings, and market share breakdowns across tags, pipelines, and licenses:

![Hugging Face AI Models Power BI Dashboard](assets/powerbi_dashboard.jpg)

---

## Quickstart & Installation

### 1. Prerequisites
* [Docker Engine](https://docs.docker.com/engine/install/) ($\ge 24.0$) and [Docker Compose](https://docs.docker.com/compose/) ($\ge 2.20$).
* A Hugging Face User Access Token (read access).

### 2. Environment Configuration & dbt Profile Setup
Clone the repository and set up the local configuration files:

```bash
git clone https://github.com/EnesAytekintr/all_in_one.git
cd all_in_one

# 1. Instantiate the root environment variables
cp .env.example .env

# 2. Instantiate the dbt connection profile
cp all_in_one_dbt/hf_models/profiles_example.yml all_in_one_dbt/hf_models/profiles.yml
```

Ensure your root `.env` contains the required keys:

```env
# PostgreSQL Credentials
DB_USER=postgres
DB_PASSWORD=postgres
DB_NAME=hf_models_db
DB_HOST=localhost
DB_PORT=5432

# Service Ports (Host Mappings)
API_PORT=8000
DAGSTER_PORT=3000

# Ingestion Settings
TOKEN=hf_your_actual_token_here
LIMIT=100000
CSV_PATH=/app/all_in_one_data_extracting/model_data/model.csv

# Application Settings
IS_DEBUG=False
```

> **Note on Container Networking:** When running through Docker Compose, internal service communication automatically targets the `db` service container on internal port `5432`. Host ports (`DB_PORT`, `DAGSTER_PORT`, `API_PORT`) can be customized in `.env` to avoid local port conflicts while external database viewers (DBeaver, pgAdmin, etc.) connect via `localhost:${DB_PORT}`.

### 3. Build & Run via Docker Compose
Start all containers in detached mode:

```bash
docker compose up --build -d
```

Verify service status and health checks:

```bash
docker compose ps
```

| Service | Container Name | Port Mapping | Status Check |
| :--- | :--- | :--- | :--- |
| **Database** | `hf_postgres_db` | `${DB_PORT:-5432}:5432` | `pg_isready` healthcheck |
| **Orchestrator** | `hf_dagster_service` | `${DAGSTER_PORT:-3000}:3000` | UI accessible at `localhost:3000` |
| **API** | `hf_fastapi_service` | `${API_PORT:-8000}:8000` | Docs accessible at `localhost:8000/docs` |

---

## Running the Pipeline

### 1. End-to-End Execution via Dagster UI
1. Navigate to `http://localhost:3000`.
2. Trigger the full pipeline by clicking **Materialize all** or launching `all_pipeline_job`.
3. The orchestrator triggers:
   * `raw_models` runs `model_extracting.py` to extract metadata and stream rows into `model.csv`.
   * `hf_models_ingestion` executes a `TRUNCATE` and binary `COPY` into `raw.models_raw`.
   * `dbt build` executes snapshots, staging/intermediate models, incremental facts, dimensions, and analytical marts.
4. The scheduled job (`weekly_schedule`) is configured to run every Saturday at 00:00 UTC and is disabled by default.

### 2. Manual CLI Extraction (Optional)
To execute the extraction script manually inside the orchestrator container:

```bash
docker compose exec orchestrator python /app/all_in_one_data_extracting/model_extracting.py
```

---

## Architecture Overview

```text
       ┌────────────────────────┐
       │   Hugging Face Hub     │  (Streaming extraction using generator pattern & expand fields)
       │       REST API         │
       └───────────┬────────────┘
                   │
                   │ all_in_one_data_extracting/model_extracting.py
                   ▼
       ┌────────────────────────┐
       │    model_data/         │  (Chunked row-by-row streaming, flat RAM footprint < 100MB)
       │       model.csv        │
       └───────────┬────────────┘
                   │
                   │ all_in_one_orchestration/assets.py
                   ▼ (psycopg2 COPY raw.models_raw FROM STDIN)
       ┌────────────────────────┐
       │   PostgreSQL (Raw)     │  raw.models_raw (Staged raw repository metadata)
       └───────────┬────────────┘
                   │
                   ▼
       ┌────────────────────────┐
       │      dbt Core          │
       │ ┌────────────────────┐ │
       │ │  SCD 2 Snapshots   │ │  snapshots/scd_hf_models_snapshot.sql (Timestamp strategy)
       │ ├────────────────────┤ │
       │ │  Staging Layer     │ │  models/staging/stg_models.sql (Deduplication, normalization)
       │ ├────────────────────┤ │
       │ │  Intermediate      │ │  int_model_tags, int_model_language, int_model_dataset
       │ ├────────────────────┤ │
       │ │  Dimensions & Fact │ │  dim_author_v1 (Unique entities), fct_model_metrics_v1 (Incremental)
       │ ├────────────────────┤ │
       │ │  Analytical Marts  │ │  mart_author_leaderboard, mart_pipeline_overview,
       │ │                    │ │  mart_tag_popularity, mart_license_distribution
       │ └────────────────────┘ │
       └───────────┬────────────┘
                   │
         ┌─────────┴─────────┐
         ▼                   ▼
┌──────────────────┐ ┌───────────────────┐
│   FastAPI API    │ │  Dagster Engine   │
│   (Port 8000)    │ │   (Port 3000)     │
│  - Asyncpg / ORM │ │ - End-to-end DAG  │
│  - Dynamic dbt   │ │ - Weekly Schedule │
│    YAML version  │ │   (Sat 00:00 UTC) │
│    discovery     │ │ - Asset lineage   │
│  - Rate Limiting │ │   telemetry       │
└────────┬─────────┘ └───────────────────┘
         │ (Optional JSON consumer / matching response schemas)
         ▼
┌──────────────────┐
│ Static Web UI    │
│ (all_in_one_web) │
│  - Zero-dep      │
│    HTML/CSS/JS   │
│  - Static sample │
└──────────────────┘
```

---

## Multi-Agent Architecture & Workflows (`.agent/` & `AGENT.md`)

Because this repository spans distinct engineering layers (Data Extraction/Dagster, dbt Modeling, FastAPI, and Web Frontend), it ships with a ready-to-use multi-agent governance and workflow system so open-source contributors and AI coding agents can safely extend the codebase with strict context isolation and zero schema drift.

* **Root Constitution ([AGENT.md](AGENT.md)):** Defines global rules, directory ownership, cross-layer data flow (`Extracting -> Dagster <-> dbt -> API -> Web`), verification standards, and repository conventions applied across every task.
* **Orchestration ([.agent/orchestration/orchestration.md](.agent/orchestration/orchestration.md)):** The central coordinator protocol. It exists so a single session never muddles concerns across layers — the Orchestrator plans work, checks upstream-to-downstream dependencies, delegates implementation to domain workers (sequentially by default, or concurrently in isolated git worktrees when contracts are locked), runs a Security Gate before integrating edits, and verifies builds end-to-end without editing production code directly.
* **Cross-Layer Gateways ([.agent/gateways/](.agent/gateways/) & [sync_gateways.py](.agent/scripts/sync_gateways.py)):** Live, compact schema and API contracts sitting between adjacent layers (`pipeline_dbt`, `dbt_orchestration`, `dbt_api`, `api_web`). They exist so a downstream worker never has to scan an upstream codebase to discover endpoints, field types, or constraints. Instead of brittle manual docs, `.agent/scripts/sync_gateways.py` deterministically parses the actual source files (CSV headers, dbt YAML/SQL, Dagster assets, FastAPI routes/Pydantic schemas) and generates compact signature files (~69% fewer tokens, zero drift). Gateways are strictly read by workers, never by the Orchestrator or code reviewer.
* **Change & Decision Log ([.agent/orchestration/EXPLANATION.md](.agent/orchestration/EXPLANATION.md)):** A concise chronological log recording non-trivial platform changes and their technical rationale. It exists so maintainers and contributors can immediately see what changed across core layers and why, without reconstructing intent from raw commit diffs.
* **Specialist Workers & Deployment Checklist ([.agent/workers/](.agent/workers/)):** Scoped rulebooks that restrict each agent to its own folder and verification pipeline:
  * `api_worker.md` — FastAPI routers, Pydantic schemas, SQLAlchemy models, async tests (`all_in_one_api/`).
  * `web_worker.md` — Frontend architecture, UI conventions, and API integration rules (`all_in_one_web/`).
  * `dbt_worker.md` — Snapshots, staging/intermediate/fact/mart SQL and YAML contracts (`all_in_one_dbt/`).
  * `orchestration_worker.md` — Extraction script, Dagster assets, schedules, and Compose wiring (`all_in_one_data_extracting/`, `all_in_one_orchestration/`).
  * `review_worker.md` — Read-only deep code & security auditor invoked **only on explicit user request**, producing structured reports under `reports/`.
  * `DEPLOY.md` — Living production hardening checklist tracking dev-only relaxations (such as CORS or proxy headers) that must be locked down before public deployment.
* **Audit Reports ([reports/README.md](reports/README.md)):** Documents the standardized severity and formatting rubric used by `review_worker`. Only `reports/README.md` is tracked in git; generated `reports/REV-*_review.md` audit files remain gitignored locally.

---

## Tech Stack & Core Decisions

| Layer | Technology | Key Architectural Decisions |
| :--- | :--- | :--- |
| **Ingestion** | Python 3.12, `huggingface_hub` | Streaming generator avoiding OOM; lightweight `expand` parameter lists avoiding full model-card downloads; single-pass direct CSV streaming. |
| **Data Staging** | PostgreSQL 16 Alpine, `psycopg2` | Ingestion via `COPY ... FROM STDIN WITH (FORMAT csv, HEADER true)` inside orchestrator assets. |
| **Data Warehouse** | PostgreSQL 16 Alpine | Relational storage hosting schemas: `raw`, `snapshots`, and `dev` (staging, intermediate, dimensions, facts, marts). |
| **Transformation** | dbt-core 1.12, `dbt-postgres` | SCD Type 2 snapshotting; surrogate keys via `dbt_utils`; bridge tables for unnested tags/languages/datasets; incremental materialization on fact tables. |
| **Orchestration** | Dagster, `dagster-dbt` | Software-Defined Assets (SDA) unifying Python ingestion and dbt compilation into a single directed acyclic graph. |
| **Serving Layer** | FastAPI, SQLAlchemy 2.0, `asyncpg` | Asynchronous database driver; dynamic table name resolution via dbt YAML parsing; centralized SlowAPI rate limiting with proxy header support. |
| **Web Preview** | Static HTML, CSS, Vanilla JS | Lightweight, zero-dependency static prototype (`all_in_one_web/`) requiring no Node.js or build step. |
| **Containerization** | Docker, Docker Compose | Fully decoupled 3-container topology (`db`, `orchestrator`, `api`) communicating over a dedicated internal bridge network (`hf_net`). |

---

## Project Directory Tree

```text
all_in_one/
├── .agent/                            # Multi-agent orchestration, workers & live gateways
│   ├── gateways/                      # Auto-synced cross-layer schema/API contracts
│   ├── orchestration/                 # Orchestrator protocol & EXPLANATION.md change log
│   ├── scripts/sync_gateways.py       # Deterministic gateway generator & drift checker
│   └── workers/                       # Domain worker specs (api, web, dbt, orch, review) & DEPLOY.md
├── all_in_one_api/                    # Asynchronous FastAPI Microservice
│   ├── routers/                       # Endpoint routers (models, author, analytics, health)
│   ├── schemas/                       # Pydantic serialization models (request/response)
│   ├── tests/                         # Pytest async test suites
│   ├── data_models.py                 # Dynamic SQLAlchemy models mapping to dbt tables
│   ├── database.py                    # Async SQLAlchemy engine & session dependency
│   ├── main.py                        # FastAPI entrypoint, CORS & rate limit wiring
│   ├── rate_limit.py                  # Shared SlowAPI limiter instance
│   ├── utils.py                       # Shared query helpers (LIKE escaping)
│   ├── Dockerfile                     # API image specification
│   └── requirements.txt               # API dependencies
├── all_in_one_data_extracting/        # Ingestion & Streaming Module
│   ├── model_data/                    # Directory for generated CSV dumps
│   │   └── model.csv
│   └── model_extracting.py            # Generator-based metadata extractor
├── all_in_one_dbt/                    # dbt Dimensional Modeling Project
│   └── hf_models/                     # Core dbt workspace
│       ├── models/                    # Staging, intermediate, dimensions, facts, marts
│       ├── snapshots/                 # SCD Type 2 snapshots
│       ├── dbt_project.yml            # Model configurations, materializations, tags
│       ├── profiles.yml               # Container database connection profile
│       ├── profiles_example.yml       # Local template profile
│       └── README.md                  # Transformation & star schema documentation
├── all_in_one_orchestration/          # Dagster Orchestration Platform
│   ├── all_in_one_orchestration/      # Dagster module
│   │   ├── assets.py                  # Upstream raw extraction, ingestion & dbt assets
│   │   ├── definitions.py             # Dagster Definitions, jobs, and weekly schedule
│   │   └── project.py                 # Dagster dbt project binding
│   ├── Dockerfile                     # Orchestrator image specification
│   └── requirements.txt               # Data engineering & orchestration dependencies
├── all_in_one_web/                    # Static Web Dashboard Prototype (Zero-dependency)
│   ├── index.html                     # Single-page analytical dashboard markup
│   ├── styles.css                     # Dark/light responsive styling
│   ├── data.js                        # Sample snapshot matching FastAPI response schemas
│   └── app.js                         # Client-side filtering, sorting, and model detail drawer
├── assets/                            # Documentation visuals (Power BI dashboard preview)
├── reports/                           # Review report rubric (README.md tracked; REV-* ignored)
├── .env.example                       # Environment configuration template
├── .gitattributes                     # Line-ending normalization
├── .gitignore
├── AGENT.md                           # Global multi-agent constitution & rules
├── DECISIONS.md                       # Comprehensive Architecture Decision Records (ADR)
├── docker-compose.yml                 # Multi-service container orchestration
└── README.md                          # Main project documentation
```

---

## API Reference & Endpoints

Interactive OpenAPI documentation is available at `http://localhost:8000/docs`.

### Endpoint Overview

| Method | Endpoint | Description | Query / Path Parameters |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health/` | Health check & database connection validation | None |
| `GET` | `/api/v1/models/` | Paginated, searchable & sortable current models list | `search`*, `pipeline_tag`, `library_name`, `license`, `gated_status`, `sort_by`*, `limit`, `offset` |
| `GET` | `/api/v1/models/top/downloads` | Models ordered by total downloads | `limit`, `offset` |
| `GET` | `/api/v1/models/top/likes` | Models ordered by total likes | `limit`, `offset` |
| `GET` | `/api/v1/models/history/{model_id}`\* | Chronological SCD Type 2 version history for a model | `model_id` (path), `limit` (`1..500`) |
| `GET` | `/api/v1/models/metadata/{model_id}`\* | Normalized tags, languages & datasets for a model | `model_id` (path) |
| `GET` | `/api/v1/models/{model_id}` | Current metrics snapshot for a single model | `model_id` (path) |
| `GET` | `/api/v1/authors/leaderboard` | Searchable & sortable author metrics and rankings | `search`*, `sort_by`*, `limit`, `offset` |
| `GET` | `/api/v1/authors/{author}/models` | All current models published by an author | `author` (path), `limit`, `offset` |
| `GET` | `/api/v1/analytics/summary` | Global KPI summary (models, downloads, active authors) | None |
| `GET` | `/api/v1/analytics/pipelines` | Task market share & dominant libraries | `limit`, `offset` |
| `GET` | `/api/v1/analytics/licenses` | Open-source vs. gated license distribution | `limit`, `offset` |
| `GET` | `/api/v1/analytics/tags` | Tag rankings and adoption metrics | `limit`, `offset` |

> **Note on Extended Frontend-Ready API Features (`*`):**
> In addition to the core ELT serving endpoints, this repository includes several extended API capabilities that were developed to power a separate, full-featured web application built on top of the API. Because the public repository ships only with the lightweight static prototype in `all_in_one_web/`, **none of these additions are required by the bundled static UI**, and you can safely remove them if you want a minimal API surface:
> * **Extended Endpoints:** `GET /api/v1/models/history/{model_id}` and `GET /api/v1/models/metadata/{model_id}` (in `all_in_one_api/routers/models.py`).
> * **Extended Query Parameters:** `search` and `sort_by` on `GET /api/v1/models/` (`model_id`, `downloads`, `likes`, `last_modified`) and `GET /api/v1/authors/leaderboard` (`downloads`, `likes`, `models`), along with `utils.escape_like` in `all_in_one_api/utils.py`.
> * **Extended ORM & Response Schemas:** `ModelTag`, `ModelLanguage`, and `ModelDataset` ORM models (loaded dynamically from `_int_models.yml` in `all_in_one_api/data_models.py`), `ModelMetadataResponse` (in `all_in_one_api/schemas/models.py`), and `CORSMiddleware` (in `all_in_one_api/main.py`).
> * **Corresponding Tests:** The matching async test cases for search, sorting, SCD2 history, and metadata in `all_in_one_api/tests/test_models.py` and `all_in_one_api/tests/test_author.py`.

---

## Static Web Dashboard Preview (`all_in_one_web`)

The repository includes a lightweight, zero-dependency static frontend prototype in `all_in_one_web/` (`index.html`, `styles.css`, `data.js`, `app.js`) featuring KPI summary cards, a searchable/filterable top models table with a detail drawer, pipeline & license distributions, an author leaderboard, popular semantic tags, and dark/light theme support.

To preview it locally without installing Node.js or running a separate web container:

```bash
python3 -m http.server 8080 --directory all_in_one_web
```

Then open `http://localhost:8080` in your browser (or open `all_in_one_web/index.html` directly).

> **Note on `.gitignore` for Custom Web Frontends:**
> The root [`.gitignore`](.gitignore) excludes `all_in_one_web_private/` (reserved for a separate local/private frontend) as well as frontend build directories (`all_in_one_web/node_modules/` and `all_in_one_web/dist/`). If you build a custom full-stack web application in this repository and want git to track it, remove or update the entries under `# --- Local / Private Web App & Build Artifacts ---` in [`.gitignore`](.gitignore).

---

## Local Development & Automated Tests

To run the application, test suite, or gateway drift check locally outside of Docker:

```bash
# 1. Create and activate virtual environment
python3.12 -m venv .venv
source .venv/bin/activate

# 2. Install split dependencies
pip install -r all_in_one_api/requirements.txt -r all_in_one_orchestration/requirements.txt

# 3. Run the automated API test suite
pytest all_in_one_api/tests -v

# 4. Verify cross-layer agent gateways are in sync with source code
python .agent/scripts/sync_gateways.py --check
```
