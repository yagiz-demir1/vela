"""Araştırma oturumları ve adayları (G-097): sonuç veritabanında iki tablo.

- `research_sessions`: istek, evren, bütçe, maliyet, durum (`calisiyor`, `bitti`, `durduruldu`, `hata`), mesaj,
  model istekleri ve tahmini maliyet (`usage`, G-808).
- `research_candidates`: oturumdaki her aday: ad, kod, hata ya da değerlendirme sonucu (JSON), final sonucu (bir kez).
  Sermaye eğrileri sonucun %90'ını tutar: ayrı sütunda sıkıştırılmış durur (`curves`, G-906), okununca sonuca eklenir.
  `timing`: şans testinin haftalık getirisi (G-885); boş = ölçülemez, NULL = henüz hesaplanmadı (eski aday).
"""

import json
import sqlite3
import zlib
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from vela.validation.cross_symbol import beats
from vela.validation.luck import Timing, pack_timing, timing_returns, unpack_timing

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
# usage (G-808: model istekleri ve tahmini maliyet, JSON),
# former (G-1032: endeks listesinin teste giren eski üyeleri, JSON; NULL: üyelik kuralı uygulanmamış oturum),
# start_date (G-1037: seçilen başlangıç günü; NULL: verinin ilk gününden),
# origin (G-1262: oturum Sonuç geçmişindeki bir kayıttan gönderildiyse o kaydın anahtarı),
# timeframe (G-1710: koşulların hesaplandığı mum; NULL: günlük),
# data_version, app_version (G-2123: oturumu üreten veri paketi ve program; NULL: eski oturum, bilinmiyor).
COLUMNS = {"research_sessions": (("assumptions", "TEXT"), ("source", "TEXT DEFAULT 'gemini'"), ("usage", "TEXT"),
                                 ("former", "TEXT"), ("start_date", "TEXT"), ("origin", "TEXT"),
                                 ("timeframe", "TEXT"), ("data_version", "TEXT"), ("app_version", "TEXT")),
           "research_candidates": (("curves", "BLOB"), ("timing", "BLOB"))}  # G-906, G-885
PACE_SAMPLE = 50  # hız son bu kadar kombinasyondan ölçülür
MIN_PACE_SAMPLE = 5  # önceki aramanın hızı en az bu kadar kombinasyonla kullanılır


def add_column(conn: sqlite3.Connection, name: str, kind: str, table: str = "research_sessions") -> None:
    """Sütunu ekler. Aynı anda açılan iki bağlantı ikisi de eksik görüp eklemeye çalışabilir (19.12, GitHub'da
    "duplicate column name" ile 500): öteki eklediyse hata yok sayılır."""
    try:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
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
    for table, wanted in COLUMNS.items():
        columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, kind in wanted:
            if name not in columns:
                add_column(conn, name, kind, table)
    return conn


def create_session(db_path: str, request: str, universe: list[str], universe_name: str, budget: int,
                   cost_bps: float, assumptions: dict | None = None, source: str = "gemini",
                   former: list[str] | None = None, start_date: str | None = None, origin: str | None = None,
                   timeframe: str | None = None, data_version: str | None = None, app_version: str | None = None) -> int:
    """Yeni oturum (`calisiyor`) ve id'si. `assumptions`: test varsayımları (G-123); None = eski hesap.
    `source`: aday kaynağı (G-809): "gemini" ya da "sablon". `former`: endeks listesinin eski üyeleri
    (G-1032); `universe` bugünkü üyeler olarak kalır. `start_date`: ölçümün başladığı gün (G-1037)."""
    with closing(_connect(db_path)) as conn:
        cursor = conn.execute(
            "INSERT INTO research_sessions (created_at, request, universe, universe_name, budget, cost_bps, status,"
            " message, assumptions, source, former, start_date, origin, timeframe, data_version, app_version)"
            " VALUES (?, ?, ?, ?, ?, ?, 'calisiyor', '', ?, ?, ?, ?, ?, ?, ?, ?)",
            (_now(), request, json.dumps(universe, ensure_ascii=False), universe_name, int(budget), float(cost_bps),
             json.dumps(assumptions) if assumptions is not None else None, source,
             json.dumps(former) if former is not None else None, start_date, origin, timeframe,
             data_version, app_version))
        conn.commit()
        return cursor.lastrowid


