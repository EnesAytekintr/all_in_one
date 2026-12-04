WITH source AS (
    SELECT
        COALESCE(NULLIF(TRIM(author), ''), 'unknown') AS author
    FROM {{ ref('stg_models', version=1) }}
),

final AS (
    SELECT
        {{ dbt_utils.generate_surrogate_key(['author']) }} AS pk_author_id,
        author
    FROM source
    GROUP BY author
)

SELECT * FROM final
