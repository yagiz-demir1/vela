"""Katmanlı strateji (G-1220 vadeli, G-1221 opsiyon): spot + vadeli + opsiyon aynı hesapta, gün gün.

Strateji kodu (giriş, çıkış) yerine katman listesi döndürür; her katmanın hedefi günlük bir seridir:

    return [spot(1.0), vadeli(-0.5 * riskli), opsiyon("satim", kullanim=95, vade=30, kosul=riskli)]

Hesap kuralları (bir sembol, sermaye 1'den başlar, karar ve işlem günün kapanışında):
- Boştaki para (teminat dahil) faiz kazanır; eksiye düşerse aynı faizi öder.
- Vadelinin fiyatı ayrıca saklanmaz: günlük kazancı = adet · (bugünkü fiyat − dünkü fiyat · (1 + günlük faiz)). Yani
  kaldıracın finansmanı fiyatın içindedir; -1 vadeli, `run_backtest`'in vadeliyle açığa satışıyla aynıdır (G-1038).
- Adet, hedef değişene kadar sabittir (G-1070): kaldıraç fiyatla birlikte oynar. `denge=N`: N işlem gününde bir hedefe
  geri getirilir. Opsiyon alınıp satıldığı gün spot da hedefe gelir (prim spot satılarak ödenir, gizli borç birikmez).
- Vade geçişi: `gecis_ay` ayda bir, ayın üçüncü cumasından bir hafta önce, pozisyon yeni vadeye taşınır; maliyeti
  `gecis_bps` (yazılmazsa iki işlem maliyeti: eskisini kapat, yenisini aç).
- Teminat çağrısı günlük kapanışta bakılır (uzlaşma fiyatı gibi): sermaye sürdürme teminatının altına inerse vadeliler
  ve açık satılmış opsiyonlar başlangıç teminatına sığacak kadar küçültülür. Sermaye biterse hesap 0'da kalır.
- Hedeflerin istediği toplam teminat sermayeyi aşamaz (`prepared_legs` hata verir).
- Opsiyon: prim `engine/options.py`'den; vadesi `vade` güne en yakın aylık vadedir (ayın üçüncü cuması). Vade dolunca
  nakit uzlaşır ve koşul sürüyorsa aynı gün yenisi alınır; koşul bitince kalan opsiyon o günün primiyle kapatılır.
  `makas`: her alım satımda primin yüzdesi kadar maliyet.
"""

from dataclasses import dataclass, fields, replace
from typing import NamedTuple

import numpy as np
import pandas as pd

from vela.engine.options import REALIZED_TO_INDEX, intrinsic, option_price, strike_vol
from vela.metrics.year import days_per_year

SPOT, FUTURES, OPTION = "spot", "vadeli", "opsiyon"
MAINTENANCE = 1.1  # başlangıç teminatı / sürdürme teminatı
# Açık satılmış opsiyon: max(%15 · fiyat − kullanıma uzaklık, %10 · fiyat). Borsanın istediği prim eklenmez: sermaye zaten
# opsiyonun bugünkü primi borç düşülerek hesaplanır.
SHORT_OPTION_MARGIN = (0.15, 0.10)
MIN_TERM, MAX_TERM = 20, 100  # opsiyon vadesi (gün): oynaklık endeksi 30 günlüktür, uzak vadede tahmin bozulur
MIN_VOL_PCT = 2  # oynaklık hiçbir gün bu yüzdeye varmıyorsa kesir olarak yazılmıştır (0.2 = yüzde 20; G-1367)
MAX_LEGS = 6
CALLS = {"alim": True, "call": True, "satim": False, "put": False}


