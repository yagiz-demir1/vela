"""Piyasaya göre gerçekçi test koşulları (güvenilirlik denetimi, 07.12): işlem maliyeti profili ve açığa satış kısıtı.

Maliyet, işlem tutarının baz puanı olarak her alım ve satımda düşülür (`run_backtest` `cost_bps`):
- komisyon: aracı kurum ve borsa ücretleri (BIST'te BSMV dahil);
- kayma: alış-satış makası ve emrin fiyatı oynatması (kapanış ya da açılış fiyatından tam işlem olmaz);
- vergi: Londra'da alışta %0,5 damga vergisi; motor alım ve satıma aynı oranı uyguladığı için işlem başına 25.
Değerler bireysel yatırımcı için ortalamadır, kesin değildir; "sabit maliyet" seçilince kullanıcının değeri geçer.

Hacme göre kayma (G-310, 11.12): az işlem gören hissede makas geniştir; sabit kayma sonucu olduğundan iyi gösterir.
`liquidity_slippage` her gün için kaymayı önceki günlerin oynaklığı ve dolar hacminden tahmin eder (aşağıda).

Açığa satış: BIST hisselerinde bireysel yatırımcı için fiilen kapalı sayılır (kredili hesap ve ödünç gerekir; SPK
2020, 2023 ve 2025'te uzun süreli yasaklar koydu). Bu piyasada kısa pozisyonlar 0'a çekilir. Endeksler (vadeli),
emtia ve dövizde kısa pozisyon mümkündür.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.data.symbols import get_symbol

FALLBACK_BPS = 10.0  # katalogda olmayan sembol: eski varsayılan

# (borsa, varlık sınıfı) → profil. Sınıfa göre genel profil "*" borsasıyla.
PROFILES: dict[tuple[str, str], dict] = {
    ("BIST", "hisse"): {"commission": 10.0, "slippage": 10.0, "label": "BIST hissesi"},
    ("NASDAQ", "hisse"): {"commission": 1.0, "slippage": 4.0, "label": "ABD hissesi"},
    ("NYSE", "hisse"): {"commission": 1.0, "slippage": 4.0, "label": "ABD hissesi"},
    ("XETRA", "hisse"): {"commission": 5.0, "slippage": 5.0, "label": "Almanya hissesi"},
    ("TSE", "hisse"): {"commission": 5.0, "slippage": 5.0, "label": "Japonya hissesi"},
    ("LSE", "hisse"): {"commission": 5.0, "slippage": 5.0, "tax": 25.0, "label": "Londra hissesi (damga vergisi)"},
    ("BIST", "endeks"): {"commission": 5.0, "slippage": 5.0, "label": "BIST endeksi (fon ya da vadeli)"},
    ("*", "endeks"): {"commission": 2.0, "slippage": 3.0, "label": "endeks (fon ya da vadeli)"},
    ("*", "emtia"): {"commission": 2.0, "slippage": 3.0, "label": "vadeli emtia"},
    ("*", "tahvil"): {"commission": 2.0, "slippage": 3.0, "label": "tahvil"},
    ("*", "kripto"): {"commission": 10.0, "slippage": 2.0, "label": "kripto"},  # Binance spot, indirimsiz: %0,1
    ("XETRA", "fon"): {"commission": 5.0, "slippage": 5.0, "label": "Avro borsa fonu"},  # G-2313
    ("*", "fon"): {"commission": 1.0, "slippage": 4.0, "label": "ABD borsa fonu"},  # G-1570
    ("*", "doviz"): {"commission": 1.0, "slippage": 2.0, "label": "döviz"},
}
TRY_FX = {"commission": 5.0, "slippage": 10.0, "label": "TL'li döviz (geniş makas)"}
UNKNOWN = {"commission": FALLBACK_BPS, "slippage": 0.0, "label": "bilinmeyen piyasa"}

NO_SHORT_MARKETS = {("BIST", "hisse")}


def _market(symbol: str) -> tuple[str, str, str] | None:
    try:
        row = get_symbol(symbol)
    except KeyError:
        return None
    return str(row["exchange"]), str(row["asset_class"]), str(row["currency"])


def cost_profile(symbol: str) -> dict:
    """Sembolün piyasasının maliyet profili: commission, slippage, (varsa) tax baz puanı ve Türkçe etiket."""
    market = _market(symbol)
    if market is None:
        return dict(UNKNOWN)
    exchange, asset_class, currency = market
    if asset_class == "doviz" and currency == "TRY":
        return dict(TRY_FX)
    profile = PROFILES.get((exchange, asset_class)) or PROFILES.get(("*", asset_class)) or UNKNOWN
    return dict(profile)


def trade_cost_bps(symbol: str) -> float:
    """İşlem başına toplam maliyet (baz puan)."""
    profile = cost_profile(symbol)
    return float(profile["commission"] + profile["slippage"] + profile.get("tax", 0.0))


def describe_cost(symbol: str) -> str:
    """Notlarda görünen açıklama: "BIST hissesi 20 bps (komisyon 10 + kayma 10)"."""
    profile = cost_profile(symbol)
    parts = f"komisyon {profile['commission']:g} + kayma {profile['slippage']:g}"
    if profile.get("tax"):
        parts += f" + vergi {profile['tax']:g}"
    return f"{profile['label']} {trade_cost_bps(symbol):g} bps ({parts})"


# --- Hacme göre kayma (G-310) --------------------------------------------------------------------------------------
# Yarım makas tahmini, Kyle-Obizhaeva (2016, Econometrica) "değişmezlik" modelinin makas terimi:
#   8,21 bps · (σ / 0,02) · (W / W*)^(-1/3),  W = σ · günlük dolar hacmi,  W* = 0,02 · 40 milyon $ (kıyas hissesi:
#   40 $ fiyat, 1 milyon lot/gün, günlük %2 oynaklık). Hacim 8 kat azalınca makas 2 kat artar.
# Günlük veriden makas tahmin eden OHLC yöntemleri (Abdi-Ranaldo) gerçek veride (715 sembol, 2016–2026) büyük
# hisselerde de ~30 bps verdi (oynaklık gürültüsü); bu yüzden hacim ve oynaklığa dayalı model seçildi.
# Kayma = max(piyasanın sabit kayması, tahmin), en çok MAX_SLIPPAGE_BPS: büyük hissede eski değer korunur.
# σ ve hacim önceki LIQ_WINDOW günden (o günün verisi kullanılmaz: geleceğe bakmaz); hacim medyanı (tek günlük
# patlama etkilemesin). Geçmiş LIQ_MIN_DAYS günden azsa ya da kur yoksa piyasanın sabit kayması.
# Kendi emrinin fiyatı oynatması (emir büyüklüğü / hacim) hesaba girmez: Vela'da hesap büyüklüğü yok.

SPREAD_BENCH_BPS = 8.21
BENCH_SIGMA = 0.02
BENCH_ACTIVITY = 0.02 * 40e6
LIQ_WINDOW = 60
LIQ_MIN_DAYS = 20
MAX_SLIPPAGE_BPS = 300.0


def spread_estimate_bps(sigma, dollar_volume):
    """Yarım makas tahmini (bps): günlük oynaklık (oran) ve günlük dolar hacminden; dizi de alır."""
    activity = sigma * dollar_volume
    return SPREAD_BENCH_BPS * (sigma / BENCH_SIGMA) * (activity / BENCH_ACTIVITY) ** (-1.0 / 3.0)


def liquidity_slippage(close: pd.Series, volume: pd.Series, usd_per_unit: pd.Series | None,
                       base_bps: float, traded: pd.Series | None = None) -> pd.Series:
    """Her gün için kayma (bps): max(base_bps, makas tahmini), tavanı MAX_SLIPPAGE_BPS.

    `close` ve `volume` aynı günler; `usd_per_unit` 1 birim fiyat parasının o günkü dolar değeri (None: zaten USD).
    `traded`: işlem tutarının fiyatı, temettüden arındırılmamış kapanış (G-2130; verilmezse `close`).
    Gün t'nin değeri sadece t'den önceki günlerden hesaplanır.
    """
    close = close.astype(float)
    turnover = (close if traded is None else traded.astype(float)) * volume.astype(float)  # eksik hacim (NaN) bilinmiyor sayılır: medyana girmez
    if usd_per_unit is not None:
        turnover = turnover * usd_per_unit.reindex(close.index)
    sigma = np.log(close).diff().rolling(LIQ_WINDOW, min_periods=LIQ_MIN_DAYS).std().shift(1)
    dollar_volume = turnover.rolling(LIQ_WINDOW, min_periods=LIQ_MIN_DAYS).median().shift(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        estimate = spread_estimate_bps(sigma, dollar_volume.where(dollar_volume > 0))
    # hacim 0 (işlem yok) ya da fiyat hiç oynamamış (σ = 0, tahmin tanımsız) → tavan; σ ya da hacim bilinmiyorsa
    # → sabit kayma
    known = sigma.notna() & dollar_volume.notna()
    estimate = estimate.where(~(known & ~np.isfinite(estimate)), MAX_SLIPPAGE_BPS)
    slip = estimate.clip(lower=base_bps, upper=max(MAX_SLIPPAGE_BPS, base_bps)).fillna(float(base_bps))
    return slip.astype(float).rename(None)


def uses_liquidity(symbol: str) -> bool:
    """Hacme göre kayma hissede ve borsa fonunda (G-1570; endeks, döviz, emtia hacmi anlamlı değil).

    `.HM` (Hamburg) kodları DAX'ın eski üyeleri: fiyat Hamburg'dan, ama işlem Xetra'daydı; küçük Hamburg hacmi
    büyük şirketi az işlem gören hisse gibi gösterirdi, bu yüzden sabit kayma kullanılır (G-996)."""
    if symbol.upper().endswith(".HM"):
        return False
    market = _market(symbol)
    return market is not None and market[1] in ("hisse", "fon")


def allow_shorts(symbol: str) -> bool:
    """Bu piyasada bireysel yatırımcı açığa satış yapabilir mi?"""
    market = _market(symbol)
    return market is None or market[:2] not in NO_SHORT_MARKETS


def restrict_shorts(positions: pd.Series, symbol: str) -> tuple[pd.Series, str | None]:
    """Açığa satışın kapalı olduğu piyasada kısa pozisyonları 0'a çeker; etkilenen gün varsa not döner."""
    if allow_shorts(symbol):
        return positions, None
    short_days = int((positions < 0).sum())
    if short_days == 0:
        return positions, None
    note = (f"{symbol}: BIST hisselerinde açığa satış bireysel yatırımcıya kapalı sayıldı; {short_days} gündeki "
            "kısa pozisyon nakitte beklendi.")
    return positions.clip(lower=0.0), note


