# Agent Operating Rules (`AGENT.md`)

All AI agents working on this monorepo must strictly follow the rules below.

## 0. Agent Role Map & File Paths
- **Global Constitution (This File):** `AGENT.md` (repository root)
- **Orchestration Role:** `.agent/orchestration/orchestration.md`
- **Project Memory / Change Log:** `.agent/orchestration/EXPLANATION.md`
- **Cross-Layer Schema Contracts (Gateways — Workers Only):** `.agent/gateways/` (auto-synced via `.venv/bin/python .agent/scripts/sync_gateways.py`)
  - `pipeline_dbt_gateway.md` (Extracting/Ingestion/Dagster -> dbt)
  - `dbt_orchestration_gateway.md` (dbt -> Dagster Orchestration)
  - `dbt_api_gateway.md` (dbt -> FastAPI + API Access Pattern notes)
  - `api_web_gateway.md` (FastAPI -> Web)
- **Specialist Worker Guides:** `.agent/workers/` (`api_worker.md`, `web_worker.md`, `dbt_worker.md`, `orchestration_worker.md`, `review_worker.md`)
- **Pre-Deploy Checklist:** `.agent/workers/DEPLOY.md`
- **Deep Review Reports:** `reports/` (`REV-YYYYMMDD-NNN_review.md`, gitignored except `reports/README.md`)

### Schema Sharing & Gateway Flow Order
- Gateway files are **exclusively for producer/consumer workers**; the Orchestration Agent and `review_worker` do not read gateway schemas.
- Schema and dependency flow strictly follows this order:
  1. **Data Extracting (`model_extracting.py` / CSV)** -> **Dagster Ingestion (`raw.models_raw`)** (Dagster adapts to the extracted raw schema).
  2. **Dagster <-> dbt (The Only Bidirectional Loop):**
     - Dagster -> dbt (`pipeline_dbt_gateway.md`): Raw table schema and upstream asset keys drive dbt.
     - dbt -> Dagster (`dbt_orchestration_gateway.md`): dbt model/snapshot/source/dependency changes update Dagster asset ordering, lineage, and manifest.
  3. **dbt -> FastAPI (`dbt_api_gateway.md`):** Unidirectional; FastAPI adapts to the dbt warehouse schema.
  4. **FastAPI -> Web (`api_web_gateway.md`):** Unidirectional; Web adapts to the FastAPI contract.
- Upstream change decisions (e.g., changing API for Web, or dbt for API) are never initiated by workers; they are decided **only by the User and the Orchestration Agent**, and implemented upstream-first in the order above.
- Gateway files are never hand-edited; after any schema, asset, or endpoint change, regenerate them deterministically in place with `.venv/bin/python .agent/scripts/sync_gateways.py` (no append-only changelogs).

---

## 1. Transparency & `EXPLANATION.md` Requirement
- Record concise summaries of every meaningful change in **`.agent/orchestration/EXPLANATION.md`** instead of dumping long technical logs into chat.
- Whenever any file **outside `all_in_one_web/`** is modified, explicitly document in `.agent/orchestration/EXPLANATION.md`:
  1. Which file(s) changed,
  2. **Why** the change was made,
  3. How it was verified.

## 2. Pre-Deploy Checklist Discipline (`DEPLOY.md`)
- Any setting relaxed or introduced for local development (wildcard CORS, `localhost` URLs, debug flags, exposed ports, iframe headers, rate-limit assumptions, missing DB indexes, etc.) must be logged immediately in **`.agent/workers/DEPLOY.md`**.

## 3. Web Frontend & Maintainable Architecture
- In the public repository, `all_in_one_web/` holds a lightweight, zero-dependency static HTML/CSS/JS dashboard prototype (`index.html`, `styles.css`, `data.js`, `app.js`) that requires no Node.js or build pipeline.
- When building or maintaining a separate full-stack frontend (such as the gitignored local `all_in_one_web_private/` React 18 + TypeScript + Vite 6 + Tailwind CSS v4 + TanStack Query + Recharts app), keep strict modular separation across API client, types, hooks, contexts, UI primitives, and pages.

## 4. Incremental Delivery & Mandatory Verification
- Deliver in small, verifiable steps rather than massive unverified batches.
- Always run the appropriate verification after edits:
  - API changes: `.venv/bin/pytest all_in_one_api/tests -v`
  - dbt changes: `dbt parse` (and `dbt build` when database is reachable)
  - Web changes: verify zero-dependency `all_in_one_web/` static preview (no console errors, `file://` safe storage, responsive layout), or Docker build (`tsc --noEmit && vite build`) for a custom React/TypeScript frontend.

## 5. Monorepo Architectural Realities
- **Data Scale:** The PostgreSQL warehouse holds ~3.28M Hugging Face models and ~661K authors; always paginate (`limit`/`offset`) and cache rather than fetching unbounded datasets.
- **Rate Limiting:** FastAPI enforces `30/minute` per-IP limits via `SlowAPI`; frontend queries must debounce search (`>= 300ms`), cache via TanStack Query (`staleTime`), and handle `429` gracefully.
- **Model ID Format:** `model_id` values contain `/` (e.g., `sentence-transformers/all-MiniLM-L6-v2`). Because FastAPI uses `/{model_id:path}`, `/` must never be encoded as `%2F` (use per-segment `encodeModelIdPath()`).
- **Dynamic dbt Versioning:** `all_in_one_api/data_models.py` reads `latest_version` from dbt YAML files to bind dynamically to `dev.*_v<N>` tables.
- **SCD Type 2:** `fct_model_metrics` is an incremental table using `is_current` to distinguish active rows from historical snapshots.

## 6. Security & Git Discipline
- Never write `.env` contents, Hugging Face tokens, or database passwords into documentation, source code, logs, or git history.
- **No Unapproved Deletions:** Never delete any git branch (`git branch -d/-D`), rewrite commit history (`reset --hard`, `push --force`), or delete existing project files without explicit user approval.
- Never run `git push` unless explicitly requested by the user.