@dataclass(frozen=True)
class Leg:
    """Bir katman. `target`: spotta sermaye payı, vadelide kaldıraç (eksi: açığa satış), opsiyonda adet (eksi: satma)."""
    kind: str
    target: object  # kodda sayı ya da seri; `prepared_legs`ten sonra günlük seri
    margin: float = 0.10
    roll_months: int = 3
    roll_bps: float | None = None
    rebalance: int = 0
    call: bool = False
    strike: float = 0.95
    term: int = 30
    spread: float = 0.03
    vol: object = None  # gerçekleşen oynaklık, yıllık yüzde; None: sembolün oynaklık endeksi


def leg_settings(leg: Leg) -> list:
    """Katmanın gün gün değişmeyen ayarları (tür, teminat, kullanım, vade ...): son fiyattan seçilirse geleceğe bakıyordur."""
    settings = [getattr(leg, item.name) for item in fields(leg) if item.name not in ("target", "vol")]
    return ["" if value is None else value for value in settings]


def _between(name: str, value, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)) or not low <= value <= high:
        raise ValueError(f"{name} {low:g} ile {high:g} arasında bir sayı olmalı.")
    return float(value)


def spot(oran=1.0, denge: int = 0) -> Leg:
    """Varlığın kendisi: `oran` sermayenin payı (0–1). Açığa satış ve kaldıraç için `vadeli`."""
    return Leg(SPOT, oran, rebalance=int(_between("denge", denge, 0, 1000)))


def vadeli(kaldirac, teminat: float = 10, gecis_ay: int = 3, gecis_bps: float | None = None, denge: int = 0) -> Leg:
    """Vadeli işlem: `kaldirac` sermayenin kaç katı (2: iki kat alış, -0.5: yarısı kadar açığa satış). `teminat`: yüzde."""
    return Leg(FUTURES, kaldirac, margin=_between("teminat", teminat, 1, 100) / 100,
               roll_months=int(_between("gecis_ay", gecis_ay, 1, 12)),
               roll_bps=None if gecis_bps is None else _between("gecis_bps", gecis_bps, 0, 1000),
               rebalance=int(_between("denge", denge, 0, 1000)))


def opsiyon(tur: str, kullanim: float = 95, vade: int = 30, adet=1.0, kosul=True, makas: float = 3, oynaklik=None) -> Leg:
    """Opsiyon: `tur` "satim" (put) ya da "alim" (call); `kullanim` alındığı günkü fiyatın yüzdesi; `adet` 1: sermayenin
    tamamı kadar varlık için bir opsiyon, eksi: opsiyon satma. `kosul` doğruyken tutulur, vade dolunca yenilenir.
    `oynaklik`: varlığın gerçekleşen oynaklığı (`g.hv(30)`); piyasa primi ve kullanım fiyatı farkı burada eklenir."""
    if tur not in CALLS:
        raise ValueError('opsiyon türü "satim" ya da "alim" olmalı.')
    return Leg(OPTION, adet * kosul, call=CALLS[tur], strike=_between("kullanim", kullanim, 50, 200) / 100,
               term=int(_between("vade", vade, MIN_TERM, MAX_TERM)), spread=_between("makas", makas, 0, 50) / 100, vol=oynaklik)


def konum(giris: pd.Series, cikis: pd.Series) -> pd.Series:
    """Giriş ve çıkış koşulundan 1/0 serisi: girişte 1 olur, çıkışa kadar kalır (giriş önceliklidir)."""
    events = np.where(giris, 1.0, np.where(cikis, 0.0, np.nan))
    return pd.Series(events, index=giris.index).ffill().fillna(0.0)


CODE_NAMES = {"spot": spot, "vadeli": vadeli, "opsiyon": opsiyon, "konum": konum}


def is_layered(result) -> bool:
    """Strateji fonksiyonu katman mı döndürdü (tek katman ya da liste)?"""
    return isinstance(result, Leg) or (isinstance(result, (list, tuple)) and any(isinstance(item, Leg) for item in result))