def update_session(db_path: str, session_id: int, status: str, message: str = "") -> None:
    finished = None if status == "calisiyor" else _now()
    with closing(_connect(db_path)) as conn:
        conn.execute("UPDATE research_sessions SET status = ?, message = ?, finished_at = ? WHERE id = ?",
                     (status, message, finished, session_id))
        conn.commit()


def note_data(db_path: str, session_id: int, version: str) -> None:
    """G-2123: ölçüm biterkenki veri sürümü; oturumun son yazılanından farklıysa arkasına eklenir ("<ilk> → <son>")."""
    with closing(_connect(db_path)) as conn:
        conn.execute("UPDATE research_sessions SET data_version = data_version || ' → ' || ?1 WHERE id = ?2"
                     " AND substr(data_version, -length(?1)) != ?1", (version, session_id))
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
    data["former"] = json.loads(data["former"]) if data.get("former") else None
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
    """En yeni oturumlar önce; strateji testinin ("sinav", G-2020) kendi ölçümleri listede yer almaz."""
    with closing(_connect(db_path)) as conn:
        rows = conn.execute("SELECT * FROM research_sessions WHERE source IS NOT 'sinav' ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_session_row(row) for row in rows]


def tried_codes(db_path: str, universe: list[str], source: str, former: list[str] | None = None,
                since: str | None = None, start_date: str | None = None,
                same_conditions: Callable[[float, dict | None], bool] | None = None,
                own_interest: bool = False, timeframe: str | None = None,
                corrected: Callable[[dict], bool] | None = None) -> set[str]:
    """G-809: aynı evrende (aynı semboller) bu kaynaktan önceki oturumlarda denenmiş kodlar. Üyelik kuralı olmadan
    yapılan deneme (`former` yok) kuralla yapılanın yerine geçmez (G-1032). `since` (G-1033): verisi bu günden sonra
    başlayan deneme de sayılmaz (eski yıllar o zaman yoktu). `start_date` (G-1037): sadece aynı başlangıç gününün denemeleri.
    `same_conditions(maliyet, varsayımlar)` (G-1404): sadece aynı koşulda ölçülenler; hatayla biten aday o zaman denenmiş
    sayılmaz. `own_interest`: farklı para birimli evrende faizli ölçüm; G-1400'den önceki hesap (`symbols_cash` alanı yok)
    listenin sırasına bağlıydı, denenmiş sayılmaz. `timeframe` (G-1710): sadece aynı mum boyunun denemeleri.
    `corrected(satır)` (G-2124): verisi sonradan düzelen deneme, denenmiş sayılmaz."""
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT c.code, c.error, c.created_at, s.cost_bps, s.assumptions, s.data_version, s.app_version,"
            " json_extract(c.result, '$.first_date') AS start, json_extract(c.result, '$.last_date') AS end,"
            " json_extract(c.result, '$.details.symbols_cash') AS symbols_cash FROM research_candidates c JOIN research_sessions s ON s.id = c.session_id"
            " WHERE s.source = ? AND s.universe = ? AND (s.former IS NULL) = ?"
            " AND s.start_date IS ? AND s.timeframe IS ? AND (? IS NULL OR c.result IS NULL"
            " OR coalesce(json_extract(c.result, '$.warm_from'), json_extract(c.result, '$.first_date')) <= ?)",
            (source, json.dumps(universe, ensure_ascii=False), former is None, start_date, timeframe, since,
             since)).fetchall()
    if corrected is not None:
        rows = [row for row in rows if not corrected(dict(row))]
    if same_conditions is None:
        return {row["code"] for row in rows}
    return {row["code"] for row in rows if row["error"] is None
            and not (own_interest and row["symbols_cash"] is None) and same_conditions(
        row["cost_bps"], json.loads(row["assumptions"]) if row["assumptions"] else None)}


def measured_codes(db_path: str) -> list[tuple[int, str]]:
    """Sonucu olan adayların (oturum, kod) ikilileri; hatayla bitenler ölçülmemiştir. Parametre aramasının adayları yalnız
    ayar değerinde ayrılır: oturumdan bir kod yeter."""
    with closing(_connect(db_path)) as conn:
        return [tuple(row) for row in conn.execute(
            "SELECT c.session_id, c.code FROM research_candidates c JOIN research_sessions s ON s.id = c.session_id"
            " WHERE c.result IS NOT NULL GROUP BY c.session_id, CASE WHEN s.source = 'parametre' THEN 0 ELSE c.id END")]


