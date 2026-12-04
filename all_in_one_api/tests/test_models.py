import pytest
from datetime import datetime, timezone
from httpx import AsyncClient
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from data_models import ModelDataset, ModelLanguage, ModelMetrics, ModelTag


@pytest.mark.asyncio
async def test_get_models_pagination_and_filters(client: AsyncClient, db_session: AsyncSession):
    now = datetime.now(timezone.utc)
    m1 = ModelMetrics(
        pk_model_version_id="v1",
        model_id="meta-llama/Llama-3-8B",
        fk_author_id="meta",
        downloads=1000,
        likes=100,
        pipeline_tag="text-generation",
        library_name="transformers",
        license="llama3",
        gated_status="auto",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=True,
    )
    m2 = ModelMetrics(
        pk_model_version_id="v2",
        model_id="bert-base-uncased",
        fk_author_id="google",
        downloads=5000,
        likes=300,
        pipeline_tag="fill-mask",
        library_name="transformers",
        license="apache-2.0",
        gated_status="false",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=True,
    )
    db_session.add_all([m1, m2])
    await db_session.commit()

    res_filter = await client.get("/api/v1/models/?pipeline_tag=fill-mask")
    assert res_filter.status_code == status.HTTP_200_OK
    data_filter = res_filter.json()
    assert len(data_filter) == 1
    assert data_filter[0]["model_id"] == "bert-base-uncased"

    res_page = await client.get("/api/v1/models/?limit=1&offset=0")
    assert res_page.status_code == status.HTTP_200_OK
    assert len(res_page.json()) == 1


@pytest.mark.asyncio
async def test_top_downloads_descending_order(client: AsyncClient, db_session: AsyncSession):
    now = datetime.now(timezone.utc)
    m_low = ModelMetrics(
        pk_model_version_id="1", model_id="low-model", fk_author_id="a",
        downloads=10, likes=1, gated_status="false", is_private=False,
        created_at=now, last_modified=now, is_current=True
    )
    m_high = ModelMetrics(
        pk_model_version_id="2", model_id="high-model", fk_author_id="b",
        downloads=99999, likes=500, gated_status="false", is_private=False,
        created_at=now, last_modified=now, is_current=True
    )
    db_session.add_all([m_low, m_high])
    await db_session.commit()

    response = await client.get("/api/v1/models/top/downloads?limit=10")
    assert response.status_code == status.HTTP_200_OK
    items = response.json()
    assert items[0]["model_id"] == "high-model"
    assert items[0]["downloads"] == 99999


@pytest.mark.asyncio
async def test_get_model_by_id_success_and_404(client: AsyncClient, db_session: AsyncSession):
    now = datetime.now(timezone.utc)
    m = ModelMetrics(
        pk_model_version_id="v_target", model_id="target-model", fk_author_id="auth",
        downloads=500, likes=50, gated_status="false", is_private=False,
        created_at=now, last_modified=now, is_current=True
    )
    db_session.add(m)
    await db_session.commit()

    res_ok = await client.get("/api/v1/models/target-model")
    assert res_ok.status_code == status.HTTP_200_OK
    assert res_ok.json()["model_id"] == "target-model"

    res_fail = await client.get("/api/v1/models/non-existing-model")
    assert res_fail.status_code == status.HTTP_404_NOT_FOUND

@pytest.mark.asyncio
async def test_top_likes_descending_order(client: AsyncClient, db_session: AsyncSession):
    now = datetime.now(timezone.utc)
    m_low = ModelMetrics(
        pk_model_version_id="1", model_id="low-likes", fk_author_id="a",
        downloads=100, likes=5, gated_status="false", is_private=False,
        created_at=now, last_modified=now, is_current=True
    )
    m_high = ModelMetrics(
        pk_model_version_id="2", model_id="high-likes", fk_author_id="b",
        downloads=50, likes=9999, gated_status="false", is_private=False,
        created_at=now, last_modified=now, is_current=True
    )
    db_session.add_all([m_low, m_high])
    await db_session.commit()

    response = await client.get("/api/v1/models/top/likes?limit=10")
    assert response.status_code == status.HTTP_200_OK
    items = response.json()
    assert items[0]["model_id"] == "high-likes"
    assert items[0]["likes"] == 9999

