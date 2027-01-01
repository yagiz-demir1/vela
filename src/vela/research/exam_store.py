"""Strateji testlerinin kaydı (G-2020): aday (`exam.fingerprint`) başına bir satır; adımlar JSON.

Ölçümün kendisi `research_sessions`te (kaynak "sinav") durur: ilk aday stratejinin kendisi, ötekiler komşu ayarlar.
"""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from vela.research.exam import STEPS
from vela.research.store import add_column

SCHEMA = """
CREATE TABLE IF NOT EXISTS strategy_exams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT, updated_at TEXT,
    fingerprint TEXT UNIQUE, record TEXT, name TEXT, lists TEXT,
    session_id INTEGER, candidate_id INTEGER,
    status TEXT, message TEXT, steps TEXT, comment TEXT
);
"""
FIELDS = ("record", "lists", "session_id", "candidate_id", "status", "message", "steps", "comment")
JSON_FIELDS = ("lists", "steps", "comment")  # comment: yapay zekânın yorumu `{date, parts}` ya da boş (G-2024)


def _connect(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    if "comment" not in {row["name"] for row in conn.execute("PRAGMA table_info(strategy_exams)")}:
        add_column(conn, "comment", "TEXT", "strategy_exams")
    return conn


def _row(row: sqlite3.Row) -> dict:
    return {**dict(row), **{name: json.loads(row[name] or "null") for name in JSON_FIELDS}}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create(db_path: str, fingerprint: str, record: str, name: str, lists: list[str]) -> dict:
    """Yeni test (`bekliyor` adımlarla); aynı aday varsa onun kaydı."""
    steps = {step: {"status": "bekliyor"} for step in STEPS}
    with closing(_connect(db_path)) as conn:
        conn.execute("INSERT OR IGNORE INTO strategy_exams (created_at, updated_at, fingerprint, record, name, lists, status,"
                     " message, steps) VALUES (?, ?, ?, ?, ?, ?, 'calisiyor', '', ?)",
                     (_now(), _now(), fingerprint, record, name, json.dumps(lists, ensure_ascii=False), json.dumps(steps)))
        conn.commit()
    return find(db_path, fingerprint)


def find(db_path: str, fingerprint: str) -> dict | None:
    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM strategy_exams WHERE fingerprint = ?", (fingerprint,)).fetchone()
    return None if row is None else _row(row)


def get(db_path: str, number: int) -> dict:
    """Test; yoksa KeyError."""
    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM strategy_exams WHERE id = ?", (number,)).fetchone()
    if row is None:
        raise KeyError(f"Strateji testi yok: {number}")
    return _row(row)


def update(db_path: str, number: int, **fields) -> None:
    unknown = set(fields) - set(FIELDS)
    if unknown:
        raise ValueError(f"Bilinmeyen alan: {', '.join(sorted(unknown))}")
    values = [json.dumps(value, ensure_ascii=False) if name in JSON_FIELDS else value for name, value in fields.items()]
    with closing(_connect(db_path)) as conn:
        conn.execute(f"UPDATE strategy_exams SET {', '.join(f'{name} = ?' for name in fields)}, updated_at = ? WHERE id = ?",
                     (*values, _now(), number))
        conn.commit()
