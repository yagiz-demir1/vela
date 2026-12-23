"""Fiyat verisi indirme ve yerel önbellek katmanı (G-010, G-046)."""

import json
import threading
import math
import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from vela.data import market_close, pack_sync, yahoo_errors
from vela.data.filenames import safe_stem


REQUIRED_COLUMNS = ["open", "high", "low", "close", "volume"]
UNFINISHED = "bitmemis_gun"  # tablonun `attrs`ında kapanışı kesinleşmemiş gün; depo dosyasında da durur (G-1061)
UNFINISHED_DAYS = 5  # kaynak bir günü bu kadar takvim günü vermezse o gün yok sayılır (ör. tatile yazılmış yarım mum)
UNFINISHED_RETRY = timedelta(hours=1)  # bitmemiş gün en erken bu kadar sonra yeniden istenir (G-1061)
RAW_CLOSE = "raw_close"  # düzeltilmemiş kapanış (11.12); kaynak vermezse boş


def from_yahoo(raw: pd.DataFrame, splits: pd.Series | None = None) -> pd.DataFrame:
    """Yahoo'nun `auto_adjust=False` tablosu → düzeltilmiş OHLCV + `raw_close` (11.12, düzeltilmemiş fiyat).

    Yahoo OHLC'yi bugüne kadarki bölünmelere göre düzeltilmiş verir; "Adj Close" temettüyü de katar. Düzeltilmiş OHLC,
    yfinance `auto_adjust` ile aynı hesapla bulunur: OHLC × (Adj Close / Close). `raw_close` o gün işlem gören fiyattır:
    Close × o günden SONRAKİ bütün bölünme oranlarının çarpımı (bölünme günü yeni fiyattan işlem görür).
    `splits`: bugüne kadarki bütün bölünmeler (tarih → oran). Verilmezse tablonun "Stock Splits" sütunu kullanılır; bu
    sadece tablo bugüne kadar uzanıyorsa doğrudur (sonraki bölünmeler tabloda yoktur).
    Gerekli sütunlar yoksa tablo küçük harfle aynen döner (`_normalize` eksik sütunu açıkça bildirir).
    """
    df = raw.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [str(col).lower() for col in df.columns]
    if df.empty or not set(REQUIRED_COLUMNS) <= set(df.columns):
        return df
    close = df["close"].astype(float)
    adjusted = df["adj close"].astype(float) if "adj close" in df else close
    # Yahoo gün kapandıktan sonra son satırın "Adj Close"unu bir süre boş verir (12.12, sembol kontrolü). Boş oran sonraki
    # günün oranını alır; son günden sonra olay yoktur: 1 (düzeltilmiş = ham fiyat).
    ratio = (adjusted / close).bfill().fillna(1.0)
    if splits is None:
        splits = df["stock splits"] if "stock splits" in df else pd.Series(dtype=float)
    splits = splits.astype(float)
    splits = splits[splits > 0]
    days = pd.DatetimeIndex(df.index).tz_localize(None) if pd.DatetimeIndex(df.index).tz else pd.DatetimeIndex(df.index)
    split_days = pd.DatetimeIndex(splits.index)
    split_days = split_days.tz_localize(None) if split_days.tz else split_days
    later = pd.Series(1.0, index=df.index)
    for day, value in zip(split_days.normalize(), splits.to_numpy()):
        later[days.normalize() < day] *= value
    out = pd.DataFrame({"open": df["open"] * ratio, "high": df["high"] * ratio, "low": df["low"] * ratio,
                        "close": adjusted.fillna(close * ratio), "volume": df["volume"], "raw_close": close * later}, index=df.index)
    return out[close.notna().to_numpy()]  # kapanışı boş satır (yarım canlı satır): fiyat yok, depoya yazılmaz


