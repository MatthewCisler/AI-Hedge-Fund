# Paper Hedge Fund Simulator — Takeout Report

Prepared December 14, 2026 (America/Chicago).

## Access and current state

Open [http://100.91.250.59:3000/login](http://100.91.250.59:3000/login) from a computer connected to the same Tailscale network.

Verified demo login: `demo@example.com` / `demo-password`. Use `/register` for your own account. Registration and the complete onboarding flow were tested against disposable databases; demo login and authenticated pages were also verified in the running production browser.

The application is running in **demo simulation**. Alpaca paper credentials are absent. No external broker order was submitted.

## Source control and backup

Repository: `/home/matthewcisler/projects/basementhedgefund/ai-hedge-fund`  
Branch: `portfolio-management`  
Remote: `https://github.com/MatthewCisler/AI-Hedge-Fund.git`

Completed and pushed milestones:

- `4bf6978` — Stabilize onboarding, session proxy, and paper order accounting.
- `2836f8d` — Add private durable user services and database backup runbook.

This report is recorded in a subsequent documentation commit. Existing onboarding/connectivity changes were preserved and included. No force push or branch merge occurred. Private environment files, database files, logs, reports, browser artifacts, and build output are excluded from Git. The reviewed changed files contained none of the configured secrets.

A consistent private pre-upgrade SQLite backup exists at `backend/backups/paper-fund-20261214T161919264855Z.sqlite3`. It is a local backup; copy it to private off-host storage for disaster recovery.

## What changed

- Preserved and completed the three-step portfolio wizard. Fixed premature submission when Continue became Create, retained Back/Continue values, normalized ticker lists, rejected overlapping rules, and fixed checkbox overflow at desktop and phone widths.
- New user portfolios start entirely in cash without positions, trades, orders, AI decisions, or invented gains. Partial rule updates preserve omitted fields.
- Kept JWTs in HttpOnly cookies, removed browser-visible token responses, restricted the proxy, added cross-origin mutation checks, and retained understandable backend-connectivity errors.
- Added durable confirmation IDs and broker client IDs, retry protection, queued reservations, broker-mode confirmation checks, and incremental partial-fill accounting. Repeated events, canceled/rejected orders, uncertain submissions, and cleared queues are covered by regressions.
- Restricted the shared Alpaca account to its configured owner and enforced the exact paper endpoint. The old direct rebalance queue shortcut now directs users through rule review and confirmation.
- Preserved recommendation and rule evidence with timestamps and data sources. Removed synthetic benchmark returns; comparisons use aligned real quote observations and clearly show missing history.
- Moved blocking backend handlers into worker threads so slow providers do not block health/login requests.
- Pinned NumPy 2.2.6, added noninteractive lint and isolated test runners, and applied targeted Next.js 15 / React 19.1 security updates.

Supported flow: register/login → create an all-cash portfolio → configure rules → request advisory analysis → inspect source, rationale and rule outcome → explicitly confirm a paper order → inspect queue/order/fill status and portfolio accounting.

## Validation

- Complete backend suite: **39 passed**.
- Backend smoke checks: **passed**.
- Disposable database initialization, repeated twice: **passed**.
- Python compilation: **passed**.
- Frontend standalone lint, TypeScript, production build: **passed**.
- Chromium onboarding checks at 1440px and 390px: **2 passed**. These cover registration, protected navigation, retained values, validation recovery, all-cash creation, rule saving, logout and login.
- Running production browser: demo login, portfolio hub, dashboard, trades, benchmarks and logout **passed**.
- Running production API: health 200; login 200; authenticated proxy 200; logout 200; logged-out proxy 401; cross-origin mutation 403; proxy access to authentication endpoints blocked.
- JWT exposure check: no token in session response or browser-readable cookies.
- Service-unit verification, automatic crash restart, and `git diff --check`: **passed**.
- Paper lifecycle and benchmark math were validated with **simulated broker responses**, not an external Alpaca account.

The sandbox prevented AnyIO worker wakeups after the threading fix. The complete isolated backend suite passed when rerun with the necessary execution permission.

## Services

- `paper-fund-backend.service`: active/enabled, `127.0.0.1:8001`.
- `paper-fund-frontend.service`: active/enabled, production Next.js, `100.91.250.59:3000`.
- Both recovered automatically after targeted process termination; restart counters increased and health returned.
- `Linger=yes` and enabled `default.target` units support operation after logout and startup at boot. **No reboot or logout test was performed.**
- Port 8000 remains with Portainer. Unrelated services were not changed.
- Secrets/configuration remain in ignored environment files. HTTP session cookies are configured for the private Tailscale connection.

Start/stop/restart/status/log/rebuild instructions: [ops/README.md](ops/README.md).

## Remaining limitations and exact next actions

1. **Ollama:** localhost:11434 is reachable and qwen3:8b is installed, but actual generation timed out at 90 seconds. A bounded 2048-context/32-token diagnostic also timed out at 180 seconds. During model loading, available memory fell to roughly 356 MB and swap use reached 3.8 GB on this 5.5 GB host. This supports resource pressure as a material contributor; model-server logs were not accessible to this user. Genuine model generation is **not verified**.
   `backend/.env.service` sets `SCHEDULED_AI_ENABLED=false` to prevent repeated scans. Reports and order reconciliation remain enabled. Run the same model on a sufficiently resourced private host, set `OLLAMA_URL`, restart the backend, and verify generation before re-enabling scheduled AI. Manual analysis currently may produce the explicitly labeled non-actionable timeout fallback.
2. **Alpaca:** add paper credentials and the intended `ALPACA_OWNER_USER_ID` to private backend configuration. Keep the exact paper/data URLs documented in README. Restart the backend and verify account connectivity. Then prepare one small specific order for review. **Explicit confirmation of that ticker, side and quantity is required before submission.** No order is awaiting approval in this session.
3. **Performance:** current portfolio totals use recorded execution marks. Continuous real market valuation, dividends/corporate actions, and reliable daily returns remain incomplete. Benchmark tracking begins with its first synchronized observation and cannot fabricate earlier history. Demo mode has no real benchmark returns.
4. **Operational scope:** one backend worker is supported. PostgreSQL/Alembic migration hardening, exchange holidays/early closes, and broker cancel/replace controls remain follow-ups. Sector classifications are incomplete and use conservative checks.
5. **Dependencies:** the critical installed Next.js advisory was removed by the targeted update. The final npm audit still reported **4 high and 6 moderate** findings across direct/transitive packages, including tooling; some proposed fixes require major upgrades. A focused dependency maintenance pass remains necessary before broader exposure.
6. Remote access was verified from the host through its Tailscale address. Opening the URL from your other computer remains your final connectivity check.
