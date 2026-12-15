# Paper Hedge Fund Simulator

Educational and experimental full-stack paper-trading application for U.S. stocks and ETFs. The system is intentionally designed so AI can analyze and rank ideas, but it cannot directly place trades. Every trade idea must pass a deterministic rules engine before it can be queued or sent to the Alpaca paper trading API.

## Project structure

```text
.
├── backend
│   ├── app
│   │   ├── api
│   │   ├── core
│   │   ├── db
│   │   ├── jobs
│   │   ├── models
│   │   ├── repositories
│   │   ├── schemas
│   │   ├── services
│   │   └── utils
│   ├── .env.example
│   └── requirements.txt
└── frontend
    ├── public
    └── src
        ├── app
        ├── components
        └── lib
```

## Architecture choices

- Backend: FastAPI + SQLAlchemy
- Database: SQLAlchemy with SQLite for local demo mode and PostgreSQL-ready configuration
- Scheduler: APScheduler for the initial scaffold
- Queue/cache placeholder: Redis
- Frontend: Next.js App Router
- Broker: Alpaca paper trading abstraction
- AI: local Ollama adapter, defaulting to `qwen3:0.6b` at `http://localhost:11434`
- News: pluggable public RSS ingestion with URL deduplication and ticker inference
- Reporting: database-backed daily reports plus CSV export

## Core safety constraints

- Paper trading only
- U.S. stocks and ETFs only
- AI cannot directly execute trades
- Deterministic rules engine is the execution gatekeeper
- Alpaca integration is scaffolded for paper mode only
- This repository is for educational simulation, not investment advice

## Current scaffold status

Implemented:

- Multi-user data model with user-isolated portfolios
- Portfolio creation and editable rule defaults by risk profile
- Order, trade, queued trade, AI decision, news, benchmark, report, and audit log models
- FastAPI routes for auth, dashboard, portfolios, benchmarks, settings, trades, AI decisions, news, and reports
- JWT bearer authentication with active-user checks and strict user/portfolio isolation
- Ollama-backed AI analysis with JSON-Schema output, strict validation, categorized failures, provider metadata, and deduplicated non-actionable fallback
- RSS news ingestion that stores source, headline, URL, timestamp, summary, and inferred tickers
- Alpaca paper-trading abstraction that refuses non-paper trading endpoints
- Alpaca paper-order polling with idempotent incremental partial-fill accounting and durable confirmation IDs
- Deterministic rules engine for cash, max position size, liquidity, daily trade count, ticker cooldown, ETF permission, and market-hours queueing
- APScheduler jobs for intraday analysis, evening scans, market-open queued orders, and daily reports at about 3:10 PM Central
- Next.js dashboard, portfolio management, portfolio tuning, rules, trades, AI decisions, benchmark comparison, and reports pages
- End-to-end browser workflow from registration through user-confirmed paper-order submission
- Guided three-step portfolio onboarding with per-step validation, strategy defaults, deterministic-rule review, and recoverable API errors
- New portfolios start entirely in cash with zero positions, orders, queued trades, executions, AI decisions, or synthetic performance
- Two-stage AI execution preview: deterministic rule approval followed by explicit paper-order confirmation
- Central-time AI decision timestamps, model/run metadata, and AI/order history linkage
- AI, Alpaca paper broker, market, and portfolio status indicators
- HttpOnly browser session cookie, protected application routes, logout, and authenticated API proxy
- Local database initializer with demo fixtures; legacy synthetic benchmark rows are retained but excluded from comparisons
- Manual local job endpoints for intraday analysis, evening scans, queued orders, and reports
- Built-in backend smoke tests using `unittest` and in-process ASGI requests

Still intentionally incomplete:

- Alembic migrations for production-grade schema upgrades
- Full charting-library integration
- Market calendar holiday awareness
- External Alpaca acceptance testing with user-approved paper orders
- Broker cancel/replace controls and dividend/corporate-action accounting

### Valuation and return interpretation

Portfolio cards show **book value** and **book return** at recorded execution prices. They are not live market returns. A generated daily report separately records a market valuation only when every held symbol has a fresh Alpaca quote and the quotes are within 60 seconds of one another. All-cash portfolios use their exact cash balance. A daily market return is calculated only against a verified report from the immediately preceding calendar day; missing, stale, or demo quotes leave it unavailable. Market total return compares the observed value with the initial paper investment and does not account for later deposits, dividends, or corporate actions. The report retains quote timestamps and source. No historical valuation is reconstructed from today's quotes.

