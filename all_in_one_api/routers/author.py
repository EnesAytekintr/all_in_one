from typing import Literal

from fastapi import APIRouter, Query, Request
from sqlalchemy import select
from starlette import status
from data_models import Author, AuthorLeaderboard, ModelMetrics
from database import db_dependency
from rate_limit import limiter
from utils import escape_like
from schemas.author import AuthorLeaderboardResponse, AuthorModelResponse

authors_router = APIRouter(
	prefix="/api/v1/authors",
	tags=["authors"],
)

AUTHOR_SORT_COLUMNS: dict[str, tuple] = {
	"downloads": (AuthorLeaderboard.rank_by_downloads.asc(),),
	"likes": (AuthorLeaderboard.rank_by_likes.asc(),),
	"models": (
		AuthorLeaderboard.total_models.desc(),
		AuthorLeaderboard.rank_by_downloads.asc(),
	),
}


@authors_router.get(
	"/leaderboard",
	response_model=list[AuthorLeaderboardResponse],
	status_code=status.HTTP_200_OK,
)
@limiter.limit("30/minute")
async def get_author_leaderboard(
	request: Request,
	db: db_dependency,
	search: str | None = Query(
		default=None,
		min_length=1,
		max_length=200,
		description="Case-insensitive substring search on author name.",
	),
	sort_by: Literal["downloads", "likes", "models"] = Query(
		default="downloads",
		description="Sort order for the author leaderboard.",
	),
	limit: int = Query(default=100, ge=1, le=10000),
	offset: int = Query(default=0, ge=0, le=1_000_000),
):
	query = select(AuthorLeaderboard)

	if search and search.strip():
		search_clean = escape_like(search.strip())
		query = query.where(
			AuthorLeaderboard.author.ilike(f"%{search_clean}%", escape="\\")
		)

	query = (
		query
		.order_by(*AUTHOR_SORT_COLUMNS[sort_by])
		.offset(offset)
		.limit(limit)
	)
	result = await db.execute(query)
	return result.scalars().all()


@authors_router.get(
	"/{author}/models",
	response_model=list[AuthorModelResponse],
	status_code=status.HTTP_200_OK,
)
@limiter.limit("30/minute")
async def get_author_models(
	request:Request,
	author: str,
	db: db_dependency,
	limit: int = Query(default=100, ge=1, le=1000),
	offset: int = Query(default=0, ge=0, le=1_000_000),
):
	query = (
		select(ModelMetrics)
		.join(Author, ModelMetrics.fk_author_id == Author.pk_author_id)
		.where(Author.author == author, ModelMetrics.is_current == True)
		.order_by(ModelMetrics.downloads.desc(), ModelMetrics.model_id)
		.offset(offset)
		.limit(limit)
	)
	result = await db.execute(query)
	return result.scalars().all()