def _daily(value, index: pd.DatetimeIndex, name: str) -> pd.Series:
    if isinstance(value, pd.Series):
        if not value.index.equals(index):
            raise ValueError(f"{name} serisinin tarihleri fiyatlarla aynı olmalıdır.")
        values = pd.to_numeric(value).to_numpy(dtype=float, na_value=np.nan)
    elif isinstance(value, (bool, int, float, np.integer, np.floating, np.bool_)):
        if value != value:
            raise ValueError(f"{name} boş (NaN): bir sayı yaz.")  # seride boş gün ısınmadır, tek sayıda hatadır
        values = np.full(len(index), float(value))
    else:
        raise ValueError(f"{name} bir sayı ya da pandas serisi olmalıdır.")
    if np.isinf(values).any():
        raise ValueError(f"{name} sonsuz değer içeriyor (sıfıra bölme olabilir).")
    return pd.Series(values, index=index)


def prepared_legs(result, index: pd.DatetimeIndex, check_units: bool = True) -> list[Leg]:
    """Kodun döndürdüğü katmanlar, hedefleri günlük seri olarak; kural dışıysa ValueError. Boş gün (ısınma) 0 sayılır.

    `check_units=False`: oynaklığın birimi denetlenmez. Geleceğe bakma denetimi kesilmiş veriyle çalışır; sakin geçen
    ilk yıllar tek başına "kesir yazılmış" gibi görünür."""
    legs = [result] if isinstance(result, Leg) else list(result)
    if not all(isinstance(leg, Leg) for leg in legs):
        raise ValueError("Katman listesinde sadece spot(...), vadeli(...) ve opsiyon(...) olabilir.")
    if len(legs) > MAX_LEGS:
        raise ValueError(f"En çok {MAX_LEGS} katman yazılabilir.")
    ready = []
    for leg in legs:
        target = _daily(leg.target, index, f"{leg.kind} hedefi").fillna(0.0)
        if leg.kind == SPOT and not target.between(0, 1).all():
            raise ValueError("spot oranı 0 ile 1 arasında olmalı; kaldıraç ve açığa satış için vadeli(...) kullan.")
        if leg.kind == FUTURES and (target.abs() * leg.margin > 1 + 1e-9).any():
            raise ValueError(f"Kaldıraç {target.abs().max():g} olamaz: %{100 * leg.margin:g} teminatla en çok {1 / leg.margin:g}.")
        if leg.kind == OPTION and (target.abs() > 10).any():
            raise ValueError("opsiyon adedi -10 ile 10 arasında olmalı.")
        vol = None if leg.vol is None else _daily(leg.vol, index, "oynaklik")
        # Ortanca: kesir yazılmış seride tek bir sıçrama günü (2,1 = %210) hatayı gizlemesin
        if vol is not None and (vol.min() < 0 or (check_units and vol.median() < MIN_VOL_PCT)):
            raise ValueError("oynaklik yüzde olarak yazılmalı: yüzde 20 için 0.2 değil 20 (ya da g.hv(30)).")
        ready.append(replace(leg, target=target, vol=vol))
    if sum((leg.target for leg in ready if leg.kind == SPOT), pd.Series(0.0, index=index)).max() > 1 + 1e-9:
        raise ValueError("spot katmanlarının toplamı 1'i geçemez.")
    if (_target_margin(ready, index) > 1 + 1e-9).any():
        raise ValueError("Katmanların istediği toplam teminat sermayeyi aşıyor: kaldıraçları ya da satılan opsiyon adedini düşür.")
    return ready


def _target_margin(legs: list[Leg], index: pd.DatetimeIndex) -> pd.Series:
    """Hedeflerin istediği başlangıç teminatı (sermayenin katı): vadeliler ve karşılıksız satılan opsiyonlar birlikte."""
    zero = pd.Series(0.0, index=index)
    futures = sum((leg.target.abs() * leg.margin for leg in legs if leg.kind == FUTURES), zero)
    sold = {call: sum(((-leg.target).clip(lower=0) for leg in legs if leg.kind == OPTION and leg.call == call), zero)
            for call in (True, False)}
    naked = (sold[True] - net_exposure(legs, index).clip(lower=0)).clip(lower=0) + sold[False]
    return futures + SHORT_OPTION_MARGIN[0] * naked


