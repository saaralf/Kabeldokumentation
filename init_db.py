import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DB_PATH = Path(os.environ.get("RAIL_DB_PATH", "rail.db")).resolve()
SCHEMA_FILE = Path(__file__).with_name("schema_sqlite.sql")
SEED_FILE = Path(__file__).with_name("seed_sqlite.sql")

def main() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
        conn.executescript(SEED_FILE.read_text(encoding="utf-8"))
        conn.commit()
        print(f"OK: SQLite DB initialisiert: {DB_PATH}")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