## Assumptions

- Scheduling and display should use Central Time where relevant.
- Market hours are approximated as 8:30 AM to 3:00 PM Central for the MVP.
- The app will run on a home server behind the user’s own network, reverse proxy, or VPN.
- Commission-free enforcement will depend on the broker/account capabilities and should be verified at integration time.
- The initial version uses APScheduler for simplicity, though Celery + Redis can be swapped in later if workload grows.
- Browser sessions are stored in an HttpOnly, same-site cookie by Next.js. The browser never receives Alpaca credentials.
- API authorization derives user identity only from a verified JWT subject; client-provided user IDs are ignored.

## Local setup

The local demo path uses SQLite and does not require real Alpaca credentials. Register through the browser, or log in to the seeded account with `demo@example.com` and `demo-password`. Direct API calls must use an access token from `/api/v1/auth/login` in an `Authorization: Bearer ...` header.

### Backend install

1. Create and activate a virtual environment.
2. Install dependencies:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

3. Copy environment variables:

```bash
cp .env.example .env
```

4. For local demo mode, keep:

```bash
DATABASE_URL=sqlite:///./paper_hedge_fund.sqlite3
ALPACA_BASE_URL=https://paper-api.alpaca.markets
ALPACA_API_KEY=paper-key
ALPACA_API_SECRET=paper-secret
OLLAMA_MODEL=qwen3:0.6b
```

5. Initialize the database and seed demo data:

```bash
PYTHONPATH=. python scripts/init_db.py
```

6. Install Ollama on the backend host, pull the configured model, and start the service. On Linux:

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen3:0.6b
sudo systemctl start ollama
sudo systemctl status ollama
```

If a system service is unavailable, run `ollama serve` in a separate terminal instead. Verify the model and API before starting the backend:

```bash
ollama list
curl http://localhost:11434/api/tags
curl http://localhost:11434/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen3:0.6b","stream":false,"format":"json","messages":[{"role":"user","content":"Return {\"status\":\"ok\"} as JSON."}]}'
```

The response must contain non-empty JSON in `message.content`. The application sends a full JSON Schema in Ollama's `format` field and validates every returned field. If Ollama is unavailable or invalid, the UI shows a warning and stores at most one deduplicated, non-actionable deterministic hold observation instead of normal model recommendations.

The small local model fits this home server but is not a substitute for evidence. A model-generated buy or sell is rejected if it cites an unsupplied URL or lacks a fresh Alpaca quote or cited relevant news. Demo prices alone cannot justify an actionable suggestion. The AI Decisions page distinguishes a reachable model with invalid output from a connection failure; scheduled analysis remains disabled on this host pending repeated valid results.

7. Start the backend:

```bash
uvicorn app.main:app --reload
```

The backend will also create tables and seed demo data at startup when needed.

Key backend environment variables:

- `DATABASE_URL`
- `JWT_SECRET_KEY`
- `ALPACA_BASE_URL=https://paper-api.alpaca.markets`
- `ALPACA_DATA_URL=https://data.alpaca.markets`
- `ALPACA_API_KEY`
- `ALPACA_API_SECRET`
- `LOCAL_AI_PROVIDER=ollama`
- `OLLAMA_URL=http://localhost:11434`
- `OLLAMA_MODEL=qwen3:0.6b`
- `OLLAMA_TIMEOUT_SECONDS=120`
- `AI_DECISION_HISTORY_LIMIT=100`
- `NEWS_RSS_SOURCES=[...]`
- `MARKET_TIMEZONE=America/Chicago`

### Frontend install

1. Install dependencies:

```bash
cd frontend
npm install
```

2. Set the API base URL:

```bash
cp .env.example .env.local
# For an existing file, edit BACKEND_API_BASE_URL and SESSION_COOKIE_SECURE in place.
```

3. Start the frontend:

```bash
npm run dev
```

Open `http://localhost:3000/dashboard`.

### Ollama troubleshooting and remote hosts