def net_exposure(legs: list[Leg], index: pd.DatetimeIndex) -> pd.Series:
    """Spot ve vadelilerin toplam hedefi (opsiyon hariç)."""
    return sum((leg.target for leg in legs if leg.kind != OPTION), pd.Series(0.0, index=index))


def roll_days(index: pd.DatetimeIndex, months: int) -> np.ndarray:
    """Vade geçişi günleri: vade ayının (`months` ayda bir) üçüncü cumasından bir hafta öncesi ya da sonraki ilk işlem günü."""
    out = np.zeros(len(index), dtype=bool)
    if not len(index):
        return out
    days = index.normalize()
    if days.tz is not None:
        days = days.tz_localize(None)
    for month in pd.period_range(days[0], days[-1], freq="M"):
        if (12 * month.year + month.month) % months:
            continue
        first = month.start_time
        due = first + pd.Timedelta(days=(4 - first.dayofweek) % 7 + 7)
        at = int(days.searchsorted(due))
        if 0 < at < len(days) and days[at - 1] < due:
            out[at] = True
    return out


def third_fridays(first: float, last: float) -> np.ndarray:
    """İki gün (1970'ten beri gün sayısı) arasındaki aylık opsiyon vadeleri: ayların üçüncü cumaları."""
    months = np.arange(np.datetime64(int(first), "D").astype("datetime64[M]"),
                       np.datetime64(int(last), "D").astype("datetime64[M]") + np.timedelta64(1, "M"))
    months = months.astype("datetime64[D]").astype(int)
    return months + (4 - (months + 3) % 7) % 7 + 14  # 1970-01-01 perşembe; pazartesi 0


class LayerRun(NamedTuple):
    """`contributions`: gün × katman (son sütun boştaki paranın faizi), o günkü getiriye katkı; toplamı `returns`tür.
    `resize`: gün × katman; günün sonunda hesap büyütülüp küçültülürse katmanın maliyeti, değişen sermayeye oranla (G-2129)."""
    returns: pd.Series
    equity: pd.Series
    contributions: np.ndarray
    trades: list[tuple[int, int, int]]  # (katman, ilk gün, son gün)
    stats: dict
    resize: np.ndarray


@dataclass
class _Held:
    """Katmanın açık pozisyonu ve sayaçları."""
    units: float = 0.0
    price: float = 0.0  # opsiyonun son primi
    strike: float = 0.0
    expiry: float = 0.0  # gün numarası
    traded: int = 0  # son hedefe getirildiği gün
    since: int = 0
    cost: float = 0.0  # sermayeye oran olarak toplam
    premium: float = 0.0
    payoff: float = 0.0
    rolls: int = 0


def _index_vol(leg: Leg, index_vol: pd.Series | None, n: int) -> list[float]:
    """Opsiyon katmanının günlük oynaklığı, oynaklık endeksi ölçüsünde (kesir). Kodda verilen gerçekleşen oynaklık endeks
    karşılığına çevrilir (G-1280): iki yolda da aynı kullanım fiyatı düzeltmesi (`strike_vol`) uygulanır."""
    if leg.vol is not None:
        return (leg.vol.to_numpy(dtype=float) * REALIZED_TO_INDEX / 100).tolist()
    return [float("nan")] * n if index_vol is None else (index_vol.to_numpy(dtype=float) / 100).tolist()


