# dbt Dimensional Modeling & Transformation Layer

This subdirectory houses the analytical transformation core of the project, turning raw Hugging Face metadata into clean, Kimball-inspired star schemas, bridge models, incremental facts, and analytical marts.

---

## Layered Architecture (DAG)

```text
               ┌────────────────────────┐
               │ source: hf_models_raw  │  (PostgreSQL raw.models_raw)
               └──────────┬─────────────┘
                          │
                          ▼
               ┌────────────────────────┐
               │ scd_hf_models_snapshot │  (SCD Type 2: tracks last_modified changes)
               └──────────┬─────────────┘
                          │
                          ▼
               ┌────────────────────────┐
               │       stg_models       │  (Deduplication, type-casting, null handling)
               └──────┬─────────┬───────┘
                      │         │
          ┌───────────┘         └───────────┐
          ▼                                 ▼
┌────────────────────────┐         ┌──────────────────┐
│  Intermediate Bridges  │         │    dim_author    │
│  - int_model_tags      │         │  (Unique authors)│
│  - int_model_language  │         └────────┬─────────┘
│  - int_model_dataset   │                  │
└─────────┬──────────────┘                  │
          │         ┌───────────────────────┘
          ▼         ▼
┌──────────────────────────────────────┐
│          fct_model_metrics           │  (Incremental fact: grain = version window)
└──────────────────┬───────────────────┘
                   │
                   ├───► mart_author_leaderboard
                   ├───► mart_pipeline_overview
                   ├───► mart_tag_popularity
                   ├───► mart_license_distribution
                   └───► mart_global_summary
```

---

## Model Descriptions & Materialization Strategy

| Layer | Model Name | Materialization | Description & Business Purpose |
| :--- | :--- | :--- | :--- |
| **Snapshot** | `scd_hf_models_snapshot` | `snapshot` | Slowly Changing Dimension Type 2 using `strategy: check` on `id` (`downloads`, `likes`, `pipeline_tag`, `library_name`, `license`, `gated`, `private`, `base_model`; `invalidate_hard_deletes: false`). Preserves historical state transitions in the `snapshots` schema. |
| **Staging** | `stg_models` | `view` | Casts types, normalizes `author` (`COALESCE` -> `'unknown'`) and `gated_status` (`'false'`/`'auto'`/`'manual'`), and defaults nulls for downstream models. |
| **Intermediate** | `int_model_tags` | `table` | Bridge model normalizing cleaned model tags into individual rows with surrogate key `pk_model_tag_id` and B-tree index `(model_id, tag)`. |
| **Intermediate** | `int_model_language` | `table` | Bridge model unnesting `language` values from `cardData` into individual rows with surrogate key `pk_model_language_id` and B-tree index `(model_id, language)`. |
| **Intermediate** | `int_model_dataset` | `table` | Bridge model unnesting `datasets` values from `cardData` into individual rows with surrogate key `pk_model_datasets_id` and B-tree index `(model_id, dataset)`. |
| **Dimension** | `dim_author` | `table` | Unique list of author and organization entities with surrogate key `pk_author_id` and B-tree index `(author)`. |
| **Fact** | `fct_model_metrics` | `incremental` | Core fact table (`unique_key: pk_model_version_id`, `on_schema_change: sync_all_columns`, B-tree indexes on `pk_model_version_id`, `(is_current, downloads)`, `(is_current, likes)`, `(is_current, last_modified)`, `(is_current, model_id)`, `(model_id, dbt_valid_from, last_modified)`, and `(fk_author_id, is_current, downloads)`). Tracks version-level likes, downloads, and lifecycle flags (`is_current`). |
| **Marts** | `mart_author_leaderboard` | `table` | Author metrics: aggregated models, total downloads, total likes, and ranks with B-tree indexes on `(rank_by_downloads)`, `(rank_by_likes)`, `(total_models, rank_by_downloads)`, and `(author)`. |
| **Marts** | `mart_pipeline_overview` | `table` | Domain breakdown by `pipeline_tag`: dominant libraries, download counts, and task market share. |
| **Marts** | `mart_tag_popularity` | `table` | Tag rankings: model adoption counts, aggregated downloads, and engagement metrics. |
| **Marts** | `mart_license_distribution` | `table` | License share metrics, gated model counts, and commercial friendliness distribution. |
| **Marts** | `mart_global_summary` | `table` | Pre-aggregated single-row global KPIs (`total_models`, `total_downloads`, `active_authors`) serving low-latency `/api/v1/analytics/summary` reads. |