# --- Tavan/taban (fiyat marjı) kuralı (G-169, Yağız 11.12) ---------------------------------------------------------
# BIST hisselerinde günlük fiyat değişimi sınırlıdır (bugün ±%10; geçmişi aşağıda). Kapanış tavandaysa o kapanıştan alım emri çoğu zaman
# dolmaz (satıcı yok), tabandaysa satış dolmaz. Motor bunu bilmezse momentum stratejileri iyi görünür. Gerçek veride
# (BIST 100, 2000–2026) ölçüm: 20 günlük kırılım stratejisinde yıllık getiri ortalama −0,7 puan, sert yükselişi
# izleyen stratejide −1,9 puan değişti (en kötü sembolde −25); 50/200 ortalama kesişiminde etkisi yok.
# Veri düzeltilmiş fiyat olduğu için sınır tam %10 değil: %9,5 ve üstü değişim ve kapanışın günün en yükseğinde (tavan)
# ya da en düşüğünde (taban) olması "kilitli" sayılır. "next_open"da işlem ertesi günün açılışında olduğu için o
# açılışın tavanda (açılış = en yüksek) ya da tabanda (açılış = en düşük) olmasına bakılır.
# Sınır tarihe göre değişti (G-1102; Borsa İstanbul duyuruları "Tek seans dönemi" 30.11.2015 ve 2020/20):
# - 27.11.2015'e kadar seans başına ±%10, baz fiyat önceki seansın ağırlıklı ortalaması: günlük veriden tam bilinemez;
#   eski yaklaşım (%9,5 ve günün ucunda kapanış) kalır.
# - 30.11.2015 – 12.03.2020: günlük ±%20, baz önceki kapanış: %10'luk hareket kilit değildir; eşik %19.
# - 13.03.2020'den beri günlük ±%10: eşik %9,5.

