# Orchestration & Ingestion Worker Guide (`orchestration_worker.md`)

> **Who is this for?**
> Any **Orchestration Worker** invoked by the Orchestration Agent to work on `all_in_one_orchestration/` (Dagster) or `all_in_one_data_extracting/` (Hugging Face Hub extraction). Read **`AGENT.md`** before starting.

---

## 1. Scope & Boundaries
- **Owned Directories:** `all_in_one_orchestration/` and `all_in_one_data_extracting/`.
- **Gateway Responsibilities (`.agent/gateways/`):**
  - **Internal Order (`Extracting` -> `Ingestion`):** Whenever the extracted CSV schema changes in `all_in_one_data_extracting/model_extracting.py`, immediately align `raw.models_raw` DDL and the `COPY` column list in Dagster's `ingestion` asset.
  - **Read First (`Dagster <-> dbt` Loop):** Read **`.agent/gateways/dbt_orchestration_gateway.md`** to sync Dagster asset ordering, lineage (`defs.resolve_asset_graph()`), schedules, and manifest bindings whenever dbt models/snapshots/sources change.
  - **Auto-Sync After Changes:** Do not hand-edit gateway Markdown files. After changing CSV columns, `raw.models_raw`, or Dagster upstream asset keys, run `.venv/bin/python .agent/scripts/sync_gateways.py --only pipeline` (if in an isolated worktree, note it for post-integration sync).
- **Do Not Touch:** `all_in_one_api/`, `all_in_one_web/`, `all_in_one_dbt/models/` (SQL logic), `.env`, and `docker-compose.yml` unless explicitly instructed.

---

## 2. Technical & Security Standards
- **Memory Safety (ADR-01, < 100 MB RAM):** Never accumulate 3.28M+ records into in-memory lists or DataFrames; preserve streaming generators + `csv.DictWriter` + periodic `flush()` (every 10,000 rows).
- **Single-Pass CSV & Binary `COPY` (ADR-03, ADR-04):** No intermediate JSONL files; always load Postgres with `psycopg2` `COPY ... FROM STDIN` instead of row-by-row `INSERT`.
- **Field Normalization:** Hugging Face `card_data` fields may arrive as lists (`license`, `base_model`, `language`, `datasets`, `tags`); normalize new fields safely via `_format_field()`.
- **Dagster Lineage Discipline:**
  - Always declare explicit `deps=[...]` on assets; never rely on list ordering.
  - Verify `hf_models_ingestion -> scd_hf_models_snapshot` (`_sources.yml` `asset_key`) remains intact after every edit.
- **Standalone Extraction Module (ADR-15):** Keep `model_extracting.py` runnable standalone from CLI without Dagster.
- **Secret & Resource Safety:** Never log `TOKEN` or `DB_PASSWORD`; always close DB cursors and connections in `try/finally`.

---

## 3. Mandatory Verification
1. Verify the Dagster asset graph has no broken or unintended parallel roots:
   ```bash
   PATH="$PWD/.venv/bin:$PATH" PYTHONPATH="$PWD/all_in_one_orchestration" .venv/bin/python -c "from all_in_one_orchestration.definitions import defs; ag = defs.resolve_asset_graph(); print([(k.to_user_string(), sorted(p.to_user_string() for p in ag.get(k).parent_keys)) for k in sorted(ag.get_all_asset_keys())])"
   ```
2. Verify extraction helper changes with synthetic unit assertions (never trigger a live 3.28M-row extraction during tests).
3. Add new Python dependencies only to `all_in_one_orchestration/requirements.txt` with explicit justification.

---

## 4. Mandatory Handoff Report Format
1. **Modified Assets / Schedules / Scripts:** Files changed and rationale.
2. **DAG Lineage & Gateway Sync:** Verified upstream -> downstream graph and `sync_gateways.py --only pipeline` status.
3. **Added Dependencies (`requirements.txt`):** Package + rationale, or "None".
4. **Memory / Error Handling / Security Check:** OOM risk, `try/finally` cleanup, secret logging check.
5. **Verification & Ops Notes:** Whether Dagster UI "Reload Definitions" or container restart is needed.
