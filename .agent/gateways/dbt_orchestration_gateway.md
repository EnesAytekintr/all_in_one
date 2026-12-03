# dbt -> Orchestration Gateway (`dbt_orchestration_gateway.md`)

> Auto-synced: `.venv/bin/python .agent/scripts/sync_gateways.py --only dbt_orch`
> Writer: `dbt_worker` | Reader: `orchestration_worker` | Flow: Dagster <-> dbt return leg (asset graph/manifest, live state)

## Project & Dagster Contract
```text
project=hf_models  profile=hf_models  dir=all_in_one_dbt/hf_models  packaged=all_in_one_orchestration/dbt-project
manifest=all_in_one_dbt/hf_models/target/manifest.json  cmds=[dbt deps, dbt build]  schedule="0 0 * * 6" (all_pipeline_job, AssetSelection.all())
sync_rule: dbt_worker runs `dbt parse` after model/source changes; orchestration_worker verifies `defs.resolve_asset_graph()`
```

## Lineage (`models/staging/_sources.yml`)
```text
source=hf_models.hf_models_raw (raw.models_raw) -> dagster.asset_key=["hf_models", "hf_models_ingestion"]
dag: hf_models_extracting -> hf_models_ingestion -> scd_hf_models_snapshot -> stg_models -> int_model_*|dim_author|fct_model_metrics -> mart_*
```

## Layers (`dbt_project.yml`)
```text
snapshots        schema=snapshots  mat=snapshot(strategy=timestamp, unique_key=id, updated_at=last_modified)  tags=['snp']
staging          schema=dev        mat=view  tags=['stg']
intermediate     schema=dev        mat=table  tags=['int']
marts/dimension  schema=dev        mat=table  tags=['dim']
marts/fact       schema=dev        mat=incremental(unique_key=pk_model_version_id, on_schema_change=sync_all_columns)  tags=['fct']
marts/mart       schema=dev        mat=table  tags=['mrt']
```
