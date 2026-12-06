# Architecture

## Components

The application keeps browser UI, HTTP routes, response schemas, and market-data generation in separate directories and modules.

```text
Browser
  ├── static UI: obsidian-quote-system/frontend/
  └── HTTP requests
        ↓
FastAPI: obsidian-quote-system/backend/app/main.py
  ├── Quote API → MarketDataAdapter → deterministic mock engine
  └── Stock-intelligence API: app/intel_routes.py
        ├── CNINFO → public announcements and PDF text
        ├── Eastmoney → financial news and public search
        ├── Google News RSS → recent published coverage
        ├── Optional Tavily → live news and research search
        └── intel_cleaner.py / intel_store.py → normalized multi-source SQLite feed
```

## Request Flow

1. The user searches by symbol, company name, or pinyin initials.
2. The frontend requests `/api/v1/stocks/search` for suggestions.
3. Submitting a symbol requests `/api/v1/stocks/{symbol}` with the selected chart period.
4. FastAPI validates the period, calls the market-data adapter, and returns a response matching the Pydantic schema.
5. The frontend normalizes the payload and renders the quote and chart.

The adapter interface isolates data generation from HTTP routing, so a future data provider can replace the mock implementation without changing the endpoint contract.

## Disclosure Flow

1. The 「公司公告」 view submits source selections and a stock code or keyword to `POST /api/intel/fetch`.
2. Selected providers run concurrently. CNINFO pulls the announcement list and extracts text from PDFs, Eastmoney returns financial news, and Google News RSS adds coverage from multiple publishers.
3. `POST /api/intel/hot-search` uses Tavily when `TAVILY_API_KEY` is configured and falls back to Eastmoney's time-sorted public news search if Tavily fails or returns no matching stories.
4. `services/intel_cleaner.py` removes PDF page artifacts, listing headers, repeated whitespace, and boilerplate, then normalizes stock codes and computes content hashes.
5. `services/intel_store.py` stores original and cleaned bodies under unique provider IDs and content hashes. A versioned migration reapplies cleaner updates to existing rows.
6. `services/intel_presenter.py` classifies announcements and extracts verifiable facts. The API computes relevance from title/body matches and heat from relevance, freshness, and provider rank.
7. `GET /api/intel` filters and ranks all matching records before pagination. `frontend/disclosures.js` renders the selected page, source links, and the raw/clean text switch with `textContent`.

The API writes the latest provider responses and article bodies to `backend/sample_raw.json`. SQLite uses `backend/data/stock_intel.sqlite3` by default. Both paths can be configured with `INTEL_RAW_SNAPSHOT` and `INTEL_DB`. Tavily credentials are read from the backend process environment and are never sent to the browser.

## Runtime Boundaries

The local frontend is served independently from the API. CORS allows the documented local origins. In a hosted deployment, `ALLOWED_ORIGINS` must contain the exact frontend origin, and `frontend/config.js` must point to the hosted API URL.

The mock dataset contains five symbols and is deterministic for repeatable demonstrations. It is not a source of live, historical, or investment-grade data.
