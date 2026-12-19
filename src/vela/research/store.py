"""Araştırma oturumları ve adayları (G-097): sonuç veritabanında iki tablo.

- `research_sessions`: istek, evren, bütçe, maliyet, durum (`calisiyor`, `bitti`, `durduruldu`, `hata`), mesaj,
  model istekleri ve tahmini maliyet (`usage`, G-808).
- `research_candidates`: oturumdaki her aday: ad, kod, hata ya da değerlendirme sonucu (JSON), final sonucu (bir kez).
"""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS research_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT, finished_at TEXT,
    request TEXT, universe TEXT, universe_name TEXT,
    budget INTEGER, cost_bps REAL,
    status TEXT, message TEXT
);
CREATE TABLE IF NOT EXISTS research_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER, created_at TEXT,
    name TEXT, code TEXT, error TEXT,
    result TEXT, final TEXT, final_at TEXT
);
"""


# Sonradan eklenen sütunlar: assumptions (G-123), source (G-809: "gemini"/"sablon"; eski oturumlar Gemini),
# usage (G-808: model istekleri ve tahmini maliyet, JSON).
COLUMNS = (("assumptions", "TEXT"), ("source", "TEXT DEFAULT 'gemini'"), ("usage", "TEXT"))


def _add_column(conn: sqlite3.Connection, name: str, kind: str) -> None:
    """Sütunu ekler. Aynı anda açılan iki bağlantı ikisi de eksik görüp eklemeye çalışabilir (19.12, GitHub'da
    "duplicate column name" ile 500): öteki eklediyse hata yok sayılır."""
    try:
        conn.execute(f"ALTER TABLE research_sessions ADD COLUMN {name} {kind}")
        conn.commit()
    except sqlite3.OperationalError as exc:
        if "duplicate column name" not in str(exc):
            raise


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    # G-123: eski veritabanlarında oturumun test varsayımları sütunu yok; eklenir (eski oturumlarda NULL kalır).
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(research_sessions)")}
    for name, kind in COLUMNS:
        if name not in columns:
            _add_column(conn, name, kind)
    return conn


def create_session(db_path: str, request: str, universe: list[str], universe_name: str, budget: int,
                   cost_bps: float, assumptions: dict | None = None, source: str = "gemini") -> int:
    """Yeni oturum (`calisiyor`) ve id'si. `assumptions`: test varsayımları (G-123); None = eski hesap.
    `source`: aday kaynağı (G-809): "gemini" ya da "sablon"."""
    with closing(_connect(db_path)) as conn:
        cursor = conn.execute(
            "INSERT INTO research_sessions (created_at, request, universe, universe_name, budget, cost_bps, status,"
            " message, assumptions, source) VALUES (?, ?, ?, ?, ?, ?, 'calisiyor', '', ?, ?)",
            (_now(), request, json.dumps(universe, ensure_ascii=False), universe_name, int(budget), float(cost_bps),
             json.dumps(assumptions) if assumptions is not None else None, source))
        conn.commit()
        return cursor.lastrowid


def update_session(db_path: str, session_id: int, status: str, message: str = "") -> None:
    finished = None if status == "calisiyor" else _now()
    with closing(_connect(db_path)) as conn:
        conn.execute("UPDATE research_sessions SET status = ?, message = ?, finished_at = ? WHERE id = ?",
                     (status, message, finished, session_id))
        conn.commit()


def set_usage(db_path: str, session_id: int, usage: dict) -> None:
    """G-808: oturumun model istekleri ve tahmini maliyeti (`GeminiProposer.cost_summary`)."""
    with closing(_connect(db_path)) as conn:
        conn.execute("UPDATE research_sessions SET usage = ? WHERE id = ?",
                     (json.dumps(usage, ensure_ascii=False), session_id))
        conn.commit()


def _session_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["usage"] = json.loads(data["usage"]) if data.get("usage") else None
    data["universe"] = json.loads(data["universe"] or "[]")
    data["assumptions"] = json.loads(data["assumptions"]) if data.get("assumptions") else None
    return data


def get_session(db_path: str, session_id: int) -> dict:
    """Oturum; yoksa KeyError."""
    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM research_sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        raise KeyError(f"Araştırma oturumu yok: {session_id}")
    return _session_row(row)


def list_sessions(db_path: str, limit: int = 20) -> list[dict]:
    """En yeni oturumlar önce."""
    with closing(_connect(db_path)) as conn:
        rows = conn.execute("SELECT * FROM research_sessions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_session_row(row) for row in rows]


def tried_codes(db_path: str, universe: list[str], source: str) -> set[str]:
    """G-809: aynı evrende (aynı semboller) bu kaynaktan önceki oturumlarda denenmiş kodlar."""
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT c.code FROM research_candidates c JOIN research_sessions s ON s.id = c.session_id"
            " WHERE s.source = ? AND s.universe = ?", (source, json.dumps(universe, ensure_ascii=False))).fetchall()
    return {row["code"] for row in rows}


def add_candidate(db_path: str, session_id: int, name: str | None, code: str, error: str | None = None,
                  result: dict | None = None) -> int:
    with closing(_connect(db_path)) as conn:
        cursor = conn.execute(
            "INSERT INTO research_candidates (session_id, created_at, name, code, error, result) VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, _now(), name, code, error, json.dumps(result, ensure_ascii=False) if result else None))
        conn.commit()
        return cursor.lastrowid


def _candidate_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["result"] = json.loads(data["result"]) if data["result"] else None
    data["final"] = json.loads(data["final"]) if data["final"] else None
    return data


def list_candidates(db_path: str, session_id: int | None = None) -> list[dict]:
    """Oturumun adayları (eklenme sırasıyla); session_id verilmezse bütün oturumların adayları."""
    query, args = "SELECT * FROM research_candidates", ()
    if session_id is not None:
        query, args = query + " WHERE session_id = ?", (session_id,)
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(query + " ORDER BY id", args).fetchall()
    return [_candidate_row(row) for row in rows]


def get_candidate(db_path: str, candidate_id: int) -> dict:
    """Aday; yoksa KeyError."""
    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM research_candidates WHERE id = ?", (candidate_id,)).fetchone()
    if row is None:
        raise KeyError(f"Aday yok: {candidate_id}")
    return _candidate_row(row)


def set_final(db_path: str, candidate_id: int, final: dict) -> None:
    """Final sonucunu yazar; aday başına bir kez (ikincisi ValueError)."""
    with closing(_connect(db_path)) as conn:
        cursor = conn.execute(
            "UPDATE research_candidates SET final = ?, final_at = ? WHERE id = ? AND final IS NULL",
            (json.dumps(final, ensure_ascii=False), _now(), candidate_id))
        conn.commit()
        if cursor.rowcount == 0:
            raise ValueError("Final dönemi bu aday için zaten açıldı; her aday için bir kez açılır.")
