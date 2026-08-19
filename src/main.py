"""CLI entry point for restaurant recommendations."""

from __future__ import annotations

import logging
from typing import Optional

import typer
from pydantic import ValidationError

from src.llm.groq_client import GroqAuthError
from src.models.preferences import UserPreferences
from src.orchestration.recommender import Recommender

app = typer.Typer(
    name="restaurant-recs",
    help="AI-powered restaurant recommendations (Zomato + Groq).",
    add_completion=False,
    no_args_is_help=True,
)


@app.callback()
def _root() -> None:
    """AI-powered restaurant recommendations (Zomato + Groq)."""


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )


def _print_response(response) -> None:
    if response.message and not response.recommendations:
        typer.echo(response.message)
        return

    if response.message:
        typer.secho(response.message, fg=typer.colors.YELLOW)
        typer.echo("")

    if response.summary:
        typer.secho("Summary", fg=typer.colors.CYAN, bold=True)
        typer.echo(response.summary)
        typer.echo("")

    if not response.recommendations:
        typer.echo("No recommendations to display.")
        return

    typer.secho("Recommendations", fg=typer.colors.CYAN, bold=True)
    for item in response.recommendations:
        restaurant = item.restaurant
        rating = (
            f"{restaurant.rating:.1f}"
            if restaurant.rating is not None
            else "n/a"
        )
        cost = (
            f"INR {restaurant.cost_for_two}"
            if restaurant.cost_for_two is not None
            else "n/a"
        )
        typer.echo("")
        typer.secho(
            f"{item.rank}. {restaurant.name}",
            fg=typer.colors.GREEN,
            bold=True,
        )
        typer.echo(f"   Cuisine: {restaurant.cuisine}")
        typer.echo(f"   Location: {restaurant.location}")
        typer.echo(f"   Rating: {rating}  |  Cost for two: {cost}")
        typer.echo(f"   Why: {item.explanation}")

    meta = response.metadata or {}
    typer.echo("")
    typer.secho("Metadata", fg=typer.colors.CYAN, bold=True)
    typer.echo(f"  Candidates considered: {meta.get('candidates_considered', 'n/a')}")
    typer.echo(f"  Filters applied: {meta.get('filters_applied', 'n/a')}")
    if meta.get("relaxed_filters"):
        typer.echo(f"  Relaxed filters: {meta.get('relaxed_filters')}")
    if "groq_latency_ms" in meta:
        typer.echo(f"  Groq latency: {meta['groq_latency_ms']} ms")
    if meta.get("degraded_mode"):
        typer.secho("  Mode: degraded (rating fallback)", fg=typer.colors.YELLOW)


@app.command("recommend")
def recommend_cmd(
    location: str = typer.Option(..., "--location", "-l", help="City or locality"),
    budget: str = typer.Option(
        ...,
        "--budget",
        "-b",
        help="Budget band: low, medium, or high",
    ),
    cuisine: str = typer.Option(
        "",
        "--cuisine",
        "-c",
        help="Cuisine preference (empty = any)",
    ),
    min_rating: float = typer.Option(
        0.0,
        "--min-rating",
        "-r",
        help="Minimum rating 0.0–5.0",
    ),
    extras: Optional[str] = typer.Option(
        None,
        "--extras",
        "-e",
        help="Additional free-text preferences for the LLM",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Enable debug logging",
    ),
) -> None:
    """Filter restaurants and rank them with Groq explanations."""
    _configure_logging(verbose)

    try:
        preferences = UserPreferences(
            location=location,
            budget=budget,  # type: ignore[arg-type]
            cuisine=cuisine,
            min_rating=min_rating,
            additional_preferences=extras,
        )
    except ValidationError as exc:
        typer.secho(f"Invalid preferences:\n{exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    try:
        recommender = Recommender()
    except GroqAuthError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        typer.echo(
            "Copy .env.example to .env and set GROQ_API_KEY from "
            "https://console.groq.com/keys",
            err=True,
        )
        raise typer.Exit(code=1) from exc
    except ValidationError as exc:
        typer.secho(
            f"Configuration error:\n{exc}\n"
            "Copy .env.example to .env and set GROQ_API_KEY from "
            "https://console.groq.com/keys",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1) from exc
    except Exception as exc:
        typer.secho(
            f"Failed to start recommender: {exc}\n"
            "If the dataset is missing, run: py -m src.ingestion.loader",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1) from exc

    response = recommender.recommend(preferences)
    _print_response(response)

    if not response.recommendations and response.metadata.get("error"):
        raise typer.Exit(code=1)


def main() -> None:
    """Entrypoint for ``python -m src.main``."""
    app()


if __name__ == "__main__":
    main()
