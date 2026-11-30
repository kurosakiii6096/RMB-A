"""Stable response models for the Obsidian Quote REST API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "obsidian-quote-backend"
    version: str = "1.0.0"
    data_source: str = "mock"
    supported_symbols: list[str]


class SearchItem(BaseModel):
    symbol: str
    name: str
    exchange: str
    sector: str
    price: float
    prev_close: float
    change_pct: float


class SearchData(BaseModel):
    query: str
    total: int
    items: list[SearchItem]


class SearchResponse(BaseModel):
    code: int = 200
    data: SearchData


class QuoteData(BaseModel):
    symbol: str
    name: str
    exchange: str
    sector: str
    price: float
    prev_close: float
    open: float
    high: float
    low: float
    turnover: str
    turnover_rate: str
    pe_ttm: str
    market_cap: str
    timestamp: str
    data_source: str
    metrics: dict[str, Any]
    sentiment: dict[str, Any]
    highlights: list[str]
    order_book: dict[str, list[dict[str, Any]]]
    series: list[dict[str, Any]] = Field(default_factory=list)


class QuoteResponse(BaseModel):
    code: int = 200
    data: QuoteData


class IndexItem(BaseModel):
    name: str
    code: str
    value: float
    change_pct: float
    turnover: str


class IndicesResponse(BaseModel):
    code: int = 200
    data: list[IndexItem]
