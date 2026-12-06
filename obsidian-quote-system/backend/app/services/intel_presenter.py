"""Extract source-backed announcement categories and investor-facing facts."""

import re
from decimal import Decimal, InvalidOperation

from app.services.event_topics import EVENT_KINDS, EVENT_SOURCES

CATEGORY_LABELS = {
    "earnings": "业绩报告",
    "operations": "经营数据",
    "dividend": "分红派息",
    "capital": "回购与股东变动",
    "risk": "风险与监管",
    "event": "重大事项",
    "meeting": "业绩交流",
    "governance": "公司治理",
    "news": "财经新闻",
    "research": "研报观点",
    "other": "其他公告",
    **{kind: title if kind != "social" else "社交事件" for kind, title in EVENT_SOURCES.items()},
}

NUMBER = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?%?")
FINANCIAL_METRICS = (
    ("营业收入", "营业收入"),
    ("归母净利润", "归属于上市公司股东的净利润"),
)
UNIT = re.compile(r"单位\s*[:：]\s*(亿元|万元|千元|元|美元|港元)")


def classify_announcement(title: str, source: str = "巨潮资讯") -> str:
    title = title or ""
    if source in EVENT_KINDS:
        return EVENT_KINDS[source]
    if source != "巨潮资讯":
        if re.search(r"研报|券商|评级|目标价|分析师|机构观点|脱水报告", title):
            return "research"
        return "news"
    if re.search(r"业绩说明会|业绩交流|投资者关系活动", title):
        return "meeting"
    if re.search(r"利润分配|现金红利|分红|权益分派", title):
        return "dividend"
    if re.search(r"主要经营数据|产销|销量|产量|生产经营", title):
        return "operations"
    if re.search(r"季度报告|半年度报告|年度报告|业绩预告|业绩快报|业绩报告", title):
        return "earnings"
    if re.search(r"回购|增持|减持|持股|股份变动|股东权益变动|股权激励|股票上市|股份上市|归属结果", title):
        return "capital"
    if re.search(r"风险|诉讼|仲裁|处罚|监管|问询|内控", title):
        return "risk"
    if re.search(r"收购|并购|投资|中标|合同|合作|项目|重大资产", title):
        return "event"
    if re.search(r"董事会|股东大会|高管|薪酬|章程|任免|聘任", title):
        return "governance"
    return "other"


def _short_fact(value: str, maximum: int = 190) -> str:
    value = re.sub(r"\s+", " ", value).strip(" ，,；;。")
    if len(value) <= maximum:
        return value
    return value[: maximum - 1].rstrip() + "…"


def _sentences(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text or "")
    return [part.strip() for part in re.split(r"(?<=[。；;])", flat) if part.strip()]


def _first_sentence(sentences: list[str], pattern: str) -> str | None:
    return next((sentence for sentence in sentences if re.search(pattern, sentence)), None)


def _amount(raw_value: str, unit: str) -> str:
    try:
        value = Decimal(raw_value.replace(",", ""))
    except InvalidOperation:
        return raw_value + (unit or "")

    multiplier = {"元": Decimal(1), "千元": Decimal(1000), "万元": Decimal(10000), "亿元": Decimal(100000000)}
    if unit not in multiplier:
        return raw_value + (unit or "")
    value *= multiplier[unit]
    if abs(value) >= Decimal(100000000):
        return f"{value / Decimal(100000000):,.2f}亿元"
    if abs(value) >= Decimal(10000):
        return f"{value / Decimal(10000):,.2f}万元"
    return f"{value:,.2f}元"


def _financial_row(lines: list[str], metric: str) -> tuple[list[str], str] | None:
    for index, line in enumerate(lines[:150]):
        if metric not in line:
            continue
        value_tail = line.split(metric, 1)[1]
        following = " ".join(lines[index + 1 : index + 4])
        row_text = (value_tail + " " + following).strip()
        values = NUMBER.findall(row_text)[:4]
        values = [value for value in values if value != "%"]
        if len(values) < 2:
            continue
        preceding_text = " ".join(lines[: index + 1])
        units = list(UNIT.finditer(preceding_text))
        unit = units[-1].group(1) if units else ""
        return values, unit

    if metric == "归属于上市公司股东的净利润":
        for index, line in enumerate(lines[:150]):
            if "归属于上市公司股东的" not in line or metric in line:
                continue
            row_text = " ".join(lines[index + 1 : index + 4])
            if "净利润" not in row_text:
                continue
            values = NUMBER.findall(row_text.split("净利润", 1)[0])[:4]
            if len(values) >= 2:
                preceding_text = " ".join(lines[: index + 1])
                units = list(UNIT.finditer(preceding_text))
                return values, units[-1].group(1) if units else ""
    return None


