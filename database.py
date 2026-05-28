import sqlite3
from datetime import datetime, timezone
from logger import get_logger

logger = get_logger("database")


class Database:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS posted_items (
                    id       INTEGER PRIMARY KEY AUTOINCREMENT,
                    nm_id    INTEGER UNIQUE NOT NULL,
                    posted_at TEXT NOT NULL
                )
                """
            )
            conn.commit()
        logger.debug("База данных инициализирована: %s", self.db_path)

    def is_posted(self, nm_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM posted_items WHERE nm_id = ?", (nm_id,)
            ).fetchone()
        return row is not None

    def mark_posted(self, nm_id: int) -> None:
        posted_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO posted_items (nm_id, posted_at) VALUES (?, ?)",
                (nm_id, posted_at),
            )
            conn.commit()
        logger.debug("Артикул %s помечен как опубликованный", nm_id)

    def total_posted(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM posted_items").fetchone()
        return row[0] if row else 0
