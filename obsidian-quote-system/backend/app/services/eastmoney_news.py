"""Search Eastmoney's public finance-news API for current A-share coverage."""

import hashlib
import html
import json
import re
from datetime import datetime, timedelta, timezone

import httpx

SHANGHAI = timezone(timedelta(hours=8))
SEARCH_URL = "https://search-api-web.eastmoney.com/search/jsonp"
MAX_RESULTS = 30


class EastmoneyError(RuntimeError):
    """Eastmoney search did not return a usable news list."""


def _strip_markup(value: str) -> str:
    value = re.sub(r"</?(?:em|strong|b)(?:\s[^>]*)?>", "", value or "", flags=re.I)
    return html.unescape(value).strip()


def _jsonp_payload(body: str) -> dict:
    start = body.find("(")
    end = body.rfind(")")
    if start < 0 or end <= start:
        raise EastmoneyError("东方财富搜索响应格式异常")
    try:
        payload = json.loads(body[start + 1 : end])
    except ValueError as exc:
        raise EastmoneyError("东方财富搜索结果不是有效 JSON") from exc
    if not isinstance(payload, dict):
        raise EastmoneyError("东方财富搜索结果格式异常")
    if payload.get("code") != 0:
        raise EastmoneyError(payload.get("msg") or "东方财富搜索暂不可用")
    return payload


def _company_from_result(query: str, code: str, title: str, content: str) -> str:
    if not code:
        return query
    match = re.search(rf"([\u4e00-\u9fff]{{2,10}})[（( ]+{re.escape(code)}(?:\.SZ|\.SH)?", title + " " + content)
    return match.group(1) if match else query


def search_eastmoney_news(
    query: str,
    limit: int = 10,
    company: str = "",
    source_name: str = "东方财富新闻",
    stock_code: str = "",
) -> tuple[list[dict], str]:
    query = query.strip()
    if not query:
        raise ValueError("请输入股票代码或关键词")
    if limit < 1 or limit > MAX_RESULTS:
        raise ValueError(f"东方财富新闻条数需在 1 到 {MAX_RESULTS} 之间")

    code = stock_code or (query if re.fullmatch(r"\d{6}", query) else "")
    is_hot = source_name == "东方财富热点搜索"
    keyword = (company or code) if code else query
    param = {
        "uid": "",
        "keyword": keyword,
        "type": ["cmsArticleWebOld"],
        "client": "web",
        "clientType": "web",
        "clientVersion": "curr",
        "param": {
            "cmsArticleWebOld": {
                "searchScope": "default",
                "sort": "time" if is_hot else "default",
                "pageIndex": 1,
                "pageSize": limit,
                "preTag": "<em>",
                "postTag": "</em>",
            }
        },
    }
    try:
        response = httpx.get(
            SEARCH_URL,
            params={"cb": "jQuery_stock_intel", "param": json.dumps(param, ensure_ascii=False, separators=(",", ":"))},
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://so.eastmoney.com/"},
            timeout=httpx.Timeout(12.0),
            follow_redirects=True,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise EastmoneyError("连接东方财富新闻搜索失败") from exc

    payload = _jsonp_payload(response.text)
    rows = payload.get("result", {}).get("cmsArticleWebOld") or []
    if not isinstance(rows, list):
        raise EastmoneyError("东方财富新闻结果格式异常")

    articles = []
    for rank, row in enumerate(rows[:limit], start=1):
        title = _strip_markup(row.get("title", ""))
        content = _strip_markup(row.get("content") or "")
        url = row.get("url") or ""
        article_id = str(row.get("code") or "")
        if not title or not url:
            continue
        published = None
        try:
            published = datetime.strptime(row.get("date", ""), "%Y-%m-%d %H:%M:%S").replace(tzinfo=SHANGHAI)
        except (TypeError, ValueError):
            continue

        resolved_company = company or _company_from_result(query, code, title, _strip_markup(content))
        articles.append({
            "stock_code": code,
            "company": resolved_company,
            "source": source_name,
            "publisher": str(row.get("mediaName") or "东方财富新闻"),
            "source_id": article_id or hashlib.sha256(url.encode("utf-8")).hexdigest(),
            "title": title,
            "raw_content": row.get("content") or title,
            "url": url,
            "published_at": published.strftime("%Y-%m-%d %H:%M"),
            "published_precision": "minute",
            "pages": 0,
            "source_rank": rank,
            "provider_score": max(0.0, (limit - rank + 1) / limit * 2.0),
        })
    return articles, response.text
