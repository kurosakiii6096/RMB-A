"""Fetch public A-share announcement records and original PDF text from CNINFO."""

import html
import re
from functools import lru_cache
from datetime import date, datetime, timedelta, timezone

import httpx
import pymupdf

from app.services.intel_cleaner import normalize_stock_code

SITE = "https://www.cninfo.com.cn"
PDF_SITE = "https://static.cninfo.com.cn/"
SHANGHAI = timezone(timedelta(hours=8))
PDF_PATH = re.compile(r"finalpage/\d{4}-\d{2}-\d{2}/\d+\.pdf", re.I)
STOCK_CODE = re.compile(r"\d{6}")
A_SHARE_PREFIXES = (
    "000", "001", "002", "003", "300", "301", "600", "601", "603",
    "605", "688", "689", "430", "830", "870", "880", "920",
)
MAX_PDF_BYTES = 24_000_000
MAX_PDF_PAGES = 300
DEFAULT_LIMIT = 10


class CNInfoError(RuntimeError):
    """CNINFO could not provide a usable announcement batch."""


def _headers() -> dict[str, str]:
    return {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": SITE + "/new/disclosure",
        "X-Requested-With": "XMLHttpRequest",
    }


def _get_stock_catalogue(client: httpx.Client) -> list[dict]:
    response = client.get(SITE + "/new/data/szse_stock.json")
    response.raise_for_status()
    try:
        rows = response.json().get("stockList")
    except (ValueError, AttributeError) as exc:
        raise CNInfoError("巨潮资讯股票目录格式异常") from exc
    if not isinstance(rows, list):
        raise CNInfoError("巨潮资讯股票目录格式异常")
    return [row for row in rows if row.get("category") == "A股"]


def _match_company(rows: list[dict], query: str) -> dict | None:
    key = query.strip().casefold()
    if STOCK_CODE.fullmatch(key):
        return next((row for row in rows if row.get("code") == key), None)
    return next(
        (row for row in rows if key in (
            row.get("zwjc", "").casefold(), row.get("pinyin", "").casefold()
        )),
        None,
    )


@lru_cache(maxsize=128)
def lookup_company(query: str) -> dict | None:
    """Resolve a code or company name through CNINFO's public A-share catalogue."""
    with httpx.Client(headers=_headers(), timeout=httpx.Timeout(12.0), follow_redirects=True) as client:
        rows = _get_stock_catalogue(client)
    normalized = normalize_stock_code(query)
    return _match_company(rows, normalized if STOCK_CODE.fullmatch(normalized) else query)


def _announcement_rows(
    client: httpx.Client,
    query: str,
    company: dict | None,
    *,
    page_number: int,
    page_size: int,
    today: date,
) -> tuple[list[dict], int, str]:
    code = company["code"] if company else ""
    fields = {
        "pageNum": page_number,
        "pageSize": page_size,
        "column": "sse" if code.startswith("6") else "szse",
        "tabName": "fulltext",
        "stock": f"{code},{company['orgId']}" if company else "",
        "searchkey": "" if company else query,
        "seDate": f"{today - timedelta(days=400)}~{today}",
        "category": "",
    }
    response = client.post(SITE + "/new/hisAnnouncement/query", data=fields)
    response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as exc:
        raise CNInfoError("巨潮资讯公告列表不是有效 JSON") from exc
    if not isinstance(payload, dict) or "totalAnnouncement" not in payload:
        raise CNInfoError("巨潮资讯公告列表格式异常")
    if not isinstance(payload.get("announcements"), list):
        payload["announcements"] = []
    return payload["announcements"], int(payload.get("totalAnnouncement") or 0), response.text