PRICE_LIMIT_MARKETS = {("BIST", "hisse")}
LIMIT_MOVE = 0.095
LIMIT_CHANGES = ((pd.Timestamp("2015-11-30"), 0.19), (pd.Timestamp("2020-03-13"), LIMIT_MOVE))  # (ilk gün, eşik)


def limit_moves(index: pd.DatetimeIndex) -> pd.Series:
    """Her işlem günü için "kilitli" sayılan en küçük günlük değişim (o gün geçerli sınıra göre)."""
    moves = np.full(len(index), LIMIT_MOVE)
    for first_day, move in LIMIT_CHANGES:
        moves[index >= first_day] = move
    return pd.Series(moves, index=index)


def has_price_limits(symbol: str) -> bool:
    """Bu piyasada günlük tavan/taban sınırı var mı (BIST hissesi)?"""
    market = _market(symbol)
    if market is None:  # katalogda yok: BIST hissesi soneki (endeksler XU… ile başlar)
        return symbol.upper().endswith(".IS") and not symbol.upper().startswith("XU")
    return market[:2] in PRICE_LIMIT_MARKETS


def locked_days(prices: pd.DataFrame, execution: str = "close") -> tuple[pd.Series, pd.Series]:
    """Her sinyal günü için (alım kilitli, satım kilitli) bool serileri.

    "close": sinyal günü kapanışı tavanda/tabanda mı. "next_open": ertesi günün açılışı tavanda/tabanda mı.
    "next_close": ertesi günün kapanışı (portföy hesabı "ertesi gün açılışı"nda pozisyonu bir gün geciktirip
    kapanıştan doldurur, `portfolio_measure.lag_for_execution`). Son gün için ertesi gün yok: kilitli değil.
    "open": o günün açılışı (kararı ve işlemi açılışta olan stratejiler, G-970).
    Önceki kapanışı olmayan ilk gün ve açılışı eksik (0 ya da boş) gün kilitli sayılmaz.
    """
    if execution not in ("close", "next_open", "next_close", "open"):
        raise ValueError(f"Bilinmeyen execution yöntemi: {execution}")
    # Sayı dizileriyle (G-1085): aynı hesap tablo işlemleriyle 25 yıllık veride çağrı başına 3,2 ms sürüyordu ve
    # toplu testte her hisse için dört kez yapılıyor. Boş değerle karşılaştırma yanlış sayılır: kilit değil.
    close = prices["close"].to_numpy(dtype=float)
    prev_close = np.concatenate([[np.nan], close[:-1]]) if len(close) else close
    price = prices["open"].to_numpy(dtype=float) if execution in ("next_open", "open") else close
    top, bottom = prices["high"].to_numpy(dtype=float), prices["low"].to_numpy(dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"):
        price = np.where(price > 0, price, np.nan)  # eksik açılış ölçümde önceki kapanışla doldurulur: kilit sayılmaz
        move = price / prev_close - 1.0
        room = 1e-9 * np.maximum(np.abs(price), 1.0)
        limit = limit_moves(prices.index).to_numpy()  # işlem gününün sınırı (aşağıda sinyal gününe kaydırılır)
        up = (move >= limit) & (np.abs(price - top) <= room)
        down = (move <= -limit) & (np.abs(price - bottom) <= room)
    if execution in ("next_open", "next_close"):  # ertesi günün kilidi sinyal gününe yazılır; son gün kilitli değil
        up, down = np.append(up[1:], False)[:len(up)], np.append(down[1:], False)[:len(down)]
    return pd.Series(up, index=prices.index), pd.Series(down, index=prices.index)


def _walk_days(target: np.ndarray, up: np.ndarray, down: np.ndarray, first: int) -> tuple[np.ndarray, int]:
    """`first` gününden sona, gün gün: kilitli günde istenen alım ya da satım yapılmaz, pozisyon önceki hâlinde kalır.
    `first`ten önce engel yoktur (pozisyon hedefe eşit). Döner: gerçekleşen pozisyonlar ve engellenen gün sayısı."""
    current, blocked = (float(target[first - 1]) if first else 0.0), 0
    held = []
    for wanted, no_buy, no_sell in zip(target[first:].tolist(), up[first:].tolist(), down[first:].tolist()):
        if (wanted > current and no_buy) or (wanted < current and no_sell):
            blocked += 1
        else:
            current = wanted
        held.append(current)
    out = target.copy()
    out[first:] = held
    return out, blocked


def block_locked_trades(positions: pd.Series, buy_locked: pd.Series, sell_locked: pd.Series) -> tuple[pd.Series, int]:
    """Kilitli günde istenen alım (pozisyon artışı) ya da satım (azalış) yapılmaz; pozisyon önceki hâlinde kalır ve
    ertesi gün hedefe yeniden gidilir. Döner: gerçekleşen pozisyonlar ve engellenen işlem günü sayısı.

    Günler yalnız ilk engelden sonra tek tek yürünür (G-1085): hiçbir alım ya da satım kilitli güne denk gelmiyorsa
    (çoğu hisse ve strateji) pozisyonlar olduğu gibi döner."""
    target = positions.to_numpy(dtype=float)
    up = buy_locked.reindex(positions.index, fill_value=False).to_numpy(dtype=bool)
    down = sell_locked.reindex(positions.index, fill_value=False).to_numpy(dtype=bool)
    before = np.concatenate([[0.0], target[:-1]]) if len(target) else target  # engel yokken bir önceki günün pozisyonu
    stuck = np.flatnonzero(((target > before) & up) | ((target < before) & down))
    out, blocked = _walk_days(target, up, down, int(stuck[0])) if len(stuck) else (target.copy(), 0)
    return pd.Series(out, index=positions.index, name=positions.name), blocked


def restrict_price_limits(positions: pd.Series, prices: pd.DataFrame, symbol: str, execution: str = "close",
                          locks: dict | None = None) -> tuple[pd.Series, str | None]:
    """Tavan/taban sınırı olan piyasada kilitli günlerdeki işlemleri erteler; etkilenen gün varsa not döner.

    `prices` sembolün yerel fiyatlarıdır (tarihleri pozisyonları kapsar; önceki gün de varsa ilk gün de ölçülür).
    `locks` (G-1290): aynı `prices` için art arda çağrıların paylaştığı sözlük (işlem anı → kilitli günler); verilirse
    kilitli günler işlem anı başına bir kez hesaplanır. Başka fiyatlar için aynı sözlük verilmez.
    """
    if not has_price_limits(symbol) or positions.empty:
        return positions, None
    if locks is None:
        up, down = locked_days(prices, execution)
    else:
        if execution not in locks:
            locks[execution] = locked_days(prices, execution)
        up, down = locks[execution]
    limited, blocked = block_locked_trades(positions, up, down)
    if blocked == 0:
        return positions, None
    note = (f"{symbol}: tavan/taban kuralı: kapanışı tavanda olan günde alım, tabanda olan günde satım yapılamadı "
            f"({blocked} gün); işlem ertesi güne kaldı.") if execution != "next_open" else (
        f"{symbol}: tavan/taban kuralı: açılışı tavanda olan günde alım, tabanda olan günde satım yapılamadı "
        f"({blocked} gün); işlem ertesi güne kaldı.")
    return limited, note
