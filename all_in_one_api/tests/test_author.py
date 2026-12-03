import pytest
from datetime import datetime, timezone
from httpx import AsyncClient
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from data_models import AuthorLeaderboard, ModelMetrics, Author


@pytest.mark.asyncio
async def test_get_author_leaderboard_empty(client: AsyncClient):
    response = await client.get("/api/v1/authors/leaderboard")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == []


@pytest.mark.asyncio
async def test_get_author_leaderboard_success(client: AsyncClient, db_session: AsyncSession):
    entry = AuthorLeaderboard(
        pk_author_leaderboard_id="lead_1",
        author="meta-llama",
        total_models=15,
        total_downloads=100000,
        total_likes=5000,
        avg_downloads_per_model=6666.6,
        avg_likes_per_model=333.3,
        first_model_created_at=datetime.now(timezone.utc),
        last_model_created_at=datetime.now(timezone.utc),
        rank_by_downloads=1,
        rank_by_likes=1,
    )
    db_session.add(entry)
    await db_session.commit()

    response = await client.get("/api/v1/authors/leaderboard")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert len(data) == 1
    assert data[0]["author"] == "meta-llama"
    assert data[0]["rank_by_downloads"] == 1


@pytest.mark.asyncio
async def test_get_author_models(client: AsyncClient, db_session: AsyncSession):
    now = datetime.now(timezone.utc)

    author_pk = "meta-llama-pk"
    author_obj = Author(
        pk_author_id=author_pk,
        author="meta-llama"
    )
    db_session.add(author_obj)

    m1 = ModelMetrics(
        pk_model_version_id="v1_meta",
        model_id="meta-llama/Llama-3-8B",
        fk_author_id=author_pk, 
        downloads=50000,
        likes=2000,
        gated_status="auto",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=True,
    )
    m2_old = ModelMetrics(
        pk_model_version_id="v0_meta",
        model_id="meta-llama/Llama-2-7B",
        fk_author_id=author_pk, 
        downloads=10000,
        likes=500,
        gated_status="auto",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=False,  
    )
    m3_google = ModelMetrics(
        pk_model_version_id="v1_google",
        model_id="google/gemma-7b",
        fk_author_id="google-pk",
        downloads=30000,
        likes=1500,
        gated_status="manual",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=True,
    )
    db_session.add_all([m1, m2_old, m3_google])
    await db_session.commit()

    response = await client.get("/api/v1/authors/meta-llama/models")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert len(data) == 1
    assert data[0]["model_id"] == "meta-llama/Llama-3-8B"


def _make_leaderboard_entry(
    pk: str,
    author: str,
    total_models: int,
    total_downloads: int,
    total_likes: int,
    rank_by_downloads: int,
    rank_by_likes: int,
) -> AuthorLeaderboard:
    now = datetime.now(timezone.utc)
    return AuthorLeaderboard(
        pk_author_leaderboard_id=pk,
        author=author,
        total_models=total_models,
        total_downloads=total_downloads,
        total_likes=total_likes,
        avg_downloads_per_model=total_downloads / max(total_models, 1),
        avg_likes_per_model=total_likes / max(total_models, 1),
        first_model_created_at=now,
        last_model_created_at=now,
        rank_by_downloads=rank_by_downloads,
        rank_by_likes=rank_by_likes,
    )


@pytest.mark.asyncio
async def test_get_author_leaderboard_search_case_insensitive_and_like_escape(
    client: AsyncClient, db_session: AsyncSession
):
    db_session.add_all([
        _make_leaderboard_entry("a1", "meta-llama", 20, 500000, 12000, 1, 2),
        _make_leaderboard_entry("a2", "Meta_AI", 10, 200000, 8000, 2, 3),
        _make_leaderboard_entry("a3", "MetaXAI", 5, 100000, 1000, 3, 4),
        _make_leaderboard_entry("a4", "google", 100, 400000, 20000, 4, 1),
    ])
    await db_session.commit()

    res_ci = await client.get("/api/v1/authors/leaderboard?search=META")
    assert res_ci.status_code == status.HTTP_200_OK
    assert [row["author"] for row in res_ci.json()] == [
        "meta-llama",
        "Meta_AI",
        "MetaXAI",
    ]

    res_escape = await client.get("/api/v1/authors/leaderboard?search=Meta_AI")
    assert res_escape.status_code == status.HTTP_200_OK
    assert [row["author"] for row in res_escape.json()] == ["Meta_AI"]

    res_none = await client.get("/api/v1/authors/leaderboard?search=nonexistent-author")
    assert res_none.status_code == status.HTTP_200_OK
    assert res_none.json() == []


