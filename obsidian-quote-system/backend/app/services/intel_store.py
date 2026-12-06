"""SQLite persistence for raw and cleaned stock-intelligence documents."""

import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.services.event_topics import EVENT_KINDS, EVENT_SOURCES, event_details, event_match
from app.services.intel_cleaner import clean_text, make_content_hash, matches_terms, normalize_stock_code
from app.services.intel_presenter import CATEGORY_LABELS, classify_announcement, enrich_article

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "stock_intel.sqlite3"
SHANGHAI = timezone(timedelta(hours=8))
HOT_SOURCES = ("东方财富热点搜索", "Tavily全网搜索")
CATEGORY_PRIORITY = {
    "earnings": 0, "dividend": 1, "operations": 2, "capital": 3,
    "research": 4, "news": 5, "event": 6, "meeting": 7,
    "risk": 8, "governance": 9, "other": 10, "policy": 3, "industry": 4, "social": 10,
}


def connect() -> sqlite3.Connection:
    path = Path(os.environ.get("INTEL_DB") or DEFAULT_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=WAL")
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS stock_intel (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            stock_code TEXT NOT NULL,
            company TEXT NOT NULL,
            source TEXT NOT NULL,
            hot_source TEXT NOT NULL DEFAULT '',
            publisher TEXT NOT NULL DEFAULT '',
            source_id TEXT NOT NULL,
            title TEXT NOT NULL,
            raw_content TEXT NOT NULL,
            clean_content TEXT NOT NULL,
            url TEXT NOT NULL,
            content_hash TEXT NOT NULL UNIQUE,
            published_at TEXT NOT NULL,
            published_precision TEXT NOT NULL DEFAULT 'minute',
            fetched_at TEXT NOT NULL,
            pages INTEGER NOT NULL DEFAULT 0,
            source_rank INTEGER NOT NULL DEFAULT 0,
            provider_score REAL NOT NULL DEFAULT 0,
            UNIQUE (source, source_id)
        );
        CREATE INDEX IF NOT EXISTS idx_stock_intel_code_published
            ON stock_intel(stock_code, published_at DESC);
        CREATE INDEX IF NOT EXISTS idx_stock_intel_title
            ON stock_intel(title);
        CREATE INDEX IF NOT EXISTS idx_stock_intel_url
            ON stock_intel(url);
        CREATE TABLE IF NOT EXISTS intel_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS stock_intel_symbols (
            stock_code TEXT NOT NULL,
            article_id INTEGER NOT NULL REFERENCES stock_intel(id) ON DELETE CASCADE,
            company TEXT NOT NULL,
            PRIMARY KEY (stock_code, article_id)
        );
    """)
    connection.execute("BEGIN IMMEDIATE")
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(stock_intel)")}
    if "hot_source" not in columns:
        connection.execute("ALTER TABLE stock_intel ADD COLUMN hot_source TEXT NOT NULL DEFAULT ''")
    if "pages" not in columns:
        connection.execute("ALTER TABLE stock_intel ADD COLUMN pages INTEGER NOT NULL DEFAULT 0")
    if "published_precision" not in columns:
        connection.execute("ALTER TABLE stock_intel ADD COLUMN published_precision TEXT NOT NULL DEFAULT 'minute'")
    if "source_rank" not in columns:
        connection.execute("ALTER TABLE stock_intel ADD COLUMN source_rank INTEGER NOT NULL DEFAULT 0")
    if "provider_score" not in columns:
        connection.execute("ALTER TABLE stock_intel ADD COLUMN provider_score REAL NOT NULL DEFAULT 0")
    if "publisher" not in columns:
        connection.execute("ALTER TABLE stock_intel ADD COLUMN publisher TEXT NOT NULL DEFAULT ''")
    connection.execute("""
        UPDATE stock_intel SET published_precision = 'date'
        WHERE source = '巨潮资讯' AND published_precision != 'date'
          AND substr(published_at, 12, 5) = '00:00'
    """)
    _upgrade_clean_text(connection)
    connection.commit()
    return connection


def _upgrade_clean_text(connection: sqlite3.Connection) -> None:
    version = connection.execute(
        "SELECT value FROM intel_metadata WHERE key = 'cleaner_version'"
    ).fetchone()
    if version and version["value"] == "3":
        return

    rows = connection.execute(
        "SELECT id, stock_code, raw_content FROM stock_intel ORDER BY id"
    ).fetchall()
    replacements = []
    seen_hashes = set()
    duplicates = []
    for row in rows:
        cleaned = clean_text(row["raw_content"])
        digest = make_content_hash(row["stock_code"], cleaned)
        if digest in seen_hashes:
            duplicates.append(row["id"])
            continue
        seen_hashes.add(digest)
        replacements.append((cleaned, digest, row["id"]))

    with connection:
        if duplicates:
            connection.executemany("DELETE FROM stock_intel WHERE id = ?", [(identifier,) for identifier in duplicates])
        connection.executemany(
            "UPDATE stock_intel SET clean_content = ?, content_hash = ? WHERE id = ?",
            replacements,
        )
        connection.execute(
            "INSERT INTO intel_metadata(key, value) VALUES ('cleaner_version', '3') "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value"
        )


def save_articles(articles: list[dict]) -> tuple[int, int]:
    inserted = 0
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(connect()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        for article in articles:
            code = normalize_stock_code(article["stock_code"])
            source = article.get("source") or "巨潮资讯"
            event_kind = EVENT_KINDS.get(source, "")
            clean_content = clean_text(article.get("raw_content"), keep_table_rows=event_kind == "industry")
            if not clean_content:
                continue
            values = {
                "stock_code": code,
                "company": article.get("company") or code,
                "source": source,
                "publisher": article.get("publisher") or "",
                "source_id": str(article["source_id"]),
                "title": article["title"].strip(),
                "raw_content": article.get("raw_content") or "",
                "clean_content": clean_content,
                "url": article["url"],
                "content_hash": make_content_hash(f"{code}:{event_kind}" if event_kind else code, clean_content),
                "event_kind": event_kind,
                "published_at": article["published_at"][:16],
                "published_precision": article.get("published_precision") or "minute",
                "fetched_at": fetched_at,
                "pages": int(article.get("pages") or 0),
                "source_rank": int(article.get("source_rank") or 0),
                "provider_score": float(article.get("provider_score") or 0),
            }
            values["hot_source"] = values["source"] if values["source"] in HOT_SOURCES else ""
            existing = connection.execute("""
                SELECT id, stock_code FROM stock_intel
                WHERE (source = :source AND source_id = :source_id)
                   OR content_hash = :content_hash
                   OR (url = :url AND :event_kind = '' AND :source != '巨潮资讯'
                       AND source IN ('东方财富新闻', 'Google 新闻', '东方财富热点搜索', 'Tavily全网搜索'))
                ORDER BY (source = :source AND source_id = :source_id) DESC, id
                LIMIT 1
            """, values).fetchone()
            if existing:
                values["id"] = existing["id"]
                if code and code != existing["stock_code"]:
                    connection.execute("""
                        INSERT OR IGNORE INTO stock_intel_symbols (stock_code, article_id, company)
                        VALUES (:stock_code, :id, :company)
                    """, values)
                connection.execute("""
                    UPDATE stock_intel SET
                        publisher = CASE WHEN publisher = '' THEN :publisher ELSE publisher END,
                        hot_source = COALESCE(NULLIF(:hot_source, ''), NULLIF(hot_source, ''),
                            CASE WHEN source IN ('东方财富热点搜索', 'Tavily全网搜索') THEN source ELSE '' END),
                        source = CASE WHEN source = '东方财富热点搜索' AND :source = '东方财富新闻'
                            AND source_id = :source_id THEN :source ELSE source END,
                        source_rank = CASE WHEN :source_rank = 0 THEN source_rank
                            WHEN source_rank = 0 THEN :source_rank ELSE MIN(source_rank, :source_rank) END,
                        provider_score = MAX(provider_score, :provider_score)
                    WHERE id = :id
                """, values)
                continue
            cursor = connection.execute("""
                INSERT INTO stock_intel (
                    stock_code, company, source, source_id, title, raw_content,
                    publisher, hot_source,
                    clean_content, url, content_hash, published_at, published_precision,
                    fetched_at, pages, source_rank, provider_score
                ) VALUES (
                    :stock_code, :company, :source, :source_id, :title, :raw_content,
                    :publisher, :hot_source,
                    :clean_content, :url, :content_hash, :published_at,
                    :published_precision, :fetched_at, :pages, :source_rank, :provider_score
                ) ON CONFLICT DO NOTHING
            """, values)
            inserted += cursor.rowcount
    return inserted, len(articles) - inserted


def _matches_query(query: str) -> tuple[str, tuple]:
    normalized = normalize_stock_code(query)
    if len(normalized) == 6 and normalized.isdigit():
        return """(stock_code = ? OR id IN (
            SELECT article_id FROM stock_intel_symbols WHERE stock_code = ?
        ))""", (normalized, normalized)
    conditions = []
    parameters = []
    for term in query.strip().split():
        pattern = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        conditions.append("(company LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\' OR clean_content LIKE ? ESCAPE '\\')")
        parameters.extend([pattern] * 3)
    return "(stock_code = ? OR (" + " AND ".join(conditions) + "))", (normalized, *parameters)


def _score_article(item: dict, query: str, now: datetime | None = None) -> dict:
    normalized_title = re.sub(r"\s+", "", item.get("title") or "").casefold()
    normalized_text = re.sub(r"\s+", "", item.get("clean_content") or "").casefold()
    company = item.get("company") or ""
    query_terms = [query]
    code = normalize_stock_code(query)
    if len(code) == 6 and code.isdigit():
        query_terms = [code, company]
    terms = list(dict.fromkeys(
        term
        for query_term in query_terms
        for term in re.findall(r"[A-Za-z0-9]{2,}|[\u4e00-\u9fff]{2,}", query_term.casefold())
    ))
    title_hits = sum(term in normalized_title for term in terms)
    body_hits = sum(term in normalized_text for term in terms)

    freshness = 0.0
    published_at = item.get("published_at") or ""
    try:
        try:
            published = datetime.strptime(published_at[:16], "%Y-%m-%d %H:%M").replace(tzinfo=SHANGHAI)
        except ValueError:
            published = datetime.strptime(published_at[:10], "%Y-%m-%d").replace(tzinfo=SHANGHAI)
        age_hours = ((now or datetime.now(SHANGHAI)) - published).total_seconds() / 3600
        if age_hours >= 0:
            freshness = 3.0 if age_hours <= 24 else 2.0 if age_hours <= 72 else 1.0 if age_hours <= 168 else 0.0
    except ValueError:
        pass

    provider_score = min(3.0, max(0.0, float(item.get("provider_score") or 0)))
    related_score = title_hits * 5.0 + body_hits
    hot_score = related_score + freshness + provider_score
    reasons = []
    if title_hits:
        reasons.append(f"标题命中 +{title_hits * 5:g}")
    if body_hits:
        reasons.append(f"正文命中 +{body_hits:g}")
    if freshness:
        reasons.append(f"新鲜度 +{freshness:g}")
    if provider_score:
        reasons.append(f"来源排序 +{provider_score:g}")
    kind = EVENT_KINDS.get(item.get("source"))
    details = {}
    if kind:
        match = None
        if query.strip():
            use_profile = code == item["stock_code"] or query.casefold() == company.casefold()
            match = event_match(
                item["title"], item["clean_content"], query, company if use_profile else "",
                item["stock_code"] if use_profile else "",
            )
        if match and match[0] == "industry":
            reasons.append("行业关联 +0.5")
            related_score += 0.5
            hot_score += 0.5
        details = event_details(kind, item["title"], item["clean_content"], match)
    return {**item, **details, "related_score": related_score, "hot_score": round(hot_score, 2), "hot_reasons": reasons}


def _article_kinds(item: dict) -> tuple[str, ...]:
    if item["source"] in EVENT_KINDS:
        return (EVENT_KINDS[item["source"]],)
    if item["source"] == "巨潮资讯":
        return ("announcement",)
    if item["source"] in HOT_SOURCES:
        return ("hot",)
    return ("news", "hot") if item["hot_source"] else ("news",)


def list_articles(
    query: str = "",
    *,
    source: str = "all",
    sort: str = "time",
    limit: int = 100,
    sources: list[str] | None = None,
    offset: int = 0,
    kind: str = "all",
    category: str = "all",
) -> dict:
    source = source.strip() or "all"
    sort_clause = "published_at ASC, id ASC" if sort == "oldest" else "published_at DESC, id DESC"
    conditions = []
    parameters: list = []
    conditions.append("title NOT LIKE '港股公告%' AND title NOT LIKE 'H股公告%'")
    if query.strip():
        clause, values = _matches_query(query)
        conditions.append(clause)
        parameters.extend(values)
    if source != "all":
        conditions.append("(source = ? OR hot_source = ?)")
        parameters.extend([source, source])
    selected_sources = [value for value in (sources or []) if value != "all"]
    if selected_sources:
        placeholders = ", ".join("?" for _ in selected_sources)
        conditions.append(f"(source IN ({placeholders}) OR hot_source IN ({placeholders}))")
        parameters.extend(selected_sources * 2)
    where = " WHERE " + " AND ".join(conditions)
    with closing(connect()) as connection:
        connection.execute("BEGIN")
        companies = dict(connection.execute(
            "SELECT article_id, company FROM stock_intel_symbols WHERE stock_code = ?",
            (normalize_stock_code(query),),
        ))
        rows = connection.execute(
            """SELECT id, stock_code, company, source, hot_source, title, clean_content,
                      published_at, provider_score FROM stock_intel"""
            + where + f" ORDER BY {sort_clause}", parameters,
        ).fetchall()
        counts = dict.fromkeys(("all", "announcement", "news", "hot", *EVENT_SOURCES), 0)
        categories = set()
        items = []
        hotspots = []
        now = datetime.now(SHANGHAI)
        for row in rows:
            item = dict(row)
            if item["id"] in companies:
                item["company"] = companies[item["id"]]
                item["stock_code"] = normalize_stock_code(query)
            if query.strip() and item["source"] in HOT_SOURCES and not matches_terms(
                f"{item['title']} {item['clean_content']}", query, item["company"]
            ):
                continue
            kinds = _article_kinds(item)
            for name in ("all", *kinds):
                counts[name] += 1
            score = _score_article(item, query, now)
            if "hot" in kinds:
                hotspots.append(score)
            if kind == "all" or kind in kinds:
                score["category_key"] = classify_announcement(item["title"], item["source"])
                categories.add(score["category_key"])
                if category == "all" or category == score["category_key"]:
                    items.append(score)

        if sort == "important":
            items.sort(key=lambda item: CATEGORY_PRIORITY.get(item["category_key"], 8))
        elif sort in {"hot", "relevance"}:
            key = "hot_score" if sort == "hot" else "related_score"
            items.sort(key=lambda item: item[key], reverse=True)
        total = len(items)
        page = items[offset:offset + min(max(limit, 1), 100)]
        hot_items = sorted(
            hotspots, key=lambda item: (item["hot_score"], item["published_at"], item["id"]), reverse=True
        )[:4]
        ids = {item["id"] for item in (*page, *hot_items)}
        details = {}
        if ids:
            placeholders = ", ".join("?" for _ in ids)
            details = {
                row["id"]: dict(row)
                for row in connection.execute(
                    f"SELECT * FROM stock_intel WHERE id IN ({placeholders})", tuple(ids)
                )
            }

    items = [enrich_article({**details[item["id"]], **item}) for item in page]
    hot_items = [enrich_article({**details[item["id"]], **item}) for item in hot_items]
    return {
        "query": query,
        "source": source,
        "sources": selected_sources or ["all"],
        "sort": sort,
        "total": total,
        "items": items,
        "next_offset": offset + len(items) if offset + len(items) < total else None,
        "counts": counts,
        "categories": {key: CATEGORY_LABELS[key] for key in sorted(categories)},
        "hot_items": hot_items,
    }
