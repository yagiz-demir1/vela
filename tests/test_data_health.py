"""Veri sağlığı (G-136, Yağız 08.12): sessiz veri hatalarını sembol sembol bulmak.

`vela.data.health.check_symbols(frames, today, exchanges, errors)` → her sembol için seviye ve sorun listesi.
Seviyeler: "tamam" < "bilgi" (düzeltildi) < "uyari" (şüpheli) < "hata" (veri yok ya da kullanılamaz).
"""

from datetime import date

import numpy as np
import pandas as pd

from vela.data.health import HALT_SESSIONS, KNOWN_BREAKS, check_symbols, halted, impossible_days, summarize

TODAY = date(2026, 12, 8)  # salı


def frame(end="2026-12-07", periods=300, close=None, volume=1000.0):
    index = pd.bdate_range(end=end, periods=periods, name="date")
    if close is None:
        close = 100 * np.exp(np.cumsum(np.random.default_rng(len(index)).normal(0, 0.01, len(index))))
    close = pd.Series(close, index=index, dtype=float)
    open_ = close.shift(1).fillna(close)
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * 1.01,
                         "low": np.minimum(open_, close) * 0.99, "close": close, "volume": volume})


def kinds(row):
    return {issue["kind"] for issue in row["issues"]}


def one(frames, exchanges=None, errors=None):
    rows = check_symbols(frames, TODAY, exchanges or {}, errors or {})
    return {row["symbol"]: row for row in rows}


def test_clean_fresh_data_is_ok():
    row = one({"AAA": frame()})["AAA"]
    assert row["level"] == "tamam" and row["issues"] == []
    assert row["last_date"] == "2026-12-07"


def test_missing_data_is_an_error_with_the_download_message():
    row = one({"AAA": None}, errors={"AAA": "kaynak cevap vermedi"})["AAA"]
    assert row["level"] == "hata" and kinds(row) == {"yok"}
    assert "kaynak cevap vermedi" in row["issues"][0]["text"]
    assert row["last_date"] is None


def test_stale_data_is_a_warning_with_business_day_count():
    row = one({"AAA": frame(end="2026-11-27")})["AAA"]  # cuma; bugün 8 Aralık salı → 7 iş günü
    assert row["level"] == "uyari" and "eski" in kinds(row)
    assert "2026-11-27" in row["issues"][0]["text"] and "7 iş günü" in row["issues"][0]["text"]


def test_data_up_to_three_business_days_old_is_not_stale():
    # 3 Aralık perşembe: 4, 7, 8 → 3 iş günü (tatil ve saat farkı payı)
    assert "eski" not in kinds(one({"AAA": frame(end="2026-12-03")})["AAA"])


def test_zero_or_negative_close_is_an_error():
    close = np.linspace(50, 60, 300)
    close[150] = 0.0
    close[200] = -3.0
    row = one({"CL=F": frame(close=close)})["CL=F"]
    assert row["level"] == "hata" and "sifir_negatif" in kinds(row)
    text = next(issue["text"] for issue in row["issues"] if issue["kind"] == "sifir_negatif")
    assert "2 günde" in text


def test_missing_days_compared_with_same_exchange():
    peers = {f"P{i}": frame() for i in range(4)}
    gappy = frame().drop(frame().index[[-30, -20, -10]])
    rows = one({**peers, "AAA": gappy}, exchanges={**{s: "BIST" for s in peers}, "AAA": "BIST"})
    assert "eksik_gun" in kinds(rows["AAA"]) and rows["AAA"]["level"] == "uyari"
    text = next(issue["text"] for issue in rows["AAA"]["issues"] if issue["kind"] == "eksik_gun")
    assert "3 günde" in text
    assert all(row["level"] == "tamam" for symbol, row in rows.items() if symbol != "AAA")


def test_missing_days_need_enough_peers_and_ignore_other_exchanges():
    gappy = frame().drop(frame().index[[-30, -20, -10]])
    # Tek eş: karşılaştırma yapılmaz.
    rows = one({"P0": frame(), "AAA": gappy}, exchanges={"P0": "BIST", "AAA": "BIST"})
    assert "eksik_gun" not in kinds(rows["AAA"])
    # Eşler başka borsada: karşılaştırma yapılmaz.
    peers = {f"P{i}": frame() for i in range(4)}
    rows = one({**peers, "AAA": gappy}, exchanges={**{s: "XETRA" for s in peers}, "AAA": "BIST"})
    assert "eksik_gun" not in kinds(rows["AAA"])


def test_suspicious_jump_from_cleaning_is_a_warning_and_unit_fix_is_info():
    close = np.full(300, 100.0) * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.01, 300)))
    close[100:] *= 0.02  # tek günde −%98 (ASELS 2000 gibi): sadece bildirilir
    row = one({"AAA": frame(close=close)})["AAA"]
    assert row["level"] == "uyari" and "sicrama" in kinds(row)
    close = 100 * np.exp(np.cumsum(np.random.default_rng(4).normal(0, 0.01, 300)))
    close[:100] /= 1000  # birim kırılması: düzeltilir
    row = one({"AAA": frame(close=close)})["AAA"]
    assert row["level"] == "bilgi" and kinds(row) == {"duzeltildi"}


def test_old_jump_is_only_info():
    """Yıllar önceki büyük hareket (ör. ASELS 2000) her gün uyarı olmasın: bilgi olarak kalır."""
    close = 100 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.01, 2000)))
    close[100:] *= 0.02
    row = one({"AAA": frame(close=close, periods=2000)})["AAA"]
    assert row["level"] == "bilgi" and kinds(row) == {"gecmis"}
    assert "çok büyük hareket" in row["issues"][0]["text"]


