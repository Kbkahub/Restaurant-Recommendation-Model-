"""API integration tests with a fixture store and mocked recommender."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.llm.groq_client import GroqAuthError
from src.models.recommendation import Recommendation, RecommendationResponse
from src.models.restaurant import Restaurant
from src.store.restaurant_store import RestaurantStore

VITE_ORIGIN = "http://localhost:5173"


def _ranked_response() -> RecommendationResponse:
    restaurant = Restaurant(
        restaurant_id="r_1",
        name="Trattoria Milano",
        location="Indiranagar",
        cuisine="Italian, Pizza",
        rating=4.5,
        cost_for_two=1200,
    )
    return RecommendationResponse(
        summary="These Italian spots in Bangalore balance quality and mid-range pricing.",
        recommendations=[
            Recommendation(
                restaurant=restaurant,
                rank=1,
                explanation="Highly rated Italian restaurant within your medium budget.",
            )
        ],
        metadata={
            "candidates_considered": 4,
            "filters_applied": ["location", "cuisine", "rating", "budget"],
            "degraded_mode": False,
        },
        message=None,
    )


@pytest.fixture
def mock_recommender() -> MagicMock:
    recommender = MagicMock()
    recommender.recommend.return_value = _ranked_response()
    return recommender


@pytest.fixture
def client(sample_store: RestaurantStore, mock_recommender: MagicMock):
    application = create_app(
        store=sample_store,
        recommender=mock_recommender,
        cors_origins=[VITE_ORIGIN],
        auto_init=False,
    )
    with TestClient(application) as test_client:
        yield test_client


def test_health_ok(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["store_loaded"] is True
    assert body["recommender_ready"] is True
    assert body["restaurant_count"] >= 10
    assert "api_key" not in str(body).lower()
    assert "GROQ_API_KEY" not in str(body)


def test_root_api_index(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "Table & Taste API"
    assert body["health"] == "/health"
    assert body["docs"] == "/docs"
    assert "web_app" not in body


def test_locations_and_cuisines(client: TestClient):
    locations = client.get("/locations")
    cuisines = client.get("/cuisines")
    assert locations.status_code == 200
    assert cuisines.status_code == 200
    location_list = locations.json()
    cuisine_list = cuisines.json()
    assert isinstance(location_list, list)
    assert isinstance(cuisine_list, list)
    assert location_list
    assert cuisine_list
    assert "Italian" in cuisine_list
    assert location_list == sorted(location_list, key=str.lower)


def test_recommendations_success(client: TestClient, mock_recommender: MagicMock):
    payload = {
        "location": "Bangalore",
        "budget": "medium",
        "cuisine": "Italian",
        "min_rating": 4.0,
        "additional_preferences": "family-friendly, outdoor seating",
    }
    response = client.post("/recommendations", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]
    assert len(body["recommendations"]) == 1
    rec = body["recommendations"][0]
    assert rec["rank"] == 1
    assert rec["restaurant"]["name"] == "Trattoria Milano"
    assert rec["restaurant"]["cuisine"]
    assert rec["restaurant"]["rating"] == 4.5
    assert rec["restaurant"]["cost_for_two"] == 1200
    assert rec["explanation"]
    assert body["metadata"]["candidates_considered"] == 4
    mock_recommender.recommend.assert_called_once()
    prefs = mock_recommender.recommend.call_args.args[0]
    assert prefs.location == "Bangalore"
    assert prefs.budget == "medium"


def test_recommendations_empty_returns_message(client: TestClient, mock_recommender: MagicMock):
    mock_recommender.recommend.return_value = RecommendationResponse(
        recommendations=[],
        summary=None,
        metadata={"candidates_considered": 0, "degraded_mode": False},
        message="No restaurants matched your preferences. Try a different location.",
    )
    response = client.post(
        "/recommendations",
        json={"location": "Tokyo", "budget": "medium", "cuisine": "Italian", "min_rating": 4.0},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["recommendations"] == []
    assert body["message"]


def test_recommendations_degraded_mode(client: TestClient, mock_recommender: MagicMock):
    ranked = _ranked_response()
    ranked.metadata["degraded_mode"] = True
    mock_recommender.recommend.return_value = ranked
    response = client.post(
        "/recommendations",
        json={"location": "Bangalore", "budget": "medium", "cuisine": "Italian", "min_rating": 4.0},
    )
    assert response.status_code == 200
    assert response.json()["metadata"]["degraded_mode"] is True


def test_recommendations_validation_error(client: TestClient):
    response = client.post("/recommendations", json={"budget": "medium"})
    assert response.status_code == 422

    invalid_rating = client.post(
        "/recommendations",
        json={"location": "Bangalore", "budget": "medium", "min_rating": 9.0},
    )
    assert invalid_rating.status_code == 422

    invalid_budget = client.post(
        "/recommendations",
        json={"location": "Bangalore", "budget": "luxury"},
    )
    assert invalid_budget.status_code == 422


def test_recommendations_truncates_long_extras(client: TestClient, mock_recommender: MagicMock):
    response = client.post(
        "/recommendations",
        json={
            "location": "Bangalore",
            "budget": "medium",
            "cuisine": "Italian",
            "additional_preferences": "x" * 600,
        },
    )
    assert response.status_code == 200
    prefs = mock_recommender.recommend.call_args.args[0]
    assert prefs.additional_preferences is not None
    assert len(prefs.additional_preferences) == 500
    assert response.json()["metadata"].get("additional_preferences_truncated") is True


def test_store_not_ready_health_is_alive_catalog_returns_503():
    """Railway liveness: /health stays 200 while store is still starting."""
    application = create_app(auto_init=False, cors_origins=[VITE_ORIGIN])
    with TestClient(application) as test_client:
        health = test_client.get("/health")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "starting"
        assert body["store_loaded"] is False

        locations = test_client.get("/locations")
        assert locations.status_code == 503

        recs = test_client.post(
            "/recommendations",
            json={"location": "Bangalore", "budget": "medium"},
        )
        assert recs.status_code == 503


def test_groq_auth_error_returns_503(sample_store: RestaurantStore):
    recommender = MagicMock()
    recommender.recommend.side_effect = GroqAuthError("bad key")
    application = create_app(
        store=sample_store,
        recommender=recommender,
        cors_origins=[VITE_ORIGIN],
        auto_init=False,
    )
    with TestClient(application) as test_client:
        response = test_client.post(
            "/recommendations",
            json={"location": "Bangalore", "budget": "medium"},
        )
    assert response.status_code == 503
    message = str(response.json())
    assert "GROQ_API_KEY" not in message or "console.groq.com" in message
    assert "bad key" not in message


def test_cors_allows_vite_origin(client: TestClient):
    response = client.get("/health", headers={"Origin": VITE_ORIGIN})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == VITE_ORIGIN


def test_cors_allows_vercel_wildcard_origin(
    sample_store: RestaurantStore, mock_recommender: MagicMock
):
    application = create_app(
        store=sample_store,
        recommender=mock_recommender,
        cors_origins=["https://table-and-taste.vercel.app"],
        cors_origin_regex=r"^https://.*\.vercel\.app$",
        auto_init=False,
    )
    with TestClient(application) as test_client:
        preview = "https://table-and-taste-git-main-team.vercel.app"
        response = test_client.get("/health", headers={"Origin": preview})
        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == preview


def test_openapi_available(client: TestClient):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    paths = spec["paths"]
    assert "/health" in paths
    assert "/locations" in paths
    assert "/cuisines" in paths
    assert "/recommendations" in paths
