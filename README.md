# Obsidian Quote | 暗曜行情

暗曜行情是一个用于课程作业的股票查询演示系统。用户在静态 Web 前端输入股票代码或名称，前端请求 FastAPI，后端返回结构化行情数据，页面据此更新报价、指标和图表。

当前数据来自确定性 Mock 引擎，不连接真实行情服务，不用于投资决策。

## Repository Layout

```text
.
├── .github/workflows/ci.yml
├── docs/architecture.md
├── obsidian-quote-system/
│   ├── backend/
│   │   ├── app/
│   │   ├── requirements.txt
│   │   ├── requirements-dev.txt
│   │   └── tests/
│   ├── frontend/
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

The startup script creates a project-local virtual environment, installs the backend dependencies, starts both services, and checks their health.

- Frontend: <http://127.0.0.1:21796/>
- API health: <http://127.0.0.1:8000/api/v1/health>
- OpenAPI: <http://127.0.0.1:8000/docs>

Stop both local services with `./stop.sh` from `obsidian-quote-system/`.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Service status and supported symbols |
| `GET` | `/api/v1/stocks/search?q=茅台` | Search by symbol, name, or pinyin initials |
| `GET` | `/api/v1/stocks/{symbol}?period=intraday` | Quote and chart series |
| `GET` | `/api/v1/market/indices` | Mock market index snapshots |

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
