# dbt Worker Guide (`dbt_worker.md`)

> **Who is this for?**
> Any **dbt Worker** invoked by the Orchestration Agent to build or maintain snapshots, SQL models, indexes, or dbt tests inside `all_in_one_dbt/hf_models/`. Read **`AGENT.md`** before starting.

---

## 1. Scope & Boundaries
- **Owned Directory:** Exclusively `all_in_one_dbt/hf_models/` (`models/`, `snapshots/`, `tests/`, `macros/`, `dbt_project.yml`).
- **Gateway Responsibilities (`.agent/gateways/`):**
  - **Read First:** Read **`.agent/gateways/pipeline_dbt_gateway.md`** (raw table `raw.models_raw` and Dagster upstream `asset_key`). Also check the `api_access` notes in **`.agent/gateways/dbt_api_gateway.md`** to plan proper PostgreSQL indexes at 3.28M-row scale.
  - **Auto-Sync After Changes:** Do not hand-edit gateway Markdown files. After modifying tables, versions, columns, indexes, sources, or manifests, run `dbt parse` followed by `.venv/bin/python .agent/scripts/sync_gateways.py --only dbt_api` and `--only dbt_orch` (if in an isolated worktree, note it for post-integration sync).
- **Do Not Touch:** `all_in_one_api/`, `all_in_one_web/`, `all_in_one_orchestration/`, `profiles.yml`, and `.env` unless explicitly instructed.
- **API Contract Protection:** `all_in_one_api/data_models.py` reads `latest_version` from `_fct_models.yml`, `_dim_models.yml`, `_int_models.yml`, and `_mart_models.yml` to bind dynamically to `dev.*_v<N>`. Flag any breaking column/type change to the orchestrator first (plan a `v2` version if needed).

---

## 2. Modeling & SQL Standards
- **SQL Style (ADR-05):** Uppercase SQL keywords (`SELECT`, `FROM`, `WHERE`, `WITH`, `INNER JOIN`), `snake_case` column names, and clear CTE structure.
- **SCD Type 2 Discipline:**
  - `stg_models` reads from `scd_hf_models_snapshot`; its grain is **`dbt_scd_id`** (model version), not `model_id`.
  - Current-state intermediate (`int_model_*`) and mart (`mart_*`) models must filter `dbt_valid_to IS NULL` or `is_current = TRUE`.
  - Use `SELECT DISTINCT` in unnested intermediate models (`STRING_TO_ARRAY` + `UNNEST`) to prevent intra-row duplicates.
- **Incremental Fact Rules (`fct_model_metrics`):**
  - Because `strategy: timestamp` (`updated_at: last_modified`) can introduce newly discovered models with older `last_modified` timestamps, never filter with `dbt_updated_at > MAX(dbt_updated_at)`; preserve `NOT EXISTS` / `EXISTS` version checks.
- **3.28M-Row Performance:** Define appropriate B-tree/GIN/unique indexes in `dbt_project.yml` for high-volume tables; avoid accidental fan-out joins.
- **Dagster Lineage Protection:** Preserve `config.meta.dagster.asset_key` in `_sources.yml` and refresh `target/manifest.json` via `dbt parse`.

---

## 3. Mandatory Verification
1. Run `dbt parse --profiles-dir .` with zero errors.
2. When PostgreSQL is reachable, run `dbt build --select <model>+` and confirm all data tests pass.
3. Add column descriptions and appropriate tests (`not_null`, `unique`, `relationships`, `accepted_values`, bounds checks) in the corresponding `_*.yml` file for every new model/column.

---

## 4. Mandatory Handoff Report Format
1. **Added / Modified Models:** Model name, layer (`stg`/`int`/`dim`/`fct`/`mart`), materialization, grain, and rationale.
2. **Schema, Version & Gateway Impact:** Column or `latest_version` changes and `sync_gateways.py` status (`dbt_api`, `dbt_orch`).
3. **Added / Updated dbt Tests:** Exact data integrity issue each test guards against.
4. **3.28M-Row Performance & Full-Refresh Notes:** Whether `--full-refresh` or new indexes are required.
5. **Verification Output:** Summary of `dbt parse` / `dbt build` results.
