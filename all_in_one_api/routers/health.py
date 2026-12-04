from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from starlette import status
from database import db_dependency


class HealthResponse(BaseModel):
    status: str


health_router = APIRouter(
    prefix="/api/v1/health",
    tags=["health"]
)


@health_router.get(
    "/live",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
)
async def liveness_check():
    return HealthResponse(status="ok")


@health_router.get(
    "/",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
)
async def health_check(db: db_dependency):
    try:
        result_raw = await db.execute(select(1))
        result = result_raw.scalars().first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        )

    if result != 1:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        )

    return HealthResponse(status="healthy")