@pytest.mark.asyncio
async def test_get_models_scd2_only_returns_current(client: AsyncClient, db_session: AsyncSession):
    now = datetime.now(timezone.utc)
    m_old = ModelMetrics(
        pk_model_version_id="scd_old_v1",
        model_id="deepseek-ai/DeepSeek-V3",
        fk_author_id="deepseek-pk",
        downloads=1000,
        likes=50,
        gated_status="false",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=False, 
    )
    m_new = ModelMetrics(
        pk_model_version_id="scd_new_v2",
        model_id="deepseek-ai/DeepSeek-V3",
        fk_author_id="deepseek-pk",
        downloads=50000,
        likes=2500,
        gated_status="false",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=True,  
    )
    db_session.add_all([m_old, m_new])
    await db_session.commit()

    response = await client.get("/api/v1/models/")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()

    assert len(data) == 1
    assert data[0]["pk_model_version_id"] == "scd_new_v2"
    assert data[0]["downloads"] == 50000


@pytest.mark.asyncio
async def test_get_model_by_id_with_slash_path(client: AsyncClient, db_session: AsyncSession):
    now = datetime.now(timezone.utc)
    m = ModelMetrics(
        pk_model_version_id="v_slash",
        model_id="meta-llama/Meta-Llama-3-70B",
        fk_author_id="meta-pk",
        downloads=75000,
        likes=3200,
        gated_status="auto",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=True,
    )
    db_session.add(m)
    await db_session.commit()

    response = await client.get("/api/v1/models/meta-llama/Meta-Llama-3-70B")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["model_id"] == "meta-llama/Meta-Llama-3-70B"
    assert data["downloads"] == 75000


@pytest.mark.asyncio
async def test_get_models_invalid_pagination_parameters(client: AsyncClient):
    res_zero = await client.get("/api/v1/models/?limit=0")
    assert res_zero.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    res_overflow = await client.get("/api/v1/models/?limit=50000")
    assert res_overflow.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    res_neg_offset = await client.get("/api/v1/models/?offset=-1")
    assert res_neg_offset.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.asyncio
async def test_get_models_search_case_insensitive_and_current_only(
    client: AsyncClient, db_session: AsyncSession
):
    now = datetime.now(timezone.utc)
    m_match = ModelMetrics(
        pk_model_version_id="s1",
        model_id="meta-llama/Llama-3.1-8B-Instruct",
        fk_author_id="meta",
        downloads=50000,
        likes=1200,
        pipeline_tag="text-generation",
        gated_status="auto",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=True,
    )
    m_old_match = ModelMetrics(
        pk_model_version_id="s2",
        model_id="meta-llama/Llama-3.1-8B-Instruct",
        fk_author_id="meta",
        downloads=1000,
        likes=50,
        pipeline_tag="text-generation",
        gated_status="auto",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=False,
    )
    m_other = ModelMetrics(
        pk_model_version_id="s3",
        model_id="openai/whisper-large-v3",
        fk_author_id="openai",
        downloads=90000,
        likes=3000,
        pipeline_tag="automatic-speech-recognition",
        gated_status="False",
        is_private=False,
        created_at=now,
        last_modified=now,
        is_current=True,
    )
    db_session.add_all([m_match, m_old_match, m_other])
    await db_session.commit()

    res = await client.get("/api/v1/models/?search=LLAMA")
    assert res.status_code == status.HTTP_200_OK
    items = res.json()
    assert len(items) == 1
    assert items[0]["pk_model_version_id"] == "s1"


