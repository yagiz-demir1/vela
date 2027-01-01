"""Sonuç geçmişi ve karşılaştırma modülü (G-113, G-120).

Ekrandan ve testlerden yapılan tekil, toplu veya tarama strateji testlerinin sonuçlarını SQLite üzerinde
saklar, listeler ve deflated Sharpe destekli karşılaştırma tabloları üretir.
G-1262: `origin` (testin hangi sonuçtan gönderildiği; kaydın anahtarı), `cross` (çapraz test özeti) ve `detail`
(eğriler, denetimler; sıkıştırılmış, yalnız `result_detail` okur) isteğe bağlıdır; deneme sayısını etkilemez.
G-2123: `data_version` ve `app_version` (`version.made_with`) kaydın hangi veri ve programla üretildiğidir; eski kayıtta boş.
G-120: `daily_stats(risk_free=…)` istatistikleri faizin üstündeki fazla getiriden hesaplar.
"""

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import zlib

import numpy as np
import pandas as pd

from vela.results.db import count_trials
from vela.validation.cross_symbol import beats
from vela.validation.dsr import expected_max_sharpe, probabilistic_sharpe


def _init_db(conn: sqlite3.Connection) -> None:
    """history tablosunu yoksa oluşturur."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            kind TEXT NOT NULL,
            strategy TEXT NOT NULL,
            target TEXT NOT NULL,
            period TEXT NOT NULL,
            cost_bps REAL NOT NULL,
            assumptions TEXT NOT NULL,
            params TEXT NOT NULL,
            metrics TEXT NOT NULL,
            benchmark TEXT NOT NULL,
            stats TEXT,
            start TEXT NOT NULL,
            end TEXT NOT NULL,
            code TEXT
        )
        """
    )
    conn.commit()


EXTRA_COLUMNS = (("origin", "TEXT"), ("cross_summary", "TEXT"), ("detail", "BLOB"),  # G-1262
                 ("data_version", "TEXT"), ("app_version", "TEXT"))  # G-2123: sonucu üreten veri paketi ve program


