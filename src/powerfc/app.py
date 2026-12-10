"""Public page and small read-only API (Cloud Run service).

  GET /                      the page: tomorrow's forecast, yesterday's result, running scorecard
  GET /api/summary           everything the page shows, as JSON
  GET /api/forecast/{day}    one stored forecast (YYYY-MM-DD)
  GET /health                liveness check

Responses are cached for 5 minutes, so heavy traffic does not multiply reads from storage.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from .store import Store

app = FastAPI(title="French electricity demand, day-ahead forecast", docs_url="/docs")
STATIC = Path(__file__).parent / "static"
_cache: dict[str, tuple[float, object]] = {}
TTL = 300


def cached(key: str, load):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    value = load()
    _cache[key] = (time.time(), value)
    return value


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/summary")
def summary() -> JSONResponse:
    st = Store()
    if not st.exists("public/summary.json"):
        raise HTTPException(404, "no summary yet")
    return JSONResponse(cached("summary", lambda: st.read_json("public/summary.json")),
                        headers={"Cache-Control": "public, max-age=300"})


@app.get("/api/forecast/{day}")
def forecast(day: str) -> JSONResponse:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise HTTPException(400, "day must be YYYY-MM-DD")
    st = Store()
    path = f"forecasts/{day}.json"
    if not st.exists(path):
        raise HTTPException(404, "no forecast for this day")
    return JSONResponse(cached(path, lambda: st.read_json(path)),
                        headers={"Cache-Control": "public, max-age=300"})


@app.get("/")
def page() -> FileResponse:
    return FileResponse(STATIC / "index.html")