@pytest.mark.asyncio
async def test_get_models_filtered_sort_by_options(
    client: AsyncClient, db_session: AsyncSession
):
    t1 = datetime(2024, 1, 1, tzinfo=timezone.utc)
    t2 = datetime(2025, 6, 1, tzinfo=timezone.utc)
    t3 = datetime(2026, 2, 1, tzinfo=timezone.utc)

    m_a = ModelMetrics(
        pk_model_version_id="sort1",
        model_id="org/a-most-downloads",
        fk_author_id="org",
        downloads=90000,
        likes=100,
        pipeline_tag="text-generation",
        gated_status="False",
        is_private=False,
        created_at=t1,
        last_modified=t1,
        is_current=True,
    )
    m_b = ModelMetrics(
        pk_model_version_id="sort2",
        model_id="org/b-most-likes",
        fk_author_id="org",
        downloads=10000,
        likes=5000,
        pipeline_tag="text-generation",
        gated_status="False",
        is_private=False,
        created_at=t1,
        last_modified=t2,
        is_current=True,
    )
    m_c = ModelMetrics(
        pk_model_version_id="sort3",
        model_id="org/c-newest",
        fk_author_id="org",
        downloads=500,
        likes=20,
        pipeline_tag="text-generation",
        gated_status="False",
        is_private=False,
        created_at=t1,
        last_modified=t3,
        is_current=True,
    )
    db_session.add_all([m_a, m_b, m_c])
    await db_session.commit()

    res_dl = await client.get(
        "/api/v1/models/?pipeline_tag=text-generation&sort_by=downloads"
    )
    assert res_dl.status_code == status.HTTP_200_OK
    assert [m["model_id"] for m in res_dl.json()] == [
        "org/a-most-downloads",
        "org/b-most-likes",
        "org/c-newest",
    ]

    res_likes = await client.get(
        "/api/v1/models/?pipeline_tag=text-generation&sort_by=likes"
    )
    assert res_likes.status_code == status.HTTP_200_OK
    assert res_likes.json()[0]["model_id"] == "org/b-most-likes"

    res_recent = await client.get(
        "/api/v1/models/?pipeline_tag=text-generation&sort_by=last_modified"
    )
    assert res_recent.status_code == status.HTTP_200_OK
    assert res_recent.json()[0]["model_id"] == "org/c-newest"

    res_invalid = await client.get("/api/v1/models/?sort_by=invalid_field")
    assert res_invalid.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.asyncio
async def test_get_model_history_chronological_scd2_and_slash_id(
    client: AsyncClient, db_session: AsyncSession
):
    t1 = datetime(2024, 1, 10, tzinfo=timezone.utc)
    t2 = datetime(2024, 6, 15, tzinfo=timezone.utc)
    t3 = datetime(2025, 2, 20, tzinfo=timezone.utc)

    v3_current = ModelMetrics(
        pk_model_version_id="hist_v3",
        model_id="meta-llama/Llama-3-8B",
        fk_author_id="meta",
        downloads=500000,
        likes=15000,
        pipeline_tag="text-generation",
        gated_status="auto",
        is_private=False,
        created_at=t1,
        last_modified=t3,
        is_current=True,
        dbt_valid_from=t3,
        dbt_valid_to=None,
    )
    v1_oldest = ModelMetrics(
        pk_model_version_id="hist_v1",
        model_id="meta-llama/Llama-3-8B",
        fk_author_id="meta",
        downloads=10000,
        likes=500,
        pipeline_tag="text-generation",
        gated_status="auto",
        is_private=False,
        created_at=t1,
        last_modified=t1,
        is_current=False,
        dbt_valid_from=t1,
        dbt_valid_to=t2,
    )
    v2_mid = ModelMetrics(
        pk_model_version_id="hist_v2",
        model_id="meta-llama/Llama-3-8B",
        fk_author_id="meta",
        downloads=120000,
        likes=4200,
        pipeline_tag="text-generation",
        gated_status="auto",
        is_private=False,
        created_at=t1,
        last_modified=t2,
        is_current=False,
        dbt_valid_from=t2,
        dbt_valid_to=t3,
    )
    other_model = ModelMetrics(
        pk_model_version_id="hist_other",
        model_id="google/gemma-2b",
        fk_author_id="google",
        downloads=999,
        likes=10,
        gated_status="false",
        is_private=False,
        created_at=t1,
        last_modified=t1,
        is_current=True,
        dbt_valid_from=t1,
        dbt_valid_to=None,
    )
    db_session.add_all([v3_current, v1_oldest, v2_mid, other_model])
    await db_session.commit()

    res = await client.get("/api/v1/models/history/meta-llama/Llama-3-8B")
    assert res.status_code == status.HTTP_200_OK
    items = res.json()
    assert [item["pk_model_version_id"] for item in items] == [
        "hist_v1",
        "hist_v2",
        "hist_v3",
    ]
    assert [item["is_current"] for item in items] == [False, False, True]
    assert [item["downloads"] for item in items] == [10000, 120000, 500000]

    res_limited = await client.get(
        "/api/v1/models/history/meta-llama/Llama-3-8B?limit=2"
    )
    assert res_limited.status_code == status.HTTP_200_OK
    limited_items = res_limited.json()
    assert [item["pk_model_version_id"] for item in limited_items] == [
        "hist_v2",
        "hist_v3",
    ]
    assert [item["is_current"] for item in limited_items] == [False, True]


