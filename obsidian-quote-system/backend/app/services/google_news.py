"""Query the public Google News RSS feed for additional Chinese coverage."""

import hashlib
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx

from app.services.cninfo import SHANGHAI
from app.services.intel_cleaner import clean_text, matches_terms

GOOGLE_NEWS = "Google 新闻"
RSS_URL = "https://news.google.com/rss/search"


class GoogleNewsError(RuntimeError):
    """The Google News feed could not be read."""


def search_google_news(
    query: str, limit: int, company: str = "", stock_code: str = ""
) -> tuple[list[dict], str]:
    keyword = company or query
    try:
        response = httpx.get(
            RSS_URL,
            params={"q": f'"{keyword}" when:30d', "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        response.raise_for_status()
        channel = ElementTree.fromstring(response.content).find("channel")
    except (httpx.HTTPError, ElementTree.ParseError) as exc:
        raise GoogleNewsError("Google 新闻暂不可用") from exc
    if channel is None:
        raise GoogleNewsError("Google 新闻返回了无效的 RSS")

    articles = []
    for rank, row in enumerate(channel.findall("item"), start=1):
        publisher = row.findtext("source", "").strip()
        title = row.findtext("title", "").strip().removesuffix(f" - {publisher}")
        url = row.findtext("link", "").strip()
        if not title or not url or urlsplit(url).scheme not in {"http", "https"}:
            continue
        description = row.findtext("description", "").strip()
        if not matches_terms(f"{title} {clean_text(description)}", query, company):
            continue
        try:
            published = parsedate_to_datetime(row.findtext("pubDate", "")).astimezone(SHANGHAI)
        except (TypeError, ValueError, OverflowError):
            continue
        articles.append({
            "stock_code": stock_code,
            "company": company or query,
            "source": GOOGLE_NEWS,
            "publisher": publisher,
            "source_id": row.findtext("guid") or hashlib.sha256(url.encode("utf-8")).hexdigest(),
            "title": title,
            "raw_content": description or title,
            "url": url,
            "published_at": published.strftime("%Y-%m-%d %H:%M"),
            "published_precision": "minute",
            "source_rank": rank,
            "provider_score": 2.0 / rank,
        })
        if len(articles) >= limit:
            break
    return articles, response.text