The backend process—not the browser—must be able to reach `OLLAMA_URL`.

- `unavailable`: nothing is listening at the configured URL, DNS failed, or a firewall blocked the connection. Check `systemctl status ollama`, `journalctl -e -u ollama`, and `curl $OLLAMA_URL/api/tags` on the backend host.
- `missing_model`: the server responded but does not have `OLLAMA_MODEL`. Run `ollama pull qwen3:0.6b` on the Ollama host and confirm it appears in `ollama list` or `/api/tags`.
- `timeout`: generation exceeded `OLLAMA_TIMEOUT_SECONDS`. Increase it for slower CPU-only hosts or use a smaller model.
- `http_error`: Ollama returned another non-success status. Inspect Ollama service logs.
- `empty_response`, `invalid_response`, or `schema_validation`: the server answered, but its content was empty, malformed, or outside the required advisory schema. The backend log identifies the category without returning internal exception details to the browser.

When Ollama runs on another machine, set the backend `.env` to that host's private LAN or Tailscale address, for example:

```bash
OLLAMA_URL=http://100.x.y.z:11434
OLLAMA_MODEL=qwen3:0.6b
OLLAMA_TIMEOUT_SECONDS=120
```

Ollama listens on loopback by default. Configure its service with `OLLAMA_HOST=0.0.0.0:11434` when remote access is required, restart it, and restrict port `11434` to the private LAN/VPN with a firewall. Do not expose an unauthenticated local Ollama endpoint to the public internet. Validate connectivity with `curl http://100.x.y.z:11434/api/tags` from the backend host, then restart Uvicorn so it reloads `.env`.

The authenticated browser journey is:

1. Register or log in.
2. Create a portfolio and configure its deterministic rules.
3. Open the portfolio and run AI analysis.
4. Review action, reasoning, confidence, and pending rule state.
5. Run the proposed order through the deterministic rules engine and review price, amount, cash, resulting position percentage, and approval reasons.
6. Press `Execute Paper Trade` and confirm the paper-money warning. This is the only step that queues or submits the order.
7. Review whether it was rejected, queued, submitted, or filled on the Trades page and inspect updated portfolio results.
8. Configured Alpaca paper orders synchronize automatically every two minutes during market hours and can also be refreshed manually from Trades.

### Local network access

Use your machine's LAN IP address in place of `YOUR_LAN_IP`.

Backend:

```bash
cd backend
source .venv/bin/activate
PYTHONPATH=. uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

Frontend:

```bash
cd frontend
cp .env.example .env.local
# For an existing file, edit BACKEND_API_BASE_URL and SESSION_COOKIE_SECURE in place.
npm run dev -- --hostname YOUR_PRIVATE_HOST_IP --port 3000
```

Then open `http://YOUR_LAN_IP:3000/dashboard` from another device on the same network.
The backend URL is server-only: remote browsers use the Next.js same-origin proxy and do not need direct access to port 8001.

## Portfolio management

- Use `/dashboard` to switch into a portfolio from the selector.
- Use `/portfolios` as the portfolio hub and to create paper portfolios through the Basics, Strategy, and Rules & review steps.
- Portfolio creation submits only from the final review step and opens the new all-cash portfolio directly after success.
- Portfolio cards show risk profile, initial paper investment, execution-price book value and book return, daily gain/loss availability, benchmark comparison when available, and active/paused status. Daily reports show verified market valuation separately.
- Use `/portfolios/{id}` for holdings, allocation bars, queued trades, recent trades, AI decisions with reasoning, benchmark performance, matching news, latest report link, and action buttons.
- Use `/portfolios/{id}/settings` or the Tuning section on the detail page to edit risk profile, trade limits, cash reserve, concentration, ticker allow/block lists, ETF permission, after-hours scanning, queueing behavior, aggressiveness, and active/paused state.

Create portfolio validation is handled in the frontend for required names, positive initial paper investment, percentage ranges, non-negative trade limits, and uppercase ticker normalization.

## Demo mode

The app works without real Alpaca credentials or Ollama running.

- Missing Alpaca credentials keep the app in local paper/demo mode.
- Missing Ollama produces deterministic fallback AI suggestions and a backend warning.
- Demo seed fixtures include a user, a balanced portfolio, sample positions, news, and an AI decision. Newly created user portfolios always start entirely in cash. Legacy fixtures are educational examples, not broker results.
- Portfolio action buttons return useful demo results and never submit live trades.

