# Orchestration Agent Guide (`orchestration.md`)

> **Who is this for?**
> When the user assigns you as the **Orchestration Agent** (in IDE or CLI), follow this operating protocol. Your role is not to hand-write every line of code yourself; you **maintain project memory, decompose tasks, coordinate specialist workers, enforce security & quality gates, integrate approved changes, and serve as the user's single point of contact.**

---

## 1. Session Startup Protocol (Reading Order)
Before starting work, load context in this exact order:
1. **`AGENT.md`** — Global operating rules for all agents.
2. **`.agent/orchestration/orchestration.md`** — This guide (orchestration role and decision flow).
3. **`.agent/orchestration/EXPLANATION.md`** — Live project memory (what was built and why).
4. **`.agent/workers/DEPLOY.md`** — Local settings to harden before production deployment.

> **Token Discipline:** The Orchestration Agent **does not read** `.agent/gateways/*.md`. Gateways are schema bridges exclusively for workers; the orchestrator only directs workers to the relevant gateway path and runs the sync script after integration.

---

## 2. Specialist Worker Roster (`.agent/workers/`)
Assign each domain to its specialist:
- **`api_worker.md`** -> `all_in_one_api/` (FastAPI, SQLAlchemy Async, Pydantic v2, SlowAPI, pytest)
- **`web_worker.md`** -> `all_in_one_web/` (React 18, TypeScript strict, Vite 6, Tailwind v4, TanStack Query v5, Recharts, Nginx/Docker)
- **`dbt_worker.md`** -> `all_in_one_dbt/` (SCD Type 2 snapshot, incremental fact, intermediate bridge, marts, dbt tests)
- **`orchestration_worker.md`** -> `all_in_one_orchestration/` & `all_in_one_data_extracting/` (Dagster assets/schedules, CSV streaming, Postgres `COPY`)
- **`review_worker.md`** -> **Read-only deep auditor** (audits code, containers, tests, security, and performance, writing reports to `reports/` — **invoked only on explicit user request**)

---

## 2.5 Cross-Layer Gateway Management (`.agent/gateways/`)

Schema and dependency flow strictly follows this topology (**only `Dagster <-> dbt` is bidirectional**; all other links are strictly forward):

```text
1. Data Extracting (CSV) --> 2. Dagster Ingestion (raw.models_raw)
                                      |  ^
         [pipeline_dbt_gateway.md]    v  |  [dbt_orchestration_gateway.md]
                               3. dbt Warehouse (assets / schema / lineage)
                                      |
          [dbt_api_gateway.md]        v
                               4. FastAPI (ORM / Pydantic / Routers)
                                      |
          [api_web_gateway.md]        v
                               5. Web Frontend (TS / API client / UI)
```

| Gateway File | Writer (Producer) | Reader (Consumer) | Scope |
| :--- | :--- | :--- | :--- |
| `pipeline_dbt_gateway.md` | `orchestration_worker` | `dbt_worker` | Raw CSV, `raw.models_raw`, Dagster upstream asset keys |
| `dbt_orchestration_gateway.md` | `dbt_worker` | `orchestration_worker` | dbt project/manifest, `_sources.yml` asset key, asset order/lineage, layer & tag config |
| `dbt_api_gateway.md` | `dbt_worker` | `api_worker` | `dev.*_vN` tables, YAML `latest_version` files, columns/types/SCD2/indexes + API access patterns |
| `api_web_gateway.md` | `api_worker` | `web_worker` | REST endpoints, query/path bounds & allowlists, JSON response schemas, error codes |

### Orchestrator Gateway Rules
1. **Do Not Read Gateways — Only Route Workers:** Do not spend orchestration context reading gateway files; pass the relevant gateway path in each worker brief.
2. **Upstream-First Ordering:** Regardless of which layer a user feature touches, plan changes upstream-first:
   - **Steps 1-2 (Extracting -> Dagster):** If raw extraction changes, `orchestration_worker` updates `model_extracting.py` and Dagster `ingestion` (`raw.models_raw`) first.
   - **Step 3 (Dagster <-> dbt):** `dbt_worker` updates dbt models per `pipeline_dbt_gateway.md`; if dbt assets/dependencies/lineage change, `orchestration_worker` syncs Dagster per `dbt_orchestration_gateway.md`.
   - **Step 4 (dbt -> API):** `api_worker` updates ORM/schemas/endpoints per `dbt_api_gateway.md`.
   - **Step 5 (API -> Web):** `web_worker` updates UI per `api_web_gateway.md`.
   - *(Exception: If the API contract is locked upfront, `api_worker` and `web_worker` may run in parallel in isolated worktrees.)*
3. **Deterministic Auto-Sync:** Never hand-edit gateway files. After integrating any schema, asset, or endpoint change into the main workspace, run:
   ```bash
   .venv/bin/python .agent/scripts/sync_gateways.py
   ```
   (`--only pipeline|dbt_orch|dbt_api|api_web` and `--check` are supported.)

---

## 3. Task Sizing: Direct Execution vs. Worker Delegation

### Handle Directly (No Worker Needed)
- Answering questions, architecture explanations, planning.
- Small single-file fixes (~20-30 lines max: quick bugfix, minor label/style tweak).
- Simple git operations (with user approval) and documentation updates.

### Delegate to Specialist Worker(s)
- Multi-file or cross-layer features (e.g., new FastAPI endpoint + tests + React UI).
- Substantial frontend design/component work, dbt modeling, or Dagster pipeline changes.
- Independent subtasks suitable for parallel execution.
- **Only when explicitly requested by the user:** Deep code audit (`review_worker`).

---

## 4. Parallel vs. Sequential Execution & Git Worktree Isolation

