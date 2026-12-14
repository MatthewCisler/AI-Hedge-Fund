"""Disposable backend for browser tests; never uses the application's database."""
import os
from pathlib import Path
import subprocess
import tempfile
import sys

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="paper-fund-browser-") as directory:
    env = {**os.environ, "PYTHONPATH": str(root),
           "DATABASE_URL": f"sqlite:///{directory}/browser.sqlite3",
           "ALPACA_API_KEY": "paper-key", "ALPACA_API_SECRET": "paper-secret",
           "OLLAMA_URL": "http://127.0.0.1:1", "NEWS_RSS_SOURCES": "[]",
           "JWT_SECRET_KEY": "browser-test-only-key", "SCHEDULER_ENABLED": "false"}
    subprocess.run([sys.executable, "-m", "uvicorn", "app.main:app",
                    "--host", "127.0.0.1", "--port", "8011"], env=env, cwd=directory, check=True)
