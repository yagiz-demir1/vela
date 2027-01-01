"""SQLite veritabanı üzerinde backtest sonuçlarını ve arayüz denemelerini saklama ve okuma işlemleri (G-026, G-032, G-035, G-039, G-052, G-055, G-057)."""

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from vela.validation.luck import Timing, pack_timing, unpack_timing


def _get_connection(db_path: str) -> sqlite3.Connection:
    """SQLite bağlantısı açar ve gerekirse runs ve trials tablolarını oluşturur veya eksik sütunları ekler."""
    conn = sqlite3.connect(db_path, timeout=30)  # yedek alınırken dosya saniyelerce kilitli kalır (G-1396)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT,
            ticker TEXT,
            grp TEXT,
            strategy TEXT,
            params TEXT,
            start TEXT,
            end TEXT,
            cost_bps REAL,
            period TEXT,
            total_return REAL,
            annual_return REAL,
            annual_volatility REAL,
            sharpe REAL,
            max_drawdown REAL,
            trades INTEGER,
            hit_rate REAL,
            bench_total_return REAL,
            bench_sharpe REAL,
            bench_max_drawdown REAL,
            n_days INTEGER,
            notes TEXT,
            error TEXT,
            sr_daily REAL,
            ret_skew REAL,
            ret_kurt REAL,
            ex_sr_daily REAL,
            ex_ret_skew REAL,
            ex_ret_kurt REAL,
            cash INTEGER,
            execution TEXT,
            borrow_bps REAL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS trials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT,
            ticker TEXT,
            strategy TEXT,
            params TEXT,
            start TEXT,
            end TEXT,
            period TEXT,
            source TEXT
        )
        """
    )
    # G-960: ekran testlerinin şans testine giren haftalık getirisi. `identity`: testin (kod, ayar, sembol…) özeti, `mark`:
    # getirinin özeti; ikisinden biri aynıysa yeni deneme değildir
    conn.execute("CREATE TABLE IF NOT EXISTS screen_timings (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT,"
                 " identity TEXT, mark TEXT, timing BLOB)")
    # G-2256: portföy testinde her kolun kodu ve ölçüldüğü semboller; sonucu geçmişe yazılmaz, çapraz test buradan bilir
    conn.execute("CREATE TABLE IF NOT EXISTS sleeve_symbols (code TEXT, symbols TEXT, UNIQUE (code, symbols))")
    # Eski veritabanlarında yeni sütunlar yoksa ekle (Migration)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(runs)")
    columns = [row[1] for row in cursor.fetchall()]
    
    for col_name, col_type in [
        ("sr_daily", "REAL"),
        ("ret_skew", "REAL"),
        ("ret_kurt", "REAL"),
        ("ex_sr_daily", "REAL"),
        ("ex_ret_skew", "REAL"),
        ("ex_ret_kurt", "REAL"),
        ("cash", "INTEGER"),
        ("execution", "TEXT"),
        ("borrow_bps", "REAL"),
    ]:
        if col_name not in columns:
            conn.execute(f"ALTER TABLE runs ADD COLUMN {col_name} {col_type}")

    conn.commit()
    return conn


def _to_sql_value(value):
    """NumPy sayılarını Python sayısına çevirir.

    sqlite3, np.int64 gibi değerleri sayı yerine ham bayt (BLOB) olarak yazar; bu yüzden önce çevrilir.
    """
    if isinstance(value, np.generic):
        return value.item()
    return value


def save_run(db_path: str, run: dict) -> int:
    """Backtest sonuç sözlüğünü SQLite veritabanına kaydeder ve yeni kaydın id'sini döndürür.

    Veritabanının klasörü yoksa oluşturulur.
    """
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    created_at = run.get("created_at")
    if not created_at:
        created_at = datetime.now(timezone.utc).isoformat()

    params = run.get("params", {})
    if isinstance(params, dict):
        params_str = json.dumps(params, ensure_ascii=False)
    else:
        params_str = str(params)

    columns = [
        "created_at",
        "ticker",
        "grp",
        "strategy",
        "params",
        "start",
        "end",
        "cost_bps",
        "period",
        "total_return",
        "annual_return",
        "annual_volatility",
        "sharpe",
        "max_drawdown",
        "trades",
        "hit_rate",
        "bench_total_return",
        "bench_sharpe",
        "bench_max_drawdown",
        "n_days",
        "notes",
        "error",
        "sr_daily",
        "ret_skew",
        "ret_kurt",
        "ex_sr_daily",
        "ex_ret_skew",
        "ex_ret_kurt",
        "cash",
        "execution",
        "borrow_bps",
    ]

    values = [
        created_at,
        run.get("ticker"),
        run.get("grp"),
        run.get("strategy"),
        params_str,
        run.get("start"),
        run.get("end"),
        run.get("cost_bps"),
        run.get("period"),
        run.get("total_return"),
        run.get("annual_return"),
        run.get("annual_volatility"),
        run.get("sharpe"),
        run.get("max_drawdown"),
        run.get("trades"),
        run.get("hit_rate"),
        run.get("bench_total_return"),
        run.get("bench_sharpe"),
        run.get("bench_max_drawdown"),
        run.get("n_days"),
        run.get("notes"),
        run.get("error"),
        run.get("sr_daily"),
        run.get("ret_skew"),
        run.get("ret_kurt"),
        run.get("ex_sr_daily"),
        run.get("ex_ret_skew"),
        run.get("ex_ret_kurt"),
        run.get("cash", 1),
        run.get("execution", "close"),
        run.get("borrow_bps", 0.0),
    ]

    placeholders = ", ".join(["?"] * len(columns))
    cols_str = ", ".join(columns)

    values = [_to_sql_value(v) for v in values]

    with closing(_get_connection(db_path)) as conn:
        cursor = conn.execute(
            f"INSERT INTO runs ({cols_str}) VALUES ({placeholders})",
            values,
        )
        conn.commit()
        return cursor.lastrowid


def load_runs(db_path: str) -> pd.DataFrame:
    """Veritabanındaki bütün runs kayıtlarını pandas DataFrame olarak döndürür.

    Dosya yoksa boş bir veritabanı oluşturmak yerine FileNotFoundError verir.
    """
    if not Path(db_path).exists():
        raise FileNotFoundError(f"Sonuç veritabanı bulunamadı: {db_path}")
    with closing(_get_connection(db_path)) as conn:
        return pd.read_sql_query("SELECT * FROM runs", conn)


def log_trial(db_path: str, trial: dict) -> int:
    """Arayüzde yapılan bir denemeyi trials tablosuna kaydeder ve ID döndürür (G-039)."""
    return log_trials(db_path, [trial])[0]


def log_trials(db_path: str, trials: list[dict]) -> list[int]:
    """Denemeleri tek işlemde kaydeder ve ID'lerini döndürür (toplu test, tarama: sembol başına ayrı kayıt onayı yok).

    Ya hepsi yazılır ya hiçbiri: bir satır yazılamazsa işlem geri alınır. Boş listede veritabanına dokunulmaz.
    """
    if not trials:
        return []
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    columns = ["created_at", "ticker", "strategy", "params", "start", "end", "period", "source"]
    placeholders = ", ".join(["?"] * len(columns))
    cols_str = ", ".join(columns)
    ids = []
    with closing(_get_connection(db_path)) as conn:
        try:
            for trial in trials:
                params = trial.get("params", {})
                values = [
                    trial.get("created_at") or datetime.now(timezone.utc).isoformat(),
                    trial.get("ticker"),
                    trial.get("strategy"),
                    json.dumps(params, ensure_ascii=False) if isinstance(params, dict) else str(params),
                    trial.get("start"),
                    trial.get("end"),
                    trial.get("period", "gelistirme"),
                    trial.get("source", "arayuz"),
                ]
                cursor = conn.execute(
                    f"INSERT INTO trials ({cols_str}) VALUES ({placeholders})",
                    [_to_sql_value(v) for v in values],
                )
                ids.append(cursor.lastrowid)
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
    return ids


def count_finalists(db_path: str) -> int:
    """Final dönemine giren strateji sayısı (G-2020): strateji testinde her aday bir kez girer; eski ekranların aynı sembol,
    ad ve ayarla yinelenen bakışları tek stratejidir."""
    if not Path(db_path).exists():
        return 0
    with closing(_get_connection(db_path)) as conn:
        return conn.execute("SELECT COUNT(DISTINCT CASE WHEN source = 'sinav' THEN CAST(id AS TEXT)"
                            " ELSE json_array(ticker, strategy, params) END) FROM trials WHERE period = 'final'").fetchone()[0]


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def save_screen_timing(db_path: str, identity: dict, timing: Timing) -> int:
    """Ekran testinin haftalık getirisini şans testi için saklar ve numarasını döndürür (G-960).

    Aynı getiri ikinci kez yazılmaz; aynı test (`identity`) düzeltilmiş fiyatla biraz farklı çıktıysa eskisinin yerine geçer."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    packed = pack_timing(timing)
    own, mark = _digest(json.dumps(identity, sort_keys=True, default=str).encode()), _digest(packed)
    now = datetime.now(timezone.utc).isoformat()
    with closing(_get_connection(db_path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")  # aynı anda biten iki test aynı satırı iki kez yazmasın
        if row := conn.execute("SELECT id FROM screen_timings WHERE mark = ?", (mark,)).fetchone():
            return row[0]
        if row := conn.execute("SELECT id FROM screen_timings WHERE identity = ?", (own,)).fetchone():
            conn.execute("UPDATE screen_timings SET created_at = ?, mark = ?, timing = ? WHERE id = ?", (now, mark, packed, row[0]))
            return row[0]
        return conn.execute("INSERT INTO screen_timings (created_at, identity, mark, timing) VALUES (?, ?, ?, ?)",
                            (now, own, mark, packed)).lastrowid


def screen_timings(db_path: str) -> list[tuple[int, Timing]]:
    """Şans testine giren ekran testleri: (numara, haftalık getiri)."""
    with closing(_get_connection(db_path)) as conn:
        rows = conn.execute("SELECT id, timing FROM screen_timings ORDER BY id").fetchall()
    return [(number, unpack_timing(packed)) for number, packed in rows]


def screen_timing_mark(db_path: str) -> tuple:
    """Kayıtlı ekran testlerinin imzası: yeni test eklenince ya da veritabanı yedekten değişince değişir."""
    with closing(_get_connection(db_path)) as conn:
        return tuple(conn.execute("SELECT COUNT(*), MAX(id), MIN(created_at), MAX(created_at) FROM screen_timings").fetchone())


def save_sleeve_symbols(db_path: str, sleeves: list[tuple[str, list[str]]]) -> None:
    """Portföy testinin kollarını (kod, semboller) saklar; aynısı ikinci kez yazılmaz."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with closing(_get_connection(db_path)) as conn, conn:
        conn.executemany("INSERT OR IGNORE INTO sleeve_symbols VALUES (?, ?)",
                         [(code, json.dumps(sorted(set(symbols)))) for code, symbols in sleeves])


def sleeve_symbols(db_path: str) -> list[tuple[str, list[str]]]:
    if not Path(db_path).is_file():
        return []
    with closing(_get_connection(db_path)) as conn:
        return [(code, json.loads(symbols)) for code, symbols in conn.execute("SELECT code, symbols FROM sleeve_symbols")]


UNCOUNTED_NOTE = "Bu test deneme sayısına eklenemedi: sonuç dosyası meşgul ya da yazılamıyor."


def log_screen_trials(db_path: str, trials: list[dict]) -> list[str]:
    """Biten testin denemelerini kaydeder; yazılamazsa sonucu düşürmez, sonuca eklenecek notu
    döndürür (yazıldıysa boş liste; G-1396).

    Final dönemi bunun dışındadır: sayılamayan bir bakış gösterilmez, hata olduğu gibi çıkar.
    """
    try:
        log_trials(db_path, trials)
    except (sqlite3.Error, OSError):
        if any(trial.get("period") == "final" for trial in trials):
            raise
        return [UNCOUNTED_NOTE]
    return []


def screen_trials(db_path: str, period: str) -> int | None:
    """Ekrandan yapılan deneme sayısı; dosya okunamıyorsa None (test sonucu yine gösterilir, G-1396)."""
    try:
        return count_trials(db_path, period, source="ekran")
    except (sqlite3.Error, OSError):
        return None


def count_trials(db_path: str, period: str, source: str | None = None) -> int:
    """Belirtilen dönem için trials tablosundaki deneme sayısını döndürür (G-039, G-055).

    source verilirse sadece o kaynağın denemeleri sayılır; verilmezse hepsi.
    """
    if not Path(db_path).exists():
        return 0
    with closing(_get_connection(db_path)) as conn:
        if source:
            cursor = conn.execute(
                "SELECT COUNT(*) FROM trials WHERE period = ? AND source = ?",
                (period, source),
            )
        else:
            cursor = conn.execute(
                "SELECT COUNT(*) FROM trials WHERE period = ?",
                (period,),
            )
        row = cursor.fetchone()
        return int(row[0]) if row else 0
