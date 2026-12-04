import os
from pathlib import Path
import sys
from dagster import AssetExecutionContext, asset
from dagster_dbt import DbtCliResource, dbt_assets
import psycopg2

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.append(str(BASE_DIR))

from all_in_one_data_extracting.model_extracting import models_to_csv
from .project import hf_models_project


def _parse_limit(raw_value: str | None, default: int | None = 100000) -> int | None:
    if raw_value is None:
        return default
    cleaned = raw_value.strip().lower()
    if not cleaned or cleaned == "none":
        return None
    parsed = int(cleaned)
    return parsed if parsed > 0 else None


def _count_csv_rows(csv_path: str) -> int:
    if not os.path.isfile(csv_path):
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    with open(csv_path, "r", encoding="utf-8") as f:
        header = f.readline()
        if not header.strip():
            return 0
        return sum(1 for line in f if line.strip())


@asset(
    key_prefix=["hf_models"],
    name="hf_models_extracting",
    group_name="data_extracting",
    description="Runs model_extracting.py script and streams metadata into CSV.",
)
def raw_models(context: AssetExecutionContext) -> int:
    limit = _parse_limit(os.getenv("LIMIT"), default=100000)

    csv_path = os.getenv(
        "CSV_PATH",
        str(
            BASE_DIR
            / "all_in_one_data_extracting"
            / "model_data"
            / "model.csv"
        ),
    )

    context.log.info(
        f"model_extracting.py running... Target: {csv_path}, Limit: {limit}"
    )

    total_extracted = models_to_csv(csv_path=csv_path, limit=limit)
    context.log.info(f"{total_extracted} rows turned into CSV.")

    return total_extracted


@asset(
    key_prefix=["hf_models"],
    name="hf_models_ingestion",
    deps=[raw_models],
    group_name="ingestion",
    description="Loads generated CSV to Postgres raw.models_raw table.",
)
def ingestion(context: AssetExecutionContext) -> int:
    csv_path = os.getenv(
        "CSV_PATH",
        str(
            BASE_DIR
            / "all_in_one_data_extracting"
            / "model_data"
            / "model.csv"
        ),
    )
    min_rows = int(os.getenv("MIN_INGESTION_ROWS", "1"))
    row_count = _count_csv_rows(csv_path)
    if row_count < min_rows:
        raise ValueError(
            f"Refusing to truncate raw.models_raw: CSV has {row_count} rows (minimum required: {min_rows})."
        )

    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "hf_models_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "postgres"),
    )
    cur = conn.cursor()
    try:
        cur.execute("CREATE SCHEMA IF NOT EXISTS raw;")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS raw.models_raw (
                id TEXT,
                author TEXT,
                created_at TEXT,
                last_modified TEXT,
                downloads BIGINT,
                likes BIGINT,
                pipeline_tag TEXT,
                library_name TEXT,
                gated TEXT,
                private BOOLEAN,
                license TEXT,
                base_model TEXT,
                language TEXT,
                datasets TEXT,
                tags TEXT
            );
        """)

        cur.execute("TRUNCATE TABLE raw.models_raw;")
        with open(csv_path, "r", encoding="utf-8") as f:
            cur.copy_expert(
                """
                    COPY raw.models_raw (
                        id, author, created_at, last_modified, downloads, likes,
                        pipeline_tag, library_name, gated, private, license,
                        base_model, language, datasets, tags
                    ) FROM STDIN WITH (FORMAT csv, HEADER true, DELIMITER ',');
                """,
                f,
            )
        conn.commit()
        context.log.info(f"raw.models_raw table successfully loaded ({row_count} rows)!")
    finally:
        cur.close()
        conn.close()

    return row_count


@dbt_assets(manifest=hf_models_project.manifest_path, name="hf_models_dbt_assets")
def hf_models_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
    dbt.cli(["deps"]).wait()
    yield from dbt.cli(["build"], context=context).stream()
