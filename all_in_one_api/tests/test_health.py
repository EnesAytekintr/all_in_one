import pytest
from httpx import ASGITransport, AsyncClient
from fastapi import status
from database import get_db
from main import app


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    response = await client.get("/api/v1/health/")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "healthy"}
    assert response.headers.get("cache-control") == "no-store"


@pytest.mark.asyncio
async def test_health_live_endpoint(client: AsyncClient):
    response = await client.get("/api/v1/health/live")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "ok"}
    assert response.headers.get("cache-control") == "no-store"


@pytest.mark.asyncio
async def test_health_check_not_rate_limited(client: AsyncClient):
    for _ in range(35):
        response = await client.get("/api/v1/health/")
        assert response.status_code == status.HTTP_200_OK


@pytest.mark.asyncio
async def test_health_check_database_unavailable():
    class FailingSession:
        async def execute(self, _query):
            raise RuntimeError("connection refused")

    async def override_failing_db():
        yield FailingSession()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_failing_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            response = await ac.get("/api/v1/health/")
        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert response.json() == {"detail": "Database unavailable"}
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous
