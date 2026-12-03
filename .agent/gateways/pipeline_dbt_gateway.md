# Pipeline -> dbt Gateway (`pipeline_dbt_gateway.md`)

> Auto-synced: `.venv/bin/python .agent/scripts/sync_gateways.py --only pipeline`
> Writer: `orchestration_worker` | Reader: `dbt_worker` | Flow: Data Extracting -> Dagster Ingestion -> dbt (live state)

## Rules
- CSV: UTF-8, `DELIMITER ','`, `HEADER true` (15 cols, exact `COPY` order); `_format_field` normalizes list-typed HF fields (`license`, `base_model`, `language`, `datasets`, `tags`).
- Load mode: `TRUNCATE TABLE raw.models_raw` + `COPY ... FROM STDIN`.
- Container env: `DB_HOST=db`, `DB_PORT=5432`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DBT_PROFILES_DIR`, `CSV_PATH`, `LIMIT`, `TOKEN` (secret).

## Dagster Upstream Assets (`all_in_one_orchestration/all_in_one_orchestration/assets.py`)
```text
raw_models   key=["hf_models", "hf_models_extracting"]  group=data_extracting  deps=—
ingestion    key=["hf_models", "hf_models_ingestion"]  group=ingestion  deps=[raw_models]
```

## Raw Table (`source('hf_models', 'hf_models_raw')`)
```text
raw.models_raw { id:TEXT, author:TEXT, created_at:TEXT, last_modified:TEXT, downloads:BIGINT, likes:BIGINT, pipeline_tag:TEXT, library_name:TEXT, gated:TEXT, private:BOOLEAN, license:TEXT, base_model:TEXT, language:TEXT, datasets:TEXT, tags:TEXT }
```