Buttons that benefit from real services:

- `Run AI analysis now`: uses Ollama when available; otherwise fallback suggestions.
- `Generate daily report now`: reports stored holdings and executions with provenance; unavailable performance stays unavailable.
- `Review a paper trade`: opens the normal rules-and-confirmation workflow. The legacy direct rebalance queue endpoint is disabled.
- `Pause portfolio`, `Resume portfolio`, and `Clear queued trades`: work locally.
- Benchmark refresh requires fresh broker quotes. Demo mode never fabricates benchmark returns.

## Smoke tests

Run backend smoke checks:

```bash
cd backend
source .venv/bin/activate
.venv/bin/python scripts/check_backend.py
```

Run compile and frontend build checks:

```bash
cd backend
source .venv/bin/activate
python -m compileall app scripts tests

cd ../frontend
npm run lint
npm run typecheck
npm run build
# Install Playwright Chromium and its OS dependencies before the first UI run.
npx playwright install chromium
npm run test:e2e
```

`check_backend.py` initializes a disposable SQLite database twice, runs the entire unittest suite, and runs smoke checks. It overrides broker credentials and external feeds, so it never trades or modifies your real portfolios. Browser tests also use a disposable database and ports 8011/3011. Do not run browser dev tests while production uses the same checkout: both use `.next`.

## Manual local actions

The frontend includes authenticated controls for common paper-trading actions:

- AI Decisions: `Run AI Analysis`, `Debug Sample`
- Benchmarks: `Refresh Benchmarks`
- Reports: `Generate Report`
- Trades: manually confirm a paper order and review rule rejections, queues, orders, and fills

Authenticate before making direct API calls. For example:

```bash
curl -X POST -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","password":"demo-password"}' \
  http://127.0.0.1:8001/api/v1/auth/login

# Copy access_token from the response, then:
curl -H 'Authorization: Bearer YOUR_ACCESS_TOKEN' http://127.0.0.1:8001/api/v1/dashboard
curl -X POST -H 'Authorization: Bearer YOUR_ACCESS_TOKEN' \
  'http://127.0.0.1:8001/api/v1/ai/analyze?portfolio_id=1'
```

## Home server deployment notes

- Follow [the user-service runbook](ops/README.md) for the private home-server deployment on backend 8001 and frontend 3000. Port 8000 is reserved for Portainer.
- Put the app behind a reverse proxy like Nginx, Caddy, or Traefik.
- Use HTTPS even on a private network if remote access is possible.
- Restrict access with VPN, Tailscale, or firewall rules if hosted at home.
- Keep Alpaca credentials in environment variables only.
- Keep `ALPACA_BASE_URL` set to `https://paper-api.alpaca.markets`; the broker adapter refuses live endpoints.
- Add backup and log-rotation policies before storing meaningful historical data.

## Stabilized execution and data semantics

Every submitted order requires a UUID `idempotency_key`. Reuse the same key and identical payload after a network error. The server stores the confirmation before contacting Alpaca, sends a stable `client_order_id`, and reconciles uncertain submissions by that ID. It does not blindly retry submissions. Queued orders reserve cash/shares, retain their AI linkage and broker mode, and are revalidated at execution. Legacy queues and confirmations from a different broker mode require a new user review. Use one backend process as documented in the service runbook.

Partial fills use the difference between the latest cumulative executed quantity/notional and the amount already accounted. Repeated and older events do not reapply cash or positions. A trade row represents the cumulative executed portion, including canceled orders with partial fills. Missing fill prices keep an order pending for reconciliation. A real broker failure never becomes a local simulated fill.

To enable Alpaca paper mode, set `ALPACA_API_KEY`, `ALPACA_API_SECRET`, and `ALPACA_OWNER_USER_ID` in the private backend environment. Keep `ALPACA_BASE_URL=https://paper-api.alpaca.markets` and `ALPACA_DATA_URL=https://data.alpaca.markets`. Only that authenticated owner may use the shared paper brokerage account. Other users retain isolated portfolio access. Verify the account in Rules, prepare a small proposal, review the rules, and explicitly confirm the exact order before submitting it. No broker order was submitted during automated validation.

