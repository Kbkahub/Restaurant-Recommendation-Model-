"""FastAPI application factory for the recommendation service."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.routes import router
from src.orchestration.recommender import Recommender
from src.store.restaurant_store import RestaurantStore

# Ensure deploy logs (Railway) show store/ingest progress.
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(levelname)s %(name)s: %(message)s",
    force=True,
)
logger = logging.getLogger(__name__)

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def _cors_config() -> tuple[list[str], str | None]:
    """Return ``(exact_origins, origin_regex)`` for CORSMiddleware."""
    try:
        from src.config import get_settings

        settings = get_settings()
        exact = settings.cors_origin_list()
        regex = settings.cors_origin_regex()
        if not exact and not regex:
            return DEFAULT_CORS_ORIGINS, None
        return exact, regex
    except Exception:
        return DEFAULT_CORS_ORIGINS, None


def create_app(
    *,
    store: RestaurantStore | None = None,
    recommender: Recommender | None = None,
    cors_origins: list[str] | None = None,
    cors_origin_regex: str | None = None,
    auto_init: bool = True,
) -> FastAPI:
    """
    Build the FastAPI app.

    Production: ``create_app()`` loads the restaurant store and Groq client on startup
    in a background task so the process can bind to ``PORT`` quickly (Railway health
    checks). Tests: pass ``store`` / ``recommender`` and ``auto_init=False``.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        init_task: asyncio.Task[None] | None = None
        if auto_init:
            app.state.store = None
            app.state.recommender = None

            async def _load_services() -> None:
                loaded_store: RestaurantStore | None = None
                loaded_recommender: Recommender | None = None
                logger.info("Background init: loading restaurant store…")
                try:
                    loaded_store = await asyncio.to_thread(RestaurantStore)
                    logger.info(
                        "Background init: store ready (%s restaurants)",
                        len(loaded_store) if loaded_store is not None else 0,
                    )
                except Exception:
                    logger.exception("Failed to load restaurant store")
                if loaded_store is not None:
                    try:
                        loaded_recommender = await asyncio.to_thread(
                            Recommender, store=loaded_store
                        )
                        logger.info("Background init: recommender ready")
                    except Exception:
                        logger.exception("Failed to initialize recommender")
                app.state.store = loaded_store
                app.state.recommender = loaded_recommender
                if loaded_store is None:
                    logger.error(
                        "Background init finished without a store; "
                        "/locations and /recommendations will return 503"
                    )

            init_task = asyncio.create_task(_load_services())
            app.state.init_task = init_task
        else:
            app.state.store = store
            app.state.recommender = recommender
            app.state.init_task = None

        try:
            yield
        finally:
            if init_task is not None and not init_task.done():
                init_task.cancel()
                try:
                    await init_task
                except asyncio.CancelledError:
                    pass

    application = FastAPI(
        title="Restaurant Recommendation API",
        version="0.1.0",
        description=(
            "Filter real Zomato restaurants and rank them with Groq. "
            "This OpenAPI schema is the contract for the web frontend."
        ),
        lifespan=lifespan,
    )

    if cors_origins is not None:
        origins = cors_origins
        origin_regex = cors_origin_regex
    else:
        origins, origin_regex = _cors_config()

    application.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_origin_regex=origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(router)

    @application.exception_handler(Exception)
    async def unhandled_error(_request: Request, exc: Exception) -> JSONResponse:
        from fastapi.exceptions import RequestValidationError
        from starlette.exceptions import HTTPException as StarletteHTTPException

        if isinstance(exc, (StarletteHTTPException, RequestValidationError)):
            raise exc
        logger.exception("Unhandled API error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": {"message": "Internal server error"}},
        )

    return application


app = create_app()
