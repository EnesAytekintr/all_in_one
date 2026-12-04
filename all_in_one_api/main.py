import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from routers import analytics, author, models, health
from rate_limit import limiter
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

app = FastAPI()
app.state.limiter = limiter

cors_origins_env = os.getenv("CORS_ORIGINS", "*")
cors_origins = [origin.strip() for origin in cors_origins_env.split(",") if origin.strip()]
cache_max_age = int(os.getenv("HTTP_CACHE_MAX_AGE", "3600"))

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_cache_control_header(request: Request, call_next):
    response = await call_next(request)
    if request.method == "GET" and response.status_code == 200:
        path = request.url.path
        if path.startswith("/api/v1/health"):
            response.headers["Cache-Control"] = "no-store"
        elif cache_max_age > 0 and path.startswith(
            ("/api/v1/analytics/", "/api/v1/models/", "/api/v1/authors/")
        ):
            response.headers["Cache-Control"] = (
                f"public, max-age={cache_max_age}, stale-while-revalidate=86400"
            )
    return response


app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.include_router(models.models_router)
app.include_router(author.authors_router)
app.include_router(analytics.analytics_router)
app.include_router(health.health_router)
