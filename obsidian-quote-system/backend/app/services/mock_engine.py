"""Deterministic market snapshots used by the local demo adapter."""

from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any


STOCKS: dict[str, dict[str, Any]] = {
    "600519": {
        "symbol": "600519", "name": "贵州茅台", "pinyin": "gzmt", "exchange": "SSE 沪市主板",
        "sector": "白酒 · 消费龙头", "price": 1588.60, "prev_close": 1554.40,
        "open": 1560.00, "high": 1594.80, "low": 1556.20,
        "turnover": "68.42亿", "turnover_rate": "0.34%", "pe_ttm": "22.84", "market_cap": "1.99万亿",
        "bull_pct": 72,
        "highlights": ["核心消费权重表现相对稳健，成交活跃度较前期回升。", "直销渠道与股息表现是市场持续关注的基本面指标。", "价格运行在短期均线附近，留意量价变化。"],
        "asks": [("卖五", 1589.40, 142), ("卖四", 1589.20, 98), ("卖三", 1589.00, 265), ("卖二", 1588.90, 184), ("卖一", 1588.80, 318)],
        "bids": [("买一", 1588.60, 426), ("买二", 1588.50, 290), ("买三", 1588.30, 195), ("买四", 1588.10, 354), ("买五", 1588.00, 512)],
    },
    "300750": {
        "symbol": "300750", "name": "宁德时代", "pinyin": "ndsd", "exchange": "SZSE 创业板",
        "sector": "锂电池 · 新能源龙头", "price": 268.45, "prev_close": 259.10,
        "open": 261.20, "high": 271.00, "low": 259.80,
        "turnover": "112.60亿", "turnover_rate": "1.08%", "pe_ttm": "21.15", "market_cap": "1.18万亿",
        "bull_pct": 78,
        "highlights": ["动力电池与储能业务需求受到市场关注。", "单日成交额处于高位，关注量价配合情况。", "估值与行业景气变化仍是市场关注重点。"],
        "asks": [("卖五", 268.55, 620), ("卖四", 268.52, 410), ("卖三", 268.50, 1180), ("卖二", 268.48, 540), ("卖一", 268.46, 890)],
        "bids": [("买一", 268.45, 1420), ("买二", 268.42, 760), ("买三", 268.40, 980), ("买四", 268.38, 530), ("买五", 268.35, 1210)],
    },
    "000001": {
        "symbol": "000001", "name": "平安银行", "pinyin": "payh", "exchange": "SZSE 深市主板",
        "sector": "股份制银行 · 红利", "price": 11.42, "prev_close": 11.58,
        "open": 11.56, "high": 11.61, "low": 11.38,
        "turnover": "16.85亿", "turnover_rate": "0.76%", "pe_ttm": "4.86", "market_cap": "2,216亿",
        "bull_pct": 41,
        "highlights": ["银行板块表现受宏观预期与利率环境影响。", "估值与股息水平是资金关注的主要维度。", "留意成交量变化与关键支撑区间。"],
        "asks": [("卖五", 11.47, 9840), ("卖四", 11.46, 7620), ("卖三", 11.45, 12450), ("卖二", 11.44, 8310), ("卖一", 11.43, 15200)],
        "bids": [("买一", 11.42, 11200), ("买二", 11.41, 9450), ("买三", 11.40, 18600), ("买四", 11.39, 8900), ("买五", 11.38, 14100)],
    },
    "688981": {
        "symbol": "688981", "name": "中芯国际", "pinyin": "zxgj", "exchange": "STAR 科创板",
        "sector": "半导体 · 晶圆代工", "price": 94.80, "prev_close": 90.12,
        "open": 91.50, "high": 96.40, "low": 90.85,
        "turnover": "148.30亿", "turnover_rate": "7.92%", "pe_ttm": "112.40", "market_cap": "7,562亿",
        "bull_pct": 84,
        "highlights": ["晶圆代工与国产半导体产能进展持续受到关注。", "板块成交活跃，短线波动幅度相对较大。", "留意换手变化与关键价格区间的承接情况。"],
        "asks": [("卖五", 94.88, 2150), ("卖四", 94.86, 1640), ("卖三", 94.84, 2890), ("卖二", 94.82, 1920), ("卖一", 94.81, 3420)],
        "bids": [("买一", 94.80, 4120), ("买二", 94.78, 2850), ("买三", 94.75, 3680), ("买四", 94.72, 2100), ("买五", 94.70, 5240)],
    },
    "002594": {
        "symbol": "002594", "name": "比亚迪", "pinyin": "byd", "exchange": "SZSE 深市主板",
        "sector": "新能源汽车 · 智驾", "price": 296.30, "prev_close": 300.50,
        "open": 299.80, "high": 301.20, "low": 294.60,
        "turnover": "54.18亿", "turnover_rate": "1.56%", "pe_ttm": "23.45", "market_cap": "8,620亿",
        "bull_pct": 58,
        "highlights": ["新能源汽车竞争与海外市场拓展是行业关注重点。", "股价在整数关口附近震荡，关注量能变化。", "中长期表现与产品周期和盈利能力相关。"],
        "asks": [("卖五", 296.40, 480), ("卖四", 296.38, 320), ("卖三", 296.35, 640), ("卖二", 296.33, 290), ("卖一", 296.31, 510)],
        "bids": [("买一", 296.30, 430), ("买二", 296.28, 380), ("买三", 296.25, 720), ("买四", 296.22, 490), ("买五", 296.20, 840)],
    },
}

