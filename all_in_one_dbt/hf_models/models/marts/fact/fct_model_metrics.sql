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