def _fetch_yfinance(ticker: str, start: str, end: str) -> pd.DataFrame:
    """yfinance'tan günlük fiyat: bölünme ve temettü düzeltilmiş OHLCV ile düzeltilmemiş kapanış (`from_yahoo`).

    Bitiş bugünden önceyse sonraki bölünmeler tabloda yoktur: bütün bölünme geçmişi ayrıca okunur (bir istek daha).
    Okunamazsa ham kapanış boş bırakılır (yanlış değer yazılmaz).
    """
    import yfinance as yf

    df = yahoo_errors.download(ticker, start=start, end=end, auto_adjust=False, actions=True)
    splits = None
    if pd.Timestamp(end) <= pd.Timestamp.now().normalize():
        try:
            splits = yf.Ticker(ticker).splits
        except Exception:  # bölünme geçmişi alınamadı: ham kapanış bilinmiyor
            out = from_yahoo(df)
            if RAW_CLOSE in out.columns:
                out[RAW_CLOSE] = float("nan")
            return out
    return from_yahoo(df, splits)


# Yahoo'da kodun ilk günleri başka şirketin ya da donuk fiyatı olan semboller (G-996, 22.12.2026'da 96 Alman hissesi
# tarandı) → doğru verinin ilk günü. LIN.DE: öncesi Praxair'in bozuk serisi (2007'de günde %790 oynar, 2018-10-29'da
# 75,96 → 146,85); eski Linde AG'nin fiyatı Yahoo'da yok. RRTL.DE: Frankfurt'a gelmeden önce 67,15'te donuk, sonra 54,00.
FIRST_DAY = {"LIN.DE": pd.Timestamp("2018-10-29"), "RRTL.DE": pd.Timestamp("2013-04-30")}


def own_days(ticker: str, df: pd.DataFrame) -> pd.DataFrame:
    """Tablonun `FIRST_DAY`'den önceki günleri atılmış hâli; öteki sembollerde tablo aynen döner."""
    first = FIRST_DAY.get(ticker)
    if first is None or df.empty or df.index[0] >= first:
        return df
    return df[df.index >= first]


def _normalize(raw: pd.DataFrame | None) -> pd.DataFrame:
    """Kaynaktan gelen veriyi küçük harfli OHLCV sütunlarına ve tarih indeksine çevirir; boşsa boş tablo."""
    if raw is None or raw.empty:
        return pd.DataFrame(columns=REQUIRED_COLUMNS + [RAW_CLOSE])
    df = raw.copy()
    df.columns = [str(col).lower() for col in df.columns]
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Veride gerekli sütunlar eksik: {missing}")
    if RAW_CLOSE not in df.columns:
        df[RAW_CLOSE] = float("nan")
    df = df[REQUIRED_COLUMNS + [RAW_CLOSE]]
    df.index = pd.to_datetime(df.index)
    return df


def _read_coverage(meta_path: Path, cached: pd.DataFrame) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """Önbellekte hangi tarih aralığının daha önce istendiğini okur (yoksa verinin ilk ve son günü)."""
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return pd.Timestamp(meta["start"]), pd.Timestamp(meta["end"])
    if cached.empty:
        return None
    return cached.index.min(), cached.index.max()


def _read_spliced(meta_path: Path) -> str | None:
    """Önbellek yazılırken paketteki düzeltmenin sürümü (G-990)."""
    return json.loads(meta_path.read_text(encoding="utf-8")).get("spliced") if meta_path.exists() else None


def _write_meta(meta_path: Path, start: pd.Timestamp, end: pd.Timestamp, spliced: str | None,
                fetched: datetime, unfinished: pd.Timestamp | None) -> None:
    meta = {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d"),
            "fetched": fetched.isoformat(timespec="seconds")}
    if unfinished is not None:
        meta["unfinished"] = unfinished.strftime("%Y-%m-%d")
    if spliced:
        meta["spliced"] = spliced
    meta_path.write_text(json.dumps(meta), encoding="utf-8")


def _record_attempt(meta_path: Path, now: datetime) -> None:
    """Kaynağa soruldu ama cevap gelmedi: sonraki deneme `UNFINISHED_RETRY` sonra."""
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["fetched"] = now.isoformat(timespec="seconds")
    meta_path.write_text(json.dumps(meta), encoding="utf-8")


