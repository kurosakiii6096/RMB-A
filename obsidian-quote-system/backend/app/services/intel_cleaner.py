"""Text normalization and content fingerprints for A-share disclosures."""

import hashlib
import re
import unicodedata

from bs4 import BeautifulSoup

NOISE_PATTERNS = (
    re.compile(r"[（(]?文章来源[:：][^）)\n]+[）)]?"),
    re.compile(r"免责声明[:：].*$", re.S),
    re.compile(r"点击查看原文.*$", re.S),
)
STOCK_CODE_PATTERN = re.compile(r"^(?:SH|SZ|BJ)?(\d{6})(?:\.(?:SH|SZ|BJ))?$", re.I)
PAGE_NUMBER = re.compile(r"^(?:第\s*)?\d{1,3}(?:\s*/\s*\d{1,3})?(?:\s*页)?$")
PAGE_FOOTER = re.compile(r"\s+\d{1,3}\s*/\s*\d{1,3}\s*$")
SECURITY_HEADER = re.compile(r"^(?:A股)?(?:证券代码|证券简称|公告编号)\s*[:：]")
LEGAL_GUARANTEE = re.compile(
    r"(?:董事会|董事|本公司|公司及董事会).*保证.*(?:真实|准确|完整|虚假记载|误导性陈述|重大遗漏)"
)


def normalize_stock_code(value: str) -> str:
    """Normalize exchange-prefixed A-share symbols to six digits."""
    normalized = value.strip().upper()
    match = STOCK_CODE_PATTERN.fullmatch(normalized)
    return match.group(1) if match else normalized


def matches_terms(text: str, query: str, company: str = "") -> bool:
    """Match the company name or code, or all words of a free-text query."""
    normalized = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).casefold()
    code = normalize_stock_code(query)
    if STOCK_CODE_PATTERN.fullmatch(code):
        return bool((company and company.casefold() in normalized) or re.search(rf"(?<!\d){code}(?!\d)", normalized))
    words = unicodedata.normalize("NFKC", query).casefold().split()
    return bool((company and company.casefold() in normalized) or (words and all(word in normalized for word in words)))


def clean_text(raw: str | None, *, keep_table_rows: bool = False) -> str:
    """Strip markup, repeated whitespace, and common finance-site boilerplate."""
    soup = BeautifulSoup(raw or "", "html.parser")
    if keep_table_rows:
        for row in soup.select("tr"):
            cells = [cell.get_text(" ", strip=True) for cell in row.find_all(["td", "th"], recursive=False)]
            if cells:
                row.clear()
                row.append(" ｜ ".join(cells))
    text = soup.get_text(separator="\n")
    text = unicodedata.normalize("NFKC", text).replace("\r", "\n").replace("\f", "\n")
    for pattern in NOISE_PATTERNS:
        text = pattern.sub("", text)

    lines = []
    seen_headers = set()
    skipping_guarantee = False
    for raw_line in text.splitlines():
        line = re.sub(r"[\t \u3000]+", " ", raw_line).strip()
        if not line:
            continue
        line = PAGE_FOOTER.sub("", line).strip()
        line = re.sub(r"^\d{1,3}\s*/\s*\d{1,3}\s+", "", line).strip()
        if not line or PAGE_NUMBER.fullmatch(line) or SECURITY_HEADER.match(line):
            continue
        if skipping_guarantee:
            if re.search(r"[。；;]", line):
                skipping_guarantee = False
            continue
        if LEGAL_GUARANTEE.search(line):
            skipping_guarantee = not bool(re.search(r"[。；;]", line))
            continue
        if len(line) > 24 and line in seen_headers:
            continue
        if len(line) > 24:
            seen_headers.add(line)
        lines.append(line)

    text = "\n".join(lines)
    return re.sub(r"\n{2,}", "\n", text).strip()


def make_content_hash(stock_code: str, clean_content: str) -> str:
    normalized = re.sub(r"\s+", "", clean_content).casefold()
    return hashlib.sha256(f"{normalize_stock_code(stock_code)}|{normalized}".encode("utf-8")).hexdigest()