def _extract_pdf(client: httpx.Client, url: str) -> tuple[str, int] | None:
    try:
        with client.stream("GET", url) as response:
            response.raise_for_status()
            chunks = []
            size = 0
            for chunk in response.iter_bytes(64 * 1024):
                size += len(chunk)
                if size > MAX_PDF_BYTES:
                    return None
                chunks.append(chunk)
    except httpx.HTTPError:
        return None

    pdf_bytes = b"".join(chunks)
    if not pdf_bytes.startswith(b"%PDF-"):
        return None
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            page_count = len(document)
            pages = [
                document[index].get_text("text", sort=True)
                for index in range(min(page_count, MAX_PDF_PAGES))
            ]
    except (pymupdf.FileDataError, RuntimeError, ValueError):
        return None
    raw_content = "\n\f\n".join(pages).strip()
    if len(raw_content) < 25:
        return None
    return raw_content, min(page_count, MAX_PDF_PAGES)


def fetch_announcements(query: str, limit: int = DEFAULT_LIMIT) -> tuple[list[dict], list[str], str]:
    """Fetch up to ``limit`` readable disclosure PDFs plus original API payloads."""
    query = query.strip()
    if not query:
        raise ValueError("请输入 A 股代码或公告关键词")
    if limit < 1 or limit > 30:
        raise ValueError("抓取条数需要在 1 到 30 之间")

    code_query = normalize_stock_code(query)
    is_code = bool(STOCK_CODE.fullmatch(code_query))
    with httpx.Client(headers=_headers(), timeout=httpx.Timeout(20.0), follow_redirects=True) as client:
        rows = _get_stock_catalogue(client)
        company = _match_company(rows, code_query if is_code else query)
        if is_code and (not code_query.startswith(A_SHARE_PREFIXES) or company is None):
            raise CNInfoError(f"巨潮资讯股票目录中没有 A 股代码 {query}")

        today = datetime.now(SHANGHAI).date()
        articles = []
        raw_responses = []
        seen_ids = set()
        page_number = 1
        total = 0
        max_pages = 3

        while len(articles) < limit and page_number <= max_pages:
            announcement_rows, total, raw_body = _announcement_rows(
                client, query, company, page_number=page_number,
                page_size=30, today=today,
            )
            raw_responses.append(raw_body)
            if not announcement_rows:
                break

            for row in announcement_rows:
                source_id = str(row.get("announcementId") or "")
                code = str(row.get("secCode") or "")
                title = html.unescape(re.sub(r"<[^>]*>", "", row.get("announcementTitle") or "")).strip()
                path = row.get("adjunctUrl") or ""
                if source_id in seen_ids or not source_id.isdigit():
                    continue
                if not re.fullmatch(r"\d{6}", code) or not code.startswith(A_SHARE_PREFIXES):
                    continue
                if not title or not PDF_PATH.fullmatch(path) or (company and code != company["code"]):
                    continue
                if re.search(r"^(?:H股|港股公告)|翌日披露|月报表", title):
                    continue
                seen_ids.add(source_id)
                try:
                    published_at = datetime.fromtimestamp(
                        int(row["announcementTime"]) / 1000, SHANGHAI
                    )
                except (KeyError, TypeError, ValueError, OverflowError, OSError):
                    continue
                published_precision = "date" if published_at.time() == datetime.min.time() else "minute"

                original_url = PDF_SITE + path
                extracted = _extract_pdf(client, original_url)
                if extracted is None:
                    continue
                raw_content, pages = extracted
                articles.append({
                    "stock_code": code,
                    "company": row.get("secName") or code,
                    "source": "巨潮资讯",
                    "source_id": source_id,
                    "title": title,
                    "raw_content": raw_content,
                    "url": original_url,
                    "published_at": published_at.strftime("%Y-%m-%d %H:%M"),
                    "published_precision": published_precision,
                    "pages": pages,
                })
                if len(articles) == limit:
                    break

            if len(articles) >= limit or page_number * 30 >= total:
                break
            page_number += 1

        if not articles:
            raise CNInfoError("找到公告列表，但暂时没有可提取文本的 PDF 公告")
        resolved = company["code"] if company else query
        return articles, raw_responses, resolved
