"""Fetch and print original A-share disclosure text from CNINFO."""

import argparse
import json
import re
import sys
import warnings
from pathlib import Path
from textwrap import fill

warnings.filterwarnings(
    "ignore",
    message="SECRET_KEY is using the insecure default.*",
    category=UserWarning,
    module=r"app\.config",
)

from app.services.cninfo import DEFAULT_LIMIT, fetch_announcements


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取巨潮资讯 A 股公告原文并保存 JSON 快照")
    parser.add_argument("query", help="A 股六位代码或公告关键词，例如 600519")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="抓取条数，默认 10，最多 30")
    parser.add_argument("--output", type=Path, default=Path("sample_raw.json"), help="原文快照路径")
    parser.add_argument("--full", action="store_true", help="在终端打印完整公告正文")
    args = parser.parse_args()

    try:
        items, raw_responses, resolved = fetch_announcements(args.query, args.limit)
    except Exception as exc:
        print(f"抓取失败：{exc}", file=sys.stderr)
        return 1

    snapshot = {
        "source": "巨潮资讯",
        "query": args.query,
        "resolved": resolved,
        "raw_list_responses": [json.loads(body) for body in raw_responses],
        "items": items,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"已从巨潮资讯抓到 {len(items)} 条公告，查询：{args.query}")
    print(f"接口原始响应和公告正文已保存：{args.output}")
    if not args.full:
        print("终端仅显示每篇正文前 360 字，添加 --full 可显示全文。")
    for index, item in enumerate(items, start=1):
        body = re.sub(r"\s+", " ", item["raw_content"]).strip()
        body = re.sub(r"(?<=[\u4e00-\u9fff]) (?=[\u4e00-\u9fff])", "", body)
        clipped = not args.full and len(body) > 360
        if clipped:
            body = body[:360].rstrip() + "……（正文节选）"
        print("\n" + "─" * 88)
        print(f"第 {index}/{len(items)} 条  {item['stock_code']} {item['company']} · {item['title']}")
        if item.get("published_precision") == "date":
            print(f"披露日期：{item['published_at'][:10]}（来源仅提供日期）")
        else:
            print(f"发布时间：{item['published_at']}（北京时间）")
        print(f"原文链接：{item['url']}")
        print(f"正文（共 {len(item['raw_content'])} 字）：")
        print(fill(body or "（无可提取文本）", width=88, initial_indent="  ", subsequent_indent="  "))
    print("\n" + "─" * 88)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