def _read_unfinished(ticker: str, cache_dir: str | Path, now: datetime) -> tuple[pd.Timestamp, datetime] | None:
    """(kapanışı kesinleşmemiş gün, kaynağa son sorulan an); böyle gün yoksa None (G-1061).

    G-1061 öncesi kayıtta indirme anı yoktur: dosyanın değişme zamanı kullanılır (son gün o anda açık mıydı)."""
    stem = safe_stem(ticker)
    meta_path = Path(cache_dir) / f"{stem}.json"
    if not meta_path.exists():
        return None
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if "fetched" in meta:
        found = (pd.Timestamp(meta["unfinished"]), datetime.fromisoformat(meta["fetched"])) if meta.get("unfinished") else None
    else:
        fetched, cache_path = datetime.fromtimestamp(meta_path.stat().st_mtime, UTC), Path(cache_dir) / f"{stem}.csv"
        if now - fetched > timedelta(days=UNFINISHED_DAYS) or not cache_path.exists():
            return None
        day = _last_unfinished(ticker, _read_cache_csv(cache_path), fetched)
        found = (day, fetched) if day is not None else None
    if found is None or now - found[0].tz_localize("UTC") > timedelta(days=UNFINISHED_DAYS):
        return None
    return found


def _retry_due(ticker: str, unfinished: tuple[pd.Timestamp, datetime], now: datetime) -> bool:
    """Bitmemiş gün yeniden istenmeli mi: gün artık bittiyse ve bittikten sonra hiç sorulmadıysa hemen, yoksa
    `UNFINISHED_RETRY` geçince."""
    day, fetched = unfinished
    if market_close.is_final(ticker, day, now) and not market_close.is_final(ticker, day, fetched):
        return True
    return now - fetched >= UNFINISHED_RETRY


def needs_final_close(ticker: str, now: datetime | None = None, cache_dir: str | None = None) -> bool:
    """Bitmemiş gün artık bitti ve yeniden istenmeli mi (web: dosya taze görünse de indirilir)?"""
    now = now or datetime.now(UTC)
    found = _read_unfinished(ticker, cache_dir or os.environ.get("VELA_CACHE_DIR", ".cache/prices"), now)
    return found is not None and market_close.is_final(ticker, found[0], now) and _retry_due(ticker, found, now)


_CSV_MEMO: dict[tuple, pd.DataFrame] = {}
_CSV_MEMO_MAX = 64
_CSV_MEMO_LOCK = threading.Lock()  # web sunucusu sembolleri aynı anda indirir (08.12)


def _read_cache_csv(cache_path: Path) -> pd.DataFrame:
    """Önbellek CSV'sini okur; aynı dosya (yol, değişme zamanı, boyut) bu süreçte tekrar okunmaz.

    Toplu çalıştırmada aynı varlık her strateji için yeniden yükleniyordu; okuma süresinin yarısı buydu.
    Dosya değişirse (yeni veri eklenirse) anahtar değişir ve yeniden okunur. Her çağrı bir kopya döndürür.
    float_precision="round_trip": okunan değerler kaynaktan gelenlerle bit bit aynıdır (G-049 incelemesi).
    """
    stat = cache_path.stat()
    key = (str(cache_path.resolve()), stat.st_mtime_ns, stat.st_size)
    with _CSV_MEMO_LOCK:
        frame = _CSV_MEMO.get(key)
    if frame is None:
        frame = pd.read_csv(cache_path, index_col=0, parse_dates=True, float_precision="round_trip")
        with _CSV_MEMO_LOCK:
            while len(_CSV_MEMO) >= _CSV_MEMO_MAX:
                _CSV_MEMO.pop(next(iter(_CSV_MEMO)))
            _CSV_MEMO[key] = frame
    return frame.copy()


_SCALE_RTOL = 1e-6


def _valid_days(cached: pd.DataFrame) -> pd.DatetimeIndex:
    """Önbellekte kapanışı geçerli (boş değil, > 0) günler; ölçek karşılaştırması bunlarla yapılır."""
    if cached.empty:
        return pd.DatetimeIndex([])
    close = pd.to_numeric(cached["close"], errors="coerce")
    return cached.index[(close > 0).to_numpy()]


