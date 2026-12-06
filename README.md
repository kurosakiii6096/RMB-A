# Obsidian Quote | 暗曜行情

暗曜行情是一个用于课程作业的股票查询演示系统。行情终端保留原有模拟报价，另增加巨潮资讯上市公司公告抓取、文本清洗、SQLite 去重入库及前端资讯流。公告按业绩、分红、经营数据、回购等类型整理，优先展示从原文提取的关键数字与事项，并可直接打开 PDF 核对。

行情报价来自确定性 Mock 引擎。场外资讯汇集巨潮公告、东方财富财经新闻及 Google 新闻 RSS，并支持实时热点搜索。相关性依据标题和正文命中计算，热度排序结合相关性、发布时间和搜索来源评分。

## Repository Layout

```text
.
├── .github/workflows/ci.yml
├── docs/architecture.md
├── obsidian-quote-system/
│   ├── backend/
│   │   ├── app/
│   │   │   ├── intel_routes.py
│   │   │   └── services/
│   │   │       ├── cninfo.py
│   │   │       ├── eastmoney_news.py
│   │   │       ├── intel_cleaner.py
│   │   │       ├── intel_presenter.py
│   │   │       ├── intel_store.py
│   │   │       └── search_api.py
│   │   ├── adapter.py
│   │   ├── requirements.txt
│   │   ├── requirements-dev.txt
│   │   └── tests/
│   ├── frontend/
│   │   ├── disclosures.js
│   │   └── disclosures.css
│   ├── start.sh
│   └── stop.sh
├── render.yaml
└── report/
    ├── 作业01-暗曜行情实践报告.pdf
    └── source/
        ├── main.tex
        └── fonts/
```

## Run Locally

Requirements are Python 3.10 or newer and a POSIX-compatible shell.

```bash
cd obsidian-quote-system
./start.sh
```

If the default API port `8000` is already in use, choose another one without stopping the other service:

```bash
API_PORT=28000 ./start.sh
```

The startup script creates a project-local virtual environment, installs the backend dependencies, starts both services, and checks their health.

- Frontend: <http://127.0.0.1:21796/>
- Company announcements: <http://127.0.0.1:21796/#disclosures>
- API health: <http://127.0.0.1:8000/api/v1/health>
- OpenAPI: <http://127.0.0.1:8000/docs>

Stop both local services with `./stop.sh` from `obsidian-quote-system/`.

### A 股公告展示

打开「公司公告」，输入股票代码、公司名或关键词，点击「抓取并入库」。页面默认选中巨潮资讯、东方财富、Google 新闻、政策与监管、行业产销数据和微博公开索引，每个来源最多收录 25 条，并显示实际返回数量。

- 政策与监管读取中国政府网和财政部的公开发布，展示可识别的政策状态和生效日期。
- 行业产销数据读取国家统计局的原文，展示统计期和匹配的行业数据。
- 社交事件读取 Google 新闻 RSS 收录的近 30 天微博条目。卡片标注「社交线索 · 待核实」并提供索引链接。收录数量取决于公开索引覆盖。

行业关联词覆盖内置的贵州茅台、宁德时代、平安银行、中芯国际和比亚迪。其他标的可按公司名或输入的行业关键词检索。试用时输入 `300750`，在三个新栏目查看匹配原因。

点击「搜索实时热点」可通过东方财富公开接口按发布时间搜索。要启用 Tavily 全网搜索，在 `obsidian-quote-system/.env` 中设置 `TAVILY_API_KEY` 并重启服务。使用 PowerShell 手动启动后端时，给 uvicorn 加上 `--env-file .env`。Tavily 不可用或无匹配结果时，自动使用东方财富。

资讯流可筛选公司公告、财经新闻、实时热点及各资讯类型。按相关性或热度切换时，后端先对全部匹配项排序，再分页展示，用「加载更多资讯」继续浏览。

在已运行系统的终端中也可以直接抓取并打印原文：

```bash
cd obsidian-quote-system
.venv/bin/python backend/adapter.py 600519
```

命令默认打印每篇正文的开头，并把巨潮公告目录原始响应和完整正文保存到 `backend/sample_raw.json`。追加 `--full` 可以在终端打印完整正文。

SQLite 文件首次访问时自动创建在 `backend/data/stock_intel.sqlite3`。删除该文件后再次抓取会自动重建数据库。可用 `INTEL_DB` 和 `INTEL_RAW_SNAPSHOT` 环境变量指定数据库及原始快照位置。

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Service status and supported symbols |
| `GET` | `/api/v1/stocks/search?q=茅台` | Search by symbol, name, or pinyin initials |
| `GET` | `/api/v1/stocks/{symbol}?period=intraday` | Quote and chart series |
| `GET` | `/api/v1/market/indices` | Mock market index snapshots |
| `POST` | `/api/intel/fetch` | Fetch selected sources (`cninfo`, `eastmoney`, `google`, `policy`, `industry`, `social`) and return per-source results |
| `POST` | `/api/intel/hot-search` | Search current news and research with Tavily or the Eastmoney public search API |
| `GET` | `/api/intel?query=600519&sort=hot&kind=hot&limit=24` | Filter and rank the feed, then page with `next_offset` |
| `GET` | `/api/intel?query=600519` | Read stored raw and cleaned disclosure text |

Supported chart periods are `intraday`, `5d`, `daily`, and `weekly`. The mock universe contains `600519`, `300750`, `000001`, `688981`, and `002594`.

## Tests

Install development dependencies and run the API tests from the application directory:

```bash
cd obsidian-quote-system
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
.venv/bin/python -m pytest
```

The GitHub Actions workflow also checks Python compilation and shell syntax on pushes and pull requests.

## Deployment

The repository contains a Render Blueprint at `render.yaml`. Connect this repository to Render and create a Blueprint Instance. It provisions the API and static frontend, sets the API CORS origin to the frontend domain, and injects the API host during the frontend build. After provisioning, check the Blueprint Events page and test the API health endpoint.

For a separate Vercel frontend, use `obsidian-quote-system/frontend` as the project root and set `OBSIDIAN_API_BASE_URL` in `obsidian-quote-system/frontend/config.js` to the Render API URL. The local default is `http://127.0.0.1:8000`.

## Assignment Report

The submitted PDF is in `report/`. The XeLaTeX source and its font files are in `report/source/`. Compile `main.tex` with XeLaTeX from that directory.

## Repository Hygiene

Local virtual environments, runtime PID/log files, `.env` files, Python caches, and LaTeX build products are excluded by `.gitignore`. Keep credentials in deployment-provider settings and never commit secret values.
