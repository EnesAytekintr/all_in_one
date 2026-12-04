# API -> Web Gateway (`api_web_gateway.md`)

> Auto-synced: `.venv/bin/python .agent/scripts/sync_gateways.py --only api_web`
> Writer: `api_worker` | Reader: `web_worker` | Flow: FastAPI -> Web (unidirectional, live state)

## Rules
- Base: `/api/v1` (Nginx proxy -> `http://api:8000`; `VITE_API_BASE_URL=/api/v1`)
- Rate limit: `30/min` / IP (`rate_limit.limiter`, `--proxy-headers`) -> `429`
- `{model_id:path}`: preserve `/` via `encodeModelIdPath()` (never `%2F`); `/top/*`, `/history/*`, `/metadata/*` precede `/{model_id:path}`
- `search`: `utils.escape_like` (`\`, `%`, `_`); `datetime`: naive UTC ISO-8601 (append `Z` if TZ missing)
- Errors: `{"detail": str}` (`?` in schema = nullable)

## Endpoints
```text
GET /api/v1/models/(search?:str[1..200], pipeline_tag?:str, library_name?:str, license?:str, gated_status?:str, sort_by?:"model_id"|"downloads"|"likes"|"last_modified"='model_id', limit?:int[1..10000]=100, offset?:int[0..1000000]=0) -> ModelMetricsResponse[]  [422,429]
GET /api/v1/models/top/downloads(limit?:int[1..10000]=100, offset?:int[0..1000000]=0) -> ModelMetricsResponse[]  [422,429]
GET /api/v1/models/top/likes(limit?:int[1..10000]=100, offset?:int[0..1000000]=0) -> ModelMetricsResponse[]  [422,429]
GET /api/v1/models/history/{model_id:path}(limit?:int[1..500]=100) -> ModelMetricsResponse[]  [404,422,429]
GET /api/v1/models/metadata/{model_id:path} -> ModelMetadataResponse  [422,429]
GET /api/v1/models/item/{model_id:path} -> ModelMetricsResponse  [422,429]
GET /api/v1/models/{model_id:path} -> ModelMetricsResponse  [422,429]
GET /api/v1/authors/leaderboard(search?:str[1..200], sort_by?:"downloads"|"likes"|"models"='downloads', limit?:int[1..10000]=100, offset?:int[0..1000000]=0) -> AuthorLeaderboardResponse[]  [422,429]
GET /api/v1/authors/{author}/models(limit?:int[1..1000]=100, offset?:int[0..1000000]=0) -> AuthorModelResponse[]  [422,429]
GET /api/v1/analytics/pipelines(limit?:int[1..10000]=100, offset?:int[0..1000000]=0) -> PipelineOverviewResponse[]  [422,429]
GET /api/v1/analytics/licenses(limit?:int[1..10000]=100, offset?:int[0..1000000]=0) -> LicenseDistributionResponse[]  [422,429]
GET /api/v1/analytics/tags(limit?:int[1..10000]=100, offset?:int[0..1000000]=0) -> TagPopularityResponse[]  [422,429]
GET /api/v1/analytics/summary -> AnalyticsSummaryResponse  [429]
GET /api/v1/health/live -> HealthResponse  [429]
GET /api/v1/health/ -> HealthResponse  [429]
```

## Schemas
```text
ModelMetricsResponse { pk_model_version_id:str, model_id:str, fk_author_id:str, downloads:int, likes:int, pipeline_tag:str?, library_name:str?, license:str?, base_model:str?, gated_status:str, is_private:bool, created_at:datetime, last_modified:datetime, is_current:bool, dbt_updated_at:datetime?, dbt_valid_from:datetime?, dbt_valid_to:datetime? }
AnalyticsSummaryResponse { total_models:int, total_downloads:float, active_authors:int }
AuthorLeaderboardResponse { pk_author_leaderboard_id:str, author:str, total_models:int, total_downloads:float, total_likes:float, avg_downloads_per_model:float, avg_likes_per_model:float, first_model_created_at:datetime, last_model_created_at:datetime, rank_by_downloads:int, rank_by_likes:int }
AuthorModelResponse = ModelMetricsResponse
HealthResponse { status:str }
LicenseDistributionResponse { pk_license_distribution_id:str, license:str, total_models:int, total_downloads:float, total_likes:float, avg_downloads_per_model:float, gated_models_count:int, gated_percentage:float, market_share_percentage:float, rank_by_downloads:int }
ModelMetadataResponse { model_id:str, tags:str[], languages:str[], datasets:str[] }
PipelineOverviewResponse { pk_pipeline_overview_id:str, pipeline_tag:str, dominant_library:str?, total_models:int, total_downloads:float, total_likes:float, avg_downloads_per_model:float, avg_likes_per_model:float, market_share_percentage:float, rank_by_downloads:int }
TagPopularityResponse { pk_tag_popularity_id:str, tag:str, total_models_using_tag:int, total_downloads:float, total_tag_likes:float, avg_downloads_per_model:float, market_share_percentage:float, rank_by_downloads:int }
```
