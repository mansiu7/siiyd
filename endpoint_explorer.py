"""Sofascore Endpoint Explorer V1.

This module deliberately uses the public Sofascore JSON routes directly.  It is
kept independent from EasySoccerData so we can discover routes the wrapper does
not expose yet.  A run returns a compact report and the full successful JSON
payloads, suitable for saving as ``pulse90_endpoints.json``.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BASE = "https://www.sofascore.com/api/v1"
TIMEOUT = 12

MATCH_ENDPOINTS = {
    "event": "event/{event_id}",
    "statistics": "event/{event_id}/statistics",
    "incidents": "event/{event_id}/incidents",
    "lineups": "event/{event_id}/lineups",
    "graph": "event/{event_id}/graph",
    "shots": "event/{event_id}/shots",
    "shotmap": "event/{event_id}/shotmap",
    "player-statistics": "event/{event_id}/player-statistics",
    "average-positions": "event/{event_id}/average-positions",
    "heatmap": "event/{event_id}/heatmap",
    "best-players": "event/{event_id}/best-players",
    "streaks": "event/{event_id}/streaks",
    "form": "event/{event_id}/form",
    "h2h": "event/{event_id}/h2h",
    "media": "event/{event_id}/media",
    "odds": "event/{event_id}/odds",
    "win-probability": "event/{event_id}/win-probability",
    "comments": "event/{event_id}/comments",
    "votes": "event/{event_id}/votes",
}


def _walk_keys(value: Any, path: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            current = f"{path}.{key}" if path else str(key)
            found.append(current)
            found.extend(_walk_keys(child, current))
    elif isinstance(value, list):
        for child in value[:20]:
            found.extend(_walk_keys(child, f"{path}[]"))
    return found


def _request(path: str) -> dict[str, Any]:
    url = f"{BASE}/{path}"
    started = datetime.now(timezone.utc)
    try:
        request = Request(url, headers={"User-Agent": "Pulse90 Endpoint Explorer/1.0"})
        with urlopen(request, timeout=TIMEOUT) as response:
            body = response.read()
            status = response.status
        size = len(body)
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            payload = {"_raw": body[:2000].decode("utf-8", errors="replace")}
        return {
            "url": url,
            "http_status": status,
            "size_bytes": size,
            "keys": sorted(set(_walk_keys(payload)))[:2000],
            "response": payload if status == 200 else None,
            "error": None if status == 200 else "route unavailable for this match",
            "tested_at": started.isoformat(),
        }
    except HTTPError as exc:
        return {
            "url": url,
            "http_status": exc.code,
            "size_bytes": 0,
            "keys": [],
            "response": None,
            "error": "route unavailable for this match",
            "tested_at": started.isoformat(),
        }
    except (URLError, TimeoutError, OSError) as exc:
        return {
            "url": url,
            "http_status": None,
            "size_bytes": 0,
            "keys": [],
            "response": None,
            "error": str(exc),
            "tested_at": started.isoformat(),
        }


def explore_event(event_id: int, include_payloads: bool = True) -> dict[str, Any]:
    """Probe all V1 match routes and return a catalog-ready report."""
    results: dict[str, Any] = {}
    event_result = _request(MATCH_ENDPOINTS["event"].format(event_id=event_id))
    results["event"] = event_result
    for name, template in MATCH_ENDPOINTS.items():
        if name == "event":
            continue
        result = _request(template.format(event_id=event_id))
        if not include_payloads:
            result.pop("response", None)
        results[name] = result

    return {
        "explorer": "Sofascore Endpoint Explorer V1",
        "event_id": event_id,
        "source": BASE,
        "tested_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "tested": len(results),
            "working": sum(1 for item in results.values() if item["http_status"] == 200),
            "unavailable": sum(1 for item in results.values() if item["http_status"] == 404),
            "errors": sum(1 for item in results.values() if item["http_status"] not in (200, 404)),
        },
        "match": results,
    }


def print_report(report: dict[str, Any]) -> None:
    for name, result in report["match"].items():
        icon = "✅" if result["http_status"] == 200 else "❌"
        status = result["http_status"] or "ERR"
        print(f"{icon} /{name:<20} {status!s:<3} {result['size_bytes']} bytes")