@pytest.mark.asyncio
async def test_get_author_leaderboard_sort_by_options(
    client: AsyncClient, db_session: AsyncSession
):
    db_session.add_all([
        _make_leaderboard_entry("s1", "dl-leader", 10, 900000, 1000, 1, 3),
        _make_leaderboard_entry("s2", "likes-leader", 50, 300000, 50000, 2, 1),
        _make_leaderboard_entry("s3", "models-tie-higher-dl", 50, 500000, 5000, 1, 2),
        _make_leaderboard_entry("s4", "models-leader", 120, 100000, 200, 4, 4),
    ])
    await db_session.commit()

    res_dl = await client.get("/api/v1/authors/leaderboard?sort_by=downloads")
    assert res_dl.status_code == status.HTTP_200_OK
    assert res_dl.json()[0]["rank_by_downloads"] == 1
    assert res_dl.json()[-1]["author"] == "models-leader"

    res_likes = await client.get("/api/v1/authors/leaderboard?sort_by=likes")
    assert res_likes.status_code == status.HTTP_200_OK
    assert [row["author"] for row in res_likes.json()] == [
        "likes-leader",
        "models-tie-higher-dl",
        "dl-leader",
        "models-leader",
    ]

    res_models = await client.get("/api/v1/authors/leaderboard?sort_by=models")
    assert res_models.status_code == status.HTTP_200_OK
    assert [row["author"] for row in res_models.json()] == [
        "models-leader",
        "models-tie-higher-dl",
        "likes-leader",
        "dl-leader",
    ]


@pytest.mark.asyncio
async def test_get_author_leaderboard_combined_search_sort_pagination_and_validation(
    client: AsyncClient, db_session: AsyncSession
):
    db_session.add_all([
        _make_leaderboard_entry("c1", "open-alpha", 5, 300000, 1000, 1, 3),
        _make_leaderboard_entry("c2", "open-beta", 30, 200000, 9000, 2, 1),
        _make_leaderboard_entry("c3", "open-gamma", 15, 100000, 4000, 3, 2),
        _make_leaderboard_entry("c4", "closed-delta", 99, 999999, 99999, 1, 1),
    ])
    await db_session.commit()

    res = await client.get(
        "/api/v1/authors/leaderboard?search=open&sort_by=likes&limit=1&offset=1"
    )
    assert res.status_code == status.HTTP_200_OK
    data = res.json()
    assert len(data) == 1
    assert data[0]["author"] == "open-gamma"

    res_invalid_sort = await client.get(
        "/api/v1/authors/leaderboard?sort_by=total_downloads"
    )
    assert res_invalid_sort.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    res_empty_search = await client.get("/api/v1/authors/leaderboard?search=")
    assert res_empty_search.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    # Huge offset must return 422 instead of 500 OverflowError
    res_huge_offset = await client.get(
        "/api/v1/authors/leaderboard?offset=99999999999999999999"
    )
    assert res_huge_offset.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    # %25 decodes to '%' and must NOT match all authors
    res_pct_search = await client.get("/api/v1/authors/leaderboard?search=%25")
    assert res_pct_search.status_code == status.HTTP_200_OK
    assert res_pct_search.json() == []

    # Whitespace-only search is safely ignored (no error, returns unfiltered leaderboard)
    res_ws_search = await client.get("/api/v1/authors/leaderboard?search=%20%20")
    assert res_ws_search.status_code == status.HTTP_200_OK
    assert len(res_ws_search.json()) == 4

