"""Veri sağlığı (G-136, Yağız 08.12): bir listedeki sembollerin depodaki verisinde sessiz hataları bulur.

Sonuçlara güvenebilmek için: veri hiç inmemişse, eskimişse, aynı borsadaki diğer semboller işlem görürken
bu sembolde gün eksikse ya da fiyat sıfır/negatifse bunu açıkça söyler. Veri değiştirilmez; sadece okunur.

Seviyeler (kötüden iyiye): "hata" (veri yok ya da kullanılamaz), "uyari" (şüpheli, bakmak gerekir),
"bilgi" (otomatik düzeltildi ya da eski bir not), "tamam".

Kontroller:
- yok: depoda veri yok (indirme hatası varsa mesajıyla).
- guncellenemedi: kayıtlı veri var ama güncelleme bu kez indirilemedi (hata mesajıyla).
- eski: son mum bugünden STALE_BUSINESS_DAYS iş gününden daha eski (tatil ve saat farkı için pay bırakıldı).
- sifir_negatif: kapanış 0 ya da negatif (ör. CL=F 20.04.2020); getiri hesabı bu günlerde anlamsız.
- eksik_gun: son bir yılda aynı borsadaki eşlerin en az %75'i işlem görmüşken bu sembolde mum yok
  (en az MIN_PEERS eş gerekir; sembolün kendi ilk ve son günü arasında bakılır).
- sicrama: son bir yılda tek günde %40'tan büyük hareket (temizlenmiş veride).
- hacim_yok: hisselerde son 5 mumun hepsinde hacim 0 (veri donmuş olabilir).
- duzeltildi / gecmis: `data.quality.clean_prices` notları; düzeltilenler ve geçmişteki şüpheli günler.

Gece işi bütün sembollerde iki kontrol daha yapar (G-2132): `impossible_days` ve `halted`.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from vela.data.quality import clean_prices

LEVELS = ["tamam", "bilgi", "uyari", "hata"]
STALE_BUSINESS_DAYS = 3
RECENT_DAYS = 365
MIN_PEERS = 3
PEER_SHARE = 0.75
JUMP_RATIO = 1.4
ZERO_VOLUME_DAYS = 5
FIXED_MARKERS = ("çevrildi", "kullanıldı")  # clean_prices'ın düzelttiği notlar
JUMP_NOTE = "çok büyük hareket"  # clean_prices'ın bütün geçmişteki sıçrama notu

# G-2132: Borsa İstanbul hisselerinin günlük fiyat sınırı (`engine.market_rules`) ve 1 puan pay; 30.11.2015 öncesinde sınır seans
# başınaydı, günlük veriden bilinemez. Tek hisse sınırı aşabilir (bedelsiz, ilk işlem günleri); aynı gün çoğu aşamaz.
PRICE_LIMITS = ((pd.Timestamp("2015-11-30"), 0.21), (pd.Timestamp("2020-03-13"), 0.11))
MANY_STOCKS = 20
KNOWN_BREAKS = {"2020-03-12"}  # kaynakta 11.03.2020 kapanışları yok: 57 hissede iki günün hareketi tek günde görünür
HALT_SESSIONS = 10


def _dates(df: pd.DataFrame) -> pd.DatetimeIndex:
    index = pd.DatetimeIndex(df.index)
    if index.tz is not None:
        index = index.tz_localize(None)
    return index.normalize()


def _issue(kind: str, level: str, text: str) -> dict:
    return {"kind": kind, "level": level, "text": text}


def _stale(last: pd.Timestamp, today: date) -> dict | None:
    behind = int(np.busday_count(last.date(), today))
    if behind <= STALE_BUSINESS_DAYS:
        return None
    return _issue("eski", "uyari", f"Son veri {last.date().isoformat()} ({behind} iş günü önce); veri güncellenmemiş.")


def _non_positive(df: pd.DataFrame) -> dict | None:
    bad = df.index[~(df["close"] > 0)]
    if len(bad) == 0:
        return None
    last = pd.Timestamp(bad[-1]).date().isoformat()
    return _issue("sifir_negatif", "hata",
                  f"{len(bad)} günde kapanış 0, negatif ya da boş (sonuncusu {last}); bu günlerin getirisi anlamsız.")


def _missing_days(dates: pd.DatetimeIndex, peer_dates: list[pd.DatetimeIndex], today: date) -> dict | None:
    """Eşlerin çoğu işlem görmüşken bu sembolde olmayan günler.

    Bir günün payı sadece o günü kapsayan eşlere göre hesaplanır (eşin ilk ve son günü arası): eskimiş ya da
    yeni eklenmiş eşler eşiği düşürüp gerçek eksikleri gizlemesin.
    """
    if len(peer_dates) < MIN_PEERS or len(dates) == 0:
        return None
    start = max(dates[0], pd.Timestamp(today) - pd.Timedelta(days=RECENT_DAYS))
    peers = [peer for peer in peer_dates if len(peer)]
    counts = pd.Series(np.concatenate([peer.values for peer in peers])).value_counts()
    days = pd.DatetimeIndex(counts.index)
    keep = (days >= start) & (days <= dates[-1])
    days, present = days[keep], counts.to_numpy()[keep]
    covered = np.zeros(len(days), dtype=int)
    for peer in peers:
        covered += (days >= peer[0]) & (days <= peer[-1])
    trading = days[(covered >= MIN_PEERS) & (present >= PEER_SHARE * covered)]
    missing = trading.difference(dates).sort_values()
    if len(missing) == 0:
        return None
    return _issue("eksik_gun", "uyari",
                  f"Son bir yılda {len(missing)} günde veri eksik (aynı borsadaki diğer semboller o gün işlem görmüş; "
                  f"sonuncusu {missing[-1].date().isoformat()}).")


def _recent_jump(cleaned: pd.DataFrame, dates: pd.DatetimeIndex, today: date) -> dict | None:
    close = pd.Series(cleaned["close"].to_numpy(dtype=float), index=dates)
    ratio = (close / close.shift(1)).where((close > 0) & (close.shift(1) > 0))
    ratio = ratio[ratio.index >= pd.Timestamp(today) - pd.Timedelta(days=RECENT_DAYS)]
    big = ratio[(ratio >= JUMP_RATIO) | (ratio <= 1 / JUMP_RATIO)]
    if big.empty:
        return None
    return _issue("sicrama", "uyari",
                  f"Son bir yılda {len(big)} günde tek günde çok büyük hareket (sonuncusu "
                  f"{big.index[-1].date().isoformat()}: {big.iloc[-1] - 1:+.0%}); bölünme ya da veri hatası olabilir.")


def _zero_volume(df: pd.DataFrame) -> dict | None:
    if "volume" not in df or len(df) < ZERO_VOLUME_DAYS:
        return None
    if (df["volume"].iloc[-ZERO_VOLUME_DAYS:].fillna(0) == 0).all():
        return _issue("hacim_yok", "uyari", f"Son {ZERO_VOLUME_DAYS} mumda hacim 0; veri donmuş olabilir.")
    return None


def _row(symbol: str, issues: list[dict], last_date: str | None) -> dict:
    level = max((issue["level"] for issue in issues), key=LEVELS.index, default="tamam")
    order = sorted(issues, key=lambda issue: -LEVELS.index(issue["level"]))
    return {"symbol": symbol, "last_date": last_date, "level": level, "issues": order}


def check_symbols(frames: dict[str, pd.DataFrame | None], today: date, exchanges: dict[str, str],
                  errors: dict[str, str], asset_classes: dict[str, str] | None = None) -> list[dict]:
    """frames: sembol → depodaki günlük veri (yoksa None ya da boş). Sıra korunur.

    exchanges: sembol → borsa (eksik gün karşılaştırması aynı borsadaki eşlerle); errors: indirme hataları;
    asset_classes: sembol → varlık sınıfı (hacim kontrolü sadece "hisse"de).
    """
    asset_classes = asset_classes or {}
    present = {symbol: df for symbol, df in frames.items() if df is not None and not df.empty}
    dates = {symbol: _dates(df) for symbol, df in present.items()}
    rows = []
    for symbol in frames:
        if symbol not in present:
            reason = errors.get(symbol)
            text = "Veri hiç inmemiş" + (f": {reason}" if reason else "; bir kez açınca ya da 'Önce güncelle' ile indirilir.")
            rows.append(_row(symbol, [_issue("yok", "hata", text)], None))
            continue
        df = present[symbol]
        own = dates[symbol]
        peers = [dates[other] for other in present
                 if other != symbol and exchanges.get(other) and exchanges.get(other) == exchanges.get(symbol)]
        cleaned, notes = clean_prices(df)
        issues = [
            _stale(own[-1], today),
            _non_positive(df),
            _missing_days(own, peers, today),
            _recent_jump(cleaned, own, today),
            _zero_volume(df) if asset_classes.get(symbol) == "hisse" else None,
        ]
        issues = [issue for issue in issues if issue is not None]
        if errors.get(symbol):  # kayıtlı veri var ama bu kez indirilemedi
            issues.insert(0, _issue("guncellenemedi", "uyari", f"Veri güncellenemedi: {errors[symbol]}"))
        recent_jump = any(issue["kind"] == "sicrama" for issue in issues)
        for note in notes:
            if recent_jump and JUMP_NOTE in note:  # aynı olay iki kez yazılmasın
                continue
            kind = "duzeltildi" if any(marker in note for marker in FIXED_MARKERS) else "gecmis"
            issues.append(_issue(kind, "bilgi", note))
        rows.append(_row(symbol, issues, own[-1].date().isoformat()))
    return rows


def summarize(rows: list[dict]) -> dict[str, int]:
    """Seviye başına sembol sayısı."""
    counts = {level: 0 for level in LEVELS}
    for row in rows:
        counts[row["level"]] += 1
    return counts


def impossible_days(frames: dict[str, pd.DataFrame]) -> dict[str, int]:
    """Aynı gün `MANY_STOCKS`'tan çok hissenin fiyat sınırını aştığı günler → hisse sayısı; `frames` Borsa İstanbul hisseleridir.
    Böyle bir gün gerçek olamaz: borsa işlemleri iptal etmiş ya da kaynak bir günü atlamıştır (08.02.2023)."""
    counts = pd.Series(dtype=float)
    for df in frames.values():
        move = df["close"].where(df["close"] > 0).pct_change(fill_method=None).abs()
        limit = pd.Series(np.inf, index=move.index)
        for first_day, most in PRICE_LIMITS:
            limit[limit.index >= first_day] = most
        broken = move.index[move > limit]
        counts = counts.add(pd.Series(1.0, index=broken), fill_value=0)
    many = counts[counts > MANY_STOCKS].sort_index()
    return {day: int(count) for day, count in zip(many.index.strftime("%Y-%m-%d") if len(many) else [], many)
            if day not in KNOWN_BREAKS}


def halted(frames: dict[str, pd.DataFrame]) -> dict[str, int]:
    """Aynı borsanın hisseleri: son işleminden (hacimli gün; hiç yoksa ilk satırından) bu yana `HALT_SESSIONS`'tan çok seans
    geçmiş olanlar → seans sayısı. Seans, hisselerin en az yarısının hacimli olduğu gündür."""
    traded = {symbol: df.index[df["volume"] > 0] for symbol, df in frames.items() if "volume" in df and len(df)}
    if len(traded) < MIN_PEERS:
        return {}
    days = pd.Series(np.concatenate([index.to_numpy() for index in traded.values()])).value_counts()
    sessions = days.index[days >= len(traded) / 2]
    behind = {symbol: int((sessions > index[-1] if len(index) else sessions >= frames[symbol].index[0]).sum())
              for symbol, index in traded.items()}
    return {symbol: count for symbol, count in behind.items() if count > HALT_SESSIONS}