def run_layers(close: pd.Series, legs: list[Leg], cost_bps: "float | pd.Series" = 0.0, cash_returns: pd.Series | None = None,
               rate: pd.Series | None = None, index_vol: pd.Series | None = None, dividend: float = 0.0,
               cost_multiple: float = 1.0) -> LayerRun:
    """Katmanların günlük hesabı (kurallar modülün başında).

    `cash_returns`: nakdin günlük getirisi; `rate`: yıllık faiz (yüzde, opsiyon primi için); `index_vol`: oynaklık endeksi
    (yıllık yüzde); boş olduğu günlerde yeni opsiyon alınmaz. `cost_multiple`: bütün maliyetler bu katla (iki kat maliyet denemesi).
    """
    index, n = close.index, len(close)
    price = close.to_numpy(dtype=float).tolist()
    zero = np.zeros(n)
    cash_rate = (zero if cash_returns is None else cash_returns.to_numpy(dtype=float)).tolist()
    annual = (zero if rate is None else rate.fillna(0.0).to_numpy(dtype=float) / 100).tolist()
    costs = (np.broadcast_to(np.asarray(cost_bps, dtype=float), n) * cost_multiple / 10000).tolist()
    days = index.to_numpy().astype("datetime64[D]").astype(float).tolist()
    targets = [leg.target.to_numpy(dtype=float).tolist() for leg in legs]
    vols = [_index_vol(leg, index_vol, n) if leg.kind == OPTION else None for leg in legs]
    rolling = [roll_days(index, leg.roll_months) if leg.kind == FUTURES else None for leg in legs]
    held = [_Held() for _ in legs]
    shares = np.zeros((n, len(legs) + 1))
    equity, resize = np.zeros(n), np.zeros((n, len(legs)))
    trades: list[tuple[int, int, int]] = []
    calls: list[int] = []
    waiting = 0  # koşul doğru ama oynaklık verisi yok
    peak_leverage = 0.0
    capital = cash = 1.0
    ruined = None
    expiries = third_fridays(days[0], days[-1] + MAX_TERM + 40)

    def expiry_for(day: float, term: int) -> float:
        """Vadesi istenen güne en yakın aylık opsiyon."""
        later = expiries[expiries >= day + MIN_TERM - 5]
        return float(later[np.argmin(np.abs(later - day - term))])

    def value(at: int, i: int) -> float:
        """i. günde opsiyonun primi."""
        leg, now = legs[at], held[at]
        vol, left = vols[at][i], now.expiry - days[i]
        if vol != vol:  # oynaklık verisi o gün yok: son bilinen
            vol = next((v for v in reversed(vols[at][:i]) if v == v), 0.2)
        return option_price(leg.call, price[i], now.strike, left, strike_vol(vol, price[i], now.strike, left), annual[i], dividend)

    for i in range(n):
        now = price[i]
        before = capital
        settled = False
        if i:
            interest = cash * cash_rate[i]
            shares[i, -1] = interest / before
            cash += interest
            for at, leg in enumerate(legs):
                pos = held[at]
                if not pos.units:
                    continue
                if leg.kind == SPOT:
                    gain = pos.units * (now - price[i - 1])
                elif leg.kind == FUTURES:
                    gain = pos.units * (now - price[i - 1] * (1 + cash_rate[i]))
                    cash += gain
                else:
                    due = days[i] >= pos.expiry
                    fresh = intrinsic(leg.call, now, pos.strike) if due else value(at, i)
                    gain = pos.units * (fresh - pos.price)
                    pos.price = fresh
                    if due:
                        cash += pos.units * fresh
                        pos.payoff += pos.units * fresh / before
                        trades.append((at, pos.since, i))
                        pos.units, settled = 0.0, True
                shares[i, at] += gain / before
        spot_value = sum(held[at].units for at, leg in enumerate(legs) if leg.kind == SPOT) * now
        capital = cash + spot_value + sum(held[at].units * held[at].price for at, leg in enumerate(legs) if leg.kind == OPTION)
        if capital <= 0:
            ruined = i
            shares[i, :] *= -1.0 / shares[i].sum()  # kayıp sermayeyle sınırlı
            trades += [(at, held[at].since, i) for at in range(len(legs)) if held[at].units]
            break

        # Vade geçişi ve teminat
        spent = [0.0] * len(legs)
        for at, leg in enumerate(legs):
            if leg.kind == FUTURES and i and rolling[at][i] and held[at].units and targets[at][i]:
                bps = 2 * costs[i] if leg.roll_bps is None else leg.roll_bps * cost_multiple / 10000
                spent[at] += bps * abs(held[at].units) * now
                held[at].rolls += 1
        needed, floor = _margin(legs, held, now)
        if capital - sum(spent) < floor:
            calls.append(i)
            keep = max(capital, 0.0) / needed
            for at, leg in enumerate(legs):
                pos = held[at]
                if leg.kind == FUTURES and pos.units:
                    spent[at] += costs[i] * abs(pos.units) * (1 - keep) * now
                    pos.units *= keep
                elif leg.kind == OPTION and pos.units < 0:
                    bought = pos.units * (1 - keep)
                    cash += bought * pos.price
                    spent[at] += leg.spread * cost_multiple * abs(bought) * pos.price
                    pos.units *= keep

        # Opsiyonlar: kapat, aç
        moved = settled
        for at, leg in enumerate(legs):
            if leg.kind != OPTION:
                continue
            pos, want = held[at], targets[at][i]
            if pos.units and (not want or want * pos.units < 0):
                spent[at] += leg.spread * cost_multiple * abs(pos.units) * pos.price
                cash += pos.units * pos.price
                pos.payoff += pos.units * pos.price / capital
                trades.append((at, pos.since, i))
                pos.units, moved = 0.0, True
            if pos.units and want != targets[at][i - 1]:  # adet değişti: fark o günün primiyle alınır ya da satılır
                change = want * capital / now - pos.units
                spent[at] += leg.spread * cost_multiple * abs(change) * pos.price
                cash -= change * pos.price
                if change * pos.units > 0:
                    pos.premium += change * pos.price / capital
                else:
                    pos.payoff -= change * pos.price / capital
                pos.units, moved = pos.units + change, True
            if want and not pos.units:
                if vols[at][i] != vols[at][i]:
                    waiting += 1
                    continue
                pos.strike, pos.expiry, pos.since = leg.strike * now, expiry_for(days[i], leg.term), i
                pos.price = value(at, i)
                pos.units, moved = want * capital / now, True
                cash -= pos.units * pos.price
                pos.premium += pos.units * pos.price / capital
                spent[at] += leg.spread * cost_multiple * abs(pos.units) * pos.price

        # Spot ve vadeli: hedef değiştiyse, denge günü geldiyse ya da (spotta) opsiyon alınıp satıldıysa
        due_legs = []
        for at, leg in enumerate(legs):
            if leg.kind == OPTION:
                continue
            want, pos = targets[at][i], held[at]
            changed = want != (targets[at][i - 1] if i else 0.0)
            periodic = leg.rebalance and want and i - pos.traded >= leg.rebalance
            if changed or periodic or (moved and leg.kind == SPOT and want):
                due_legs.append(at)
        options_value = sum(held[at].units * held[at].price for at, leg in enumerate(legs) if leg.kind == OPTION)
        for at in due_legs:
            base = capital - options_value if legs[at].kind == SPOT else capital
            spent[at] += costs[i] * abs(targets[at][i] * base - held[at].units * now)
        total = sum(spent)
        if total:
            for at, amount in enumerate(spent):
                shares[i, at] -= amount / before
                held[at].cost += amount / before
            capital -= total
            cash -= total
        for at in due_legs:
            leg, pos, want = legs[at], held[at], targets[at][i]
            base = capital - options_value if leg.kind == SPOT else capital
            units = want * max(base, 0.0) / now
            if pos.units and units * pos.units <= 0:
                trades.append((at, pos.since, i))
            if units and units * pos.units <= 0:
                pos.since = i
            if leg.kind == SPOT:
                cash -= (units - pos.units) * now
            pos.units, pos.traded = units, i
        if capital <= 0:
            ruined = i
            break
        equity[i] = capital
        gross = sum(abs(held[at].units) for at, leg in enumerate(legs) if leg.kind != OPTION) * now
        peak_leverage = max(peak_leverage, gross / capital)
        for at, leg in enumerate(legs):
            size = abs(held[at].units) / capital
            resize[i, at] = size * (leg.spread * cost_multiple * held[at].price if leg.kind == OPTION else costs[i] * now)
    else:
        trades += [(at, held[at].since, n - 1) for at in range(len(legs)) if held[at].units]

    still_open = set() if ruined is not None else {(at, held[at].since) for at in range(len(legs)) if held[at].units}
    curve = pd.Series(equity, index=index)
    return LayerRun(curve.pct_change().fillna(0.0), curve, shares, sorted(trades, key=lambda t: (t[1], t[0])), {
        "margin_calls": [index[i].date().isoformat() for i in calls], "peak_leverage": peak_leverage, "waiting": waiting,
        "open": still_open,  # (katman, ilk gün): son günün sonunda da elde
        "ruined": None if ruined is None else index[ruined].date().isoformat(),
        "legs": [{"cost": pos.cost, "premium": pos.premium, "payoff": pos.payoff, "rolls": pos.rolls} for pos in held]}, resize)