def _same_scale(cached: pd.DataFrame, fresh: pd.DataFrame, day: pd.Timestamp) -> bool:
    """Önbellekteki gün ile yeni indirilen aynı gün aynı ölçekte mi (kapanışların göreli farkı ≤ 1e-6)?"""
    if day not in fresh.index:
        return False
    old, new = float(cached.at[day, "close"]), float(fresh.at[day, "close"])
    return math.isclose(old, new, rel_tol=_SCALE_RTOL, abs_tol=0.0)


def _last_unfinished(ticker: str, data: pd.DataFrame, now: datetime) -> pd.Timestamp | None:
    """Yeni inen tablonun son geçerli günü `now` anında bitmemişse o gün."""
    valid = _valid_days(data)
    return valid[-1] if len(valid) and not market_close.is_final(ticker, valid[-1], now) else None


def forget_latest_day(ticker: str, cache_dir: str | None = None) -> bool:
    """Önbelleğin kapsadığı aralığı son geçerli güne kısaltır: sonraki `load_prices` o günü ve sonrasını yeniden
    indirir (Ayarlar → "Şimdi güncelle", 10.12; aynı gün içinde önbellek aralığı kapsadığı için kaynak çağrılmıyordu).
    Döner: önbellekte sembol varsa True."""
    cache_dir = cache_dir or os.environ.get("VELA_CACHE_DIR", ".cache/prices")
    stem = safe_stem(ticker)
    cache_path, meta_path = Path(cache_dir) / f"{stem}.csv", Path(cache_dir) / f"{stem}.json"
    if not cache_path.exists() or not meta_path.exists():
        return False
    valid = _valid_days(_read_cache_csv(cache_path))
    if not len(valid):
        meta_path.unlink()
        return True
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["end"] = min(pd.Timestamp(meta["end"]), valid[-1]).strftime("%Y-%m-%d")
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    return True


