from pathlib import Path
from app.db import connect


def migrate():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(782332)")
        db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz DEFAULT now())")
        for path in sorted(Path("migrations").glob("*.sql")):
            if not db.execute("SELECT 1 FROM schema_migrations WHERE version=%s", (path.name,)).fetchone():
                db.execute(path.read_text(encoding="utf-8"))
                db.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (path.name,))


if __name__ == "__main__":
    migrate()
