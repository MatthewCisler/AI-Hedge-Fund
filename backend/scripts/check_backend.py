"""Run database initialization, tests and smoke against disposable SQLite databases."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="paper-fund-check-") as directory:
    env = {
        **os.environ, "PYTHONPATH": str(root),
        "DATABASE_URL": f"sqlite:///{directory}/checks.sqlite3",
        "ALPACA_API_KEY": "paper-key", "ALPACA_API_SECRET": "paper-secret",
        "ALPACA_BASE_URL": "https://paper-api.alpaca.markets",
        "OLLAMA_URL": "http://127.0.0.1:1", "NEWS_RSS_SOURCES": "[]",
        "JWT_SECRET_KEY": "isolated-test-key-never-used-by-running-services",
    }
    commands = [
        [str(root / "scripts/init_db.py")],
        [str(root / "scripts/init_db.py")],
        ["-m", "unittest", "discover", "-s", str(root / "tests"), "-v"],
        [str(root / "scripts/smoke_backend.py")],
    ]
    for args in commands:
        subprocess.run([sys.executable, *args], cwd=directory, env=env, check=True)