---

## Slowly Changing Dimensions (SCD Type 2) Implementation

To track updates across dynamic repositories (e.g., download spikes, license alterations from MIT to proprietary), snapshots are configured in `dbt_project.yml` and `snapshots/scd_hf_models_snapshot.sql`:

* **Strategy:** `check` (`downloads`, `likes`, `pipeline_tag`, `library_name`, `license`, `gated`, `private`, `base_model`)
* **Target Schema:** `snapshots`
* **Unique Key:** `id`
* **Hard Delete Invalidation:** `invalidate_hard_deletes: false` (prevents `LIMIT`-capped runs from expiring active models)

Every run computes delta rows and assigns metadata columns:
* `dbt_scd_id`: Deterministic hash representing the distinct record version.
* `dbt_valid_from`: Start timestamp of the version window.
* `dbt_valid_to`: Expiration timestamp (`NULL` if actively valid).

### Fact Table Grain & Incremental Strategy
The fact table (`models/marts/fact/fct_model_metrics.sql`) defines its granularity as **one row per model version window**. Materialization (`incremental`), `unique_key: pk_model_version_id`, `on_schema_change: sync_all_columns`, and B-tree indexes are configured centrally under `models.hf_models.marts.fact` in `dbt_project.yml`.

Instead of filtering by `dbt_updated_at > MAX(dbt_updated_at)` (which would drop newly discovered models whose `last_modified` timestamp is older than the current table max), the incremental predicate uses `NOT EXISTS` / `EXISTS` against `pk_model_version_id` so both newly inserted versions and newly expired SCD2 rows (`is_current: TRUE -> FALSE`) are captured deterministically:

```sql
WITH models AS (
    SELECT
        stg.dbt_scd_id AS pk_model_version_id,
        stg.model_id,
        {{ dbt_utils.generate_surrogate_key(['stg.author']) }} AS fk_author_id,
        stg.downloads,
        stg.likes,
        stg.pipeline_tag,
        stg.library_name,
        stg.license,
        stg.base_model,
        stg.gated_status,
        stg.is_private,
        stg.created_at,
        stg.last_modified,
        CASE
            WHEN stg.dbt_valid_to IS NULL THEN TRUE
            ELSE FALSE
        END AS is_current,
        stg.dbt_updated_at,
        stg.dbt_valid_from,
        stg.dbt_valid_to
    FROM {{ ref('stg_models', version=1) }} AS stg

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
)
SELECT * FROM models
```

---

## Dynamic Model Versioning for Downstream APIs

Intermediate bridge tables, dimensions, facts, and marts utilize dbt model versions (`_int_models.yml`, `_dim_models.yml`, `_fct_models.yml`, `_mart_models.yml`).

The downstream FastAPI backend parses these YAML definitions on startup using `latest_version` tags, constructing dynamic table bindings (e.g., `fct_model_metrics_v1`, `int_model_tags_v1`, `mart_author_leaderboard_v1`). Upgrading dbt model versions never requires breaking manual schema rewrites in the API service.

---

## CLI Usage (Standalone)

When developing or debugging inside the `orchestrator` container or local virtual environment:

```bash
# Compile and test database connection
dbt debug

# Execute snapshot tracking
dbt snapshot

# Run all models
dbt run

# Run specific layers using tags
dbt run --select tag:stg
dbt run --select tag:int
dbt run --select tag:fct
dbt run --select tag:mrts

# Execute dbt tests (uniqueness, not-null, relationships)
dbt test

# Build everything (snapshots, models, tests) sequentially
dbt build
```