@pytest.mark.asyncio
async def test_get_model_history_404_and_invalid_limit(client: AsyncClient):
    res_404 = await client.get("/api/v1/models/history/unknown-org/no-such-model")
    assert res_404.status_code == status.HTTP_404_NOT_FOUND
    assert res_404.json()["detail"] == "Model not found"

    res_zero = await client.get("/api/v1/models/history/org/model?limit=0")
    assert res_zero.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    res_too_high = await client.get("/api/v1/models/history/org/model?limit=501")
    assert res_too_high.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.asyncio
async def test_get_model_metadata_sorted_and_slash_id(
    client: AsyncClient, db_session: AsyncSession
):
    target_id = "Qwen/Qwen2.5-7B-Instruct"
    db_session.add_all([
        ModelTag(pk_model_tag_id="t1", model_id=target_id, tag="transformers"),
        ModelTag(pk_model_tag_id="t2", model_id=target_id, tag="chat"),
        ModelTag(pk_model_tag_id="t3", model_id=target_id, tag="pytorch"),
        ModelTag(pk_model_tag_id="t_other", model_id="other/model", tag="unrelated"),
        ModelLanguage(pk_model_language_id="l1", model_id=target_id, language="zh"),
        ModelLanguage(pk_model_language_id="l2", model_id=target_id, language="en"),
        ModelLanguage(pk_model_language_id="l_other", model_id="other/model", language="fr"),
        ModelDataset(pk_model_datasets_id="d1", model_id=target_id, dataset="wikipedia"),
        ModelDataset(pk_model_datasets_id="d2", model_id=target_id, dataset="c4"),
        ModelDataset(pk_model_datasets_id="d_other", model_id="other/model", dataset="mnist"),
    ])
    await db_session.commit()

    res = await client.get(f"/api/v1/models/metadata/{target_id}")
    assert res.status_code == status.HTTP_200_OK
    assert res.json() == {
        "model_id": target_id,
        "tags": ["chat", "pytorch", "transformers"],
        "languages": ["en", "zh"],
        "datasets": ["c4", "wikipedia"],
    }


@pytest.mark.asyncio
async def test_get_model_metadata_empty_returns_empty_lists(client: AsyncClient):
    res = await client.get("/api/v1/models/metadata/sparse-org/no-metadata-model")
    assert res.status_code == status.HTTP_200_OK
    assert res.json() == {
        "model_id": "sparse-org/no-metadata-model",
        "tags": [],
        "languages": [],
        "datasets": [],
    }


@pytest.mark.asyncio
async def test_get_models_search_like_escape_and_large_offset_validation(
    client: AsyncClient, db_session: AsyncSession
):
    now = datetime.now(timezone.utc)
    db_session.add_all([
        ModelMetrics(
            pk_model_version_id="esc1",
            model_id="org/regular-model",
            fk_author_id="org",
            downloads=100,
            likes=10,
            gated_status="false",
            is_private=False,
            created_at=now,
            last_modified=now,
            is_current=True,
        ),
        ModelMetrics(
            pk_model_version_id="esc2",
            model_id="org/100%-quantized",
            fk_author_id="org",
            downloads=200,
            likes=20,
            gated_status="false",
            is_private=False,
            created_at=now,
            last_modified=now,
            is_current=True,
        ),
    ])
    await db_session.commit()

    res_pct = await client.get("/api/v1/models/?search=%25")
    assert res_pct.status_code == status.HTTP_200_OK
    assert [m["model_id"] for m in res_pct.json()] == ["org/100%-quantized"]

    res_huge_offset = await client.get("/api/v1/models/?offset=99999999999999999999")
    assert res_huge_offset.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.asyncio
