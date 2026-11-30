import asyncio
from typing import Any

import httpx
import pytest

from app.main import app


def request(method: str, path: str, **kwargs: Any) -> httpx.Response:
    async def send() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(send())


def test_health_lists_supported_symbols() -> None:
    response = request("GET", "/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["data_source"] == "mock"
    assert "600519" in payload["supported_symbols"]


@pytest.mark.parametrize(
    ("period", "expected_points"),
    [
        ("intraday", 40),
        ("5d", 30),
        ("daily", 26),
        ("weekly", 20),
    ],
)
def test_quote_returns_requested_chart_period(
    period: str,
    expected_points: int,
) -> None:
    response = request("GET", f"/api/v1/stocks/600519?period={period}")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["symbol"] == "600519"
    assert data["name"] == "贵州茅台"
    assert data["data_source"] == "mock_engine_v1"
    assert len(data["series"]) == expected_points


@pytest.mark.parametrize("query", ["600519", "茅台", "gzmt"])
def test_search_matches_symbol_name_and_pinyin(query: str) -> None:
    response = request(
        "GET",
        "/api/v1/stocks/search",
        params={"q": query},
    )

    assert response.status_code == 200
    items = response.json()["data"]["items"]
    assert items
    assert items[0]["symbol"] == "600519"


def test_unknown_symbol_returns_documented_error() -> None:
    response = request("GET", "/api/v1/stocks/999999")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "SYMBOL_NOT_FOUND"


def test_cors_allows_local_frontend_origin() -> None:
    response = request(
        "OPTIONS",
        "/api/v1/stocks/600519",
        headers={
            "Origin": "http://127.0.0.1:21796",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "accept",
        },
    )

    assert response.status_code == 200
    assert (
        response.headers["access-control-allow-origin"]
        == "http://127.0.0.1:21796"
    )
