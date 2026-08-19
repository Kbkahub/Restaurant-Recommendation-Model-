"""FastAPI dependencies that read application state."""

from __future__ import annotations

from fastapi import HTTPException, Request, status

from src.orchestration.recommender import Recommender
from src.store.restaurant_store import RestaurantStore


def get_store(request: Request) -> RestaurantStore:
    store = getattr(request.app.state, "store", None)
    if store is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"message": "Service initializing. Restaurant data is not loaded yet."},
        )
    return store


def get_recommender(request: Request) -> Recommender:
    recommender = getattr(request.app.state, "recommender", None)
    if recommender is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": (
                    "Recommendation service is not ready. "
                    "Confirm the dataset is ingested and GROQ_API_KEY is set."
                )
            },
        )
    return recommender