def add_candidate(db_path: str, session_id: int, name: str | None, code: str, error: str | None = None,
                  result: dict | None = None) -> int:
    curves = timing = None
    if result and "curves" in result:
        cash = result["curves"].get("cash_equity")  # sadece şans testi için; saklanan eğrilere girmez
        result = {**result, "curves": {key: value for key, value in result["curves"].items() if key != "cash_equity"}}
        timing = pack_timing(timing_returns(result["curves"]["equity"], result["curves"]["benchmark_equity"], cash))
        packed = result["curves"]
        if trades := (result.get("details") or {}).get("trade_list"):  # G-1820: en uzun bölüm eğrilerle sıkışık saklanır
            packed = {**packed, "trade_list": trades}
            result["details"] = {key: value for key, value in result["details"].items() if key != "trade_list"}
        curves = zlib.compress(json.dumps(packed).encode())
        result = {key: value for key, value in result.items() if key != "curves"}
    with closing(_connect(db_path)) as conn:
        cursor = conn.execute(
            "INSERT INTO research_candidates (session_id, created_at, name, code, error, result, curves, timing)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, _now(), name, code, error, json.dumps(result, ensure_ascii=False) if result else None, curves,
             timing))
        conn.commit()
        return cursor.lastrowid


def _counted(windows: list[dict]) -> list[dict]:
    """G-1366: "al-tut'tan iyi" okunurken yeniden sayılır; eski kayıtlarda eşit yıllar hesap artığıyla kazanç yazılmıştı."""
    return [{**window, "beat": beats(window["strategy"], window["benchmark"])} if "strategy" in window else window
            for window in windows]


def _candidate_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    data.pop("timing", None)
    data["result"] = json.loads(data["result"]) if data["result"] else None
    for part in (data["result"], (data["result"] or {}).get("alt")):
        if part and "windows" in part:
            part["windows"] = _counted(part["windows"])
    data["final"] = json.loads(data["final"]) if data["final"] else None
    curves = data.pop("curves", None)
    if curves is not None and data["result"] is not None:
        data["result"]["curves"] = json.loads(zlib.decompress(curves))
        if trades := data["result"]["curves"].pop("trade_list", None):
            data["result"]["details"]["trade_list"] = trades
    return data


def list_candidates(db_path: str, session_id: int | None = None) -> list[dict]:
    """Oturumun adayları (eklenme sırasıyla); session_id verilmezse bütün oturumların adayları."""
    query, args = "SELECT * FROM research_candidates", ()
    if session_id is not None:
        query, args = query + " WHERE session_id = ?", (session_id,)
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(query + " ORDER BY id", args).fetchall()
    candidates = [_candidate_row(row) for row in rows]
    for candidate in candidates:  # sayfa bu cevabı arama sürerken sık okur: işlem listesi yalnız `get_candidate`'te (G-1820)
        ((candidate["result"] or {}).get("details") or {}).pop("trade_list", None)
    return candidates


