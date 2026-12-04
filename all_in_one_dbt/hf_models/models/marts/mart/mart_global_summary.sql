WITH current_models AS (
    SELECT
        model_id,
        fk_author_id,
        downloads
    FROM {{ ref('fct_model_metrics', version=1) }}
    WHERE is_current = TRUE
)

SELECT
    {{ dbt_utils.generate_surrogate_key(["'global_summary'"]) }} AS pk_global_summary_id,
    COUNT(DISTINCT model_id) AS total_models,
    COALESCE(SUM(downloads), 0) AS total_downloads,
    COUNT(DISTINCT fk_author_id) AS active_authors
FROM current_models
