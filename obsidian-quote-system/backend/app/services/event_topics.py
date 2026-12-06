"""Explain industry exposure using explicit topics for the demo stocks."""

import re

from app.services.intel_cleaner import matches_terms

EVENT_SOURCES = {"policy": "政策与监管", "industry": "行业产销数据", "social": "微博公开索引"}
EVENT_KINDS = {source: kind for kind, source in EVENT_SOURCES.items()}

AUTO_DEMAND = (("新能源汽车", "新能源车", "电动汽车", "纯电动车"), "整车需求与销量")
BATTERY_DEMAND = (AUTO_DEMAND[0], "下游整车需求与动力电池装车量")
BATTERY = (("动力电池", "锂电池", "磷酸铁锂", "碳酸锂"), "电池订单与原料成本")
STORAGE = (("储能", "储能电站", "新型储能"), "储能设备需求与项目落地")
TOPICS = {
    "300750": (BATTERY, BATTERY_DEMAND, STORAGE),
    "002594": (AUTO_DEMAND, BATTERY, STORAGE),
    "600519": (
        (("茅台", "飞天茅台", "白酒", "白酒消费"), "白酒需求、渠道价格与销量"),
        (("酒类", "烟酒类", "酒、饮料和精制茶制造业"), "酒类消费与行业经营"),
    ),
    "000001": (
        (("商业银行", "银行业", "存贷款", "贷款市场报价利率", "LPR"), "存贷业务、息差与信贷需求"),
        (("个人住房贷款", "房贷利率", "房地产贷款"), "住房信贷需求与资产质量"),
    ),
    "688981": (
        (("集成电路", "晶圆代工", "晶圆制造", "半导体"), "晶圆订单、产能利用率与设备采购"),
        (("芯片", "光刻机", "半导体设备"), "芯片需求与制造供应链"),
    ),
}


def event_match(title: str, text: str, query: str, company: str, code: str) -> tuple[str, str, str] | None:
    """Return the match type, matched term, and relevant business exposure."""
    # A similarly named hospital is unrelated to the battery manufacturer.
    combined = f"{title} {text}"
    if code == "300750":
        combined = combined.replace("宁德时代医院", "")
    name = company or (query if not code else "")
    if name and matches_terms(combined, name):
        return ("company", company or query, "内容提及查询对象")

    for content in (title.casefold(), text.casefold()):
        for terms, exposure in TOPICS.get(code, ()):
            for term in sorted(terms, key=len, reverse=True):
                if term.casefold() in content:
                    return ("industry", term, exposure)
    return None


def social_keywords(query: str, company: str, code: str) -> list[str]:
    terms = [company or query]
    terms.extend(group[0][0] for group in TOPICS.get(code, ())[:2])
    if code == "600519":
        terms.append("白酒")
    return list(dict.fromkeys(terms))


def event_details(kind: str, title: str, text: str, match: tuple[str, str, str] | None) -> dict:
    details = {}
    if match:
        relation, term, exposure = match
        details["event_relation"] = "行业关联" if relation == "industry" else "直接匹配"
        details["event_reason"] = f"匹配「{term}」 · {exposure}"
        if relation == "industry" and term not in title:
            sentences = re.split(r"[。；;\n]+", text)
            evidence = next((line.strip() for line in sentences if term in line and len(line.strip()) > len(term)), "")
            if evidence:
                details["event_excerpt"] = evidence[:220]
    if kind == "policy":
        if re.search(r"征求意见|征求意见稿|草案", title):
            details["event_status"] = "征求意见或草案"
        else:
            details["event_status"] = "已发布"
            dates = re.findall(r"(?:自\s*)?(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)\s*(?:起)?(?:施行|实施|执行|生效)", text)
            if not dates and match:
                dates = [
                    date for clause in re.split(r"[。；;\n]+", text) if match[1] in clause
                    for date in re.findall(r"自\s*(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)\s*起", clause)
                ]
            dates = list(dict.fromkeys(re.sub(r"\s+", "", date) for date in dates))
            if len(dates) == 1:
                details["event_date"] = f"生效日期 {dates[0]}"
    if kind == "industry":
        period = re.search(r"(?:\d{4}年)?\s*\d{1,2}(?:\s*[—–－~至-]\s*\d{1,2})?\s*月(?:份|上旬|中旬|下旬)?", title)
        if period:
            details["event_date"] = f"统计期 {period.group().strip()}"
    if kind == "social":
        details["event_status"] = "社交线索 · 待核实"
    return details
