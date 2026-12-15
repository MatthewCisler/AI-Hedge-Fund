# Private home-server services

The supplied user units assume the checkout is at `%h/projects/basementhedgefund/ai-hedge-fund`, Python at `backend/.venv/bin/python`, and Node at `%h/.local/bin/node`. Adjust those paths before installation on another host. Backend configuration loads from `backend/.env` through Pydantic; it must remain private and untracked.

Backend listens only on `127.0.0.1:8001`. Frontend listens on the host address in the ignored `frontend/.env.service`, port 3000. Port 8000 belongs to Portainer. Use exactly one backend worker: the scheduler and accounting lock run in the same process. Multiple workers or separate schedulers require database-level locking before use.

Optional backend service overrides live in ignored `backend/.env.service`. This host sets `SCHEDULED_AI_ENABLED=false` after qwen3:8b caused substantial memory/swap pressure. The smaller `qwen3:0.6b` model is configured. Manual analysis remains available; re-enable scheduled analysis only after repeated successful, timely full-portfolio inference under normal load. To use another private Ollama host, change the server-only `OLLAMA_URL` and restart the backend.

Create `frontend/.env.service` locally with:

```dotenv
FRONTEND_HOST=YOUR_TAILSCALE_IPV4
BACKEND_API_BASE_URL=http://127.0.0.1:8001/api/v1
SESSION_COOKIE_SECURE=false
```

Use `127.0.0.1` for a host-only frontend. Do not use `0.0.0.0` for this private deployment. `SESSION_COOKIE_SECURE=false` supports HTTP over Tailscale; use `true` when terminating HTTPS. JWT cookies remain HttpOnly and SameSite=Lax. Browser requests use the Next.js proxy. Never put broker secrets in frontend environment files.

Build, back up, and install from the repository root:

```bash
cd frontend
npm ci
npm run lint
npm run typecheck
npm run build
cd ../backend
PYTHONPATH=. .venv/bin/python scripts/backup_database.py
cd ..
install -d -m 700 /home/matthewcisler/.config/systemd/user
install -m 644 ops/paper-fund-backend.service ops/paper-fund-frontend.service /home/matthewcisler/.config/systemd/user/
chmod 600 backend/.env frontend/.env.local frontend/.env.service
systemctl --user daemon-reload
systemctl --user enable --now paper-fund-backend paper-fund-frontend
```

Lifecycle commands:

```bash
systemctl --user start paper-fund-backend paper-fund-frontend
systemctl --user stop paper-fund-frontend paper-fund-backend
systemctl --user restart paper-fund-backend paper-fund-frontend
systemctl --user status paper-fund-backend paper-fund-frontend --no-pager
journalctl --user -u paper-fund-backend -u paper-fund-frontend -n 100 --no-pager
journalctl --user -u paper-fund-backend -f
curl --fail http://127.0.0.1:8001/health
```

For a source update, stop the frontend before rebuilding its `.next` directory. Stop the backend and make a backup before schema updates. Run validation, build, and start both units again. Reinstall the unit files and run `daemon-reload` only when the units change. Do not run `next dev` against the same `.next` directory while production is serving it.

```bash
systemctl --user stop paper-fund-frontend paper-fund-backend
cd backend
PYTHONPATH=. .venv/bin/python scripts/backup_database.py
.venv/bin/python scripts/check_backend.py
.venv/bin/python -m compileall -q app tests scripts
cd ../frontend
npm ci
npm run lint
npm run typecheck
npm run build
systemctl --user start paper-fund-backend paper-fund-frontend
```

Both units restart after a crash, retry every five seconds, and log to the user journal. The frontend retries if Tailscale is not yet available during boot. `WantedBy=default.target` plus enabled units and `loginctl show-user matthewcisler -p Linger` reporting `yes` support startup at boot and continued operation after logout. If linger is absent, the remaining privileged command is `sudo loginctl enable-linger matthewcisler`. Inspect actual unit state before claiming boot persistence; a reboot is not required for configuration verification.

SQLite backups live under `backend/backups/`, are private, and are excluded from Git. Keep an additional private off-host copy for disaster recovery. Never restore over a running database. PostgreSQL deployments need their own backup and migration procedure.

Before wider use, verify the Tailscale URL from a second enrolled device and copy a fresh backup to a private destination on a different machine. A backup stored only on this host does not protect against host or disk loss. Keep the destination out of the repository and restrict access to the account owner. Run `npm audit --omit=dev` after dependency changes; review each production finding before attempting major-version upgrades. The targeted transitive overrides in `frontend/package.json` currently remove production advisories without upgrading Next.js. Five moderate advisories remain in development-only ESLint dependencies; their automatic remedy is a major ESLint upgrade and should be planned as a separate toolchain change.
