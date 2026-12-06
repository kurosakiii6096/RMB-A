"""FastAPI routes for the Obsidian Quote demo application."""

from __future__ import annotations

import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.intel_routes import router as intel_router
from app.schemas import HealthResponse, IndicesResponse, QuoteResponse, SearchResponse
from app.services.adapter import market_data
from app.services.mock_engine import INDICES, PERIODS, STOCKS


def configured_origins() -> list[str]:
    value = os.getenv(
        "ALLOWED_ORIGINS",
        "http://127.0.0.1:21796,http://localhost:21796,http://127.0.0.1:5173,http://localhost:5173",
    )
    return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]


app = FastAPI(
    title="Obsidian Quote API",
    description="Mock stock quote API powering the Obsidian Quote frontend.",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=configured_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Accept", "Content-Type"],
)

app.include_router(intel_router)


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {"service": "obsidian-quote-backend", "docs": "/docs", "health": "/api/v1/health"}


@app.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
def health() -> dict[str, object]:
    return {"supported_symbols": list(STOCKS)}


@app.get("/api/v1/stocks/search", response_model=SearchResponse, tags=["stocks"])
def search(q: str = Query(default="", max_length=64)) -> dict[str, object]:
    items = market_data.search(q)
    return {"code": 200, "data": {"query": q, "total": len(items), "items": items}}


@app.get("/api/v1/stocks/{symbol}", response_model=QuoteResponse, tags=["stocks"])
def quote(
    symbol: str,
    period: Literal["intraday", "5d", "daily", "weekly"] = "intraday",
) -> dict[str, object]:
    normalized = symbol.strip()
    if period not in PERIODS:
        raise HTTPException(status_code=422, detail="Unsupported chart period")
    result = market_data.get_quote(normalized, period)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "SYMBOL_NOT_FOUND", "message": "未找到该股票代码"},
        )
    return {"code": 200, "data": result}


@app.get("/api/v1/market/indices", response_model=IndicesResponse, tags=["market"])
def market_indices() -> dict[str, object]:
    return {"code": 200, "data": INDICES}
