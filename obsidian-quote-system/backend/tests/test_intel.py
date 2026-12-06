import asyncio
from datetime import datetime
from typing import Any
from xml.etree import ElementTree

import httpx
import pytest

from app.main import app
from app.services.intel_cleaner import clean_text, normalize_stock_code
from app.services.eastmoney_news import search_eastmoney_news
from app.services.event_sources import search_social
from app.services.event_topics import EVENT_SOURCES
from app.services.google_news import search_google_news
from app.services.intel_presenter import enrich_article
from app.services.search_api import SearchAPIError, search_tavily
from app.services.intel_store import _score_article
from app.services.intel_store import list_articles, save_articles


def request(method: str, path: str, **kwargs: Any) -> httpx.Response:
    async def send() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(send())


def test_cleaner_removes_markup_boilerplate_and_normalizes_symbol() -> None:
    text = clean_text(
        "<p>证券代码：600519</p><p>董事会及全体董事保证信息真实、准确、完整。</p>"
        "<p>贵州茅台  公告正文</p><p>（文章来源：财经网）</p><p>3 / 12</p>"
    )

    assert text == "贵州茅台 公告正文"
    assert normalize_stock_code("SH600519") == "600519"
    assert normalize_stock_code("600519.SH") == "600519"


def test_fetch_endpoint_persists_both_text_versions_and_skips_duplicates(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("INTEL_DB", str(tmp_path / "intel.sqlite3"))
    monkeypatch.setenv("INTEL_RAW_SNAPSHOT", str(tmp_path / "sample_raw.json"))
    fixtures = [
        {
            "stock_code": "SH600519",
            "company": "贵州茅台",
            "source": "巨潮资讯",
            "source_id": "10001",
            "title": "贵州茅台公告",
            "raw_content": "<p>公告正文</p><p>免责声明：仅供参考</p>",
            "url": "https://static.cninfo.com.cn/example.pdf",
            "published_at": "2026-12-01 16:30",
            "published_precision": "minute",
            "pages": 1,
        },
    ]
    monkeypatch.setattr(
        "app.intel_routes.fetch_announcements",
        lambda query, limit: (fixtures, ['{"announcements": []}'], "600519"),
    )

    first = request("POST", "/api/intel/fetch", json={"query": "600519"})
    second = request("POST", "/api/intel/fetch", json={"query": "600519"})
    result = request("GET", "/api/intel", params={"query": "SH600519"})

    assert first.status_code == 200
    assert first.json()["inserted"] == 1
    assert first.json()["skipped"] == 0
    assert second.json()["inserted"] == 0
    assert second.json()["skipped"] == 1
    item = result.json()["items"][0]
    assert item["stock_code"] == "600519"
    assert item["pages"] == 1
    assert item["published_precision"] == "minute"
    assert item["raw_content"].startswith("<p>")
    assert item["clean_content"] == "公告正文"


def test_presentation_extracts_dividend_and_report_metrics_from_source_text() -> None:
    dividend = enrich_article({
        "title": "贵州茅台2026年中期利润分配方案公告",
        "clean_content": "每股派发现金红利25.60 元(含税)。截至2026年10月31日，以此计算合计派发现金红利32,002,088,985.60元。",
    })
    report = enrich_article({
        "title": "贵州茅台2026年第三季度报告",
        "clean_content": "单位:元币种:人民币\n营业收入 40,267,482,684.56 3.08 130,970,743,649.04 1.96\n"
        "归属于上市公司股东的\n19,950,545,560.09 3.78 64,467,425,981.95 -0.25\n净利润",
    })
    operations = enrich_article({
        "title": "贵州茅台2026年第三季度主要经营数据公告",
        "clean_content": "单位:万元\n茅台酒 系列酒 直销 批发代理 国内 国外\n"
        "末的主营业务 11,292,545.23 1,796,854.27 7,377,359.30 5,712,040.20 12,925,258.61 164,140.89\n收入",
    })
    repurchase = enrich_article({
        "title": "关于回购公司A股股份的进展公告",
        "clean_content": "截至本公告披露日，公司通过交易系统累计回购公司A股股份26,159,295股，"
        "占公司同日A股总股本的0.5933%，最高成交价为331.61元/股，最低成交价为202.39元/股，"
        "成交总金额为人民币6,810,485,854.09元(不含交易费用)。",
    })

    assert dividend["category"] == "分红派息"
    assert "25.60元" in dividend["key_points"][0]
    assert "320.02亿元" in dividend["key_points"][1]
    assert report["category"] == "业绩报告"
    assert "402.67亿元" in report["key_points"][0]
    assert "644.67亿元" in report["key_points"][1]
    assert operations["category"] == "经营数据"
    assert "茅台酒 1,129.25亿元" in operations["key_points"][0]
    assert repurchase["category"] == "回购与股东变动"
    assert "26,159,295 股" in repurchase["key_points"][0]
    assert "68.10亿元" in repurchase["key_points"][1]


def test_fetch_endpoint_merges_selected_sources_and_can_filter_them(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("INTEL_DB", str(tmp_path / "intel.sqlite3"))
    monkeypatch.setenv("INTEL_RAW_SNAPSHOT", str(tmp_path / "sample_raw.json"))
    announcement = {
        "stock_code": "600519", "company": "贵州茅台", "source": "巨潮资讯",
        "source_id": "ann-1", "title": "贵州茅台利润分配公告",
        "raw_content": "每股派发现金红利10元。", "url": "https://example.com/a.pdf",
        "published_at": "2026-12-01 10:00", "published_precision": "minute", "pages": 1,
    }
    news = {
        "stock_code": "600519", "company": "贵州茅台", "source": "东方财富新闻",
        "source_id": "news-1", "title": "贵州茅台新闻热点",
        "raw_content": "公司最新消息摘要。", "url": "https://example.com/news",
        "published_at": "2026-12-02 10:00", "published_precision": "minute",
        "pages": 0, "source_rank": 1, "provider_score": 2.0,
    }
    monkeypatch.setattr(
        "app.intel_routes.fetch_announcements",
        lambda query, limit: ([announcement], ['{"announcements": []}'], "600519"),
    )
    monkeypatch.setattr(
        "app.intel_routes.lookup_company",
        lambda query: {"code": "600519", "zwjc": "贵州茅台"},
    )
    monkeypatch.setattr(
        "app.intel_routes.search_eastmoney_news",
        lambda query, limit, company="", source_name="东方财富新闻", stock_code="": ([news], "jsonp-response"),
    )

    fetched = request("POST", "/api/intel/fetch", json={"query": "600519", "sources": ["cninfo", "eastmoney"]})
    all_items = request("GET", "/api/intel", params={"query": "600519", "sources": "all"})
    news_only = request(
        "GET", "/api/intel", params={"query": "600519", "sources": "东方财富新闻"}
    )

    assert fetched.status_code == 200
    assert fetched.json()["fetched"] == 2
    assert set(fetched.json()["sources"]) == {"巨潮资讯", "东方财富新闻"}
    assert all_items.json()["total"] == 2
    assert news_only.json()["total"] == 1
    assert news_only.json()["items"][0]["source"] == "东方财富新闻"


def test_hot_search_uses_public_search_fallback_when_tavily_is_not_configured(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("INTEL_DB", str(tmp_path / "intel.sqlite3"))
    monkeypatch.setenv("INTEL_RAW_SNAPSHOT", str(tmp_path / "sample_raw.json"))
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr("app.intel_routes.tavily_configured", lambda: False)
    monkeypatch.setattr(
        "app.intel_routes.lookup_company",
        lambda query: {"code": "300750", "zwjc": "宁德时代"},
    )
    hot_article = {
        "stock_code": "300750", "company": "宁德时代", "source": "东方财富热点搜索",
        "source_id": "hot-1", "title": "宁德时代最新热点消息",
        "raw_content": "最新市场热点摘要。", "url": "https://example.com/hot",
        "published_at": "2026-12-03 12:30", "published_precision": "minute",
        "pages": 0, "source_rank": 1, "provider_score": 5.0,
    }
    monkeypatch.setattr(
        "app.intel_routes.search_eastmoney_news",
        lambda query, limit, company="", source_name="东方财富新闻", stock_code="": ([hot_article], "raw-search-response"),
    )

    response = request("POST", "/api/intel/hot-search", json={"query": "300750"})
    feed = request("GET", "/api/intel", params={"query": "300750", "sort": "hot"})

    assert response.status_code == 200
    assert response.json()["search_provider"] == "东方财富公开搜索"
    assert response.json()["inserted"] == 1
    assert feed.json()["total"] == 1
    assert feed.json()["items"][0]["source"] == "东方财富热点搜索"


def test_hot_search_uses_tavily_when_a_key_is_configured(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("INTEL_DB", str(tmp_path / "intel.sqlite3"))
    monkeypatch.setenv("INTEL_RAW_SNAPSHOT", str(tmp_path / "sample_raw.json"))
    monkeypatch.setenv("TAVILY_API_KEY", "test-only-key")
    monkeypatch.setattr("app.intel_routes.tavily_configured", lambda: True)
    monkeypatch.setattr(
        "app.intel_routes.lookup_company",
        lambda query: {"code": "600519", "zwjc": "贵州茅台"},
    )
    result = {
        "stock_code": "600519", "company": "贵州茅台", "source": "Tavily全网搜索",
        "source_id": "tavily-1", "title": "贵州茅台最新研报观点",
        "raw_content": "公开搜索结果摘要。", "url": "https://example.com/research",
        "published_at": "2026-12-04 08:30", "published_precision": "minute",
        "pages": 0, "source_rank": 1, "provider_score": 5.5,
    }
    monkeypatch.setattr(
        "app.intel_routes.search_tavily",
        lambda query, limit, company="": ([result], '{"results": []}'),
    )

    response = request("POST", "/api/intel/hot-search", json={"query": "600519"})
    feed = request("GET", "/api/intel", params={"query": "600519", "sources": "Tavily全网搜索"})

    assert response.status_code == 200
    assert response.json()["search_provider"] == "Tavily"
    assert feed.json()["total"] == 1
    assert feed.json()["items"][0]["source"] == "Tavily全网搜索"


def test_eastmoney_search_parses_public_jsonp_results(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        text = (
            'jQuery_test({"code":0,"result":{"cmsArticleWebOld":[{'
            '"code":"202612040001","title":"宁德时代<em>最新</em>消息",'
            '"content":"回购进展摘要","url":"https://example.com/news",'
            '"date":"2026-12-04 10:15:00","mediaName":"证券时报"}]}})'
        )

        def raise_for_status(self) -> None:
            return None

    monkeypatch.setattr("app.services.eastmoney_news.httpx.get", lambda *args, **kwargs: Response())
    items, raw = search_eastmoney_news("300750", limit=5, company="宁德时代")

    assert len(items) == 1
    assert items[0]["source"] == "东方财富新闻"
    assert items[0]["stock_code"] == "300750"
    assert items[0]["title"] == "宁德时代最新消息"
    assert items[0]["published_at"] == "2026-12-04 10:15"
    assert items[0]["publisher"] == "证券时报"
    assert "jQuery_test" in raw


def test_tavily_search_maps_results_without_exposing_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "test-secret-key")

    class Response:
        text = '{"results": [{"title": "公司最新研报", "url": "https://example.com/report", "content": "研报摘要", "score": 0.91, "published_date": "2026-12-04"}]}'

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"results": [{
                "title": "公司最新研报", "url": "https://example.com/report",
                "content": "研报摘要", "score": 0.91, "published_date": "2026-12-04",
            }]}

    requests = []

    def fake_post(url, **kwargs):
        requests.append((url, kwargs))
        return Response()

    monkeypatch.setattr("app.services.search_api.httpx.post", fake_post)
    items, raw = search_tavily("600519", company="贵州茅台")

    assert items[0]["source"] == "Tavily全网搜索"
    assert items[0]["stock_code"] == "600519"
    assert items[0]["published_precision"] == "date"
    assert items[0]["provider_score"] == pytest.approx(5.46)
    assert items[0]["publisher"] == "example.com"
    assert requests[0][1]["json"]["api_key"] == "test-secret-key"
    assert "test-secret-key" not in raw


def test_relevance_and_hot_scores_use_title_match_freshness_and_provider_rank() -> None:
    recent = {
        "title": "贵州茅台最新消息",
        "clean_content": "贵州茅台市场新闻内容",
        "published_at": "2026-12-04 10:00",
        "provider_score": 2.0,
    }
    older = {
        "title": "其他公司公告",
        "clean_content": "贵州茅台出现在正文中",
        "published_at": "2026-11-01 10:00",
        "provider_score": 0.0,
    }

    recent_score = _score_article(recent, "贵州茅台")
    older_score = _score_article(older, "贵州茅台")

    assert recent_score["related_score"] == 6
    assert recent_score["hot_score"] > older_score["hot_score"]
    assert "标题命中 +5" in recent_score["hot_reasons"]
    assert any(reason.startswith("新鲜度") for reason in recent_score["hot_reasons"])


def test_financial_news_and_research_use_news_categories() -> None:
    news = enrich_article({
        "source": "东方财富新闻",
        "title": "宁德时代最新回购消息",
        "clean_content": "公司披露了最新回购进展。",
    })
    research = enrich_article({
        "source": "东方财富热点搜索",
        "title": "宁德时代脱水研报：份额与利润增速",
        "clean_content": "报告摘要认为公司仍保持行业领先。",
    })

    assert news["category"] == "财经新闻"
    assert research["category"] == "研报观点"


def test_stock_hot_feed_excludes_search_results_without_matching_headlines(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("INTEL_DB", str(tmp_path / "intel.sqlite3"))
    rows = [
        {
            "stock_code": "300750", "company": "宁德时代", "source": "东方财富热点搜索",
            "source_id": "hot-relevant", "title": "宁德时代最新回购消息",
            "raw_content": "回购进展摘要。", "url": "https://example.com/relevant",
            "published_at": "2026-12-04 10:00", "provider_score": 2,
        },
        {
            "stock_code": "300750", "company": "宁德时代", "source": "东方财富热点搜索",
            "source_id": "hot-unrelated", "title": "AI金融脆弱性研究",
            "raw_content": "宏观研究摘要。", "url": "https://example.com/unrelated",
            "published_at": "2026-12-04 10:00", "provider_score": 2,
        },
    ]
    save_articles(rows)

    result = list_articles("300750", sort="hot", sources=["东方财富热点搜索"])

    assert result["total"] == 1
    assert result["items"][0]["title"] == "宁德时代最新回购消息"


def test_feed_ranks_before_pagination_and_keeps_news_linked_to_hot_search(monkeypatch, tmp_path):
    monkeypatch.setenv("INTEL_DB", str(tmp_path / "intel.sqlite3"))
    news = {
        "stock_code": "", "company": "", "source": "东方财富新闻", "source_id": "shared",
        "title": "贵州茅台营业收入增长", "raw_content": "贵州茅台发布主要经营数据",
        "url": "https://example.com/shared", "published_at": "2026-11-01 10:00",
    }
    newer = {
        **news, "stock_code": "600519", "company": "贵州茅台", "source_id": "newer",
        "title": "行业要闻", "raw_content": "文中提到贵州茅台",
        "url": "https://example.com/newer", "published_at": "2026-12-04 10:00",
    }
    hot = {**news, "stock_code": "600519", "company": "贵州茅台", "source": "东方财富热点搜索"}
    assert save_articles([news, newer]) == (2, 0)
    assert save_articles([hot]) == (0, 1)

    first = list_articles("SH600519", sort="relevance", limit=1)
    second = list_articles("600519", sort="relevance", limit=1, offset=first["next_offset"])
    assert first["items"][0]["title"] == news["title"]
    assert second["items"][0]["title"] == newer["title"]
    assert first["counts"] == {"all": 2, "announcement": 0, "news": 2, "hot": 1, **dict.fromkeys(EVENT_SOURCES, 0)}
    assert list_articles("600519", kind="hot")["items"][0]["stock_code"] == "600519"


def test_tavily_failure_falls_back_to_news_matching_the_body(monkeypatch, tmp_path):
    monkeypatch.setenv("INTEL_DB", str(tmp_path / "intel.sqlite3"))
    monkeypatch.setenv("INTEL_RAW_SNAPSHOT", str(tmp_path / "raw.json"))
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setattr("app.intel_routes.lookup_company", lambda query: {"code": "000001", "zwjc": "平安银行"})

    def unavailable(*args):
        raise SearchAPIError("Tavily 搜索失败")

    article = {
        "source": "东方财富热点搜索", "source_id": "hot-1", "title": "银行业本周动态",
        "raw_content": "<p>平安银行公布最新进展。</p>", "url": "https://example.com/hot",
        "published_at": "2026-12-04 10:00",
    }
    monkeypatch.setattr("app.intel_routes.search_tavily", unavailable)
    monkeypatch.setattr("app.intel_routes.search_eastmoney_news", lambda *args, **kwargs: ([article], "raw"))

    result = request("POST", "/api/intel/hot-search", json={"query": "000001"})
    assert result.json()["fallback_reason"] == "Tavily 搜索失败"
    assert result.json()["search_provider"] == "东方财富公开搜索"
    assert list_articles("000001", kind="hot")["total"] == 1


def test_google_news_preserves_publisher_rss_text_and_publication_time(monkeypatch):
    body = """<rss><channel>
        <item><title>无关消息</title><link>https://example.com/other</link></item>
        <item><title>贵州茅台最新消息 - 财经网</title>
        <link>https://news.google.com/rss/articles/example</link><guid>article-1</guid>
        <pubDate>Fri, 04 Dec 2026 02:30:57 GMT</pubDate>
        <description>&lt;p&gt;贵州茅台公布最新经营数据&lt;/p&gt;</description>
        <source>财经网</source></item>
        </channel></rss>"""
    response = httpx.Response(200, text=body, request=httpx.Request("GET", "https://news.google.com"))
    monkeypatch.setattr("app.services.google_news.httpx.get", lambda *args, **kwargs: response)

    items, raw = search_google_news("600519", 1, "贵州茅台", "600519")
    assert raw == body
    assert len(items) == 1
    assert items[0]["title"] == "贵州茅台最新消息"
    assert items[0]["publisher"] == "财经网"
    assert items[0]["published_at"] == "2026-12-04 10:30"
    assert items[0]["raw_content"].startswith("<p>")


def test_non_news_sources_are_filtered_by_sector_and_explain_matches(monkeypatch, tmp_path):
    monkeypatch.setenv("INTEL_DB", str(tmp_path / "intel.sqlite3"))
    monkeypatch.setenv("INTEL_RAW_SNAPSHOT", str(tmp_path / "raw.json"))
    monkeypatch.setattr("app.intel_routes.lookup_company", lambda query: {"code": "300750", "zwjc": "宁德时代"})
    def event(kind, title, body):
        return {
            "stock_code": "300750", "company": "宁德时代", "source": EVENT_SOURCES[kind], "source_id": kind,
            "title": title, "raw_content": body, "url": f"https://example.com/{kind}",
            "published_at": "2026-11-15", "published_precision": "date",
        }

    policy = event("policy", "关于调整部分产品出口退税政策的公告", "<p>自2027年4月1日起，调整新能源汽车的出口退税率。</p>")
    industry = event("industry", "2026年10月份工业生产情况", "<table><tr><td>新能源汽车</td><td>180万辆</td></tr></table>")
    social = event("social", "新能源汽车销量公布", "新能源汽车销量公布")
    for name, item in (("policy", policy), ("industry", industry), ("social", social)):
        monkeypatch.setattr(f"app.intel_routes.search_{name}", lambda *args, item=item, **kwargs: ([item], "raw"))

    result = request("POST", "/api/intel/fetch", json={"query": "300750", "sources": list(EVENT_SOURCES)})
    assert result.json()["inserted"] == 3
    repeat = request("POST", "/api/intel/fetch", json={"query": "300750", "sources": list(EVENT_SOURCES)})
    assert repeat.json()["inserted"] == 0

    policy_item = list_articles("300750", kind="policy")["items"][0]
    assert policy_item["event_relation"] == "行业关联"
    assert policy_item["event_date"] == "生效日期 2027年4月1日"
    industry_item = list_articles("300750", kind="industry")["items"][0]
    assert industry_item["event_date"] == "统计期 2026年10月份"
    assert "180万辆" in industry_item["event_excerpt"]
    assert list_articles("300750", kind="social")["items"][0]["event_status"] == "社交线索 · 待核实"
    assert list_articles("600519", kind="social")["total"] == 0


def test_weibo_index_filters_unrelated_and_other_publishers(monkeypatch):
    published = datetime.now().astimezone().strftime("%a, %d %b %Y %H:%M:%S %z")
    titles = (
        ("新能源汽车销量公布", "weibo.com"),
        ("宁德时代医院新增设备合作", "weibo.com"),
        ("动力电池出口增长", "other.example"),
    )
    rows = [
        ElementTree.fromstring(
            f"<item><title>{title} - 微博</title><pubDate>{published}</pubDate>"
            f"<link>https://news.google.com/rss/articles/{rank}</link>"
            f'<source url="https://{host}">微博</source></item>'
        )
        for rank, (title, host) in enumerate(titles)
    ]
    monkeypatch.setattr("app.services.event_sources._weibo_index", lambda keyword: (rows, "rss"))
    articles, _ = search_social("300750", 10, "宁德时代", "300750")
    assert [article["title"] for article in articles] == ["新能源汽车销量公布"]
