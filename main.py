from __future__ import annotations

import json
import os
import secrets
import threading
import time
from dataclasses import asdict, is_dataclass
from typing import Any, Callable
from urllib.request import Request, urlopen

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from esd import SofascoreClient
from endpoint_explorer import explore_event

APP_NAME = "Pulse90 Data API"
API_KEY = os.getenv("PULSE90_API_KEY", "")
client = SofascoreClient()
cache: dict[str, tuple[float, Any]] = {}
cache_lock = threading.Lock()

app = FastAPI(title=APP_NAME, version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://pulse90.netlify.app",
        "http://localhost:8888",
        "http://localhost:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["x-api-key", "content-type"],
)


def jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return {key: jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(item) for item in value]
    if hasattr(value, "value") and not isinstance(value, (str, bytes, int, float, bool)):
        return jsonable(value.value)
    return value


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if not API_KEY:
        raise HTTPException(status_code=503, detail="PULSE90_API_KEY is not configured")
    if not x_api_key or not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API key")


def cached(key: str, loader: Callable[[], Any], ttl: int = 20) -> Any:
    now = time.time()
    with cache_lock:
        saved = cache.get(key)
        if saved and now - saved[0] < ttl:
            return saved[1]
    value = jsonable(loader())
    with cache_lock:
        cache[key] = (now, value)
    return value


def source_call(loader: Callable[[], Any]) -> Any:
    try:
        return loader()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Football source unavailable: {exc}") from exc


def sofascore_live_fallback() -> list[dict[str, Any]]:
    """Small provider fallback when EasySoccerData is temporarily unavailable."""
    request = Request(
        "https://www.sofascore.com/api/v1/sport/football/events/live",
        headers={"Accept": "application/json", "User-Agent": "Pulse90/1.0"},
    )
    with urlopen(request, timeout=12) as response:
        payload = json.loads(response.read().decode("utf-8"))
    events = payload.get("events", []) if isinstance(payload, dict) else []
    return events if isinstance(events, list) else []


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": APP_NAME}


@app.get("/api/live", dependencies=[Depends(require_api_key)])
def live() -> Any:
    def load_live() -> Any:
        try:
            return client.get_events(live=True)
        except Exception:
            return sofascore_live_fallback()
    return cached("live", lambda: source_call(load_live), ttl=15)


@app.get("/api/matches", dependencies=[Depends(require_api_key)])
def matches(date: str = Query(default="today", pattern=r"^(today|\d{4}-\d{2}-\d{2})$")) -> Any:
    return cached(f"matches:{date}", lambda: source_call(lambda: client.get_events(date=date)), ttl=120)


@app.get("/api/matches/{event_id}", dependencies=[Depends(require_api_key)])
def match(event_id: int) -> Any:
    return cached(f"match:{event_id}", lambda: source_call(lambda: client.get_event(event_id)), ttl=30)


def detail_endpoint(name: str, method: str, event_id: int, ttl: int = 30) -> Any:
    return cached(
        f"{name}:{event_id}",
        lambda: source_call(lambda: getattr(client, method)(event_id)),
        ttl=ttl,
    )


@app.get("/api/matches/{event_id}/stats", dependencies=[Depends(require_api_key)])
def stats(event_id: int) -> Any:
    return detail_endpoint("stats", "get_match_stats", event_id)


@app.get("/api/matches/{event_id}/lineups", dependencies=[Depends(require_api_key)])
def lineups(event_id: int) -> Any:
    return detail_endpoint("lineups", "get_match_lineups", event_id, ttl=120)


@app.get("/api/matches/{event_id}/events", dependencies=[Depends(require_api_key)])
def events(event_id: int) -> Any:
    return detail_endpoint("events", "get_match_incidents", event_id)


@app.get("/api/matches/{event_id}/shots", dependencies=[Depends(require_api_key)])
def shots(event_id: int) -> Any:
    return detail_endpoint("shots", "get_match_shots", event_id)


@app.get("/api/explorer/{event_id}", dependencies=[Depends(require_api_key)])
def explorer(event_id: int, include_payloads: bool = Query(default=True)) -> Any:
    if event_id <= 0:
        raise HTTPException(status_code=400, detail="event_id must be positive")
    return cached(
        f"explorer:{event_id}:{include_payloads}",
        lambda: source_call(lambda: explore_event(event_id, include_payloads)),
        ttl=300,
    )