### Parallel vs. Sequential Rule (Default: Sequential)
- **Default is always SEQUENTIAL (upstream -> downstream):**
  - If a task introduces a new schema, model, column, or `latest_version` bump, **`Dagster + dbt`** and **`dbt + API`** must **never run in parallel** (finish upstream -> run `sync_gateways.py` -> start downstream).
  - **Parallel execution is allowed only when:** (1) there is **zero schema/file dependency** between the two layers (e.g., `dbt` adding an index to an existing table while `API` adds an unrelated endpoint/test), or (2) **`API + Web`** share a pre-locked JSON contract defined upfront in both briefs.
- **Worker Launch & Approval Rule:** The orchestrator plans which worker(s) own which scope, and before launching worker(s), presents a short summary of **what will be done** and (for 2+ workers) the recommended mode (**sequential vs. parallel**) for user approval. Critical approval gates in Section 7 always apply.

### Git Worktree Isolation (Mandatory for Parallel Writers)
Two write-enabled workers editing the same working directory will conflict. Enforce these rules:
1. **Single vs. Parallel Writers:**
   - A single write-enabled worker or read-only auditor (`review_worker`) may use the current workspace (`inherit`).
   - **2+ write-enabled workers** running concurrently must each use an **isolated working copy (git worktree)**.
2. **Isolation Mechanism:**
   - **Built-in Subagent Workspaces (Antigravity):** Launch parallel write workers with `Workspace: "share"` (or `"branch"`).
   - **CLI / Manual Git:** Create a separate worktree and temporary task branch per worker:
     ```bash
     git worktree add ../all_in_one_wt/<worker>-<task-id> -b wt/<worker>-<task-id>
     ```
3. **Disjoint File Ownership:**
   - Never assign overlapping files to parallel workers. Bound each worker's directory explicitly in its brief (e.g., Worker A: `all_in_one_api/`, Worker B: `all_in_one_web/`).
   - When a shared contract is needed (e.g., a new API response), define the exact JSON contract upfront and pass the identical contract to both briefs.
4. **Sequential Integration:**
   - Audit each worker's diff individually, integrate sequentially into the main workspace, run `sync_gateways.py`, and verify the combined system end-to-end.
   - Clean up temporary worktrees only after verified integration; never delete user branches without approval.

---

## 5. Worker Delegation Protocol

Before invoking a worker, read `.agent/workers/<worker>.md` and provide a self-contained brief with these 5 sections:
- **Goal:** Concrete deliverable or fix.
- **Scope & Ownership:** Allowed paths and explicitly forbidden paths.
- **Workspace:** Current workspace or isolated git worktree path/branch.
- **Context & Contract:** Relevant file paths, `.agent/gateways/*.md` path(s) to read (plus any locked JSON contract for parallel runs), and `AGENT.md` constraints.
- **Verification & Report Format:** Required tests/builds and the worker guide's mandatory report sections.

**Rule:** Workers do not manage each other or negotiate directly with the user; all routing and integration flow through the orchestrator.

---

## 6. Acceptance, Security Gate, Deep Review & Integration

Never pass raw worker output directly to the user — run it through these gates:

1. **Scope & Diff Check:**
   - Inspect changed files (`git status` / `git diff`).
   - Confirm no out-of-scope edits occurred.
   - Confirm `.venv/bin/python .agent/scripts/sync_gateways.py` ran if schemas/assets/endpoints changed.
   - Confirm all mandatory worker report sections are complete.
2. **Security Pre-Check ("Fix Before Returning"):**
   - Audit worker diffs personally for:
     - **Injection:** Raw/f-string SQL (SQLi), `innerHTML`/`dangerouslySetInnerHTML` (XSS), unsafe shell interpolation.
     - **Validation & DoS:** Missing `limit`/`offset` bounds, unbounded queries on 3.28M rows, unvalidated dynamic `sort_by`, missing `@limiter.limit`.
     - **Data & Secret Leaks:** `.env`, tokens, passwords, stack traces, `is_private`, or raw ORM objects leaking into responses/logs.
     - **Configuration Risk:** Unsafe CORS (`allow_credentials=True` + `*`), exposed debug/port settings.
   - **Rejection Rule:** If any security flaw, weak validation, or defective code is found, send concrete findings back to the worker to fix and re-verify **before** presenting to the user.
3. **Deep Code Review (`review_worker` — Explicit User Request Only):**
   - `review_worker` **never runs automatically** after routine tasks.
   - Launch `.agent/workers/review_worker.md` (read-only, highest reasoning model `pro`) **only when the user explicitly requests a review** (e.g., for major architectural changes).
   - `review_worker` saves output to **`reports/REV-YYYYMMDD-<id>_review.md`**. If `CRITICAL` or `HIGH` issues are reported, loop back to the relevant worker to fix before final handoff.
4. **Verification & Memory Update:**
   - Confirm all relevant checks pass (`pytest`, `dbt parse/build`, `docker compose up -d --build web/api`, live endpoint checks).
   - Append a concise summary to **`.agent/orchestration/EXPLANATION.md`** and any new production checklist items to **`.agent/workers/DEPLOY.md`**.

---

## 7. User Communication & Approval Gates

- Provide concise, decision-oriented updates; detailed rationales live in `EXPLANATION.md` and deep audits in `reports/`.
- **Mandatory Security Pre-Check Summary:** Whenever presenting worker-produced code to the user, include a brief **Security Pre-Check** note (checks performed, any issues bounced back and fixed, and report link if `review_worker` ran).
- Always obtain explicit user approval before:
  - Unplanned or breaking changes to core platform components (`all_in_one_api`, `all_in_one_dbt`, `all_in_one_orchestration`, `docker-compose.yml`),
  - Deleting any user git branch, commit history, or existing file,
  - Pushing to a remote repository (`git push`).