Sector metadata is incomplete in this MVP. Unclassified holdings share one conservative concentration bucket, and pending buys reserve concentration capacity. When ETFs are disabled, uncertain asset classifications fail closed. Market scheduling still approximates weekdays and hours; exchange holidays and early closes remain a follow-up.

AI records retain model/provider, creation time, rationale, news sources, market quotes and their timestamps, and rule outcomes. Execution stores a copy of the linked recommendation and rule preview. Demo quotes are labeled `demo`; unavailable/stale broker quotes do not become invented market evidence. Portfolio values currently reflect recorded execution marks, not continuously refreshed live valuations. Daily return is unavailable where a reliable prior-close valuation is absent.

Benchmark comparison starts at the first synchronized real quote observation, **not** portfolio creation. For a single benchmark, return is `(latest price / baseline price - 1) × 100`; 60/40 uses `0.6 × SPY price ratio + 0.4 × BND price ratio - 1`. Portfolio comparison uses cash plus holdings at the same observation, divided by its value at that shared baseline. All quote timestamps must be on the current UTC date and within one minute of each other, with none older than 15 minutes. The UI shows observation dates; stale or missing refreshes retain only the last dated observation. These are price returns without dividend or fee adjustments. Legacy synthetic benchmarks are retained for audit but excluded from current results.

NumPy is pinned to 2.2.6 because newer 2.4.4 binaries previously failed on this CPU. Next.js was updated within major version 15 and React within 19.1 to address the installed critical security advisory. See the [Next.js security notice](https://nextjs.org/blog/security-update-2025-12-11). Remaining dependency audit findings are recorded in the takeout report; no major framework upgrade was performed.

## Suggested next steps

1. Add Alembic migrations for production database upgrades.
2. Validate a specifically approved Alpaca paper order, then add broker-side cancel/replace controls.
3. Add a real market calendar and holiday-aware scheduler.
4. Add richer charts and historical performance curves.

## Example API surface

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `GET /api/v1/dashboard`
- `GET /api/v1/ai/decisions`
- `POST /api/v1/ai/analyze?portfolio_id=1`
- `GET /api/v1/ai/status`
- `POST /api/v1/ai/debug-sample`
- `POST /api/v1/jobs/intraday-analysis`
- `POST /api/v1/jobs/evening-scan`
- `POST /api/v1/jobs/queued-orders`
- `POST /api/v1/jobs/daily-reports`
- `GET /api/v1/news`
- `GET /api/v1/portfolios`
- `POST /api/v1/portfolios`
- `GET /api/v1/portfolios/{portfolio_id}`
- `PATCH /api/v1/portfolios/{portfolio_id}`
- `GET /api/v1/portfolios/{portfolio_id}/rules`
- `PATCH /api/v1/portfolios/{portfolio_id}/rules`
- `PUT /api/v1/portfolios/{portfolio_id}/rules`
- `POST /api/v1/portfolios/{portfolio_id}/run-analysis`
- `POST /api/v1/portfolios/{portfolio_id}/rebalance`
- `POST /api/v1/portfolios/{portfolio_id}/generate-report`
- `POST /api/v1/portfolios/{portfolio_id}/pause`
- `POST /api/v1/portfolios/{portfolio_id}/resume`
- `DELETE /api/v1/portfolios/{portfolio_id}/queued-trades`
- `GET /api/v1/portfolios/{portfolio_id}/benchmarks`
- `POST /api/v1/portfolios/{portfolio_id}/benchmarks/refresh`
- `GET /api/v1/settings/risk-profile-defaults`
- `GET /api/v1/trades/orders`
- `POST /api/v1/trades/orders`
- `POST /api/v1/trades/orders/validate`
- `POST /api/v1/trades/orders/sync`
- `GET /api/v1/trades/broker/status`
- `GET /api/v1/trades/broker/account`
- `GET /api/v1/settings/system-status`
- `GET /api/v1/trades/queued`
- `GET /api/v1/trades`
- `GET /api/v1/reports`
- `GET /api/v1/reports/{report_id}`
- `GET /api/v1/reports/{report_id}/csv`
- `POST /api/v1/reports/generate?portfolio_id=1`
