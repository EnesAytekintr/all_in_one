from database import Base
from sqlalchemy import BigInteger, Boolean, Column, DateTime, Numeric, String
from pathlib import Path
import yaml

BASE_DIR = Path(__file__).resolve().parent.parent

fct_path = BASE_DIR / "all_in_one_dbt/hf_models/models/marts/fact/_fct_models.yml"
dim_path = BASE_DIR / "all_in_one_dbt/hf_models/models/marts/dimension/_dim_models.yml"
mart_path = BASE_DIR / "all_in_one_dbt/hf_models/models/marts/mart/_mart_models.yml"
int_path = BASE_DIR / "all_in_one_dbt/hf_models/models/intermediate/_int_models.yml"

def _load_models_by_name(path: Path) -> dict[str, dict]:
    if not path.is_file():
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        models = (yaml.safe_load(handle) or {}).get("models", [])
    return {model["name"]: model for model in models}


facts_by_name = _load_models_by_name(fct_path)
dimensions_by_name = _load_models_by_name(dim_path)
marts_by_name = _load_models_by_name(mart_path)
intermediates_by_name = _load_models_by_name(int_path)

fct_model_version = facts_by_name.get("fct_model_metrics", {}).get("latest_version", "1")
dim_model_version = dimensions_by_name.get("dim_author", {}).get("latest_version", "1")

tag_popularity_version = marts_by_name.get("mart_tag_popularity", {}).get("latest_version", "1")
license_distribution_version = marts_by_name.get("mart_license_distribution", {}).get("latest_version", "1")
pipeline_overview_version = marts_by_name.get("mart_pipeline_overview", {}).get("latest_version", "1")
author_leaderboard_version = marts_by_name.get("mart_author_leaderboard", {}).get("latest_version", "1")
global_summary_version = marts_by_name.get("mart_global_summary", {}).get("latest_version", "1")

model_tags_version = intermediates_by_name.get("int_model_tags", {}).get("latest_version", "1")
model_language_version = intermediates_by_name.get("int_model_language", {}).get("latest_version", "1")
model_dataset_version = intermediates_by_name.get("int_model_dataset", {}).get("latest_version", "1")

class ModelMetrics(Base):
    __tablename__ = f"fct_model_metrics_v{fct_model_version}"
    __table_args__ = {"schema": "dev"}

    pk_model_version_id = Column(String, primary_key=True)
    model_id = Column(String, nullable=False)
    fk_author_id = Column(String, nullable=False)
    downloads = Column(BigInteger, nullable=False)
    likes = Column(BigInteger, nullable=False)
    pipeline_tag = Column(String)       
    library_name = Column(String)
    license = Column(String)
    base_model = Column(String)
    gated_status = Column(String, nullable=False)
    is_private = Column(Boolean, nullable=False)
    created_at = Column(DateTime, nullable=False)
    last_modified = Column(DateTime, nullable=False)
    is_current = Column(Boolean, nullable=False)
    dbt_updated_at = Column(DateTime)
    dbt_valid_from = Column(DateTime)
    dbt_valid_to = Column(DateTime)


class Author(Base):
    __tablename__ = f"dim_author_v{dim_model_version}"
    __table_args__ = {"schema": "dev"}

    pk_author_id = Column(String, primary_key=True)
    author = Column(String, nullable=False, unique=True)


class AuthorLeaderboard(Base):
    __tablename__ = f"mart_author_leaderboard_v{author_leaderboard_version}"
    __table_args__ = {"schema": "dev"}

    pk_author_leaderboard_id = Column(String, primary_key=True)
    author = Column(String, nullable=False, unique=True)
    total_models = Column(BigInteger, nullable=False)
    total_downloads = Column(Numeric, nullable=False)
    total_likes = Column(Numeric, nullable=False)
    avg_downloads_per_model = Column(Numeric, nullable=False)
    avg_likes_per_model = Column(Numeric, nullable=False)
    first_model_created_at = Column(DateTime, nullable=False)
    last_model_created_at = Column(DateTime, nullable=False)
    rank_by_downloads = Column(BigInteger, nullable=False)
    rank_by_likes = Column(BigInteger, nullable=False)


class LicenseDistribution(Base):
    __tablename__ = f"mart_license_distribution_v{license_distribution_version}"
    __table_args__ = {"schema": "dev"}

    pk_license_distribution_id = Column(String, primary_key=True)
    license = Column(String, nullable=False)
    total_models = Column(BigInteger, nullable=False)
    total_downloads = Column(Numeric, nullable=False)
    total_likes = Column(Numeric, nullable=False)
    avg_downloads_per_model = Column(Numeric, nullable=False)
    gated_models_count = Column(BigInteger, nullable=False)
    gated_percentage = Column(Numeric, nullable=False)
    market_share_percentage = Column(Numeric, nullable=False)
    rank_by_downloads = Column(BigInteger, nullable=False, unique=True)


class PipelineOverview(Base):
    __tablename__ = f"mart_pipeline_overview_v{pipeline_overview_version}"
    __table_args__ = {"schema": "dev"}

    pk_pipeline_overview_id = Column(String, primary_key=True)
    pipeline_tag = Column(String, nullable=False, unique=True)
    dominant_library = Column(String)
    total_models = Column(BigInteger, nullable=False)
    total_downloads = Column(Numeric, nullable=False)
    total_likes = Column(Numeric, nullable=False)
    avg_downloads_per_model = Column(Numeric, nullable=False)
    avg_likes_per_model = Column(Numeric, nullable=False)
    market_share_percentage = Column(Numeric, nullable=False)
    rank_by_downloads = Column(BigInteger, nullable=False, unique=True)


class TagPopularity(Base):
    __tablename__ = f"mart_tag_popularity_v{tag_popularity_version}"
    __table_args__ = {"schema": "dev"}

    pk_tag_popularity_id = Column(String, primary_key=True)
    tag = Column(String, nullable=False, unique=True)
    total_models_using_tag = Column(BigInteger, nullable=False)
    total_downloads = Column(Numeric, nullable=False)
    total_tag_likes = Column(Numeric, nullable=False)
    avg_downloads_per_model = Column(Numeric, nullable=False)
    market_share_percentage = Column(Numeric, nullable=False)
    rank_by_downloads = Column(BigInteger, nullable=False, unique=True)


class ModelTag(Base):
    __tablename__ = f"int_model_tags_v{model_tags_version}"
    __table_args__ = {"schema": "dev"}

    pk_model_tag_id = Column(String, primary_key=True)
    model_id = Column(String, nullable=False)
    tag = Column(String, nullable=False)


class ModelLanguage(Base):
    __tablename__ = f"int_model_language_v{model_language_version}"
    __table_args__ = {"schema": "dev"}

    pk_model_language_id = Column(String, primary_key=True)
    model_id = Column(String, nullable=False)
    language = Column(String, nullable=False)


class ModelDataset(Base):
    __tablename__ = f"int_model_dataset_v{model_dataset_version}"
    __table_args__ = {"schema": "dev"}

    pk_model_datasets_id = Column(String, primary_key=True)
    model_id = Column(String, nullable=False)
    dataset = Column(String, nullable=False)


class GlobalSummary(Base):
    __tablename__ = f"mart_global_summary_v{global_summary_version}"
    __table_args__ = {"schema": "dev"}

    pk_global_summary_id = Column(String, primary_key=True)
    total_models = Column(BigInteger, nullable=False)
    total_downloads = Column(Numeric, nullable=False)
    active_authors = Column(BigInteger, nullable=False)

