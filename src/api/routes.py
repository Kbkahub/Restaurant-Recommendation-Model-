"""HTTP routes for the restaurant recommendation API."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status

from src.api.deps import get_recommender, get_store
from src.api.schemas import HealthResponse, RecommendationResponse, UserPreferences
from src.llm.groq_client import GroqAuthError, GroqClientError
from src.orchestration.recommender import Recommender
from src.store.restaurant_store import RestaurantStore

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/", tags=["meta"], summary="API index")
def root() -> dict[str, str]:
    """Avoid a confusing 404 if someone opens the API port in a browser."""
    return {
        "service": "Table & Taste API",
        "docs": "/docs",
        "health": "/health",
        "locations": "/locations",
        "cuisines": "/cuisines",
        "recommendations": "/recommendations",
    }


def _configured_model() -> str | None:
    try:
        from src.config import get_settings

        return get_settings().groq_model
    except Exception:
        return None


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service health check",
    tags=["meta"],
)
def health(request: Request) -> HealthResponse:
    """
    Liveness probe for Railway / load balancers.

    Always returns HTTP 200 while the process is up. Readiness is conveyed in the
    body via ``store_loaded`` / ``status`` so deploys do not fail during dataset ingest.
    """
    store = getattr(request.app.state, "store", None)
    recommender = getattr(request.app.state, "recommender", None)
    if store is None:
        return HealthResponse(
            status="starting",
            store_loaded=False,
            recommender_ready=False,
            restaurant_count=0,
            model=_configured_model(),
        )
    return HealthResponse(
        status="ok",
        store_loaded=True,
        recommender_ready=recommender is not None,
        restaurant_count=len(store),
        model=_configured_model(),
    )


@router.get(
    "/locations",
    response_model=list[str],
    summary="Distinct locations for the location combobox",
    tags=["catalog"],
)
def list_locations(store: RestaurantStore = Depends(get_store)) -> list[str]:
    return store.get_locations()


@router.get(
    "/cuisines",
    response_model=list[str],
    summary="Distinct cuisines for the cuisine combobox",
    tags=["catalog"],
)
def list_cuisines(store: RestaurantStore = Depends(get_store)) -> list[str]:
    return store.get_cuisines()


@router.post(
    "/recommendations",
    response_model=RecommendationResponse,
    summary="Rank restaurants for the given preferences",
    tags=["recommendations"],
)
def create_recommendations(
    preferences: UserPreferences,
    recommender: Recommender = Depends(get_recommender),
) -> RecommendationResponse:
    """
    Filter candidates then rank with Groq.

    Always returns 200 when the pipeline runs: empty lists include a user-facing
    ``message``; Groq fallback sets ``metadata.degraded_mode``.
    """
    try:
        response = recommender.recommend(preferences)
    except GroqAuthError:
        logger.warning("Groq authentication failed during recommend")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": (
                    "The ranking service is not configured. "
                    "Set GROQ_API_KEY from https://console.groq.com/keys"
                )
            },
        ) from None
    except GroqClientError as exc:
        logger.warning("Groq client error escaped orchestrator: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": (
                    "The ranking service is temporarily unavailable. Please try again."
                )
            },
        ) from None

    if preferences.additional_preferences_truncated:
        response.metadata["additional_preferences_truncated"] = True

    return response