def _financial_facts(lines: list[str]) -> list[str]:
    facts = []
    for display_name, metric in FINANCIAL_METRICS:
        row = _financial_row(lines, metric)
        if row is None:
            continue
        values, unit = row
        numeric_values = [value.rstrip("%") for value in values]
        if len(values) >= 4:
            first_amount, first_change, period_amount, period_change = values[:4]
            if _looks_like_rate(first_change) and _looks_like_rate(period_change):
                facts.append(
                    f"{display_name}：本报告期 {_amount(first_amount, unit)}，同比{_signed_rate(first_change)}；"
                    f"年初至报告期末 {_amount(period_amount, unit)}，同比{_signed_rate(period_change)}"
                )
                continue
        if len(values) >= 3 and _looks_like_rate(values[2]):
            facts.append(
                f"{display_name}：本期 {_amount(values[0], unit)}，上年同期 {_amount(values[1], unit)}，"
                f"同比{_signed_rate(values[2])}"
            )
        else:
            facts.append(f"{display_name}：" + " · ".join(numeric_values[:4]) + (f" {unit}" if unit else ""))
    return facts


def _looks_like_rate(value: str) -> bool:
    try:
        number = Decimal(value.rstrip("%").replace(",", ""))
    except InvalidOperation:
        return False
    return value.endswith("%") or abs(number) <= Decimal(100)


def _signed_rate(value: str) -> str:
    number = value.rstrip("%")
    if number.startswith("-"):
        return number + "%"
    return "+" + number + "%"


def _dividend_facts(text: str) -> list[str]:
    sentences = _sentences(text)
    flat = re.sub(r"\s+", " ", text or "")
    facts = []
    per_share = _first_sentence(sentences, r"每股派发现金红利|每股现金红利")
    if per_share:
        amount = re.search(r"每股派发现金红利\s*([\d,.]+\s*元(?:\s*\(含税\))?)", per_share)
        facts.append("每股现金红利 " + re.sub(r"\s+", "", amount.group(1)) if amount else _short_fact(per_share))
    total = re.search(r"以此计算合计派发现金红\s*利\s*([\d,]+(?:\.\d+)?)\s*元", flat)
    if total:
        facts.append("按公告列示股本计算，现金红利合计 " + _amount(total.group(1), "元"))
    registration = re.search(r"股权登记日(?:为|：|:)?\s*(20\d{2}年\d{1,2}月\d{1,2}日)", text)
    if registration:
        facts.append("股权登记日 " + registration.group(1))
    return facts[:3]


def _operations_facts(lines: list[str]) -> list[str]:
    facts = []
    for index, line in enumerate(lines[:120]):
        if "主营业务" not in line or "收入" not in " ".join(lines[index : index + 3]):
            continue
        values = NUMBER.findall(" ".join(lines[index : index + 3]))
        values = [value for value in values if value not in ("年初", "报告期")]
        if len(values) >= 6:
            labels = ("茅台酒", "系列酒", "直销", "批发代理", "国内", "国外")
            unit_context = " ".join(lines[max(0, index - 5) : index + 1])
            units = list(UNIT.finditer(unit_context))
            unit = units[-1].group(1) if units else ""
            income = "；".join(
                f"{label} {_amount(value, unit)}" for label, value in zip(labels, values[:6])
            )
            facts.append("年初至报告期末主营业务收入（未经审计）：" + income)
        break

    for index, line in enumerate(lines[:160]):
        if "国内" not in line or "经销商" not in " ".join(lines[max(0, index - 1) : index + 2]):
            continue
        values = NUMBER.findall(" ".join(lines[index + 1 : index + 4]))
        if len(values) >= 3:
            facts.append(f"国内经销商：期末 {values[0]} 家，期内新增 {values[1]} 家、减少 {values[2]} 家")
            break
    return facts[:2]