INDICES = [
    {"name": "上证指数", "code": "SSE 000001", "value": 3412.07, "change_pct": 0.42, "turnover": "4,218亿"},
    {"name": "深证成指", "code": "SZSE 399001", "value": 10772.65, "change_pct": -0.18, "turnover": "5,634亿"},
    {"name": "创业板指", "code": "SZSE 399006", "value": 2186.44, "change_pct": 0.86, "turnover": "2,107亿"},
    {"name": "科创 50", "code": "STAR 000688", "value": 1234.86, "change_pct": 1.24, "turnover": "986亿"},
]

PERIODS = {"intraday", "5d", "daily", "weekly"}


def _build_series(stock: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Return repeatable intraday, five-day, daily and weekly chart points."""
    previous = float(stock["prev_close"])
    current = float(stock["price"])
    rng = random.Random(int(stock["symbol"]))
    intraday: list[dict[str, Any]] = []
    labels = ["09:30", "09:36", "09:42", "09:48", "09:54", "10:00", "10:06", "10:12", "10:18", "10:24", "10:30", "10:36", "10:42", "10:48", "10:54", "11:00", "11:06", "11:12", "11:18", "11:30", "13:06", "13:12", "13:18", "13:24", "13:30", "13:36", "13:42", "13:48", "13:54", "14:00", "14:06", "14:12", "14:18", "14:24", "14:30", "14:36", "14:42", "14:48", "14:54", "15:00"]
    value = previous * (1 + (rng.random() - 0.5) * 0.006)
    for index, label in enumerate(labels):
        progress = index / (len(labels) - 1)
        target = previous + (current - previous) * progress
        value += (target - value) * 0.28 + (rng.random() - 0.48) * previous * 0.0045
        if index == len(labels) - 1:
            value = current
        intraday.append({"time": label, "price": round(value, 2), "volume": rng.randint(1200, 6000)})

    five_day: list[dict[str, Any]] = []
    for day, date in enumerate(("11-19", "11-20", "11-21", "11-24", "11-25")):
        for slot in range(6):
            index = day * 6 + slot
            progress = index / 29
            target = previous * 0.985 + (current - previous * 0.985) * progress
            value += (target - value) * 0.18 + (rng.random() - 0.5) * previous * 0.006
            if index == 29:
                value = current
            five_day.append({"time": f"{date} {10 + slot}:00", "price": round(value, 2), "volume": rng.randint(3500, 12700)})

    def candles(count: int, weekly: bool) -> list[dict[str, Any]]:
        points: list[dict[str, Any]] = []
        close = previous * (0.86 if weekly else 0.94)
        for index in range(count):
            opening = close * (1 + (rng.random() - 0.5) * (0.018 if weekly else 0.012))
            progress = index / (count - 1)
            drift = 0.048 if weekly else 0.032
            closing = opening * (1 + (rng.random() - 0.47) * drift) + (current - close) * (0.18 if weekly else 0.14) * progress
            if index == count - 1:
                closing = current
            spread = 0.022 if weekly else 0.014
            high = max(opening, closing) * (1 + rng.random() * spread)
            low = min(opening, closing) * (1 - rng.random() * spread)
            label = f"26W{28 + index:02d}" if weekly else f"11-{min(25, index + 1):02d}"
            points.append({"time": label, "open": round(opening, 2), "high": round(high, 2), "low": round(low, 2), "close": round(closing, 2), "volume": rng.randint(82000, 227000) if weekly else rng.randint(18000, 60000)})
            close = closing
        return points

    return {"intraday": intraday, "5d": five_day, "daily": candles(26, False), "weekly": candles(20, True)}


def search_stocks(query: str) -> list[dict[str, Any]]:
    normalized = query.strip().lower()
    if not normalized:
        return []
    results = []
    for stock in STOCKS.values():
        if normalized in stock["symbol"] or normalized in stock["name"].lower() or normalized in stock["pinyin"]:
            change_pct = (stock["price"] - stock["prev_close"]) / stock["prev_close"] * 100
            results.append({
                "symbol": stock["symbol"], "name": stock["name"], "exchange": stock["exchange"],
                "sector": stock["sector"], "price": stock["price"], "prev_close": stock["prev_close"],
                "change_pct": round(change_pct, 2),
            })
    return results


def get_quote(symbol: str, period: str) -> dict[str, Any] | None:
    stock = STOCKS.get(symbol)
    if stock is None:
        return None
    if period not in PERIODS:
        return None
    series = _build_series(stock)[period]
    asks = [{"label": label, "price": price, "vol": volume} for label, price, volume in stock["asks"]]
    bids = [{"label": label, "price": price, "vol": volume} for label, price, volume in stock["bids"]]
    return {
        "symbol": stock["symbol"], "name": stock["name"], "exchange": stock["exchange"], "sector": stock["sector"],
        "price": stock["price"], "prev_close": stock["prev_close"], "open": stock["open"], "high": stock["high"], "low": stock["low"],
        "turnover": stock["turnover"], "turnover_rate": stock["turnover_rate"], "pe_ttm": stock["pe_ttm"], "market_cap": stock["market_cap"],
        "timestamp": datetime.now(timezone.utc).isoformat(), "data_source": "mock_engine_v1",
        "metrics": {
            "open": stock["open"], "prev_close": stock["prev_close"], "high": stock["high"], "low": stock["low"],
            "turnover": stock["turnover"], "turnover_rate": stock["turnover_rate"], "pe_ttm": stock["pe_ttm"], "market_cap": stock["market_cap"],
        },
        "sentiment": {"bull_pct": stock["bull_pct"], "bear_pct": 100 - stock["bull_pct"], "highlights": stock["highlights"]},
        "highlights": stock["highlights"],
        "order_book": {"asks": asks, "bids": bids},
        "series": series,
    }
