"""Create a consistent private SQLite backup before local schema upgrades."""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from sqlalchemy.engine import make_url
from app.core.config import settings

if __name__ == "__main__":
    url = make_url(settings.database_url)
    if url.get_backend_name() != "sqlite" or not url.database:
        raise SystemExit("Use your PostgreSQL backup procedure before upgrading this database.")
    source = Path(url.database).resolve()
    if not source.is_file():
        raise SystemExit("Database does not exist; no backup created.")
    destination = Path("backups") / f"paper-fund-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.sqlite3"
    destination.parent.mkdir(mode=0o700, exist_ok=True)
    with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as original, sqlite3.connect(destination) as backup:
        original.backup(backup)
    destination.chmod(0o600)
    print(f"Consistent database backup created: {destination}")