def _add_columns(conn: sqlite3.Connection) -> None:
    """Eski veritabanına sonradan eklenen sütunları ekler; aynı anda başka bağlantı eklediyse hata sayılmaz."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(history)")}
    for name, kind in EXTRA_COLUMNS:
        if name in columns:
            continue
        try:
            conn.execute(f"ALTER TABLE history ADD COLUMN {name} {kind}")
            conn.commit()
        except sqlite3.OperationalError as exc:
            if "duplicate column name" not in str(exc):
                raise


def record_result(db_path: str, entry: dict) -> int:
    """Bir backtest sonucunu history tablosuna kaydeder ve id döndürür."""
    required_fields = [
        "kind",
        "strategy",
        "target",
        "period",
        "cost_bps",
        "assumptions",
        "params",
        "metrics",
        "benchmark",
        "start",
        "end",
    ]
    for field in required_fields:
        if field not in entry:
            raise ValueError(f"Eksik zorunlu alan: {field}")

    kind = entry["kind"]
    if kind not in ("tek", "toplu", "tarama", "capraz"):
        raise ValueError(f"Geçersiz kind: {kind}")

    period = entry["period"]
    if period not in ("gelistirme", "final"):
        raise ValueError(f"Geçersiz period: {period}")

    strategy = entry["strategy"]
    if not isinstance(strategy, str) or not strategy.strip():
        raise ValueError("Geçersiz strategy: boş olamaz")

    target = entry["target"]
    if not isinstance(target, str) or not target.strip():
        raise ValueError("Geçersiz target: boş olamaz")

    cost_bps = entry["cost_bps"]
    if not isinstance(cost_bps, (int, float)) or cost_bps < 0:
        raise ValueError(f"Geçersiz cost_bps: {cost_bps} (negatif olamaz)")

    assumptions = entry["assumptions"]
    if not isinstance(assumptions, dict):
        raise ValueError("assumptions sözlük olmalıdır")

    params = entry["params"]
    if not isinstance(params, dict):
        raise ValueError("params sözlük olmalıdır")

    metrics = entry["metrics"]
    if not isinstance(metrics, dict):
        raise ValueError("metrics sözlük olmalıdır")
    for m_key in ("total_return", "sharpe", "max_drawdown", "trades"):
        if m_key not in metrics:
            raise ValueError(f"metrics içinde {m_key} alanı eksik")

    benchmark = entry["benchmark"]
    if not isinstance(benchmark, dict):
        raise ValueError("benchmark sözlük olmalıdır")
    for b_key in ("total_return", "sharpe", "max_drawdown"):
        if b_key not in benchmark:
            raise ValueError(f"benchmark içinde {b_key} alanı eksik")

    start = entry["start"]
    if not isinstance(start, str) or not start:
        raise ValueError("start alanı geçersiz")

    end = entry["end"]
    if not isinstance(end, str) or not end:
        raise ValueError("end alanı geçersiz")

    stats = entry.get("stats")
    if stats is not None and not isinstance(stats, dict):
        raise ValueError("stats sözlük veya None olmalıdır")

    code = entry.get("code")
    if code is not None and not isinstance(code, str):
        raise ValueError("code metin veya None olmalıdır")

    created_at = entry.get("created_at")
    if not created_at:
        created_at = datetime.now(timezone.utc).isoformat()

    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path, timeout=30)) as conn:
        _init_db(conn)
        _add_columns(conn)
        cross, detail = entry.get("cross"), entry.get("detail")
        cursor = conn.execute(
            """
            INSERT INTO history (
                created_at, kind, strategy, target, period, cost_bps,
                assumptions, params, metrics, benchmark, stats,
                start, end, code, origin, cross_summary, detail, data_version, app_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                kind,
                strategy,
                target,
                period,
                float(cost_bps),
                json.dumps(assumptions, ensure_ascii=False),
                json.dumps(params, ensure_ascii=False),
                json.dumps(metrics, ensure_ascii=False),
                json.dumps(benchmark, ensure_ascii=False),
                json.dumps(stats, ensure_ascii=False) if stats is not None else None,
                start,
                end,
                code,
                entry.get("origin"),
                json.dumps(cross, ensure_ascii=False) if cross is not None else None,
                zlib.compress(json.dumps(detail, ensure_ascii=False).encode()) if detail is not None else None,
                entry.get("data_version"),
                entry.get("app_version"),
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def _as_dict(row) -> dict:
    """`history` satırı (SELECT sırası: id … app_version) → sözlük; JSON sütunları açılır."""
    entry = {
        "id": row[0], "created_at": row[1], "kind": row[2], "strategy": row[3], "target": row[4], "period": row[5],
        "cost_bps": float(row[6]), "assumptions": json.loads(row[7]), "params": json.loads(row[8]),
        "metrics": json.loads(row[9]), "benchmark": json.loads(row[10]),
        "stats": json.loads(row[11]) if row[11] is not None else None, "start": row[12], "end": row[13],
    }
    if row[14] is not None:  # G-1262: isteğe bağlı alanlar yalnız doluysa döner (kayıt verildiği gibi okunur)
        entry["origin"] = row[14]
    if row[15] is not None:
        entry["cross"] = json.loads(row[15])
    for name, value in (("data_version", row[16]), ("app_version", row[17])):
        if value is not None:
            entry[name] = value
    return entry


def list_results(
    db_path: str,
    kind: str | None = None,
    strategy: str | None = None,
    target: str | None = None,
    limit: int = 200,
) -> list[dict]:
    """Veritabanındaki sonuç kayıtlarını en yeni önce listeler (code hariç)."""
    path = Path(db_path)
    if not path.is_file():
        return []

    with closing(sqlite3.connect(db_path, timeout=30)) as conn:
        cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='history'")
        if not cur.fetchone():
            return []
        _add_columns(conn)

        sql = """
            SELECT id, created_at, kind, strategy, target, period, cost_bps,
                   assumptions, params, metrics, benchmark, stats, start, end, origin, cross_summary, data_version, app_version
            FROM history
            WHERE 1=1
        """
        params = []
        if kind is not None:
            sql += " AND kind = ?"
            params.append(kind)
        if strategy is not None:
            sql += " AND strategy = ?"
            params.append(strategy)
        if target is not None:
            sql += " AND target = ?"
            params.append(target)

        sql += " ORDER BY created_at DESC, id DESC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        return [_as_dict(row) for row in conn.execute(sql, params).fetchall()]


def get_result(db_path: str, id: int) -> dict:
    """Belirtilen id'ye sahip kaydı code dahil tüm alanlarıyla döndürür."""
    path = Path(db_path)
    if not path.is_file():
        raise KeyError(f"Sonuç bulunamadı: id={id}")

    with closing(sqlite3.connect(db_path, timeout=30)) as conn:
        cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='history'")
        if not cur.fetchone():
            raise KeyError(f"Sonuç bulunamadı: id={id}")
        _add_columns(conn)

        sql = """
            SELECT id, created_at, kind, strategy, target, period, cost_bps,
                   assumptions, params, metrics, benchmark, stats, start, end, origin, cross_summary, data_version, app_version, code
            FROM history
            WHERE id = ?
        """
        row = conn.execute(sql, (id,)).fetchone()
        if not row:
            raise KeyError(f"Sonuç bulunamadı: id={id}")

        return {**_as_dict(row), "code": row[18]}


def codes(db_path: str, skip: str) -> list[tuple[int, str]]:
    """Kodu saklanan kayıtların (kimlik, kod) ikilileri; `skip` türündekiler hariç."""
    if not Path(db_path).is_file():
        return []
    with closing(sqlite3.connect(db_path, timeout=30)) as conn:
        _init_db(conn)
        return conn.execute("SELECT id, code FROM history WHERE code IS NOT NULL AND kind != ?", (skip,)).fetchall()


def result_detail(db_path: str, id: int) -> dict | None:
    """G-1262: kaydın ayrıntısı (eğriler, denetimler); ayrıntı saklanmadan önceki kayıtta None."""
    with closing(sqlite3.connect(db_path, timeout=30)) as conn:
        row = conn.execute("SELECT detail FROM history WHERE id = ?", (id,)).fetchone()
    return json.loads(zlib.decompress(row[0])) if row and row[0] is not None else None


def delete_result(db_path: str, id: int) -> None:
    """Belirtilen id'ye sahip kaydı siler; yoksa KeyError verir."""
    path = Path(db_path)
    if not path.is_file():
        raise KeyError(f"Sonuç bulunamadı: id={id}")

    with closing(sqlite3.connect(db_path, timeout=30)) as conn:
        cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='history'")
        if not cur.fetchone():
            raise KeyError(f"Sonuç bulunamadı: id={id}")

        cursor = conn.execute("DELETE FROM history WHERE id = ?", (id,))
        if cursor.rowcount == 0:
            raise KeyError(f"Sonuç bulunamadı: id={id}")
        conn.commit()


def daily_stats(equity: pd.Series, risk_free: pd.Series | None = None) -> dict | None:
    """Sermaye eğrisinin günlük getirilerinden getiri istatistiklerini hesaplar.

    30 günden az getiri ya da standart sapma 0 ise None döner.
    """
    if equity is None or len(equity) < 2:
        return None
    returns = equity.pct_change().dropna()
    if len(returns) < 30:
        return None
        
    if risk_free is not None:
        if not risk_free.index.equals(equity.index):
            raise ValueError("risk_free getirinin bütün günlerini kapsamıyor")
        if risk_free.isna().any():
            raise ValueError("risk_free NaN içeriyor")
        # basic.sharpe ile tutarlı olarak fazla getiri paydadaki nominal std ile ölçeklenir.
        excess = returns - risk_free.reindex(returns.index)
    else:
        excess = returns

    std = float(returns.std())
    if std <= 0 or np.isnan(std) or std < 1e-12:
        return None
    
    sr_daily = float(excess.mean() / std)
    skew = float(excess.skew())
    kurt = float(excess.kurt() + 3.0)
    n_days = int(len(excess))
    return {
        "sr_daily": sr_daily,
        "skew": skew,
        "kurt": kurt,
        "n_days": n_days,
    }


def comparison(db_path: str, ids: list[int]) -> list[dict]:
    """Verilen id'lerdeki sonuçları aynı sırada, deflated Sharpe ve al-tut karşılaştırmasıyla döndürür."""
    path = Path(db_path)
    if not path.is_file():
        raise KeyError("Veritabanı dosyası bulunamadı")

    records = {}
    for rid in ids:
        records[rid] = get_result(db_path, rid)

    periods = {r["period"] for r in records.values()}
    period_stats = {}
    period_n_trials = {}

    with closing(sqlite3.connect(db_path, timeout=30)) as conn:
        for p in periods:
            cur = conn.execute("SELECT COUNT(*) FROM history WHERE period = ?", (p,))
            hist_count = cur.fetchone()[0]
            trial_cnt = count_trials(db_path, p)
            period_n_trials[p] = max(trial_cnt, hist_count)

            cur = conn.execute("SELECT stats FROM history WHERE period = ? AND stats IS NOT NULL", (p,))
            rows = cur.fetchall()
            sr_list = []
            for (s_json,) in rows:
                if s_json:
                    data = json.loads(s_json)
                    if "sr_daily" in data and data["sr_daily"] is not None:
                        sr_list.append(float(data["sr_daily"]))
            period_stats[p] = sr_list

    out = []
    for rid in ids:
        rec = records[rid]
        p = rec["period"]
        n_trials = period_n_trials[p]

        tot_ret = rec["metrics"].get("total_return")
        b_tot_ret = rec["benchmark"].get("total_return")
        shr = rec["metrics"].get("sharpe")
        b_shr = rec["benchmark"].get("sharpe")

        excess_ret = (tot_ret - b_tot_ret) if (tot_ret is not None and b_tot_ret is not None) else None
        beat = beats(shr, b_shr)

        dsr = None
        stats = rec.get("stats")
        if stats is not None:
            sr_list = period_stats[p]
            if len(sr_list) >= 2:
                var_sr = float(np.var(sr_list, ddof=1))
                threshold = expected_max_sharpe(n_trials, var_sr)
                dsr = float(probabilistic_sharpe(
                    stats["sr_daily"],
                    threshold,
                    stats["n_days"],
                    stats["skew"],
                    stats["kurt"],
                ))

        row_dict = {
            "id": rec["id"],
            "created_at": rec["created_at"],
            "kind": rec["kind"],
            "strategy": rec["strategy"],
            "target": rec["target"],
            "period": rec["period"],
            "params": rec["params"],
            "cost_bps": rec["cost_bps"],
            "assumptions": rec["assumptions"],
            "start": rec["start"],
            "end": rec["end"],
            "total_return": tot_ret,
            "sharpe": shr,
            "max_drawdown": rec["metrics"].get("max_drawdown"),
            "trades": rec["metrics"].get("trades"),
            "bench_total_return": b_tot_ret,
            "bench_sharpe": b_shr,
            "excess_return": excess_ret,
            "beat": beat,
            "deflated_sharpe": dsr,
            "n_trials": n_trials,
        }
        out.append(row_dict)

    return out
