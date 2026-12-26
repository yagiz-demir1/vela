"""Katmanlı stratejinin (vadeli, opsiyon; G-1220, G-1221) test varsayımlarıyla ölçümü: hesapları hazırlar, notları yazar.

Öteki stratejilerden farkı: boştaki para hep faiz kazanır (vadelinin ve opsiyonun fiyatında faiz vardır; faizsiz ölçüm
kaldıracı bedava gösterirdi), işlem kapanışta sayılır ve hesap yerel para biriminde yapılıp sonuç kurla çevrilir.
"""

from typing import Callable, Iterable

import numpy as np
import pandas as pd

from vela.data.cash import cash_series
from vela.data.option_vol import option_vol, source_name
from vela.data.rates import load_history
from vela.data.symbols import get_symbol
from vela.engine.layers import FUTURES, OPTION, SPOT, LayerRun, Leg, cut_legs, lagged_legs, masked_legs, trade_extremes, trade_gains
from vela.engine.market_rules import has_price_limits
from vela.engine.options import DIVIDEND_YIELD
from vela.indicators.coverage import PREFIX, ROLL_GAPS
from vela.research.layered import Account
from vela.ui.workshop import COLUMNS
from vela.web.assumptions import TOTAL_RETURN_INDEXES, Assumptions, symbol_currency

LATE_DAYS = 30  # oynaklık verisi testten bu kadar geç başlıyorsa uyarılır
# G-1365: katmanlı stratejide işlemin gerçekten yapıldığı zaman (opsiyon ve vadeli açılış fiyatı yok).
LAYERED_EXECUTIONS = {"close": "aynı gün kapanışı", "next_open": "ertesi gün kapanışı"}
RISK_WITH_LAYERS = ("Risk kuralları (zarar kes, boyut, azami düşüş) katmanlı stratejide (vadeli, opsiyon) "
                    "kullanılamaz; Risk penceresinden kapatıp yeniden dene.")
OWN_VOL_NOTE = ("Kodda verilen oynaklık varlığın gerçekleşen oynaklığı sayıldı ve 1,15 ile çarpıldı (piyasa opsiyonu bundan pahalı "
                "fiyatlar), kullanım fiyatı farkı eklendi; koda ayrıca çarpan yazma. S&P 500 ve NASDAQ-100'de g.hv(30) ile gerçek "
                "opsiyon endekslerinden fark yılda en çok yaklaşık 1,3 puan. Hissede gerçek opsiyon fiyatıyla karşılaştırılmadı; "
                "hata daha büyük olabilir.")


def layered_assumptions(assumptions: Assumptions, symbols: Iterable[str] = ()) -> tuple[Assumptions, list[str]]:
    """Katmanlı stratejide geçerli varsayımlar ve değişenlerin notu."""
    notes = []
    if assumptions.cash != "rate":
        notes.append("Boştaki para faiz kazandı: vadelinin ve opsiyonun fiyatında faiz vardır, faizsiz ölçüm kaldıracı "
                     "bedava gösterirdi. Varsayımlardaki \"faizsiz\" seçimi bu stratejide kullanılmadı.")
    if assumptions.limits == "market" and any(has_price_limits(symbol) for symbol in symbols):  # G-1406
        notes.append("Tavan/taban kuralı katmanlı stratejide uygulanmadı: kilitli günde de işlem yapılmış sayıldı.")
    return assumptions.model_copy(update={"cash": "rate", "limits": "none"}), notes


