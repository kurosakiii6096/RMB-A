# Obsidian Quote Application

This directory contains the static frontend and FastAPI backend. Repository-level setup, tests, CI, report, and deployment instructions are documented in the [root README](../README.md).

Run both local services with `./start.sh`. The quote terminal uses deterministic Mock data for five sample symbols. The 「公司公告」 view aggregates CNINFO disclosures, Eastmoney financial news, and recent Google News RSS entries, and adds live hot-search results to the same SQLite feed.

After starting, open <http://127.0.0.1:21796/#disclosures>. Enter a stock code or keyword and click 「抓取并入库」 to request up to 25 entries from each selected provider. Use the tabs and category menu to filter the entire feed, then 「加载更多资讯」 for the next page of the current sort. 「搜索实时热点」 uses Tavily when `TAVILY_API_KEY` is set in this directory's `.env`, with a fallback to Eastmoney's time-sorted search. Click a headline to switch between original and cleaned text.

To fetch official disclosures from a terminal, run `.venv/bin/python backend/adapter.py 600519` from this directory. The command writes the raw API response and complete PDF text to `backend/sample_raw.json`.