async def test_empty_model_id_rejected_on_metadata_and_history(client: AsyncClient):
    res_meta_empty = await client.get("/api/v1/models/metadata/")
    assert res_meta_empty.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    res_meta_spaces = await client.get("/api/v1/models/metadata/%20%20")
    assert res_meta_spaces.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    res_hist_empty = await client.get("/api/v1/models/history/")
    assert res_hist_empty.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT



@pytest.mark.asyncio
async def test_get_models_combined_filters_like_escaping_and_whitespace(
    client: AsyncClient, db_session: AsyncSession
):
    now = datetime(2026, 4, 1, 10, 0, 0)
    db_session.add_all(
        [
            ModelMetrics(
                pk_model_version_id="flt_1",
                model_id="org/under_score\\model",
                fk_author_id="auth_f",
                downloads=500,
                likes=20,
                pipeline_tag="text-generation",
                library_name="transformers",
                license="mit",
                gated_status="auto",
                is_private=False,
                created_at=now,
                last_modified=now,
                is_current=True,
            ),
            ModelMetrics(
                pk_model_version_id="flt_2",
                model_id="org/underXscoreYmodel",
                fk_author_id="auth_f",
                downloads=800,
                likes=30,
                pipeline_tag="text-generation",
                library_name="diffusers",
                license="apache-2.0",
                gated_status="false",
                is_private=False,
                created_at=now,
                last_modified=now,
                is_current=True,
            ),
            ModelMetrics(
                pk_model_version_id="flt_inactive",
                model_id="org/archived-only",
                fk_author_id="auth_f",
                downloads=100,
                likes=5,
                pipeline_tag="text-generation",
                library_name="transformers",
                license="mit",
                gated_status="auto",
                is_private=False,
                created_at=now,
                last_modified=now,
                is_current=False,
            ),
        ]
    )
    await db_session.commit()

    res_filters = await client.get(
        "/api/v1/models/?library_name=transformers&license=mit&gated_status=auto"
    )
    assert res_filters.status_code == status.HTTP_200_OK
    assert [m["model_id"] for m in res_filters.json()] == ["org/under_score\\model"]

    res_underscore = await client.get("/api/v1/models/?search=under_score")
    assert res_underscore.status_code == status.HTTP_200_OK
    assert [m["model_id"] for m in res_underscore.json()] == ["org/under_score\\model"]

    res_backslash = await client.get("/api/v1/models/?search=score%5Cmodel")
    assert res_backslash.status_code == status.HTTP_200_OK
    assert [m["model_id"] for m in res_backslash.json()] == ["org/under_score\\model"]

    res_ws = await client.get("/api/v1/models/?search=%20%20")
    assert res_ws.status_code == status.HTTP_200_OK
    assert len(res_ws.json()) == 2

    res_archived = await client.get("/api/v1/models/org/archived-only")
    assert res_archived.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.asyncio
async def test_get_model_item_prefix_avoids_namespace_collision_and_null_history(
    client: AsyncClient, db_session: AsyncSession
):
    t1 = datetime(2026, 1, 1, 0, 0, 0)
    t2 = datetime(2026, 2, 1, 0, 0, 0)
    db_session.add_all(
        [
            ModelMetrics(
                pk_model_version_id="col_v1",
                model_id="history/sample-model",
                fk_author_id="auth_h",
                downloads=100,
                likes=5,
                gated_status="false",
                is_private=False,
                created_at=t1,
                last_modified=t1,
                is_current=False,
                dbt_valid_from=None,
                dbt_valid_to=t2,
            ),
            ModelMetrics(
                pk_model_version_id="col_v2",
                model_id="history/sample-model",
                fk_author_id="auth_h",
                downloads=250,
                likes=12,
                gated_status="false",
                is_private=False,
                created_at=t1,
                last_modified=t2,
                is_current=True,
                dbt_valid_from=t2,
                dbt_valid_to=None,
            ),
        ]
    )
    await db_session.commit()

    res_item = await client.get("/api/v1/models/item/history/sample-model")
    assert res_item.status_code == status.HTTP_200_OK
    assert res_item.json()["model_id"] == "history/sample-model"
    assert res_item.json()["downloads"] == 250

    res_hist = await client.get("/api/v1/models/history/history/sample-model")
    assert res_hist.status_code == status.HTTP_200_OK
    assert [m["pk_model_version_id"] for m in res_hist.json()] == ["col_v1", "col_v2"]