def _margin(legs: list[Leg], held: list[_Held], now: float) -> tuple[float, float]:
    """(başlangıç, sürdürme) teminatı. Net alış pozisyonuyla (spot + vadeliler) karşılanan alım opsiyonu satışı teminat istemez."""
    futures = [(leg, pos.units) for leg, pos in zip(legs, held) if leg.kind == FUTURES and pos.units]
    needed = sum(leg.margin * abs(units) for leg, units in futures) * now
    floor = needed / MAINTENANCE
    cover = max(sum(pos.units for leg, pos in zip(legs, held) if leg.kind != OPTION), 0.0)
    for leg, pos in zip(legs, held):
        if leg.kind != OPTION or pos.units >= 0:
            continue
        short = -pos.units
        if leg.call:
            covered = min(short, cover)
            short, cover = short - covered, cover - covered
        out = max(pos.strike - now, 0.0) if leg.call else max(now - pos.strike, 0.0)
        amount = short * max(SHORT_OPTION_MARGIN[0] * now - out, SHORT_OPTION_MARGIN[1] * now)
        needed += amount
        floor += amount
    return needed, floor


def trade_days(run: LayerRun) -> list[tuple[int, int, int]]:
    """İşlemin kazancının yazıldığı günler: (katman, ilk gün, son gün), iki uç dahil. Vadesi dolan opsiyonun yerine aynı
    gün yenisi alındıysa o gün eskisinindir (yenisinin alım maliyeti de), iki işlemde birden sayılmaz."""
    ends: dict[int, int] = {}
    days = []
    for at, start, end in run.trades:
        days.append((at, start + 1 if ends.get(at) == start else start, end))
        ends[at] = end
    return days


