from datetime import datetime
import pytest
from httpx import AsyncClient
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from data_models import (
    GlobalSummary,
    LicenseDistribution,
    ModelMetrics,
    PipelineOverview,
    TagPopularity,
)


@pytest.mark.asyncio
async def test_get_license_distribution(client: AsyncClient, db_session: AsyncSession):
    entry = LicenseDistribution(
        pk_license_distribution_id="lic_1",
        license="apache-2.0",
        total_models=5000,
        total_downloads=1000000,
        total_likes=50000,
        avg_downloads_per_model=200.0,
        gated_models_count=50,
        gated_percentage=1.0,
        market_share_percentage=45.5,
        rank_by_downloads=1,
    )
    db_session.add(entry)
    await db_session.commit()

    response = await client.get("/api/v1/analytics/licenses")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert len(data) == 1
    assert data[0]["license"] == "apache-2.0"
    assert data[0]["market_share_percentage"] == 45.5


@pytest.mark.asyncio
async def test_get_pipeline_overview(client: AsyncClient, db_session: AsyncSession):
    entry = PipelineOverview(
        pk_pipeline_overview_id="pipe_1",
        pipeline_tag="text-generation",
        dominant_library="transformers",
        total_models=1200,
        total_downloads=500000,
        total_likes=25000,
        avg_downloads_per_model=416.6,
        avg_likes_per_model=20.8,
        market_share_percentage=35.5,
        rank_by_downloads=1,
    )
    db_session.add(entry)
    await db_session.commit()

    response = await client.get("/api/v1/analytics/pipelines")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert len(data) == 1
    assert data[0]["pipeline_tag"] == "text-generation"
    assert data[0]["dominant_library"] == "transformers"


@pytest.mark.asyncio
async def test_get_tag_popularity(client: AsyncClient, db_session: AsyncSession):
    entry = TagPopularity(
        pk_tag_popularity_id="tag_1",
        tag="pytorch",
        total_models_using_tag=850,
        total_downloads=900000,
        total_tag_likes=45000,
        avg_downloads_per_model=1058.8,
        market_share_percentage=28.4,
        rank_by_downloads=1,
    )
    db_session.add(entry)
    await db_session.commit()

    response = await client.get("/api/v1/analytics/tags")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert len(data) == 1
    assert data[0]["tag"] == "pytorch"
    assert data[0]["rank_by_downloads"] == 1


@pytest.mark.asyncio
async def test_get_analytics_summary_empty(client: AsyncClient):
    response = await client.get("/api/v1/analytics/summary")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "total_models": 0,
        "total_downloads": 0.0,
        "active_authors": 0,
    }


@pytest.mark.asyncio
async def test_get_analytics_summary_current_only_and_distinct(
    client: AsyncClient, db_session: AsyncSession
):
    now = datetime(2026, 3, 1, 12, 0, 0)
    db_session.add_all(
        [
            ModelMetrics(
                pk_model_version_id="sum_old",
                model_id="org-a/m1",
                fk_author_id="auth_a",
                downloads=999999,
                likes=10,
                gated_status="false",
                is_private=False,
                created_at=now,
                last_modified=now,
                is_current=False,
            ),
            ModelMetrics(
                pk_model_version_id="sum_curr_1",
                model_id="org-a/m1",
                fk_author_id="auth_a",
                downloads=1000,
                likes=50,
                gated_status="false",
                is_private=False,
                created_at=now,
                last_modified=now,
                is_current=True,
            ),
            ModelMetrics(
                pk_model_version_id="sum_curr_2",
                model_id="org-a/m2",
                fk_author_id="auth_a",
                downloads=2500,
                likes=80,
                gated_status="false",
                is_private=False,
                created_at=now,
                last_modified=now,
                is_current=True,
            ),
            ModelMetrics(
                pk_model_version_id="sum_curr_3",
                model_id="org-b/m3",
                fk_author_id="auth_b",
                downloads=500,
                likes=20,
                gated_status="false",
                is_private=False,
                created_at=now,
                last_modified=now,
                is_current=True,
            ),
        ]
    )
    await db_session.commit()

    response = await client.get("/api/v1/analytics/summary")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "total_models": 3,
        "total_downloads": 4000.0,
        "active_authors": 2,
    }


@pytest.mark.asyncio
async def test_get_analytics_summary_prefers_global_summary_mart(
    client: AsyncClient, db_session: AsyncSession
):
    db_session.add(
        GlobalSummary(
            pk_global_summary_id="global_1",
            total_models=3280000,
            total_downloads=95000000000,
            active_authors=661000,
        )
    )
    await db_session.commit()

    response = await client.get("/api/v1/analytics/summary")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "total_models": 3280000,
        "total_downloads": 95000000000.0,
        "active_authors": 661000,
    }


@pytest.mark.asyncio
async def test_analytics_pagination_validation(client: AsyncClient):
    for path in (
        "/api/v1/analytics/pipelines",
        "/api/v1/analytics/licenses",
        "/api/v1/analytics/tags",
    ):
        res_limit = await client.get(f"{path}?limit=0")
        assert res_limit.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        res_offset = await client.get(f"{path}?offset=1000001")
        assert res_offset.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