def test_zero_volume_in_last_days_is_a_warning_for_stocks_only():
    data = frame()
    data.iloc[-5:, data.columns.get_loc("volume")] = 0.0
    rows = check_symbols({"AAA": data, "EURUSD=X": data}, TODAY, {}, {},
                         asset_classes={"AAA": "hisse", "EURUSD=X": "doviz"})
    by_symbol = {row["symbol"]: row for row in rows}
    assert "hacim_yok" in kinds(by_symbol["AAA"])
    assert "hacim_yok" not in kinds(by_symbol["EURUSD=X"])


def test_rows_keep_order_and_summary_counts_levels():
    rows = check_symbols({"B": frame(), "A": None, "C": frame(end="2026-11-20")}, TODAY, {}, {})
    assert [row["symbol"] for row in rows] == ["B", "A", "C"]
    assert summarize(rows) == {"tamam": 1, "bilgi": 0, "uyari": 1, "hata": 1}


def test_missing_days_still_found_when_some_peers_are_stale():
    """İnceleme bulgusu: eskimiş eşler eşiği düşürüp son günlerdeki eksikleri gizlemesin."""
    fresh = {f"P{i}": frame() for i in range(7)}
    stale = {f"S{i}": frame(end="2026-10-30") for i in range(4)}
    gappy = frame().drop(frame().index[[-8, -6, -4]])
    peers = {**fresh, **stale}
    rows = one({**peers, "AAA": gappy}, exchanges={**{s: "BIST" for s in peers}, "AAA": "BIST"})
    text = next(issue["text"] for issue in rows["AAA"]["issues"] if issue["kind"] == "eksik_gun")
    assert "3 günde" in text


def test_recent_jump_is_reported_once():
    close = 100 * np.exp(np.cumsum(np.random.default_rng(6).normal(0, 0.01, 300)))
    close[100:] *= 0.2
    row = one({"AAA": frame(close=close)})["AAA"]
    assert [issue["kind"] for issue in row["issues"]] == ["sicrama"]


def test_failed_update_of_stored_data_is_a_warning_with_the_message():
    row = one({"AAA": frame(end="2026-11-27")}, errors={"AAA": "kaynak cevap vermedi"})["AAA"]
    assert row["level"] == "uyari" and {"guncellenemedi", "eski"} <= kinds(row)
    assert any("kaynak cevap vermedi" in issue["text"] for issue in row["issues"])


def market(days, moves, stocks=30):
    """`stocks` hisse; `moves`: gün → o günkü getiri (hepsinde aynı)."""
    index = pd.bdate_range(*days)
    change = pd.Series(0.005, index=index)
    for day, move in moves.items():
        change[day] = move
    close = 50 * (1 + change).cumprod()
    return {f"H{i}.IS": pd.DataFrame({"close": close * (1 + i / 10), "volume": 1000.0}) for i in range(stocks)}


def test_a_cancelled_session_is_seen_as_an_impossible_move():
    """G-2132: 08.02.2023 iptal edildi ama satırı duruyor; 15.02 açılışı 07.02'den sayılınca hisseler %18 artmış görünür."""
    halt = market(("2023-01-16", "2023-02-28"), {"2023-02-08": -0.07, "2023-02-15": 0.18})
    assert impossible_days(halt) == {"2023-02-15": 30}
    assert impossible_days(dict(list(halt.items())[:20])) == {}  # 20 hisse yetmez: bedelsiz günleri çakışabilir
    assert impossible_days({}) == {}


def test_limit_days_are_not_impossible():
    assert impossible_days(market(("2023-01-16", "2023-02-28"), {"2023-02-06": -0.10, "2023-02-15": 0.0999})) == {}
    assert impossible_days(market(("2018-08-01", "2018-08-31"), {"2018-08-10": -0.16})) == {}  # o yıl sınır %20
    assert impossible_days(market(("2018-08-01", "2018-08-31"), {"2018-08-10": -0.25})) == {"2018-08-10": 30}
    assert impossible_days(market(("2000-12-01", "2000-12-15"), {"2000-12-05": -0.25})) == {}  # sınır seans başınaydı
    known = next(iter(KNOWN_BREAKS))
    assert impossible_days(market(("2020-03-02", "2020-03-31"), {known: -0.3, "2020-03-20": -0.3})) == {"2020-03-20": 30}


def test_stocks_without_a_trade_for_more_than_ten_sessions_are_listed():
    frames = market(("2026-10-01", "2026-12-07"), {}, stocks=10)
    frames["H1.IS"].loc[frames["H1.IS"].index[-HALT_SESSIONS:], "volume"] = 0.0  # tam on seans: henüz değil
    frames["H2.IS"].loc[frames["H2.IS"].index[-HALT_SESSIONS - 1:], "volume"] = 0.0
    frames["H3.IS"] = frames["H3.IS"].iloc[:-15]  # satırı hiç gelmiyor
    for df in frames.values():  # bütün borsanın kapalı olduğu günler seans sayılmaz
        df.loc["2026-10-28":"2026-10-30", "volume"] = 0.0
    frames["H4.IS"] = frames["H4.IS"].iloc[-3:].assign(volume=0.0)  # yeni listelenmiş, daha hiç işlem görmemiş
    frames["H5.IS"] = frames["H5.IS"].iloc[-12:].assign(volume=0.0)
    assert halted(frames) == {"H2.IS": HALT_SESSIONS + 1, "H3.IS": 15, "H5.IS": 12}
    assert halted(dict(list(frames.items())[:2])) == {}
