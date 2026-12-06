"""Fetch and query A-share off-market disclosure text."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.cninfo import CNInfoError, DEFAULT_LIMIT, fetch_announcements, lookup_company
from app.services.eastmoney_news import EastmoneyError, search_eastmoney_news
from app.services.event_sources import EventSourceError, search_industry, search_policy, search_social
from app.services.event_topics import EVENT_SOURCES
from app.services.google_news import GOOGLE_NEWS, GoogleNewsError, search_google_news
from app.services.intel_cleaner import clean_text, matches_terms, normalize_stock_code
from app.services.intel_store import HOT_SOURCES, list_articles, save_articles
from app.services.search_api import SearchAPIError, search_tavily, tavily_configured

router = APIRouter(prefix="/api/intel", tags=["stock-intel"])
FETCH_SOURCES = {"cninfo": "巨潮资讯", "eastmoney": "东方财富新闻", "google": GOOGLE_NEWS, **EVENT_SOURCES}


class FetchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=64)
    limit: int = Field(default=DEFAULT_LIMIT, ge=1, le=30)
    sources: list[str] = Field(default_factory=lambda: ["cninfo"])


class HotSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=64)
    limit: int = Field(default=20, ge=1, le=30)


def _company_fields(query: str) -> tuple[str, str]:
    try:
        company = lookup_company(query)
    except (CNInfoError, httpx.HTTPError):
        company = None
    if company:
        return company["zwjc"], company["code"]
    code = normalize_stock_code(query)
    return "", code if len(code) == 6 and code.isdigit() else ""


def _save_raw_snapshot(query: str, articles: list[dict], raw_responses: dict[str, str], resolved: str) -> None:
    output = Path(os.environ.get("INTEL_RAW_SNAPSHOT") or Path(__file__).resolve().parents[1] / "sample_raw.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    snapshot = {
        "source": "多源聚合" if len(raw_responses) > 1 else next(iter(raw_responses), "未知来源"),
        "query": query,
        "resolved": resolved,
        "raw_list_responses": [
            {"source": source, "response": body}
            for source, body in raw_responses.items()
        ],
        "items": articles,
    }
    file = NamedTemporaryFile(mode="w", dir=output.parent, encoding="utf-8", delete=False)
    temporary = Path(file.name)
    try:
        with file:
            json.dump(snapshot, file, ensure_ascii=False, indent=2)
            file.write("\n")
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)


@router.post("/fetch")
def fetch_intel(request: FetchRequest) -> dict:
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="请输入 A 股代码或公告关键词")
    sources = list(dict.fromkeys(request.sources))
    if not sources or any(source not in FETCH_SOURCES for source in sources):
        raise HTTPException(status_code=422, detail="请选择有效的抓取来源")
    articles = []
    raw_responses = {}
    resolved = query
    provider_results = []
    try:
        with ThreadPoolExecutor(max_workers=len(sources)) as pool:
            futures = {}
            if "cninfo" in sources:
                futures["cninfo"] = pool.submit(fetch_announcements, query, request.limit)
            fetchers = {
                "eastmoney": search_eastmoney_news, "google": search_google_news,
                "policy": search_policy, "industry": search_industry, "social": search_social,
            }
            if any(source in fetchers for source in sources):
                company, code = _company_fields(query)
                resolved = code or query
                for source, fetcher in fetchers.items():
                    if source in sources:
                        futures[source] = pool.submit(fetcher, query, request.limit, company, stock_code=code)
            for source, future in futures.items():
                name = FETCH_SOURCES[source]
                try:
                    result = future.result()
                    items, raw = result[:2]
                    if source == "cninfo":
                        raw = "\n".join(raw)
                        resolved = result[2]
                    raw_responses[name] = raw
                    articles.extend(items)
                    provider_results.append({"source": name, "fetched": len(items)})
                except (CNInfoError, EastmoneyError, GoogleNewsError, EventSourceError, ValueError, httpx.HTTPError) as exc:
                    provider_results.append({"source": name, "fetched": 0, "error": str(exc)})
        if not articles and not raw_responses:
            raise ValueError("所选信息源暂时没有返回可用内容，请稍后重试")
        _save_raw_snapshot(query, articles, raw_responses, resolved)
        inserted, skipped = save_articles(articles)
    except (CNInfoError, ValueError, SearchAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail="原始响应快照保存失败，请检查目录权限") from exc
    fetched_sources = sorted({item["source"] for item in articles})
    return {
        "query": query,
        "resolved": resolved,
        "source": "多源聚合" if len(fetched_sources) > 1 else (fetched_sources or list(raw_responses))[0],
        "fetched": len(articles),
        "inserted": inserted,
        "skipped": skipped,
        "sources": fetched_sources,
        "provider_results": provider_results,
        "provider_errors": [result for result in provider_results if "error" in result],
        "raw_snapshot": str(Path(os.environ.get("INTEL_RAW_SNAPSHOT") or Path(__file__).resolve().parents[1] / "sample_raw.json")),
    }


@router.post("/hot-search")
def fetch_hot_search(request: HotSearchRequest) -> dict:
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="请输入股票代码或关键词")
    try:
        company, code = _company_fields(query)
        articles = []
        fallback_reason = ""
        if tavily_configured():
            try:
                results, raw_body = search_tavily(query, request.limit, company)
                articles = _relevant_results(results, query, company)
                if not articles:
                    fallback_reason = "Tavily 未返回匹配资讯"
                source_name = "Tavily全网搜索"
            except SearchAPIError as exc:
                fallback_reason = str(exc)
        if not articles:
            source_name = "东方财富热点搜索"
            results, raw_body = search_eastmoney_news(
                company or code or query, request.limit, company=company,
                source_name=source_name, stock_code=code,
            )
            articles = _relevant_results(results, query, company)
        if not articles:
            raise ValueError("没有找到可用热点结果，请换个关键词再试")
        for article in articles:
            article["stock_code"] = code
            article["company"] = company or query
        _save_raw_snapshot(query, articles, {source_name: raw_body}, query)
        inserted, skipped = save_articles(articles)
    except (CNInfoError, EastmoneyError, SearchAPIError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="实时热点搜索服务暂不可用") from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail="热点原始响应快照保存失败") from exc
    return {
        "query": query,
        "resolved": company or query,
        "source": source_name,
        "fetched": len(articles),
        "inserted": inserted,
        "skipped": skipped,
        "search_provider": "Tavily" if source_name == "Tavily全网搜索" else "东方财富公开搜索",
        "fallback_reason": fallback_reason,
    }


def _relevant_results(articles: list[dict], query: str, company: str) -> list[dict]:
    return [
        article for article in articles
        if matches_terms(f"{article['title']} {clean_text(article['raw_content'])}", query, company)
    ]


@router.get("")
def get_intel(
    query: str = Query(default="", max_length=128),
    source: str = Query(default="all", max_length=64),
    sort: str = Query(default="time", pattern="^(time|oldest|important|hot|relevance)$"),
    limit: int = Query(default=100, ge=1, le=100),
    sources: str = Query(default="all", max_length=256),
    offset: int = Query(default=0, ge=0),
    kind: str = Query(default="all", pattern="^(all|announcement|news|hot|policy|industry|social)$"),
    category: str = Query(default="all", max_length=32),
) -> dict:
    selected_sources = [value.strip() for value in sources.split(",") if value.strip()]
    if selected_sources != ["all"] and any(value not in {
        *FETCH_SOURCES.values(), *HOT_SOURCES,
    } for value in selected_sources):
        raise HTTPException(status_code=422, detail="包含未知的信息源筛选项")
    return list_articles(
        query, source=source, sort=sort, limit=limit, sources=selected_sources,
        offset=offset, kind=kind, category=category,
    )
