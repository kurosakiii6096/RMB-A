# Architecture

## Components

The application keeps browser UI, HTTP routes, response schemas, and market-data generation in separate directories and modules.

```text
Browser
  ├── static UI: obsidian-quote-system/frontend/
  └── HTTP requests
        ↓
FastAPI: obsidian-quote-system/backend/app/main.py
  ├── Pydantic response contracts: schemas.py
  └── MarketDataAdapter
        ↓
Deterministic mock engine: services/mock_engine.py
```

## Request Flow

1. The user searches by symbol, company name, or pinyin initials.
2. The frontend requests `/api/v1/stocks/search` for suggestions.
3. Submitting a symbol requests `/api/v1/stocks/{symbol}` with the selected chart period.
4. FastAPI validates the period, calls the market-data adapter, and returns a response matching the Pydantic schema.
5. The frontend normalizes the payload and renders the quote and chart.

The adapter interface isolates data generation from HTTP routing, so a future data provider can replace the mock implementation without changing the endpoint contract.

## Runtime Boundaries

The local frontend is served independently from the API. CORS allows the documented local origins. In a hosted deployment, `ALLOWED_ORIGINS` must contain the exact frontend origin, and `frontend/config.js` must point to the hosted API URL.

The mock dataset contains five symbols and is deterministic for repeatable demonstrations. It is not a source of live, historical, or investment-grade data.