def load_prices(
    ticker: str,
    start: str,
    end: str,
    source: Callable[..., pd.DataFrame] | None = None,
    cache_dir: str | None = None,
    now: datetime | None = None,
) -> pd.DataFrame:
    """Tarih indeksli OHLCV fiyat verisini varlık başına artımlı önbellekle yükler (G-010, G-046).

    Önbellek varlık başına tek dosyadır ({ticker}.csv) ve yanında daha önce istenen tarih aralığını
    tutan {ticker}.json bulunur. İstenen aralık bu aralığın içindeyse kaynak çağrılmaz; dışında kalan
    baş ya da son kısım varsa sadece o kısım indirilip birleştirilir (aynı tarihte yeni veri geçerli).
    Dönen veri [start, end) aralığıdır (yfinance gibi bitiş günü hariç); aynı istek önbelleğin
    geçmişinden bağımsız olarak hep aynı veriyi verir.
    Not: aralığın kaydı tatil ve hafta sonları yüzünden gereksiz indirme yapılmasını önler.

    Düzeltilmiş fiyatlar (auto_adjust): veri sağlayıcı her yeni temettü ve bölünmede geçmiş fiyatları
    yeniden ölçekler. Eski ölçekteki önbellek parçası yeni ölçekteki parçayla birleşirse birleşme gününde
    sahte bir sıçrama oluşur (2'ye 1 bölünmede −%50). Bu yüzden eksik kısım indirilirken önbellekteki
    son (baş kısımda ilk) geçerli gün de yeniden indirilir; o günün kapanışı değişmişse bütün aralık
    yeniden indirilir ve önbellek baştan yazılır.

    Bitmemiş gün (G-1061): son gün piyasası kapanmadan indiyse kapanışı o anki fiyattır. Kayda "unfinished" yazılır;
    gün bitince (bitmeden önce en erken `UNFINISHED_RETRY` sonra) aralık kapsansa da yeniden istenir. Ölçek
    karşılaştırması bu günle değil, önceki günle yapılır. `now` testler içindir.
    """
    now = now or datetime.now(UTC)
    if cache_dir is None:
        # Klasör verilmezse VELA_CACHE_DIR (testler geçici klasöre ayarlar), yoksa .cache/prices.
        cache_dir = os.environ.get("VELA_CACHE_DIR", ".cache/prices")
    # G-621: gerçek kaynakta önce gece hazırlanan veri paketi; paketten sonraki günler ve paketsiz sembol Yahoo'dan.
    read = source if source is not None else pack_sync.pack_first(_fetch_yfinance)

    def fetch(symbol: str, first: str, last: str) -> pd.DataFrame:
        return own_days(symbol, _normalize(read(symbol, first, last)))

    req_start, req_end = pd.Timestamp(start), pd.Timestamp(end)
    stem = safe_stem(ticker)  # Windows: CON.DE gibi ayrılmış adlar (filenames.py)
    cache_path = Path(cache_dir) / f"{stem}.csv"
    meta_path = Path(cache_dir) / f"{stem}.json"

    cached = own_days(ticker, _read_cache_csv(cache_path)) if cache_path.exists() else _normalize(None)
    coverage = _read_coverage(meta_path, cached)
    if not cached["close"].notna().any():  # eksi fiyat (Nisan 2020 petrol) gerçek veridir, boş sayılmaz
        coverage = None  # G-909: boş önbellek "bu aralık indirildi" demek değildir (eski sürüm ağ hatasında yazıyordu)
    # G-990: paketteki bazı semboller ikinci kaynakla düzeltilir; önbellek başka bir düzeltme sürümüyle yazıldıysa
    # bir kez yenilenir. Ölçek karşılaştırması bunu göremez: son günler aynıdır.
    spliced = pack_sync.spliced_version(ticker) if source is None else None
    outdated = bool(spliced) and _read_spliced(meta_path) != spliced
    if (RAW_CLOSE not in cached.columns or outdated) and coverage is not None:
        # 11.12 öncesi önbellek düzeltilmemiş kapanışı tutmuyor: önbelleğin ve isteğin bütün aralığı bir kez baştan
        # indirilir. İndirilemezse (ağ yok) istek önbellekteyse eski veri döner, yazılmaz; sonraki çağrı yeniden dener.
        span_start, span_end = min(req_start, coverage[0]), max(req_end, coverage[1])
        try:
            fresh = fetch(ticker, span_start.strftime("%Y-%m-%d"), span_end.strftime("%Y-%m-%d"))
        except Exception:
            if coverage[0] <= req_start and req_end <= coverage[1]:
                old = cached.loc[(cached.index >= req_start) & (cached.index < req_end)].copy()
                if old.empty:
                    raise ValueError(f"{ticker} için veri boş döndü veya bulunamadı.") from None
                return old
            raise
        # Kaynak kapalıyken paket önbellekten geride olabilir: eldeki son günler silinmez, sonraki çağrı yeniden dener.
        behind = outdated and not fresh.empty and fresh.index[-1] < cached.index[-1]
        if not fresh.empty and not behind:
            cached, coverage = fresh, (span_start, span_end)
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            cached.to_csv(cache_path)
            _write_meta(meta_path, span_start, span_end, spliced, now, _last_unfinished(ticker, cached, now))
            cached = _read_cache_csv(cache_path)
        elif RAW_CLOSE not in cached.columns:
            cached = cached.assign(**{RAW_CLOSE: float("nan")})

    pending = _read_unfinished(ticker, cache_dir, now) if coverage is not None else None
    # Aralık zaten elde, sadece bitmemiş gün yeniden soruluyor: kaynak kapalıysa eldeki tablo döner.
    only_retry = pending is not None and coverage[0] <= req_start and req_end <= coverage[1]

    received: list[pd.DataFrame] = []

    def ask(first: str, last: str) -> pd.DataFrame:
        try:
            received.append(fetch(ticker, first, last))
            return received[-1]
        except Exception:
            if pending is not None:
                _record_attempt(meta_path, now)
            raise

    parts = [cached]
    rescaled = False
    asked = pending[1] if pending is not None else now  # son günlerin kaynağa sorulduğu an
    if coverage is None:
        parts.append(fetch(ticker, start, end))
        new_start, new_end = req_start, req_end
    else:
        cov_start, cov_end = coverage
        valid = _valid_days(cached)
        settled = valid
        if pending is not None:
            settled = valid[valid < pending[0]]
            if _retry_due(ticker, pending, now):
                cov_end = min(cov_end, pending[0])
        if req_start < cov_start:
            # Önbellekteki ilk geçerli gün de indirilir (bitiş hariç olduğu için +1 gün): ölçek kontrolü.
            head_end = valid[0] + pd.Timedelta(days=1) if len(valid) else cov_start
            head = ask(start, head_end.strftime("%Y-%m-%d"))
            rescaled = len(valid) > 0 and not head.empty and not _same_scale(cached, head, valid[0])
            parts.insert(0, head)
        if req_end > cov_end and not rescaled:
            # Önbellekteki son geçerli günden başlanır: o gün ölçek kontrolü için tekrar indirilir.
            tail_start = settled[-1] if len(settled) else valid[-1] if len(valid) else cov_end
            try:
                tail = ask(tail_start.strftime("%Y-%m-%d"), end)
            except Exception:
                if not only_retry:
                    raise
                tail = None
            if tail is not None:
                asked = now
                rescaled = len(settled) > 0 and not tail.empty and not _same_scale(cached, tail, settled[-1])
                if pending is not None and len(tail) and tail.index[-1] > pending[0]:
                    # Kaynak sonraki günü verdi: gün içi fiyatı tabloda kalmaz (tam hâli geldiyse `tail`dedir).
                    parts = [part[part.index != pending[0]] if part is cached else part for part in parts]
                parts.append(tail)
        new_start, new_end = min(req_start, cov_start), max(req_end, coverage[1])

    if rescaled:
        # Geçmiş yeniden ölçeklenmiş: eski önbellek atılır, bütün aralık tek seferde (tek ölçekte) indirilir.
        try:
            parts = [ask(new_start.strftime("%Y-%m-%d"), new_end.strftime("%Y-%m-%d"))]
        except Exception:
            if not only_retry:
                raise
            parts, rescaled = [cached], False

    non_empty = [p for p in parts if not p.empty]
    merged = pd.concat(non_empty) if non_empty else _normalize(None)
    merged = merged[~merged.index.duplicated(keep="last")].sort_index()

    if merged.empty:  # G-909: boş sonuç önbelleğe yazılmaz; sonraki çağrı bütün aralığı yeniden ister
        raise ValueError(f"{ticker} için veri boş döndü veya bulunamadı.")
    Path(cache_dir).mkdir(parents=True, exist_ok=True)
    unfinished = pending[0] if pending is not None else None
    if len(parts) > 1 or rescaled or coverage is None or not meta_path.exists():
        merged.to_csv(cache_path)
        # Kaynak bitmemiş günü yine vermediyse gün işaretli kalır (satırı olsun olmasın) ve yeniden istenir.
        if pending is None or any(pending[0] in part.index for part in received):
            unfinished = _last_unfinished(ticker, merged, now)
        _write_meta(meta_path, new_start, new_end,
                    spliced if coverage is None or rescaled else _read_spliced(meta_path), asked, unfinished)

    # Bitiş günü hariç (yfinance ile aynı): sonuç önbelleğin geçmişine bağlı olmasın, hep aynı olsun.
    df = merged.loc[(merged.index >= req_start) & (merged.index < req_end)].copy()
    if df[RAW_CLOSE].isna().all():  # kaynak ham fiyat vermedi (ör. test kaynağı): sütun eklenmez, eski biçim
        df = df.drop(columns=RAW_CLOSE)
    if df.empty:
        raise ValueError(f"{ticker} için veri boş döndü veya bulunamadı.")
    inferred = pd.infer_freq(df.index) if len(df) >= 3 else None
    if inferred is not None:
        df.index.freq = inferred
    if unfinished is not None and unfinished < req_end:
        df.attrs[UNFINISHED] = unfinished.strftime("%Y-%m-%d")
    return df
