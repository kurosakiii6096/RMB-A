"""Optional Tavily news search with a key-free Eastmoney search fallback."""

import hashlib
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx

TAVILY_URL = "https://api.tavily.com/search"
SHANGHAI = timezone(timedelta(hours=8))


class SearchAPIError(RuntimeError):
    """The configured web search API failed or returned unusable data."""


def tavily_configured() -> bool:
    return bool(os.environ.get("TAVILY_API_KEY", "").strip())


def search_tavily(query: str, limit: int = 10, company: str = "") -> tuple[list[dict], str]:
    api_key = os.environ.get("TAVILY_API_KEY", "").strip()
    if not api_key:
        raise SearchAPIError("尚未配置 TAVILY_API_KEY")
    if not query.strip():
        raise ValueError("请输入股票代码或关键词")

    search_query = f"{company or query} A股 最新财经新闻 研报 催化".strip()
    try:
        response = httpx.post(
            TAVILY_URL,
            json={
                "api_key": api_key,
                "query": search_query,
                "topic": "news",
                "search_depth": "advanced",
                "max_results": min(max(limit, 1), 20),
                "days": 7,
                "include_answer": False,
                "include_raw_content": False,
            },
            headers={"Content-Type": "application/json"},
            timeout=httpx.Timeout(20.0),
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SearchAPIError("Tavily 实时搜索失败，请检查密钥或稍后重试") from exc

    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list):
        raise SearchAPIError("Tavily 搜索结果格式异常")

    code = query.strip() if query.strip().isdigit() and len(query.strip()) == 6 else ""
    articles = []
    for rank, row in enumerate(results[:limit], start=1):
        title = str(row.get("title") or "").strip()
        url = str(row.get("url") or "").strip()
        content = str(row.get("content") or row.get("raw_content") or "").strip()
        if not title or not url or not content:
            continue
        published_at = ""
        precision = "unknown"
        published = row.get("published_date") or row.get("published_at")
        if published:
            try:
                published_text = str(published)
                precision = "minute" if "T" in published_text or " " in published_text else "date"
                timestamp = datetime.fromisoformat(published_text.replace("Z", "+00:00"))
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=SHANGHAI)
                published_at = timestamp.astimezone(SHANGHAI).strftime("%Y-%m-%d %H:%M")
            except ValueError:
                published_at = str(published)[:16]
                precision = "date"
        try:
            provider_score = max(0.0, min(1.0, float(row.get("score") or 0))) * 6.0
        except (TypeError, ValueError):
            provider_score = 0.0
        articles.append({
            "stock_code": code,
            "company": company or query,
            "source": "Tavily全网搜索",
            "publisher": str(row.get("source") or urlparse(url).netloc),
            "source_id": hashlib.sha256(url.encode("utf-8")).hexdigest(),
            "title": title,
            "raw_content": content,
            "url": url,
            "published_at": published_at,
            "published_precision": precision,
            "pages": 0,
            "source_rank": rank,
            "provider_score": provider_score,
        })
    return articles, response.text
