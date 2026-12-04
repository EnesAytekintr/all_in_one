from typing import Literal
from fastapi import APIRouter, HTTPException, Query, Request
from starlette import status
from database import db_dependency
from rate_limit import limiter
from utils import escape_like
from data_models import ModelDataset, ModelLanguage, ModelMetrics, ModelTag
from schemas.models import ModelMetadataResponse, ModelMetricsResponse
from sqlalchemy import func, select


models_router = APIRouter(
    prefix="/api/v1/models",
    tags=["models"]
)

MODEL_SORT_COLUMNS = {
    "model_id": ModelMetrics.model_id.asc(),
    "downloads": ModelMetrics.downloads.desc(),
    "likes": ModelMetrics.likes.desc(),
    "last_modified": ModelMetrics.last_modified.desc(),
}


@models_router.get(
        "/",
        response_model=list[ModelMetricsResponse],
        status_code=status.HTTP_200_OK)
@limiter.limit("30/minute")
async def get_models(
    request:Request,
    db: db_dependency,
    search: str | None = Query(default=None, min_length=1, max_length=200, description="Case-insensitive substring search on model_id."),
    pipeline_tag: str | None = Query(default=None),
    library_name: str | None = Query(default=None),
    license: str | None = Query(default=None),
    gated_status: str | None = Query(default=None),
    sort_by: Literal["model_id", "downloads", "likes", "last_modified"] = Query(default="model_id", description="Field used to sort results."),
    limit: int = Query(default=100, ge= 1, le=10000, description="Limit of the records to display."), 
    offset: int = Query(default=0, ge=0, le=1_000_000, description="Amount of records to skip.")):

    conditions = [ModelMetrics.is_current == True]

    if search and search.strip():
        search_clean = escape_like(search.strip())
        conditions.append(
            ModelMetrics.model_id.ilike(f"%{search_clean}%", escape="\\")
        )
    if pipeline_tag:
        conditions.append(ModelMetrics.pipeline_tag == pipeline_tag)
    if library_name:
        conditions.append(ModelMetrics.library_name == library_name)
    if license:
        conditions.append(ModelMetrics.license == license)
    if gated_status:
        conditions.append(
            func.lower(ModelMetrics.gated_status) == gated_status.strip().lower()
        )

    order_clauses = [MODEL_SORT_COLUMNS[sort_by]]
    if sort_by != "model_id":
        order_clauses.append(ModelMetrics.model_id.asc())

    query = (select(ModelMetrics)
            .where(*conditions)
            .order_by(*order_clauses)
            .offset(offset)
            .limit(limit))
    result = await db.execute(query)
    models = result.scalars().all()

    return models

@models_router.get(
        "/top/downloads",
        response_model=list[ModelMetricsResponse], 
        status_code=status.HTTP_200_OK)
@limiter.limit("30/minute")
async def get_top_downloaded(
    request:Request,
    db: db_dependency, 
    limit: int = Query(default=100, ge=1, le=10000, description="Limit of top records"),
    offset: int = Query(default=0, ge=0, le=1_000_000, description="Amount of records to skip.")):

    query = (
        select(ModelMetrics)
        .order_by(ModelMetrics.downloads.desc())
        .where(ModelMetrics.is_current == True)
        .offset(offset)
        .limit(limit)
    )

    result_raw = await db.execute(query)
    result = result_raw.scalars().all()

    return result

@models_router.get(
        "/top/likes", 
        response_model=list[ModelMetricsResponse], 
        status_code=status.HTTP_200_OK)
@limiter.limit("30/minute")
async def get_top_likes(
    request:Request,
    db: db_dependency, 
    limit: int = Query(default=100, ge=1, le=10000, description="Limit of top records"),
    offset: int = Query(default=0, ge=0, le=1_000_000, description="Amount of records to skip.")):

    query = (
        select(ModelMetrics)
        .order_by(ModelMetrics.likes.desc())
        .where(ModelMetrics.is_current == True)
        .offset(offset)
        .limit(limit)
    )

    result_raw = await db.execute(query)
    result = result_raw.scalars().all()

    return result


@models_router.get(
    "/history/{model_id:path}",
    response_model=list[ModelMetricsResponse],
    status_code=status.HTTP_200_OK,
)
@limiter.limit("30/minute")
async def get_model_history(
    request: Request,
    db: db_dependency,
    model_id: str,
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
        description="Maximum number of historical SCD Type 2 versions to return.",
    ),
):
    if not model_id or not model_id.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="model_id must not be empty",
        )

    query = (
        select(ModelMetrics)
        .where(ModelMetrics.model_id == model_id)
        .order_by(
            ModelMetrics.dbt_valid_from.desc().nulls_last(),
            ModelMetrics.last_modified.desc().nulls_last(),
            ModelMetrics.pk_model_version_id.desc(),
        )
        .limit(limit)
    )
    result = await db.execute(query)
    history = list(reversed(result.scalars().all()))

    if not history:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Model not found",
        )

    return history


@models_router.get(
    "/metadata/{model_id:path}",
    response_model=ModelMetadataResponse,
    status_code=status.HTTP_200_OK,
)
@limiter.limit("30/minute")
async def get_model_metadata(
    request: Request,
    db: db_dependency,
    model_id: str,
):
    if not model_id or not model_id.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="model_id must not be empty",
        )

    tags_query = (
        select(ModelTag.tag)
        .where(ModelTag.model_id == model_id)
        .order_by(ModelTag.tag.asc())
        .limit(500)
    )
    languages_query = (
        select(ModelLanguage.language)
        .where(ModelLanguage.model_id == model_id)
        .order_by(ModelLanguage.language.asc())
        .limit(500)
    )
    datasets_query = (
        select(ModelDataset.dataset)
        .where(ModelDataset.model_id == model_id)
        .order_by(ModelDataset.dataset.asc())
        .limit(500)
    )

    tags_result = await db.execute(tags_query)
    languages_result = await db.execute(languages_query)
    datasets_result = await db.execute(datasets_query)

    tags = list(dict.fromkeys(v for v in tags_result.scalars().all() if v))
    languages = list(dict.fromkeys(v for v in languages_result.scalars().all() if v))
    datasets = list(dict.fromkeys(v for v in datasets_result.scalars().all() if v))

    return ModelMetadataResponse(
        model_id=model_id,
        tags=tags,
        languages=languages,
        datasets=datasets,
    )


async def _fetch_current_model_by_id(db: db_dependency, model_id: str):
    query = select(ModelMetrics).where(
        ModelMetrics.is_current == True,
        ModelMetrics.model_id == model_id,
    )
    result = await db.execute(query)
    model = result.scalars().first()
    if not model:
        raise HTTPException(status_code=404, detail="No model found with this id.")
    return model


@models_router.get(
    "/item/{model_id:path}",
    response_model=ModelMetricsResponse,
    status_code=status.HTTP_200_OK,
)
@limiter.limit("30/minute")
async def get_model_by_item_id(
    request: Request,
    db: db_dependency,
    model_id: str,
):
    return await _fetch_current_model_by_id(db, model_id)


@models_router.get(
    "/{model_id:path}",
    response_model=ModelMetricsResponse,
    status_code=status.HTTP_200_OK,
)
@limiter.limit("30/minute")
async def get_model_by_id(
    request: Request,
    db: db_dependency,
    model_id: str,
):
    return await _fetch_current_model_by_id(db, model_id)

