"""Load public policy releases, statistical reports, and indexed Weibo items."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import httpx
from bs4 import BeautifulSoup

from app.services.cninfo import SHANGHAI
from app.services.event_topics import EVENT_SOURCES, event_match, social_keywords
from app.services.google_news import RSS_URL
from app.services.intel_cleaner import clean_text

GOV_FEED = "https://www.gov.cn/zhengce/zuixin/ZUIXINZHENGCE.json"
MOF_LIST = "https://szs.mof.gov.cn/zhengcefabu/"
NBS_LIST = "https://www.stats.gov.cn/sj/zxfb/"
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
INDUSTRY_TITLES = re.compile(r"工业增加值|工业生产|工业企业利润|社会消费品零售|生产资料市场价格|居民消费价格|主要统计数据")
WEIBO_PUBLISHERS = {"weibo.com", "www.weibo.com", "m.weibo.cn", "weibo.cn"}
SOCIAL_EVENTS = re.compile(
    r"召回|事故|起火|关税|补贴|退税|购置税|销量|产量|产销|装车|出口|交付|订单|价格|降价|涨价|"
    r"投产|停产|扩产|减产|涨跌|渗透率|标准|禁令|处罚|投诉|调查|维权|故障|合作|量产|限购|断供"
)


class EventSourceError(RuntimeError):
    """A public event source could not be loaded."""


def _get(url: str, params: dict | None = None) -> httpx.Response:
    response = httpx.get(url, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
    response.raise_for_status()
    return response


def _article(kind, query, company, stock_code, title, url, published, raw, publisher, source_id=None):
    return {
        "stock_code": stock_code, "company": company or query, "source": EVENT_SOURCES[kind],
        "source_id": source_id or url, "publisher": publisher, "title": title, "url": url,
        "published_at": published, "published_precision": "date", "raw_content": raw,
    }


def _list_links(response: httpx.Response, selector: str, path_pattern: str, publisher: str) -> list[tuple]:
    page = BeautifulSoup(response.content, "html.parser")
    rows = []
    for anchor in page.select(selector):
        href = anchor["href"]
        if not re.fullmatch(path_pattern, href):
            continue
        row = anchor.find_parent("li") or anchor.parent
        published = DATE.search(row.get_text(" ", strip=True)) or DATE.search(href)
        title = (anchor.get("title") or anchor.get_text(" ", strip=True)).strip()
        if published and title:
            rows.append((title, urljoin(str(response.url), href), published.group(), publisher))
    if not rows:
        raise EventSourceError(f"{publisher}列表格式异常")
    return rows


def _read_release(row: tuple) -> str:
    try:
        page = BeautifulSoup(_get(row[1]).content, "html.parser")
    except httpx.HTTPError:
        return ""
    body = page.select_one("#UCAP-CONTENT, .txt-content, .TRS_Editor, .trs_editor, #zoom, .content")
    if body:
        for node in body.select("script, style"):
            node.decompose()
        return str(body)
    return ""


def _collect_releases(kind: str, rows: list[tuple], query: str, limit: int, company: str, code: str) -> list[dict]:
    candidates = []
    for row in dict.fromkeys(rows):
        title = row[0]
        direct = event_match(title, "", query, company, code)
        if kind == "policy":
            select_body = bool(code and re.search(r"部分产品出口退税|强制性国家标准", title))
        else:
            select_body = bool(INDUSTRY_TITLES.search(title))
        if direct or select_body:
            candidates.append(row)
    candidates.sort(key=lambda row: row[2], reverse=True)
    articles = []
    for start in range(0, min(18, len(candidates)), 6):
        batch = candidates[start:start + 6]
        with ThreadPoolExecutor(max_workers=len(batch)) as pool:
            bodies = list(pool.map(_read_release, batch))
        for (title, url, published, publisher), body in zip(batch, bodies):
            if body and event_match(title, clean_text(body), query, company, code):
                articles.append(_article(kind, query, company, code, title, url, published, body, publisher))
                if len(articles) == limit:
                    return articles
    return articles


def _policy_index(url: str) -> tuple[list[tuple], str]:
    response = _get(url)
    if url == MOF_LIST:
        return _list_links(response, "a[href]", r"\./\d{6}/t\d{8}_\d+\.htm", "财政部税政司"), response.text
    rows = response.json()
    if not isinstance(rows, list):
        raise EventSourceError("中国政府网政策列表格式异常")
    releases = [
        (row["TITLE"], row["URL"], row["DOCRELPUBTIME"], "中国政府网")
        for row in rows if isinstance(row, dict) and row.get("TITLE")
        and str(row.get("URL", "")).startswith("https://www.gov.cn/zhengce/")
        and DATE.fullmatch(str(row.get("DOCRELPUBTIME", "")))
        and not row["TITLE"].startswith(("图解", "一图", "政策解读"))
    ]
    if not releases:
        raise EventSourceError("中国政府网政策列表为空")
    return releases, response.text


def _releases(kinds: str, urls: tuple[str, ...], parse, query: str, limit: int, company: str, code: str):
    rows = []
    snapshots = {}
    for url in urls:
        try:
            found, body = parse(url)
        except (EventSourceError, httpx.HTTPError, ValueError):
            continue
        rows.extend(found)
        snapshots[url] = body
    if not snapshots:
        raise EventSourceError(f"{EVENT_SOURCES[kinds]}来源暂不可用")
    return _collect_releases(kinds, rows, query, limit, company, code), json.dumps(snapshots, ensure_ascii=False)


def search_policy(query: str, limit: int, company: str = "", stock_code: str = "") -> tuple[list[dict], str]:
    return _releases("policy", (GOV_FEED, MOF_LIST), _policy_index, query, limit, company, stock_code)


def _industry_index(url: str) -> tuple[list[tuple], str]:
    response = _get(url)
    return _list_links(response, "li a.pc_1600[href]", r"\./\d{6}/t\d{8}_\d+\.html", "国家统计局"), response.text


def search_industry(query: str, limit: int, company: str = "", stock_code: str = "") -> tuple[list[dict], str]:
    urls = (NBS_LIST, urljoin(NBS_LIST, "index_1.html"), urljoin(NBS_LIST, "index_2.html"))
    return _releases("industry", urls, _industry_index, query, limit, company, stock_code)


def _weibo_index(keyword: str) -> tuple[list, str]:
    keyword = keyword.replace('"', " ").strip()
    response = _get(RSS_URL, {
        "q": f'site:weibo.com "{keyword}" when:30d', "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans",
    })
    return ElementTree.fromstring(response.content).findall("./channel/item"), response.text


def search_social(query: str, limit: int, company: str = "", stock_code: str = "") -> tuple[list[dict], str]:
    articles = {}
    snapshots = {}
    now = datetime.now(SHANGHAI).date()
    keywords = social_keywords(query, company, stock_code)
    with ThreadPoolExecutor(max_workers=len(keywords)) as pool:
        searches = {keyword: pool.submit(_weibo_index, keyword) for keyword in keywords}
        for keyword, task in searches.items():
            try:
                rows, body = task.result()
            except (httpx.HTTPError, ElementTree.ParseError):
                continue
            snapshots[keyword] = body
            for row in rows:
                source = row.find("source")
                if source is None or urlsplit(source.get("url", "")).hostname not in WEIBO_PUBLISHERS:
                    continue
                title = row.findtext("title", "").removesuffix(" - 微博").strip()
                url = row.findtext("link", "").strip()
                if not url.startswith("https://news.google.com/rss/articles/") or not SOCIAL_EVENTS.search(title):
                    continue
                if not event_match(title, "", query, company, stock_code):
                    continue
                try:
                    published = parsedate_to_datetime(row.findtext("pubDate", "")).astimezone(SHANGHAI).date()
                except (TypeError, ValueError, OverflowError):
                    continue
                if not 0 <= (now - published).days <= 30:
                    continue
                raw = row.findtext("description") or title
                articles.setdefault(title, _article(
                    "social", query, company, stock_code, title, url, date.isoformat(published), raw, "微博",
                    source_id=row.findtext("guid"),
                ))
    if not snapshots:
        raise EventSourceError("微博公开索引暂不可用")
    items = sorted(articles.values(), key=lambda item: item["published_at"], reverse=True)
    return items[:limit], json.dumps(snapshots, ensure_ascii=False)