def brief_candidates(db_path: str, session_id: int) -> list[dict]:
    """G-906: `list_candidates`'in özeti (eğriler, yıllar, pencere ayrıntıları okunmaz): sonuçta sadece tabloda ve
    kararda kullanılanlar; `partial: True`. Tam sonuç `get_candidate` ile tek tek okunur."""
    keys = ("metrics", "benchmark", "stats", "windows", "lookahead", "alt")
    columns = ", ".join(f"json_extract(result, '$.{key}') AS {key}" for key in keys)
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(f"SELECT id, session_id, created_at, name, code, error, final, final_at,"
                            f" result IS NOT NULL AS has_result, json_extract(result, '$.first_date') AS first_date,"
                            f" json_extract(result, '$.last_date') AS last_date, json_extract(result, '$.warm_from') AS warm_from,"
                            f" json_extract(result, '$.missing') AS missing, {columns}"
                            f" FROM research_candidates WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()

    def only_beats(part: dict) -> dict:
        return {**part, "windows": [{"beat": window["beat"]} for window in _counted(part["windows"])]}

    candidates = []
    for row in rows:
        data = {key: row[key] for key in ("id", "session_id", "created_at", "name", "code", "error", "final_at")}
        data["final"] = json.loads(row["final"]) if row["final"] else None
        result = None
        if row["has_result"]:
            result = only_beats({key: json.loads(row[key]) for key in keys if row[key] is not None})
            if result.get("alt"):
                result["alt"] = only_beats(result["alt"])
            result.update(partial=True, first_date=row["first_date"], last_date=row["last_date"])  # G-1033: sayfadaki dönemin başı
            if row["warm_from"]:  # G-1037: ısınma verisinin ilk günü ("Eksik veri" uyarısı)
                result["warm_from"] = row["warm_from"]
            if row["missing"]:  # G-1161
                result["missing"] = json.loads(row["missing"])
        candidates.append({**data, "result": result})
    return candidates


def promising(metrics: dict, benchmark: dict, lookahead: str | None = None) -> bool:
    """G-1200: "umut veren" deneme: al-tut'u riske göre geçer (Sharpe'ı daha yüksek), en az `MIN_BEST_TRADES` işlemi var
    ve geleceğe bakmıyor. Gerisi listede "zayıf" sayılır ve varsayılan olarak gizlenir (kayıt silinmez). Şans testinin
    kararı değildir: o bütün denemelerle birlikte atölyede hesaplanır."""
    ours, hold = metrics.get("sharpe"), benchmark.get("sharpe")
    peeks = bool(json.loads(lookahead)) if lookahead else False
    return (beats(ours, hold)
            and (metrics.get("trades") or 0) >= MIN_BEST_TRADES and not peeks)


HISTORY_SELECT = (
    "SELECT c.id, c.session_id, c.created_at, c.name, json_extract(c.result, '$.metrics') AS metrics,"
    " json_extract(c.result, '$.benchmark') AS benchmark, json_extract(c.result, '$.first_date') AS first_date,"
    " json_extract(c.result, '$.last_date') AS last_date, json_extract(c.result, '$.lookahead') AS lookahead, s.source, s.universe, s.universe_name, s.cost_bps,"
    " s.assumptions, s.origin, s.timeframe, s.data_version, s.app_version FROM research_candidates c JOIN research_sessions s ON s.id = c.session_id"
    " WHERE c.result IS NOT NULL AND ")
MIN_BEST_TRADES = 3  # `param_map.MIN_TRADES` ile aynı: daha az işlemli ayar "en iyi" seçilmez (başkası varsa)


def history_rows(db_path: str, limit: int = 5000) -> list[dict]:
    """G-1190: atölye denemeleri Sonuç geçmişi satırı biçiminde (en yeni önce); kopyalanmaz, okurken kurulur.
    Parametre aramasında oturum başına tek satır: yeterli işlemi olanlardan Sharpe'ı en yüksek ayar (`count`: sonuç
    veren ayar sayısı). Aramanın bütün ayarlarının sonucu açılmaz; sıralama için sadece Sharpe ve işlem sayısı okunur."""
    if not Path(db_path).is_file():
        return []
    with closing(_connect(db_path)) as conn:
        scores = conn.execute(
            "SELECT c.id, c.session_id, json_extract(c.result, '$.metrics.sharpe') AS sharpe,"
            " json_extract(c.result, '$.metrics.trades') AS trades FROM research_candidates c"
            " JOIN research_sessions s ON s.id = c.session_id WHERE c.result IS NOT NULL AND s.source = 'parametre'"
            " ORDER BY c.id").fetchall()
        best, counts = {}, {}
        for score in scores:
            rank = ((score["trades"] or 0) >= MIN_BEST_TRADES,
                    float("-inf") if score["sharpe"] is None else score["sharpe"])
            counts[score["session_id"]] = counts.get(score["session_id"], 0) + 1
            if score["session_id"] not in best or rank > best[score["session_id"]][0]:
                best[score["session_id"]] = (rank, score["id"])
        chosen = sorted((picked for _, picked in best.values()), reverse=True)[:limit]
        # Umut verenler zayıfların arkasında kaybolmasın: sınır ikisine ayrı uygulanır (önce hafif okuma, sonra seçilenler).
        light = conn.execute(
            "SELECT c.id, json_extract(c.result, '$.metrics.sharpe') AS sharpe,"
            " json_extract(c.result, '$.metrics.trades') AS trades,"
            " json_extract(c.result, '$.benchmark.sharpe') AS hold, json_extract(c.result, '$.lookahead') AS lookahead"
            " FROM research_candidates c JOIN research_sessions s ON s.id = c.session_id"
            " WHERE c.result IS NOT NULL AND s.source NOT IN ('parametre', 'sinav') ORDER BY c.id DESC").fetchall()
        good = [row["id"] for row in light if promising({"sharpe": row["sharpe"], "trades": row["trades"]},
                                                          {"sharpe": row["hold"]}, row["lookahead"])]
        weak = sorted(set(row["id"] for row in light) - set(good), reverse=True)
        wanted = sorted(chosen + good[:limit] + weak[:limit], reverse=True)
        found = []
        for start in range(0, len(wanted), 500):
            part = wanted[start:start + 500]
            found += conn.execute(HISTORY_SELECT + f"c.id IN ({', '.join('?' * len(part))})", part).fetchall()
    rows = []
    for item in sorted(found, key=lambda item: item["id"], reverse=True):
        symbols = json.loads(item["universe"] or "[]")
        search = item["source"] == "parametre"
        rows.append({
            "id": f"atolye-{item['id']}", "created_at": item["created_at"], "kind": "parametre" if search else "atolye",
            "strategy": item["name"] or "Adsız", "target": item["universe_name"] or ", ".join(symbols[:3]) or "–",
            "period": "gelistirme", "cost_bps": float(item["cost_bps"] or 0.0),
            "assumptions": {**(json.loads(item["assumptions"]) if item["assumptions"] else {}),
                            **({"timeframe": item["timeframe"]} if item["timeframe"] else {})}, "params": {},
            "metrics": json.loads(item["metrics"] or "{}"), "benchmark": json.loads(item["benchmark"] or "{}"),
            "stats": None, "start": item["first_date"], "end": item["last_date"], "session_id": item["session_id"],
            "candidate_id": item["id"], "origin": item["origin"], "symbols": symbols, "count": counts[item["session_id"]] if search else 1})
        rows[-1].update({name: item[name] for name in ("data_version", "app_version") if item[name]})
        rows[-1]["promising"] = promising(rows[-1]["metrics"], rows[-1]["benchmark"], item["lookahead"])
    return rows


BACKUP_SUFFIX = ".yedek-g1200"  # sıkıştırmadan önceki veritabanı kopyası (aynı klasörde)
WARN_BYTES = 500 * 1024 * 1024  # kayıt dosyası bunu geçince Sonuç geçmişi uyarır; hiçbir şey kendiliğinden silinmez


OLD_CURVES = "curves IS NULL AND result IS NOT NULL AND json_type(result, '$.curves') IS NOT NULL"


def backup_files(db_path: str) -> list[Path]:
    """Sıkıştırmadan önce alınmış veritabanı kopyaları (kullanıcı silebilir; yer hesabına girer)."""
    path = Path(db_path)
    return sorted(path.parent.glob(path.name + BACKUP_SUFFIX + "*")) if path.parent.is_dir() else []


def _covered(backup: Path, ids: list[int]) -> bool:
    """Bu kopya, şimdi değişecek adayların eski hâlini tutuyor mu (geri yüklenmiş başka bir veritabanının kopyası değil)."""
    try:
        with closing(sqlite3.connect(f"file:{backup}?mode=ro", uri=True)) as conn:
            have = {row[0] for row in conn.execute(f"SELECT id FROM research_candidates WHERE {OLD_CURVES}")}
    except sqlite3.Error:
        return False
    return set(ids) <= have


def compress_old(db_path: str) -> dict:
    """G-1200: G-906'dan önceki adayların sermaye eğrileri sonucun içinde sıkıştırılmamış duruyor (aday başına ~150 KB);
    bugünkü biçime (`curves` sütunu, zlib) geçirilir. Kayıpsız ve güvenli:

    - iş varsa önce veritabanının kopyası alınır (`BACKUP_SUFFIX`); değişecek adayların eski hâlini tutan bir kopya
      zaten varsa yenisi alınmaz (yarıda kalan iş ilk kopyayla sürer), tutmuyorsa (geri yüklenmiş eski veritabanı)
      numaralı yeni bir kopya alınır,
    - her aday sıkıştırılıp geri açılır ve okunan sonuç eskisiyle birebir karşılaştırılır; farklıysa aday olduğu gibi kalır,
    - her aday ayrı işlemdir: yarıda kesilirse kalanlar sonraki açılışta sürer.

    Sonunda dosya küçültülür (`VACUUM`, birkaç saniye kilitler; `history` ve bu modülün bağlantıları 30 sn bekler).
    Döner: `{"moved", "kept", "left"}` (geçen, farklı ya da okunamaz çıktığı için bırakılan, hâlâ eski biçimdeki aday)."""
    if not Path(db_path).is_file():
        return {"moved": 0, "kept": 0, "left": 0}
    with closing(_connect(db_path)) as conn:
        ids = [row["id"] for row in conn.execute(f"SELECT id FROM research_candidates WHERE {OLD_CURVES} ORDER BY id")]
        if not ids:
            return {"moved": 0, "kept": 0, "left": 0}
        copies = backup_files(db_path)
        for leftover in [copy for copy in copies if copy.name.endswith(".yarim")]:
            leftover.unlink()  # önceki açılışta yarım kalan kopya
        copies = [copy for copy in copies if not copy.name.endswith(".yarim")]
        if not any(_covered(copy, ids) for copy in copies):
            backup = Path(db_path + BACKUP_SUFFIX + (f"-{len(copies) + 1}" if copies else ""))
            partial = Path(str(backup) + ".yarim")
            with closing(sqlite3.connect(partial)) as copy:
                conn.backup(copy)
            partial.replace(backup)  # yarım kalan kopya yedek sayılmaz
        moved = kept = 0
        for candidate_id in ids:
            row = conn.execute(f"SELECT result FROM research_candidates WHERE id = ? AND {OLD_CURVES}",
                               (candidate_id,)).fetchone()
            if row is None:
                continue
            try:
                before = json.loads(row["result"])
                packed = zlib.compress(json.dumps(before["curves"]).encode())
                slim = json.dumps({key: value for key, value in before.items() if key != "curves"}, ensure_ascii=False)
                after = {**json.loads(slim), "curves": json.loads(zlib.decompress(packed))}
                same = json.dumps(after, sort_keys=True) == json.dumps(before, sort_keys=True)
            except (ValueError, TypeError, KeyError, zlib.error):
                same = False
            if not same:
                kept += 1
                continue
            conn.execute(f"UPDATE research_candidates SET result = ?, curves = ? WHERE id = ? AND {OLD_CURVES}",
                         (slim, packed, candidate_id))
            conn.commit()
            moved += 1
        left = conn.execute(f"SELECT COUNT(*) FROM research_candidates WHERE {OLD_CURVES}").fetchone()[0]
        if moved:
            try:  # boşalan yer dosyadan düşer; o an başka bir bağlantı yazıyorsa atlanır (yer yeni kayıtlara kalır)
                conn.execute("VACUUM")
            except sqlite3.OperationalError:
                pass
    return {"moved": moved, "kept": kept, "left": left}


def trial_count(db_path: str) -> int:
    """Bütün oturumlarda değerlendirilmiş (hata vermemiş) aday sayısı."""
    with closing(_connect(db_path)) as conn:
        return conn.execute("SELECT COUNT(*) FROM research_candidates WHERE result IS NOT NULL").fetchone()[0]


def missing_timing(db_path: str) -> list[int]:
    """Şans testinin haftalık getirisi henüz hesaplanmamış adaylar (G-885'ten önce eklenenler)."""
    with closing(_connect(db_path)) as conn:
        rows = conn.execute("SELECT id FROM research_candidates WHERE result IS NOT NULL AND timing IS NULL"
                            " ORDER BY id").fetchall()
    return [row["id"] for row in rows]


def set_timing(db_path: str, candidate_id: int, timing: Timing | None) -> None:
    with closing(_connect(db_path)) as conn:
        conn.execute("UPDATE research_candidates SET timing = ? WHERE id = ?", (pack_timing(timing), candidate_id))
        conn.commit()


def timing_mark(db_path: str) -> tuple:
    """Ölçülebilen adayların imzası: aday eklenince (ya da veritabanı yedekten değişince) değişir."""
    with closing(_connect(db_path)) as conn:
        return tuple(conn.execute("SELECT COUNT(*), MAX(id), MIN(created_at), MAX(created_at), SUM(LENGTH(timing))"
                                  " FROM research_candidates WHERE LENGTH(timing) > 0").fetchone())


def timings(db_path: str) -> list[tuple[int, Timing]]:
    """Ölçülebilen bütün adaylar: (id, haftalık getiri)."""
    with closing(_connect(db_path)) as conn:
        rows = conn.execute("SELECT id, timing FROM research_candidates WHERE LENGTH(timing) > 0 ORDER BY id").fetchall()
    return [(row["id"], unpack_timing(row["timing"])) for row in rows]


def progress(db_path: str, session_id: int) -> dict:
    """G-906: `{done, total, seconds_left}`: denenen aday, bütçe ve kalan süre (son kombinasyonların hızıyla; ölçecek
    en az iki kombinasyon yoksa None). Sonuçlar okunmaz: sık sorulabilir."""
    with closing(_connect(db_path)) as conn:
        total = conn.execute("SELECT budget FROM research_sessions WHERE id = ?", (session_id,)).fetchone()["budget"]
        done, pace = _pace(conn, session_id)
    return {"done": done, "total": total, "seconds_left": None if pace is None else max(total - done, 0) * pace}


def _pace(conn: sqlite3.Connection, session_id: int) -> tuple[int, float | None]:
    """(aday sayısı, son `PACE_SAMPLE` adayda aday başına saniye)."""
    done = conn.execute("SELECT COUNT(*) FROM research_candidates WHERE session_id = ?", (session_id,)).fetchone()[0]
    times = [datetime.fromisoformat(row["created_at"]) for row in conn.execute(
        "SELECT created_at FROM research_candidates WHERE session_id = ? ORDER BY id DESC LIMIT ?",
        (session_id, PACE_SAMPLE))]
    return done, (times[0] - times[-1]).total_seconds() / (len(times) - 1) if len(times) > 1 else None


def last_pace(db_path: str, source: str) -> dict | None:
    """Bu bilgisayarda `source` kaynağının son yeterli oturumunun hızı: `{seconds, symbols}`; yoksa None."""
    with closing(_connect(db_path)) as conn:
        for row in conn.execute("SELECT id, universe, former FROM research_sessions WHERE source = ? ORDER BY id DESC LIMIT 20",
                                (source,)).fetchall():
            done, pace = _pace(conn, row["id"])
            if done >= MIN_PACE_SAMPLE and pace:
                return {"seconds": pace, "symbols": len(json.loads(row["universe"] or "[]")) + len(json.loads(row["former"] or "[]"))}
    return None


def last_activity(db_path: str, session_id: int) -> datetime:
    """Oturumun son adayının (yoksa başlangıcının) zamanı."""
    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT COALESCE((SELECT MAX(created_at) FROM research_candidates WHERE session_id = s.id),"
                           " s.created_at) AS moment FROM research_sessions s WHERE s.id = ?", (session_id,)).fetchone()
    return datetime.fromisoformat(row["moment"])


def get_candidate(db_path: str, candidate_id: int) -> dict:
    """Aday; yoksa KeyError."""
    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM research_candidates WHERE id = ?", (candidate_id,)).fetchone()
    if row is None:
        raise KeyError(f"Aday yok: {candidate_id}")
    return _candidate_row(row)


def final_candidates(db_path: str) -> list[dict]:
    """Final dönemi açılmış adaylar: `{id, code, session_id}` (G-2020: aynı strateji ikinci kez açmasın)."""
    with closing(_connect(db_path)) as conn:
        return [dict(row) for row in conn.execute(
            "SELECT id, code, session_id FROM research_candidates WHERE final IS NOT NULL ORDER BY id")]


def set_final(db_path: str, candidate_id: int, final: dict) -> None:
    """Final sonucunu yazar; aday başına bir kez (ikincisi ValueError)."""
    with closing(_connect(db_path)) as conn:
        cursor = conn.execute(
            "UPDATE research_candidates SET final = ?, final_at = ? WHERE id = ? AND final IS NULL",
            (json.dumps(final, ensure_ascii=False), _now(), candidate_id))
        conn.commit()
        if cursor.rowcount == 0:
            raise ValueError("Final dönemi bu aday için zaten açıldı; her aday için bir kez açılır.")
