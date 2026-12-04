# dbt -> API Gateway (`dbt_api_gateway.md`)

> Auto-synced: `.venv/bin/python .agent/scripts/sync_gateways.py --only dbt_api`
> Writer: `dbt_worker` | Reader: `api_worker` | Flow: dbt Warehouse -> FastAPI ORM (unidirectional, live state)

## Rules
- Dynamic table binding: `all_in_one_api/data_models.py` reads `latest_version` from dbt YAMLs -> `dev.<model>_v<N>`.
- SCD2 (`fct_model_metrics`): current queries require `is_current=TRUE`; timestamps are naive UTC (`TIMESTAMP`).
- Notation: `!`=NOT NULL, `?`=NULLABLE, `[PK]`=Primary Key, `[UQ]`=Unique. `api_access` guides `dbt_worker` indexing at 3.28M-row scale.

## Tables & Schemas
```text
fct_model_metrics -> dev.fct_model_metrics_v1  (ORM:ModelMetrics, v1, yaml:models/marts/fact/_fct_models.yml, idx:[btree(pk_model_version_id), btree(is_current, downloads), btree(is_current, likes), btree(is_current, last_modified), btree(is_current, model_id), btree(model_id, dbt_valid_from, last_modified), btree(fk_author_id, is_current, downloads)])
  api_access: WHERE is_current=TRUE + model_id ILIKE '%...%' / pipeline_tag / library_name / license / gated_status + ORDER BY downloads|likes|last_modified DESC; history: WHERE model_id=? ORDER BY dbt_valid_from DESC, last_modified DESC LIMIT N; summary: COUNT(DISTINCT model_id), SUM(downloads), COUNT(DISTINCT fk_author_id) WHERE is_current=TRUE
  cols: { pk_model_version_id:str![PK], model_id:str!, fk_author_id:str!, downloads:bigint!, likes:bigint!, pipeline_tag:str?, library_name:str?, license:str?, base_model:str?, gated_status:str!, is_private:bool!, created_at:datetime!, last_modified:datetime!, is_current:bool!, dbt_updated_at:datetime?, dbt_valid_from:datetime?, dbt_valid_to:datetime? }

dim_author -> dev.dim_author_v1  (ORM:Author, v1, yaml:models/marts/dimension/_dim_models.yml, idx:[])
  api_access: JOIN ON pk_author_id WHERE author=? (GET /authors/{author}/models)
  cols: { pk_author_id:str![PK], author:str![UQ] }

int_model_tags -> dev.int_model_tags_v1  (ORM:ModelTag, v1, yaml:models/intermediate/_int_models.yml, idx:[])
  api_access: WHERE model_id=? ORDER BY tag ASC LIMIT 500 (GET /models/metadata/{id})
  cols: { pk_model_tag_id:str![PK], model_id:str!, tag:str! }

int_model_language -> dev.int_model_language_v1  (ORM:ModelLanguage, v1, yaml:models/intermediate/_int_models.yml, idx:[])
  api_access: WHERE model_id=? ORDER BY language ASC LIMIT 500 (GET /models/metadata/{id})
  cols: { pk_model_language_id:str![PK], model_id:str!, language:str! }

int_model_dataset -> dev.int_model_dataset_v1  (ORM:ModelDataset, v1, yaml:models/intermediate/_int_models.yml, idx:[])
  api_access: WHERE model_id=? ORDER BY dataset ASC LIMIT 500 (GET /models/metadata/{id})
  cols: { pk_model_datasets_id:str![PK], model_id:str!, dataset:str! }

mart_author_leaderboard -> dev.mart_author_leaderboard_v1  (ORM:AuthorLeaderboard, v1, yaml:models/marts/mart/_mart_models.yml, idx:[])
  api_access: WHERE author ILIKE '%...%' + ORDER BY rank_by_downloads ASC / rank_by_likes ASC / total_models DESC, rank_by_downloads ASC (~661K rows)
  cols: { pk_author_leaderboard_id:str![PK], author:str![UQ], total_models:bigint!, total_downloads:numeric!, total_likes:numeric!, avg_downloads_per_model:numeric!, avg_likes_per_model:numeric!, first_model_created_at:datetime!, last_model_created_at:datetime!, rank_by_downloads:bigint!, rank_by_likes:bigint! }

mart_license_distribution -> dev.mart_license_distribution_v1  (ORM:LicenseDistribution, v1, yaml:models/marts/mart/_mart_models.yml, idx:[])
  api_access: ORDER BY rank_by_downloads ASC (GET /analytics/licenses)
  cols: { pk_license_distribution_id:str![PK], license:str!, total_models:bigint!, total_downloads:numeric!, total_likes:numeric!, avg_downloads_per_model:numeric!, gated_models_count:bigint!, gated_percentage:numeric!, market_share_percentage:numeric!, rank_by_downloads:bigint![UQ] }

mart_pipeline_overview -> dev.mart_pipeline_overview_v1  (ORM:PipelineOverview, v1, yaml:models/marts/mart/_mart_models.yml, idx:[])
  api_access: ORDER BY rank_by_downloads ASC (GET /analytics/pipelines)
  cols: { pk_pipeline_overview_id:str![PK], pipeline_tag:str![UQ], dominant_library:str?, total_models:bigint!, total_downloads:numeric!, total_likes:numeric!, avg_downloads_per_model:numeric!, avg_likes_per_model:numeric!, market_share_percentage:numeric!, rank_by_downloads:bigint![UQ] }

mart_tag_popularity -> dev.mart_tag_popularity_v1  (ORM:TagPopularity, v1, yaml:models/marts/mart/_mart_models.yml, idx:[])
  api_access: WHERE tag IS NOT NULL ORDER BY rank_by_downloads ASC (GET /analytics/tags)
  cols: { pk_tag_popularity_id:str![PK], tag:str![UQ], total_models_using_tag:bigint!, total_downloads:numeric!, total_tag_likes:numeric!, avg_downloads_per_model:numeric!, market_share_percentage:numeric!, rank_by_downloads:bigint![UQ] }

mart_global_summary -> dev.mart_global_summary_v1  (ORM:GlobalSummary, v1, yaml:models/marts/mart/_mart_models.yml, idx:[])
  api_access: SELECT * LIMIT 1 (GET /analytics/summary, single-row pre-aggregated KPIs)
  cols: { pk_global_summary_id:str![PK], total_models:bigint!, total_downloads:numeric!, active_authors:bigint! }
```