def account_for(symbol: str, prices: pd.DataFrame, legs: list[Leg], cost_bps: "float | pd.Series", assumptions: Assumptions,
                read_daily: Callable[[str], pd.DataFrame], measured_close: pd.Series, history: pd.DataFrame,
                member: np.ndarray | None = None) -> Account:
    """Sembolün hesabı. `prices`: ölçülen dönemin yerel mumları, `measured_close`: ölçüm para birimindeki kapanış,
    `history`: kesilmemiş yerel mumlar (oynaklık ısınsın), `member`: listenin üyesi olduğu günler."""
    index, currency = prices.index, symbol_currency(symbol)
    legs = cut_legs(legs, index)
    if member is not None:
        legs = masked_legs(legs, member)
    if assumptions.execution == "next_open":
        legs = lagged_legs(legs)
    needs_vol = any(leg.kind == OPTION and leg.vol is None for leg in legs)
    vol = option_vol(symbol, history["close"], read_daily) if needs_vol else None
    if needs_vol and vol is None:
        raise ValueError(f"{symbol} için oynaklık endeksi yok; opsiyonun oynaklığını kodda ver: "
                         "opsiyon(..., oynaklik=g.hv(30)).")
    rates = load_history(currency)
    if rates.empty and any(leg.kind != SPOT for leg in legs):  # 0 faizle kaldıraç bedava görünürdü
        raise ValueError(f"{currency} için politika faizi verisi yok; vadeli ve opsiyon ölçülemez.")
    rate = rates.reindex(rates.index.union(index)).ffill().reindex(index) if len(rates) else None
    if isinstance(cost_bps, pd.Series):
        cost_bps = cost_bps.reindex(cost_bps.index.union(index)).ffill().bfill().reindex(index)
    ratio = measured_close / prices["close"]
    return Account(close=prices["close"], legs=legs, cost_bps=cost_bps, cash_returns=cash_series(index, currency)["idle"],
                   rate=rate, index_vol=None if vol is None else vol.reindex(index), dividend=DIVIDEND_YIELD.get(symbol, 0.0),
                   fx=None if np.allclose(ratio, 1.0) else ratio)


def layer_notes(accounts: dict[str, Account], report: dict, assumptions: Assumptions) -> list[str]:
    """Sonuçla birlikte gösterilen açıklamalar: neyin tahmin olduğu, neyin hesaba girmediği."""
    legs = [leg for account in accounts.values() for leg in account.legs]
    kinds = {leg.kind for leg in legs}
    notes = []
    if assumptions.execution == "next_open":
        notes.append("Katmanlı stratejide işlemler ertesi günün kapanışında varsayıldı (opsiyon ve vadeli açılış fiyatı yok).")
    if len(accounts) > 1:
        notes.append("Her sembol ayrı hesap olarak ölçüldü; portföy hesapların eşit ağırlıklı ortalamasıdır.")
    if OPTION in kinds:
        notes += _option_notes(accounts, report)
    if FUTURES in kinds:
        notes += _futures_notes(accounts)
    if assumptions.shorts == "market" and any(has_price_limits(symbol) and leg.kind == FUTURES and (leg.target < 0).any()
                                              for symbol, account in accounts.items() for leg in account.legs):
        notes.append("BIST'te açığa satış yasağı hissenin kendisi içindir; vadeliyle açığa satış serbest sayıldı.")
    if any(account.fx is not None for account in accounts.values()):  # G-1420
        notes.append("İşlemlerin getirisi ve kâr faktörü varlığın kendi para biriminde; kur değişimi sadece toplam sonuçta.")
    for row in report["ruined"][:3]:
        notes.append(f"Sermaye bitti: {row['symbol']}, {row['date']}. O günden sonra hesap 0'da kaldı.")
    return notes


def _option_notes(accounts: dict[str, Account], report: dict) -> list[str]:
    indexed = [symbol for symbol, account in accounts.items() if account.index_vol is not None]
    own = any(leg.kind == OPTION and leg.vol is not None for account in accounts.values() for leg in account.legs)
    names = sorted({name for symbol in indexed for name in [source_name(symbol)] if name})
    source = (f"{', '.join(names)} (oynaklık endeksi) ile faizden" if names else "kodda verilen oynaklık ile faizden")
    notes = [f"Tahmini prim: ücretsiz geçmiş opsiyon fiyatı yok; prim {source} hesaplandı."]
    if own:  # G-1280
        notes.append(OWN_VOL_NOTE)
    if set(indexed) - {"^GDAXI"}:
        notes.append("Prim tahmini S&P 500 ve NASDAQ-100'ün gerçek opsiyon endeksleriyle karşılaştırıldı: uzun dönemde fark yılda "
                     "en çok yaklaşık 1 puan, tek ayda genelde 0,5–0,8 puan, sert düşüşte 2 puan ve üstü.")
    if "^GDAXI" in indexed:  # G-1282
        notes.append("Prim DAX'ta gerçek opsiyon fiyatıyla karşılaştırılmadı (ücretsiz veri yok). Oynaklık tahmini yerine gerçek "
                     "VDAX endeksi konunca sonuç 2005–2024'te yılda en çok 0,6 puan değişti; 2005 öncesi denetlenemedi, "
                     "2000–2004'te satım opsiyonu olasılıkla olduğundan ucuz.")
    notes.append("Vade haftasının şansı opsiyonlu sonucu yılda 1–3 puan oynatabilir.")
    if any(leg.kind == OPTION and leg.term > 45 for account in accounts.values() for leg in account.legs):
        notes.append("45 günden uzun vadeli opsiyonda prim tahmini daha zayıftır (oynaklık endeksleri 30 günlüktür).")
    late = {}
    for symbol, account in accounts.items():
        if account.index_vol is None:
            continue
        first = account.index_vol.first_valid_index()
        if first is None or (first - account.close.index[0]).days > LATE_DAYS:
            late[symbol] = first
    for symbol, first in list(late.items())[:3]:
        name = source_name(symbol)
        notes.append(f"{PREFIX} {symbol} için oynaklık verisi ({name}) bu dönemde yok; opsiyon alınmadı." if first is None else
                     f"{PREFIX} {symbol} için oynaklık verisi ({name}) {first:%d.%m.%Y} gününde başlıyor; öncesinde opsiyon "
                     "alınmadı, öteki katmanlar çalıştı.")
    if report["waiting_days"] and not late:
        notes.append(f"{report['waiting_days']} günde oynaklık verisi olmadığı için opsiyon alınamadı.")
    return notes


