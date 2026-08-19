"""FastAPI application factory for the recommendation service."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.routes import router
from src.orchestration.recommender import Recommender
from src.store.restaurant_store import RestaurantStore

logger = logging.getLogger(__name__)

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def _cors_origins() -> list[str]:
    try:
        from src.config import get_settings

        origins = get_settings().cors_origin_list()
        return origins or DEFAULT_CORS_ORIGINS
    except Exception:
        return DEFAULT_CORS_ORIGINS


def create_app(
    *,
    store: RestaurantStore | None = None,
    recommender: Recommender | None = None,
    cors_origins: list[str] | None = None,
    auto_init: bool = True,
) -> FastAPI:
    """
    Build the FastAPI app.

    Production: ``create_app()`` loads the restaurant store and Groq client on startup.
    Tests: pass ``store`` / ``recommender`` and ``auto_init=False`` to skip disk and Groq.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if auto_init:
            loaded_store: RestaurantStore | None = None
            loaded_recommender: Recommender | None = None
            try:
                loaded_store = RestaurantStore()
            except Exception:
                logger.exception("Failed to load restaurant store")
            if loaded_store is not None:
                try:
                    loaded_recommender = Recommender(store=loaded_store)
                except Exception:
                    logger.exception("Failed to initialize recommender")
            app.state.store = loaded_store
            app.state.recommender = loaded_recommender
        else:
            app.state.store = store
            app.state.recommender = recommender
        yield

    application = FastAPI(
        title="Restaurant Recommendation API",
        version="0.1.0",
        description=(
            "Filter real Zomato restaurants and rank them with Groq. "
            "This OpenAPI schema is the contract for the web frontend."
        ),
        lifespan=lifespan,
    )

    origins = cors_origins if cors_origins is not None else _cors_origins()
    application.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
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
