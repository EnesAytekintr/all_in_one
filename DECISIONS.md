# Architecture Decision Records (ADR): Hugging Face ELT & Analytics Pipeline

This document provides a comprehensive log of the engineering, architectural, operational, and data modeling decisions made during the design and implementation of the end-to-end Hugging Face Hub intelligence pipeline (high-volume catalog spanning millions of AI models).

---

## Table of Contents
1. [Data Ingestion & Raw Layer](#1-data-ingestion--raw-layer)
2. [Data Warehousing & Dimensional Modeling (dbt)](#2-data-warehousing--dimensional-modeling-dbt)
3. [Historical Tracking & SCD Strategy](#3-historical-tracking--scd-strategy)
4. [Backend API Architecture (FastAPI & Async Engine)](#4-backend-api-architecture-fastapi--async-engine)
5. [Orchestration & Workflow Automation (Dagster)](#5-orchestration--workflow-automation-dagster)
6. [Containerization, Networking & Infrastructure (Docker)](#6-containerization-networking--infrastructure-docker)
7. [Environment & Configuration Management](#7-environment--configuration-management)
8. [Frontend Preview & Multi-Agent Engineering Governance](#8-frontend-preview--multi-agent-engineering-governance)

---

## 1. Data Ingestion & Raw Layer

### ADR-01: Memory-Safe Streaming vs. In-Memory DataFrames
* **Status:** Accepted
* **Context:**
  The Hugging Face Hub hosts millions of models. Initial extraction attempts using Pandas (`pd.read_json`) or accumulating full repository objects in a Python list triggered massive RAM consumption (20+ GB), leading to Linux Kernel Out-Of-Memory (OOM) kills (`Killed`).
* **Decision:**
  - Adopt a streaming/generator pattern using Python's native `HfApi.list_models()` generator.
  - Stream records directly to disk row-by-row using Python's built-in `csv.DictWriter` instead of staging full model objects in memory.
  - Deduplicate extracted repository IDs with a lightweight ID set and flush file buffers (`f.flush()`) every 10,000 records to prevent buffer bloat and limit data loss during network or process interruptions.
* **Consequences:**
  - Eliminates multi-gigabyte DataFrame overhead and OOM crashes across high-volume extractions.
  - High resilience against network failures; extracted rows are incrementally persisted to disk.

### ADR-02: API Payload Optimization (`expand` vs. `cardData=True` / `full=True`)
* **Status:** Accepted
* **Context:**
  Calling `list_models(cardData=True, full=True)` forced Hugging Face's backend to parse model README markdown headers and YAML metadata across millions of repositories. This resulted in frequent timeouts, rate limits, `Invalid model-index` parsing warnings, and degraded extraction throughput.
* **Decision:**
  - Deprecate `cardData=True` and `full=True`.
  - Use explicit `expand` parameter lists requesting only required attributes: `author`, `createdAt`, `lastModified`, `downloads`, `likes`, `pipeline_tag`, `library_name`, `gated`, `private`, `tags`, `cardData`.
  - Suppress internal SDK parsing warnings via `logging.getLogger("huggingface_hub").setLevel(logging.ERROR)`.
* **Consequences:**
  - Extraction velocity increased by roughly 4x–5x.
  - Network footprint dropped drastically while gathering complete metadata needed for analytics.

### ADR-03: Single-Pass Direct CSV Streaming (Deprecating JSONL Intermediaries)
* **Status:** Accepted
* **Context:**
  Earlier pipelines generated intermediate `.jsonl` files and executed a second pass to convert them to `.csv`. This two-stage process doubled disk I/O and required substantial local disk overhead.
* **Decision:**
  - Eliminate the `.jsonl` intermediate file entirely.
  - Format incoming records on the fly and write directly to `.csv` in a single pass.
* **Consequences:**
  - Cut ingestion execution time and storage I/O requirements in half.
  - Simplified failure recovery and script maintenance.

### ADR-04: High-Performance Ingestion via PostgreSQL `COPY`
* **Status:** Accepted
* **Context:**
  Standard row-by-row SQL `INSERT` statements or ORM-driven batch inserts would take hours to load millions of records into PostgreSQL.
* **Decision:**
  - Utilize PostgreSQL's binary streaming copy command (`psycopg2.cursor.copy_expert` with `COPY ... FROM STDIN WITH (FORMAT csv, HEADER true)`).
  - Pre-validate the CSV row count (`MIN_INGESTION_ROWS`) before truncating and loading into the dedicated `raw.models_raw` staging table.
* **Consequences:**
  - Loading high-volume CSV snapshots completes within seconds.
  - Relieves database CPU, locks minimal transaction resources, and prevents empty/corrupt CSVs from wiping `raw.models_raw`.

---

## 2. Data Warehousing & Dimensional Modeling (dbt)

### ADR-05: Modern Analytics Engine & SQL Standards
* **Status:** Accepted
* **Context:**
  Transformation across millions of rows requires strict maintainability, clear DAG lineages, and performant data processing.
* **Decision:**
  - Standardize on `dbt` (data build tool) for transformations.
  - Enforce SQL formatting standards: Uppercase SQL keywords (`SELECT`, `FROM`, `WHERE`, `WITH`), snake_case column identifiers, and Common Table Expressions (CTEs) for intermediate logic.
* **Consequences:**
  - Clean visual DAG lineage inside dbt and Dagster.
  - Readability and consistency maintained across staging, intermediate, and marts layers.

### ADR-06: Materialization Strategy per Layer
* **Status:** Accepted
* **Context:**
  Balancing query latency against storage footprint across a high-volume catalog of millions of models.
* **Decision:**
  1. **Staging (`stg_models`):** Materialized as `view`. Acts as a pass-through layer for type casting, null normalization, and column standardization without storage overhead.
  2. **Intermediate (`int_model_tags`, `int_model_language`, `int_model_dataset`):** Materialized as `table`. Heavy unnesting operations (`string_to_array`, `unnest`) are pre-computed physically to prevent recurrent CPU spikes.
  3. **Fact (`fct_model_metrics`):** Materialized as `incremental`. Appends new version rows and updates expired SCD2 rows using dedicated tracking keys.
  4. **Dimensions (`dim_author`):** Materialized as `table`. Full rebuild ensures author entity keys stay aligned with staging and fact tables.
  5. **Marts (`mart_author_leaderboard`, `mart_tag_popularity`, `mart_pipeline_overview`, `mart_license_distribution`):** Materialized as physical `table`s to serve low-latency responses to BI dashboards and FastAPI endpoints.
* **Consequences:**
  - Maximum query performance for downstream consumers with balanced compute loads during dbt compilation runs.

### ADR-07: Modeling Many-to-Many Attributes (Tags, Languages & Datasets Bridge Tables)
* **Status:** Accepted
* **Context:**
  A single model contains multiple tags (e.g., `pytorch`, `llama`, `nlp`), supported languages, and training datasets, while each value spans thousands of models. Storing delimited arrays directly in fact tables degrades relational JOIN performance and violates 1NF.
* **Decision:**
  - Keep raw serialized representations inside staging for traceability.
  - Create normalized intermediate bridge models: `int_model_tags`, `int_model_language`, and `int_model_dataset`, unnesting multi-valued attributes into individual rows.
  - Generate deterministic surrogate primary keys via `dbt_utils.generate_surrogate_key(...)` enforced with both `not_null` and `unique` dbt tests.
* **Consequences:**
  - Enables granular tag popularity analysis and per-model metadata queries (tags, languages, datasets) without Cartesian product bugs in the fact table.

### ADR-08: Degenerate Dimensions in Fact Table
* **Status:** Accepted
* **Context:**
  Attributes like `pipeline_tag`, `library_name`, `license`, `base_model`, `gated_status`, and `is_private` represent low-cardinality flags or single-valued descriptors. Creating separate dimension tables (e.g., `dim_base_model`, `dim_license`) would force unnecessary relational JOINs.
* **Decision:**
  - Retain these dimensions directly inside `fct_model_metrics` as degenerate dimensions.
  - Limit dedicated dimension tables to entities exhibiting distinct lifecycle metrics (e.g., `dim_author`).
* **Consequences:**
  - Dramatically simplifies SQL queries for backend developers and BI dashboards.
  - Decreases execution time of analytical queries.

### ADR-20: PostgreSQL B-Tree Indexing Strategy Across High-Volume Tables (dbt)
* **Status:** Accepted
* **Context:**
  As warehouse volume grew into multi-million-row fact tables, high-cardinality intermediate bridge tables, and hundreds of thousands of author leaderboard rows, unindexed API lookups (model details, SCD2 version histories, metadata badges, author leaderboards, and sorted pagination) caused expensive full sequential scans and risked saturating the async connection pool under concurrency.
* **Decision:**
  - Declare explicit, portable PostgreSQL B-tree `+indexes` directly in `all_in_one_dbt/hf_models/dbt_project.yml` so indexes are recreated deterministically on every `dbt run`/`dbt build` without requiring superuser extensions:
    - `fct_model_metrics`: `(pk_model_version_id)`, `(is_current, downloads)`, `(is_current, likes)`, `(is_current, last_modified)`, `(is_current, model_id)`, `(model_id, dbt_valid_from, last_modified)`, and `(fk_author_id, is_current, downloads)`.
    - `int_model_tags`, `int_model_language`, `int_model_dataset`: composite `(model_id, tag)`, `(model_id, language)`, and `(model_id, dataset)`.
    - `dim_author`: `(author)`.
    - `mart_author_leaderboard`: `(rank_by_downloads)`, `(rank_by_likes)`, `(total_models, rank_by_downloads)`, and `(author)`.
* **Consequences:**
  - Converts high-volume point lookups, SCD2 history queries, metadata queries, and leaderboard sorting from sequential scans into fast index/index-only scans.
  - Keeps index definitions version-controlled alongside dbt models with zero manual DDL drift.

### ADR-21: Extraction Null/Timestamp Normalization & Staging/Mart Data Quality Contracts
* **Status:** Accepted
* **Context:**
  Real-world Hugging Face Hub records can omit timestamps, authors, `pipeline_tag`, or `gated` flags. Stringifying missing timestamps as literal `"None"` crashed PostgreSQL `::TIMESTAMP` casts; `range(limit)` threw `TypeError` when `limit=None`; uncoalesced `author` values broke `fct_model_metrics -> dim_author` foreign-key tests; `mart_tag_popularity` dropped tagged models without a `pipeline_tag`; and `mart_license_distribution` miscounted `"None"` or empty `gated_status` values as gated.
* **Decision:**
  - In `model_extracting.py`, stream with `itertools.islice` when `limit` is provided (supporting `limit=None` for full-catalog pulls), emit `None` instead of `"None"` for missing timestamps, and normalize `gated` to lowercase (`"false"` when missing).
  - In `scd_hf_models_snapshot.sql`, guard timestamp casts with `NULLIF(NULLIF(TRIM(...), ''), 'None')::TIMESTAMP`.
  - In `stg_models.sql`, normalize `author` (`COALESCE(..., 'unknown')`), `gated_status` (`'false'`/`'auto'`/`'manual'`), and `tags` (`''`), aligning `dim_author.sql`, `mart_author_leaderboard.sql` (`GROUP BY COALESCE(...)`), and YAML `accepted_values` tests.
  - In `mart_tag_popularity.sql`, remove the `pipeline_tag IS NOT NULL` filter so untyped models (e.g., LoRAs, GGUF checkpoints) retain their tag adoption metrics; in `mart_license_distribution.sql`, count gated rows explicitly via `LOWER(gated_status) IN ('auto', 'manual', 'true')`.
* **Consequences:**
  - Eliminates ingestion and dbt test crashes caused by sparse upstream Hub metadata.
  - Ensures referential integrity across `dim_author`, `fct_model_metrics`, and all analytical marts.

---

## 3. Historical Tracking & SCD Strategy

### ADR-9: Type 2 Slowly Changing Dimensions (SCD Type 2) via dbt Snapshots (`strategy: check`)
* **Status:** Accepted (Amended)
* **Context:**
  AI models evolve dynamically on Hugging Face: download counts and likes grow continuously even when no new git commit updates `last_modified`, while licenses, libraries, and access-gating rules also change. Using `strategy: timestamp` (`updated_at: last_modified`) left metrics permanently stale for repositories without recent git commits. Furthermore, enabling `invalidate_hard_deletes: true` while loading a `LIMIT`-bounded subset risked falsely expiring active models outside the current batch.
* **Decision:**
  - Configure `scd_hf_models_snapshot` in `dbt_project.yml` using dbt's snapshot framework:
    - `strategy`: `check`
    - `check_cols`: `['downloads', 'likes', 'pipeline_tag', 'library_name', 'license', 'gated', 'private', 'base_model']`
    - `unique_key`: `id`
    - `target_schema`: dedicated `snapshots` schema (isolated from operational tables)
    - `invalidate_hard_deletes`: `false` (protects existing active versions during `LIMIT`-capped runs).
* **Consequences:**
  - Captures download/like growth and metadata transitions accurately even when `last_modified` does not advance.
  - Every detected change generates a versioned record tagged with `dbt_valid_from`, `dbt_valid_to`, and a unique `dbt_scd_id`, while preventing partial runs from expiring active catalog records.

### ADR-10: Fact Table Granularity, Surrogate Keys & `NOT EXISTS / EXISTS` Incremental Logic
* **Status:** Accepted (Amended)
* **Context:**
  Because the fact table consumes data from an SCD Type 2 snapshot source, `model_id` is no longer unique; a single model can appear across multiple version windows. An earlier `WHERE dbt_updated_at > MAX(dbt_updated_at)` incremental filter risked dropping newly discovered models whose timestamps lagged behind the table maximum.
* **Decision:**
  - Set fact table grain to: **One record per model version window**.
  - Assign `pk_model_version_id` mapped directly to `dbt_scd_id` as the Primary Key, with `unique_key: pk_model_version_id` and `on_schema_change: sync_all_columns` configured in `dbt_project.yml`.
  - Expose an operational helper flag: `is_current` (`CASE WHEN stg.dbt_valid_to IS NULL THEN TRUE ELSE FALSE END`).
  - Use deterministic `NOT EXISTS` / `EXISTS` incremental filtering indexed on `pk_model_version_id`:
    ```sql
    {% if is_incremental() %}
    WHERE NOT EXISTS (
        SELECT 1
        FROM {{ this }} AS existing
        WHERE existing.pk_model_version_id = stg.dbt_scd_id
    )
    OR EXISTS (
        SELECT 1
        FROM {{ this }} AS existing
        WHERE existing.pk_model_version_id = stg.dbt_scd_id
          AND existing.is_current = TRUE
          AND stg.dbt_valid_to IS NOT NULL
    )
    {% endif %}
    ```
* **Consequences:**
  - Prevents surrogate key collisions and ensures newly discovered models are never skipped regardless of timestamp ordering.
  - Reliably transitions expired SCD2 versions from `is_current = TRUE` to `FALSE`, letting downstream marts and APIs filter active records via `WHERE is_current = TRUE` while preserving full longitudinal history.

---

## 4. Backend API Architecture (FastAPI & Async Engine)

### ADR-11: Asynchronous Database Driver (`asyncpg`) & URL Separation
* **Status:** Accepted
* **Context:**
  Synchronous blocking database drivers (`psycopg2`) bottleneck web applications under high concurrency. FastAPI requires non-blocking I/O to achieve high throughput.
* **Decision:**
  - Standardize API database interactions on SQLAlchemy 2.0 Async IO paired with `asyncpg`.
  - Separate connection strings cleanly into:
    - `ASYNC_DATABASE_URL`: `postgresql+asyncpg://...` (Used exclusively by FastAPI).
    - `SYNC_DATABASE_URL`: `postgresql://...` (Used by Dagster, migration scripts, and dbt).
* **Consequences:**
  - FastAPI handles concurrent requests without thread starvation.
  - Zero driver-level protocol collisions between dbt/Dagster sync workloads and API async routes.

### ADR-12: Dynamic Table Versioning via dbt YAML Parsing
* **Status:** Accepted (Amended)
* **Context:**
  dbt models increment versions across facts, dimensions, intermediates, and marts (`fct_model_metrics_v1`, `int_model_tags_v1`, `mart_author_leaderboard_v1`, etc.). Hardcoding table names into SQLAlchemy ORM classes introduces brittle coupling and manual code updates.
* **Decision:**
  - Implement dynamic table name discovery in `all_in_one_api/data_models.py` by parsing `_fct_models.yml`, `_dim_models.yml`, `_mart_models.yml`, and `_int_models.yml` on startup using `latest_version` tags.
  - Use `Path(__file__).resolve().parent.parent` to reliably resolve dbt metadata paths across container and host environments.
* **Consequences:**
  - Incrementing versions in dbt automatically updates the API layer upon restart without manual ORM rewrites.

### ADR-13: API Route Ordering and Static vs. Dynamic Paths
* **Status:** Accepted
* **Context:**
  Declaring a dynamic parameter route (`/{model_id:path}`) prior to static specialized routes (`/top/downloads`, `/top/likes`, `/history/{model_id:path}`, `/metadata/{model_id:path}`, `/item/{model_id:path}`) causes FastAPI to match literal prefixes as `model_id`, producing serialization errors or 404 responses.
* **Decision:**
  - Register all static evaluation and prefixed routes (`/`, `/top/downloads`, `/top/likes`, `/history/{model_id:path}`, `/metadata/{model_id:path}`, `/item/{model_id:path}`) before the catch-all parameterized route (`/{model_id:path}`).
  - Enforce explicit `response_model` declarations across all endpoints.
* **Consequences:**
  - Predictable route resolution adhering to OpenAPI standards.

### ADR-23: Extended API Surface, Non-Colliding Item Route & Container/Security Hardening
* **Status:** Accepted
* **Context:**
  Building full-featured analytical frontends on top of the API required server-side search/sorting across high-volume tables, SCD Type 2 version history charts, and normalized tag/language/dataset metadata. Simultaneously, security auditing revealed several hardening gaps: wildcard `--forwarded-allow-ips=*` allowed `X-Forwarded-For` rate-limit spoofing on directly exposed port `8000`; unbounded `offset` risked PostgreSQL int64 `OverflowError`; raw `%`/`_`/`\` search input acted as SQL wildcards; `/api/v1/health/` was rate-limited and lacked `503` error handling; Hugging Face orgs named `history`/`metadata`/`top` could collide with static route prefixes; and the API container ran as `root` with `build-essential` left in runtime.
* **Decision:**
  - **Extended Frontend-Ready Capabilities:** Added `GET /api/v1/models/history/{model_id:path}` (fetching the latest `N` versions `DESC NULLS LAST` and reversing chronologically so `is_current=True` is never truncated), `GET /api/v1/models/metadata/{model_id:path}` (backed by dynamic `ModelTag`/`ModelLanguage`/`ModelDataset` ORM models), server-side `search` (`utils.escape_like`) and `Literal`-allowlisted `sort_by` on `/models/` and `/authors/leaderboard`, and configurable `CORSMiddleware` (`GET`/`OPTIONS`). Documented these optional extensions in `README.md` for consumers who prefer a minimal API surface.
  - **Namespace Safety:** Added non-colliding `GET /api/v1/models/item/{model_id:path}` ahead of backward-compatible `/{model_id:path}`.
  - **Security & Runtime Hardening:** Consolidated SlowAPI onto a single shared `rate_limit.limiter`, capped all `offset` parameters at `le=1_000_000`, exempted `/api/v1/health/` from rate limiting with typed `HealthResponse` and clean `503 Service Unavailable` handling, restricted Uvicorn `--forwarded-allow-ips` to `${FORWARDED_ALLOW_IPS:-127.0.0.1}`, added `all_in_one_api/.dockerignore`, and converted `all_in_one_api/Dockerfile` to a multi-stage build running as non-root `appuser` with a built-in `HEALTHCHECK`.
* **Consequences:**
  - Prevents rate-limit bypass, LIKE-wildcard DoS, int64 overflow crashes, and false unhealthy probe alerts while shrinking the API container image and removing root privileges.
  - Verified by a comprehensive async `pytest` suite (`test_models.py`, `test_author.py`, `test_analytics.py`, `test_health.py`).

---

## 5. Orchestration & Workflow Automation (Dagster)

### ADR-14: Software-Defined Assets (SDA) Architecture
* **Status:** Accepted
* **Context:**
  Historically, data ingestion and dbt runs existed as detached scripts and manual cron executions, lacking dependency visibility, automated retries, and data lineage tracking.
* **Decision:**
  - Unify the entire ELT cycle within Dagster using Software-Defined Assets (`@asset` and `@dbt_assets`).
  - Map upstream Python assets into dbt's staging sources via `dagster-dbt`.
* **Consequences:**
  - A single click ("Materialize All") or schedule automatically triggers: API Extraction $\rightarrow$ PostgreSQL COPY $\rightarrow$ dbt Snapshots $\rightarrow$ dbt Staging $\rightarrow$ Intermediate $\rightarrow$ Marts.
  - Real-time logging, materialization metadata, and execution telemetry are visible in the Dagster Web UI.

### ADR-15: Wrapper Pattern for Extraction Scripts
* **Status:** Accepted
* **Context:**
  Rewriting existing ingestion modules into Dagster-specific code would duplicate business logic and complicate standalone debugging.
* **Decision:**
  - Keep `model_extracting.py` as an independent, decoupled module.
  - Dagster asset definitions import and execute the module's core functions directly (`models_to_csv()`).
* **Consequences:**
  - Preserves modularity: ingestion scripts remain runnable from CLI, tests, or Dagster without redundant codebases.

### ADR-22: Explicit Dagster Asset Separation, Lineage Wiring & Ingestion Safeguards
* **Status:** Accepted
* **Context:**
  Combining Hugging Face API extraction and PostgreSQL `COPY` loading into a single monolithic asset created a costly failure mode: extracting a high-volume catalog over the network takes significant time, so if a transient PostgreSQL error, credential issue, or connection drop occurred during the write phase, the entire extraction had to be repeated from scratch. Additionally, running `dbt deps` on every asset materialization added unnecessary network latency, and storing `DAGSTER_HOME` inside ephemeral container storage lost run history on container recreation.
* **Decision:**
  - Split upstream ingestion into two distinct Dagster assets:
    1. `hf_models_extracting` (`raw_models`): streams Hugging Face metadata to disk (`model.csv`).
    2. `hf_models_ingestion` (`ingestion`, declaring `deps=[raw_models]`): validates the generated CSV against `MIN_INGESTION_ROWS` before executing `TRUNCATE` + `COPY` into `raw.models_raw`.
  - Bind dbt's raw source directly to the ingestion asset in `all_in_one_dbt/hf_models/models/staging/_sources.yml` via `config.meta.dagster.asset_key: ["hf_models", "hf_models_ingestion"]`, guaranteeing strict `extract -> ingest -> dbt` execution order.
  - Persist `/app/dagster_home` via a named Docker volume (`dagster_home`), move `dbt deps` out of per-materialization asset execution into container startup, add `all_in_one_orchestration/.dockerignore` + `HEALTHCHECK`, align `pyproject.toml`/`setup.py` with `dbt-core>=1.12,<2.0`, and remove unused dead code (`schedules.py`).
* **Consequences:**
  - **Fault Isolation & Fast Recovery:** If database ingestion fails after extraction succeeds, operators simply re-materialize `hf_models_ingestion` from the already-written CSV without re-fetching millions of records from the Hugging Face API.
  - Eliminates empty-CSV truncation disasters, preserves Dagster run/schedule metadata across restarts, and keeps `dbt build` executions fast and deterministic.

---

## 6. Containerization, Networking & Infrastructure (Docker)

### ADR-16: Service Topology & Container Decoupling
* **Status:** Accepted
* **Context:**
  Deploying the platform across different developer machines or staging servers previously required resolving varying Python versions, system libraries, and database permissions.
* **Decision:**
  - Containerize the core platform using Docker Compose into three isolated services:
    1. `db`: `postgres:16-alpine` (Data persistence layer with `pg_isready -U ... -d ...` healthcheck).
    2. `orchestrator`: Python 3.12-slim running Dagster Webserver, Dagster Daemon, dbt-postgres, and extraction dependencies.
    3. `api`: Multi-stage Python 3.12-slim serving the FastAPI application via Uvicorn as non-root `appuser`.
* **Consequences:**
  - True portability: the core ELT platform runs identically across macOS, Linux, and Windows via `docker compose up --build -d`.

### ADR-17: Split `requirements.txt` Strategy
* **Status:** Accepted
* **Context:**
  Packaging the entire development environment (`pip freeze` containing Dagster, dbt, FastAPI, Pandas, and development tooling) into every Docker container resulted in bloated image sizes (over 2 GB per image) and lengthy build times.
* **Decision:**
  - Segregate dependencies per service responsibility:
    - `all_in_one_api/requirements.txt`: Lightweight web stack (`fastapi`, `uvicorn`, `sqlalchemy`, `asyncpg`, `pydantic`, `slowapi`, `aiosqlite`).
    - `all_in_one_orchestration/requirements.txt`: Data engineering stack (`dagster`, `dagster-dbt`, `dbt-postgres`, `huggingface_hub`, `psycopg2-binary`, `pandas`).
* **Consequences:**
  - Minimized container attack surface and disk footprints.
  - Dramatically accelerated container build caching cycles.

### ADR-18: Docker Inter-Container DNS & Port Mapping
* **Status:** Accepted
* **Context:**
  Developers frequently confuse host-to-container port mapping (e.g., exposing Postgres externally on `5433:5432`) with container-to-container network communication, causing `Connection refused` or DNS lookup failures (`could not translate host name "db"`).
* **Decision:**
  - Establish a dedicated bridge network (`hf_net`) shared across all services.
  - Standardize inter-container communication on default container ports:
    - Containers communicate using Docker's internal DNS service name: `db:5432`.
    - Host machines connect to published external ports (e.g., `localhost:${DB_PORT}` for DBeaver/pgAdmin, `localhost:${DAGSTER_PORT}` for Dagster, `localhost:${API_PORT}` for API).
* **Consequences:**
  - Eliminates fragile references to `host.docker.internal` and local `pg_hba.conf` subnet permissions.
  - Zero network ambiguity across container boundaries.

---

## 7. Environment & Configuration Management

### ADR-19: Unified Environment Configurations (.env Contract)
* **Status:** Accepted
* **Context:**
  Services requiring database credentials must maintain consistent configuration without hardcoding sensitive strings or environment-specific IP addresses.
* **Decision:**
  - Centralize configuration in a root `.env` file referenced across the stack.
  - Provide a tracked `.env.example` defining contract variables (`DB_*`, `TOKEN`, `LIMIT`, `CSV_PATH`, `API_PORT`, `DAGSTER_PORT`, `FORWARDED_ALLOW_IPS`, `IS_DEBUG`).
  - In Docker Compose, dynamically construct connection strings using environment interpolation:
    ```yaml
    ASYNC_DATABASE_URL: postgresql+asyncpg://${DB_USER:-postgres}:${DB_PASSWORD:-postgres}@db:5432/${DB_NAME:-hf_models_db}
    ```
* **Consequences:**
  - Eliminates secret leakage into source control.
  - Seamless environment switching between local debugging and container orchestration.

---

## 8. Frontend Preview & Multi-Agent Engineering Governance

### ADR-24: Parameterized Host Ports & Zero-Dependency Static Web Preview (`all_in_one_web`)
* **Status:** Accepted
* **Context:**
  Hardcoded host ports in `docker-compose.yml` collided with locally installed PostgreSQL or developer services on contributor machines. Meanwhile, bundling a full Node.js / React / Nginx frontend inside the public data-engineering repository introduced heavy frontend build tooling, lockfile maintenance, and container complexity for users who only want the ELT pipeline, dbt warehouse, and REST API.
* **Decision:**
  - Parameterize all host port mappings in `docker-compose.yml` and `.env.example` (`DB_PORT`, `DAGSTER_PORT`, `API_PORT`) alongside `FORWARDED_ALLOW_IPS`, keeping the public Compose topology lean at 3 core services (`db`, `orchestrator`, `api`).
  - Keep `all_in_one_web/` in the public repository as a lightweight, zero-dependency static HTML/CSS/Vanilla JS dashboard preview (`index.html`, `styles.css`, `data.js`, `app.js`) styled in a 16-bit Pixel Art / Neo-Brutalist theme with `file://`-safe `localStorage`, per-segment `encodeModelIdPath()`, and sample data matching FastAPI response schemas.
  - Isolate optional/private full-stack web applications via `.gitignore` (`all_in_one_web_private/`, `all_in_one_web/node_modules/`, `all_in_one_web/dist/`) and document in `README.md` how contributors can untrack or enable custom frontends.
* **Consequences:**
  - Zero host Node.js dependency or extra web container required to clone, run, and preview the repository.
  - Clean separation between the open-source ELT/API platform and any private production web application built on top of it.

### ADR-25: Multi-Agent Orchestration, Cross-Layer Gateways & Project Memory (`.agent/`)
* **Status:** Accepted
* **Context:**
  Maintaining a multi-layer monorepo (Python extraction, Dagster orchestration, dbt warehouse, FastAPI backend, and web frontend) with AI coding agents or new contributors creates recurring failure modes: context pollution across unrelated layers, stale hand-written schema docs, silent cross-layer contract breakage, excessive token usage from scanning upstream directories, and opaque multi-step changes with no rationale trail.
* **Decision:**
  - **Role Separation & Execution Model (`AGENT.md`, `.agent/orchestration/orchestration.md`, `.agent/workers/`):**
    - Establish `AGENT.md` as the root constitution and separate the **Orchestration Agent** (planning, upstream-first sequencing, Security Gate, verification — never editing production code directly) from directory-scoped specialist workers (`orchestration_worker`, `dbt_worker`, `api_worker`, `web_worker`).
    - Default to sequential execution; run workers concurrently in isolated git worktrees only when tasks have no upstream schema dependency or share an explicitly locked contract.
    - Keep `review_worker` strictly read-only and triggered **only on explicit user request**, saving numbered audit reports in `reports/` (`reports/README.md` tracked; generated `reports/REV-*` reports gitignored).
  - **Strict Cross-Layer Flow (`Extracting -> Dagster <-> dbt -> API -> Web`):**
    - `Extracting -> Dagster`, `dbt -> FastAPI`, and `FastAPI -> Web` are strictly **unidirectional** downstream so lower layers adapt to upstream contracts and never silently mutate upstream schemas; any upstream change required by a downstream layer must be decided by the user and Orchestrator and implemented upstream-first.
    - **`Dagster <-> dbt` is intentionally the only bidirectional loop:** Dagster owns raw table creation (`raw.models_raw`) and upstream asset keys that dbt sources consume (`pipeline_dbt_gateway.md`), while dbt's model graph, snapshots, sources, and compiled manifest directly dictate Dagster's `@dbt_assets` DAG, execution ordering, and lineage (`dbt_orchestration_gateway.md`).
  - **Deterministic Schema Gateways (`.agent/gateways/` & `.agent/scripts/sync_gateways.py`):**
    - Maintain 4 live cross-layer contracts (`pipeline_dbt_gateway.md`, `dbt_orchestration_gateway.md`, `dbt_api_gateway.md`, `api_web_gateway.md`) generated automatically in compact signature format by `.agent/scripts/sync_gateways.py` (with `--check` drift detection) directly from source CSV headers, Dagster AST, dbt YAML/SQL, and FastAPI routes/Pydantic schemas.
    - Restrict gateways strictly to producer/consumer workers (Orchestrator and `review_worker` never read gateways and always inspect real source code directly).
  - **Project Change & Decision Log (`.agent/orchestration/EXPLANATION.md`) & Open-Source Hygiene:**
    - Maintain `EXPLANATION.md` as a concise chronological log recording non-trivial cross-layer changes (what changed, why, and how it was verified) so contributors and maintainers can immediately trace architectural evolution without reverse-engineering raw commit diffs.
    - Standardize the entire repository in English and track `.agent/` and `reports/README.md` in git so open-source contributors inherit the full multi-agent workflow out of the box.
* **Consequences:**
  - Cuts cross-layer context/token overhead by roughly 69% while eliminating manual schema drift between adjacent layers.
  - Prevents accidental cross-layer regressions, enforces clear ownership boundaries, and makes the repository immediately approachable for both human contributors and AI-assisted development workflows.

---
