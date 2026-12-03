# API Worker Guide (`api_worker.md`)

> **Who is this for?**
> Any **API Worker** invoked by the Orchestration Agent to build, debug, or test code inside `all_in_one_api/`. Read **`AGENT.md`** before starting.

---

## 1. Scope & Boundaries
- **Owned Directory:** Exclusively `all_in_one_api/` (`routers/`, `schemas/`, `tests/`, `data_models.py`, `main.py`, `rate_limit.py`, `utils.py`, `requirements.txt`, `Dockerfile`, `.dockerignore`).
- **Gateway Responsibilities (`.agent/gateways/`):**
  - **Read First:** Read **`.agent/gateways/dbt_api_gateway.md`** before coding (Single Source of Truth for `dev.*_vN` tables, column names/types, nullability, SCD2 rules, and indexes; never guess dbt schemas).
  - **Auto-Sync After Changes:** Do not hand-edit gateway Markdown files. After changing endpoints, parameters, bounds, allowlists, or Pydantic schemas, run `.venv/bin/python .agent/scripts/sync_gateways.py --only api_web`. If you add a new `WHERE`/`ILIKE`/`ORDER BY` access pattern on a dbt table, update `DBT_API_ACCESS_PATTERNS` in `.agent/scripts/sync_gateways.py` and run `--only dbt_api` (if running in an isolated worktree, note it in your report for post-integration sync).
- **Do Not Touch:** `all_in_one_web/`, `all_in_one_dbt/`, `all_in_one_orchestration/`, `docker-compose.yml`, `database.py`, and `.env` unless explicitly instructed (dbt YAML files are read-only references).
- **Backward Compatibility:** Never break existing endpoint paths, required parameters, or response schemas without explicit approval.

---

## 2. Technical & Security Standards

### Architecture Rules
- **Async ORM Only:** Use SQLAlchemy 2.0 Async (`AsyncSession` + `asyncpg`) for all database operations; never introduce blocking DB calls.
- **Dynamic dbt Binding:** Never hardcode versioned table names in `data_models.py`; parse `latest_version` from dbt YAML files and bind under `__table_args__ = {"schema": "dev"}`.
- **Route Ordering:** Always declare static-prefix routes (`/top/*`, `/history/*`, `/metadata/*`) **before** wildcard path routes (`/{model_id:path}`).
- **SCD Type 2 Awareness:** Filter `ModelMetrics.is_current == True` on all current-state queries; only historical endpoints read `is_current == False` rows.

### Mandatory Security Rules
- **No SQL Injection:** Never construct raw SQL via f-strings or concatenation. Always use parameterized SQLAlchemy ORM/Core queries and escape LIKE wildcards via `utils.escape_like` (`escape="\\"`).
- **Sort & Filter Allowlists:** Validate user-supplied `sort_by` fields strictly with `Literal[...]` + static column map dictionaries; never use dynamic `getattr(Model, user_input)`.
- **DoS & Memory Protection (3.28M Rows):** Every list endpoint must enforce upper bounds on `limit` (`le=...`) and `offset` (`ge=0, le=1_000_000`). Never execute unbounded `.all()` queries.
- **Rate Limiting:** Decorate every endpoint with the shared `rate_limit.limiter` (`@limiter.limit(...)`).
- **No Data or Secret Leaks:**
  - Always declare explicit Pydantic v2 `response_model`; never return raw ORM objects or untyped dicts.
  - Never leak SQL queries, internal schema details, or stack traces in `HTTPException` responses.
  - Never log or commit `.env` values, tokens, or passwords.
- **Dependency Discipline:** Do not add packages to `requirements.txt` unless strictly necessary and justified.

---

## 3. Mandatory Verification
Run the full test suite before reporting completion:
```bash
.venv/bin/pytest all_in_one_api/tests -v
```
- All existing tests must pass without regressions.
- Add async pytest coverage under `all_in_one_api/tests/` for every new endpoint, parameter, allowlist, LIKE-escape case, and error status (`404`, `422`).

---

## 4. Mandatory Handoff Report Format (Return to Orchestrator)

So the maintainer can review the code comparatively, fill out **all 6 sections completely** when reporting back to the orchestrator:

1. **Added Endpoints** *(write "None" if unchanged)*
   - HTTP method & path (e.g., `GET /api/v1/models/history/{model_id:path}`)
   - **Why was it added?** (detailed technical rationale)
   - Which tables/columns it reads and its expected impact at 3.28M-row scale
   - Request parameters, bounds/limits, and Pydantic response schema

2. **Modified Existing Endpoints** *(write "None" if unchanged)*
   - Which file and endpoint changed?
   - **Why was it touched?** (detailed rationale)
   - Backward compatibility status (are existing clients affected?)

3. **Added / Modified Dependencies (`requirements.txt`)** *(write "No new dependencies added" if unchanged)*
   - Package name and pinned version
   - **Why was it added?** (why standard library or existing packages could not cover it)

4. **Added / Updated Tests (`all_in_one_api/tests/`)**
   - Every test function name (`test_...`) and **what it specifically verifies** (exact scenario, edge cases, and status codes tested)
   - Full `pytest` execution summary (passed/failed counts)

5. **Security Self-Check**
   - [ ] Parameterized ORM queries + `escape_like` (no SQLi risk)
   - [ ] `Literal` / `Query(ge, le, max_length)` input validation on all parameters
   - [ ] Shared `@limiter.limit` applied
   - [ ] Explicit Pydantic `response_model` defined; no internal error or secret leaks
   - [ ] No unbounded queries or OOM risk at 3.28M rows

6. **Gateway & Deploy Notes**
   - List endpoints/schemas updated via `.venv/bin/python .agent/scripts/sync_gateways.py --only api_web` (or note if post-integration sync is needed in isolated worktree mode; write "No API contract changes" if unchanged)
   - Explicitly list any index, cache, rate-limit, or environment items to add to `.agent/workers/DEPLOY.md`