def _money(run: LayerRun, costs: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Her günün başındaki sermaye ve katmanların o güne kadar kazandırdığı para (ikisinde de bir satır fazla).
    `costs`: gün × katman, hesabın dışında kapanışta ödenen maliyet (portföyde payları eşitlemek), sermayeye oran."""
    before = np.concatenate([[1.0], run.equity.to_numpy()])  # son öğe: son gün açılan, sayılacak günü olmayan işlem
    earned = run.contributions * before[:-1, None]
    if costs is not None:
        earned[:, :-1] -= costs * before[1:, None]
    return before, np.vstack([np.zeros(earned.shape[1]), np.cumsum(earned, axis=0)])


def trade_extremes(run: LayerRun, costs: np.ndarray | None = None) -> list[tuple[float, float]]:
    """İşlem başına (en kötü ≤ 0, en iyi ≥ 0): işlem sürerken `trade_gains` ölçüsündeki getirinin kapanışlardaki ucu (G-1420).
    Opsiyonun gün içi fiyatı bilinmediğinden gün içi uçlar görülmez."""
    before, money = _money(run, costs)
    ranges = []
    for at, first, end in trade_days(run):
        path = (money[first + 1:end + 2, at] - money[first, at]) / before[first] if first <= end else np.zeros(1)
        ranges.append((float(min(path.min(), 0.0)), float(max(path.max(), 0.0))))
    return ranges


def trade_gains(run: LayerRun, costs: np.ndarray | None = None) -> np.ndarray:
    """İşlem başına getiri: işlem boyunca kazanılan paranın, ilk günün başındaki sermayeye oranı (maliyetler dahil; `costs`: `_money`).
    Günlük katkıların düz toplamı değildir: kaldıraçlı uzun işlemde o toplamın işareti bile yanlış olabilir (G-1281)."""
    before, money = _money(run, costs)
    return np.array([(money[end + 1, at] - money[first, at]) / before[first] if first <= end else 0.0
                     for at, first, end in trade_days(run)])


def cut_legs(legs: list[Leg], index: pd.DatetimeIndex) -> list[Leg]:
    """Katmanların `index` günlerindeki hedefleri (dönem ya da final kesimi)."""
    return [replace(leg, target=leg.target.loc[index], vol=None if leg.vol is None else leg.vol.loc[index]) for leg in legs]


def masked_legs(legs: list[Leg], inside: np.ndarray) -> list[Leg]:
    """`inside` yanlışken bütün hedefler 0 (sembol o gün listenin üyesi değil)."""
    return [replace(leg, target=leg.target.where(inside, 0.0)) for leg in legs]


def lagged_legs(legs: list[Leg]) -> list[Leg]:
    """Hedefler bir gün geç: karar bugünün kapanışında, işlem ertesi günün kapanışında."""
    return [replace(leg, target=leg.target.shift(1, fill_value=0.0)) for leg in legs]


def active_days(legs: list[Leg]) -> np.ndarray:
    """En az bir katmanın hedefi olan günler."""
    return np.logical_or.reduce([leg.target.to_numpy() != 0 for leg in legs])


def layer_report(run: LayerRun, legs: list[Leg], counted: np.ndarray | None = None,
                 costs: np.ndarray | None = None) -> list[dict]:
    """Katman başına tek satır: yıllık katkı, maliyet, prim (ödenen +, alınan −) ve geri gelen; hepsi sermayeye oran.
    `counted`: sembolün sayıldığı günler (listenin üyesi ya da pozisyonda); yıllık değerler o günlere bölünür.
    `costs` (`_money`): yalnız kazanan işlem oranına girer; öteki sayılar hesabın kendisinindir."""
    counted = np.ones(len(run.equity), dtype=bool) if counted is None else counted
    years = max(int(counted.sum()) - 1, 1) / days_per_year(run.equity.index)
    gains = trade_gains(run, costs)
    rows = []
    for at, leg in enumerate(legs):
        own = [gain for gain, trade in zip(gains, run.trades) if trade[0] == at]
        stats = run.stats["legs"][at]
        row = {"kind": leg.kind, "contribution": float(run.contributions[:, at].sum() / years), "cost": stats["cost"] / years,
               "trades": len(own), "win_rate": sum(gain > 1e-12 for gain in own) / len(own) if own else None,
               "max_target": float(leg.target.abs().max()) if len(leg.target) else 0.0,
               "short": bool((leg.target < 0).any()), "long": bool((leg.target > 0).any())}
        if leg.kind == FUTURES:
            row.update(margin=leg.margin, rolls=stats["rolls"])
        if leg.kind == OPTION:
            row.update(call=leg.call, strike=leg.strike, term=leg.term, premium=stats["premium"] / years,
                       payoff=stats["payoff"] / years)
        rows.append(row)
    rows.append({"kind": "faiz", "contribution": float(run.contributions[counted, -1].sum() / years)})
    return rows