def _capital_facts(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text or "")
    sentences = _sentences(flat)
    progress = [sentence for sentence in sentences if re.search(r"累计回购|累计增持|累计减持", sentence)]
    if progress and re.search(r"回购", flat):
        latest = next((sentence for sentence in reversed(progress) if "截至本公告披露日" in sentence), progress[-1])
        shares = re.search(r"累计回购公司A股股份\s*([\d,]+)\s*股", latest)
        ratio = re.search(r"占公司同日A股总股本的\s*([\d.]+)%", latest)
        amount = re.search(r"成交总金额为人民币\s*([\d,]+(?:\.\d+)?)\s*元", latest)
        high = re.search(r"最高成交价为\s*([\d.]+)\s*元/股", latest)
        low = re.search(r"最低成交价为\s*([\d.]+)\s*元/股", latest)
        facts = []
        if shares:
            progress_fact = "累计回购 " + shares.group(1) + " 股"
            if ratio:
                progress_fact += "，占A股总股本 " + ratio.group(1) + "%"
            facts.append(progress_fact)
        if amount:
            price_range = f"；成交价 {low.group(1)}–{high.group(1)} 元/股" if high and low else ""
            facts.append("累计成交金额 " + _amount(amount.group(1), "元") + price_range)
        if facts:
            return facts[:2]
        return [_short_fact(latest)]

    people = re.search(r"本次归属人数\s*[:：]?\s*([\d,]+)\s*人", flat)
    shares = re.search(r"本次归属数量\s*([\d,.]+)\s*(万股|股)", flat)
    facts = []
    if people:
        facts.append("本次归属人数 " + people.group(1) + " 人")
    if shares:
        facts.append("本次归属股份 " + shares.group(1) + " " + shares.group(2))
    if facts:
        return facts

    movement = _first_sentence(sentences, r"持股比例|股份数量|增持股份|减持股份")
    return [_short_fact(movement)] if movement else []


def _notice_facts(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text or "")
    markers = (
        r"会议召开时间|会议时间|实施时间|股权登记日|投资金额|中标金额|合同金额|诉讼请求|仲裁请求|风险提示",
    )
    results = []
    for pattern in markers:
        match = re.search(pattern, flat)
        if match:
            value = flat[match.start() :]
            fact = _short_fact(re.split(r"[。；;●\uf06c]", value, maxsplit=1)[0])
            if fact not in results:
                results.append(fact)
    return results[:3]


def _governance_facts(text: str) -> list[str]:
    sentences = _sentences(text)
    if "薪酬" in text:
        sentence = _first_sentence(sentences, r"薪酬由|基本年薪|绩效年薪")
        if sentence:
            match = re.search(r"薪酬由|基本年薪", sentence)
            return [_short_fact(sentence[match.start() :] if match else sentence)]
    decisions = [sentence for sentence in sentences if "会议决定" in sentence]
    if decisions:
        return [_short_fact(decisions[0])]
    approved = [sentence for sentence in sentences if "审议通过" in sentence]
    return [_short_fact(sentence) for sentence in approved[:1]]


def enrich_article(article: dict) -> dict:
    """Add an extractive summary and category for the announcement feed."""
    result = dict(article)
    title = result.get("title") or ""
    content = result.get("clean_content") or ""
    category_key = classify_announcement(title, result.get("source", "巨潮资讯"))
    lines = content.splitlines()

    if category_key == "dividend":
        facts = _dividend_facts(content)
    elif category_key == "capital":
        facts = _capital_facts(content)
    elif category_key in ("earnings", "operations"):
        facts = _operations_facts(lines) if category_key == "operations" else _financial_facts(lines)
        if not facts:
            facts = _notice_facts(content)
    elif category_key == "governance":
        facts = _governance_facts(content)
    else:
        facts = _notice_facts(content)

    if not facts:
        candidates = [sentence for sentence in _sentences(content) if len(sentence) >= 24]
        candidates = [
            sentence for sentence in candidates
            if not re.search(r"香港交易及结算|不承担任何责任|董事会及全体董事保证|证券代码|公告编号", sentence)
        ]
        facts = [_short_fact(sentence) for sentence in candidates[:2]]
    result["category_key"] = category_key
    result["category"] = CATEGORY_LABELS[category_key]
    result["key_points"] = facts[:3]
    result["summary"] = facts[0] if facts else "公告正文已提取，可打开原文查看详情。"
    return result