def _futures_notes(accounts: dict[str, Account]) -> list[str]:
    notes = ["Vadelinin fiyatı endeksin (ya da varlığın) kapanışından ve faizden hesaplandı; vade farkı faiz kadar sayıldı. "
             "Teminat her gün kapanışta denetlendi, gün içi teminat çağrısı görülmez."]
    price_only, rolled, fx = [], [], []
    for symbol in accounts:
        try:
            info = get_symbol(symbol)
        except KeyError:
            continue
        if info["asset_class"] == "endeks" and symbol not in TOTAL_RETURN_INDEXES:
            price_only.append(symbol)
        if info["asset_class"] == "emtia" and symbol not in ROLL_GAPS:  # onların kendi uyarısı var (G-1520)
            rolled.append(symbol)
        if info["asset_class"] == "doviz":
            fx.append(symbol)
    if price_only:
        notes.append("Fiyat endeksinde temettü hesapta yok: vadelide alış yılda yaklaşık temettü oranı kadar olduğundan kötü, "
                     "açığa satış o kadar iyi görünür.")
    if rolled:
        notes.append(f"{', '.join(rolled[:3])}: Yahoo'nun fiyatı en yakın vadelerin birleşimidir; vade değişimindeki fiyat "
                     "farkı getiri gibi görünür. Petrol, gaz ve tarımda sonuç gerçekte alınandan belirgin sapabilir.")
    if fx:
        notes.append(f"{', '.join(fx[:3])}: vadelide yabancı paranın faizi hesapta yok; alış o faiz kadar kötü, satış o "
                     "kadar iyi görünür.")
    return notes


def layered_trades(account: Account, run: LayerRun) -> pd.DataFrame:
    """Tek testin işlem listesi: `trade_list` sütunları ve `katman`. Fiyatlar dayanak varlığın kapanışıdır; `getiri`
    işlemin kazandırdığı paranın girişteki sermayeye oranıdır (prim, kaldıraç ve maliyet dahil), varlığın fiyat değişimi değil.
    `en_kotu`, `en_iyi`: aynı ölçünün işlem sürerken kapanışlardaki ucu (G-1420)."""
    close, last = account.close, len(account.close) - 1
    rows = []
    for (at, start, end), gain, (worst, best) in zip(run.trades, trade_gains(run), trade_extremes(run)):
        leg = account.legs[at]
        open_ = end == last
        rows.append({"giris_tarihi": close.index[start], "giris_fiyati": float(close.iloc[start]),
                     "cikis_tarihi": pd.NaT if open_ else close.index[end], "cikis_fiyati": np.nan if open_ else float(close.iloc[end]),
                     "yon": "uzun" if leg.target.iloc[start] > 0 else "kisa", "getiri": float(gain), "gun": end - start,
                     "en_kotu": worst, "en_iyi": best, "net_getiri": float(gain),
                     "katman": leg.kind if leg.kind != OPTION else ("alım opsiyonu" if leg.call else "satım opsiyonu")})
    return pd.DataFrame(rows, columns=[*COLUMNS, "en_kotu", "en_iyi", "net_getiri", "katman"])
