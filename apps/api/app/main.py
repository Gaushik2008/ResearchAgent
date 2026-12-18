import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text

from app.api.v1 import auth, research
from app.api.v1 import settings as settings_router
from app.core.config import settings
from app.core.database import close_db, engine, init_db
from app.core.logging import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("starting_up", environment=settings.ENVIRONMENT)
    if settings.is_development:
        await init_db()
    elif settings.SECRET_KEY.startswith("dev-secret-"):
        raise RuntimeError("Set a private SECRET_KEY")
    yield
    logger.info("shutting_down")
    await close_db()


app = FastAPI(
    title="ResearchAgent API",
    description="Autonomous Multi-Agent Research Platform API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.is_development else None,
    redoc_url="/redoc" if settings.is_development else None,
    openapi_url="/openapi.json" if settings.is_development else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.NEXT_PUBLIC_APP_URL] if not settings.is_development else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next: Callable) -> Response:
    logger.info(
        "request_started",
        method=request.method,
        url=request.url.path,
        client=request.client.host if request.client else None,
    )
    response = await call_next(request)
    logger.info(
        "request_completed",
        method=request.method,
        url=request.url.path,
        status_code=response.status_code,
    )
    return response  # type: ignore[no-any-return]


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled_exception",
        method=request.method,
        url=request.url.path,
        error=str(exc),
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


@app.get("/api/v1/health", tags=["Health"])
async def health_check() -> dict:
    return {"status": "healthy", "service": "research-agent-api", "version": "0.1.0"}


@app.get("/api/v1/readiness", tags=["Health"])
async def readiness_check(response: Response) -> dict:
    async def probe() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1 FROM research_checkpoints LIMIT 1"))
        async with Redis.from_url(settings.REDIS_URL) as redis:
            await redis.ping()

    try:
        await asyncio.wait_for(probe(), timeout=4)
    except Exception:
        response.status_code = 503
        return {"status": "unavailable"}
    return {"status": "ready", "service": "research-agent-api"}


app.include_router(auth.router, prefix="/api/v1", tags=["Authentication"])
app.include_router(settings_router.router, prefix="/api/v1/settings", tags=["Configuration"])
app.include_router(research.router, prefix="/api/v1/research", tags=["Research"])


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.is_development,
        log_level=settings.LOG_LEVEL.lower(),
    )
