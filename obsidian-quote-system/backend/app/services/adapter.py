"""Market data adapter boundary for the API routes."""

from __future__ import annotations

from typing import Any, Protocol

from app.services import mock_engine


class MarketDataAdapter(Protocol):
    def get_quote(self, symbol: str, period: str) -> dict[str, Any] | None: ...

    def search(self, query: str) -> list[dict[str, Any]]: ...


class MockMarketDataAdapter:
    """Default deterministic data source used for local development."""

    name = "mock"

    def get_quote(self, symbol: str, period: str) -> dict[str, Any] | None:
        return mock_engine.get_quote(symbol, period)

    def search(self, query: str) -> list[dict[str, Any]]:
        return mock_engine.search_stocks(query)


market_data: MarketDataAdapter = MockMarketDataAdapter()
