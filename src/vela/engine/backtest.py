"""Tek varlık backtest motoru hesaplama fonksiyonları (G-044, G-051, G-056, G-057)."""

import numpy as np
import pandas as pd

from vela.engine.rebalancing import day_ends, single_before_trade
from vela.engine.shorting import carried_weights, price_factors


def has_nan(series: pd.Series) -> bool:
    """Seride boş değer var mı? Düz ondalık seride tablo işlemi yapmadan bakar (G-1292)."""
    values = series.to_numpy()
    return bool(np.isnan(values).any() if values.dtype == np.float64 else series.isna().any())


def _outside_unit_range(positions: pd.Series) -> bool:
    """Pozisyonlardan biri -1 ile 1 arasında değil ya da boş mu? Sayı türlerinde tablo işlemi yapmadan bakar."""
    values = positions.to_numpy()
    if values.dtype.kind in "fib":  # ondalık, tam sayı, mantıksal; boş değer iki karşılaştırmada da yanlış çıkar
        return not ((values >= -1) & (values <= 1)).all()
    return bool(not positions.between(-1, 1).all() or positions.isna().any())


def _calendar_days(index: pd.Index) -> np.ndarray:
    """G-057: gün i ile önceki işlem günü arasındaki takvim günü (ödünç maliyeti için)."""
    return np.diff(index.to_numpy().astype("datetime64[D]")).astype(float)


def result_table(equity_values: np.ndarray, index: pd.Index) -> pd.DataFrame:
    """Sermaye eğrisinden sonuç tablosu: `returns` (günlük değişim; ilk gün ve tanımsız değişim 0) ve `equity`.

    `pd.Series(...).pct_change().fillna(0.0)` ile bit bit aynı sonucu tablo işlemi yapmadan verir (G-1292)."""
    returns = np.zeros(len(equity_values))
    with np.errstate(all="ignore"):  # tablo işlemindeki gibi: sıfıra bölme uyarı vermez
        returns[1:] = equity_values[1:] / equity_values[:-1] - 1.0
    returns[np.isnan(returns)] = 0.0
    return pd.DataFrame({"returns": returns, "equity": equity_values}, index=index)


def _open_and_close_trades(targets: np.ndarray, before: np.ndarray, ov_ret: np.ndarray, id_ret: np.ndarray, overnight: np.ndarray,
                           intraday: np.ndarray, ends: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    """"next_open"da kısmi alım pozisyonu (G-2249): (açılışta işlemden önceki pay, kapanışta hedefe geri çekilen pay).

    Fiyat noktaları c0, o1, c1, o2 …: hedef açılışta değişir, kayma günün kapanışında geri çekilir (yarım günlük adımlardaki
    gibi). `before`: açılıştaki kaymasız paylar."""
    def points(first, at_open, at_close):
        return np.concatenate(([first], np.column_stack((at_open, at_close)).ravel()))

    steps = points(0.0, targets, targets)
    closes = np.ones(len(targets), dtype=bool) if ends is None else ends[1:]
    drifted = single_before_trade(steps, points(0.0, ov_ret, id_ret)[1:], points(1.0, overnight, intraday)[1:],
                                  points(0.0, before, targets), points(True, np.zeros(len(targets), dtype=bool), closes))
    return drifted[1::2], np.abs(targets - drifted[2::2])


def run_backtest(
    close: pd.Series,
    positions: pd.Series,
    cost_bps: "float | pd.Series" = 0.0,
    cash_returns: pd.Series | None = None,
    open_prices: pd.Series | None = None,
    execution: str = "close",
    borrow_bps: float = 0.0,
    short_interest: bool = False,
    fx: pd.Series | None = None,
) -> pd.DataFrame:
    """Tek varlık için komisyon, spread ve nakit getirili günlük backtest hesaplar.

    Pozisyonlar -1 (açığa satış) ile 1 (tam alım) arasında olabilir. Pozisyonun kullanılmayan
    kısmı (1 - |p|) nakit kabul edilir ve varsa cash_returns oranında getiri kazanır. `short_interest` ise (endeks ve
    emtia: açığa satış vadeliyle yapılır) teminat ve satış tutarı da faiz kazanır: nakit 1 - p, yani -1'de iki kat (G-1038).
    Açığa satışta satılan adet hedef değişene kadar sabittir (G-1070, `engine/shorting.py`): -1'de tutulan pozisyonun
    getirisi işlem listesindekiyle aynıdır, kapanışında o günkü gerçek büyüklüğü kadar maliyet ödenir. Zarar sermayeyi
    bitirirse sermaye 0'da kalır.
    `fx` (G-2279): fiyatlar ve nakit başka paraya çevrilmişse kur. Açığa satış varsa hesap yerel parada yapılır, sermaye kurla
    çarpılır: teminat da boştaki nakit gibi varlığın parasında durur.
    Alım pozisyonu her gün hedefte tutulur; kısmi pozisyonda fiyatın kaydırdığı payı geri çekmek de işlemdir (G-2249, `rebalancing`).
    Maliyet = cost_bps / 10000 * |işlem gören pay|. cost_bps tek sayı ya da günlük seri olabilir (hacme göre
    kayma, G-310): seri tarihle eşlenir; gün i'deki işlem (kapanışta ya da açılışta) gün i'nin değerini öder.
    Ödünç maliyeti (G-057): gün i'de taşınan açık pozisyon p < 0 ise sermaye ayrıca
    1 − max(−p, 0) · borrow_bps / 10000 · takvim_günü / 365 ile çarpılır (takvim_günü: gün i ile önceki
    işlem günü arası). "close"da taşınan pozisyon p_{i-1}, "next_open"da gün içi s_{i-1}.

    Yöntemler (execution):
    - "close" (varsayılan): Sinyal ve işlem aynı günün kapanış fiyatından yapılır.
      Sermaye eğrisi 1.0'dan başlar; 0. günde pozisyon alınıyorsa başlangıç maliyeti düşülür.
    - "next_open": Sinyal kapanışta oluşur, işlem ertesi günün açılış fiyatından yapılır.
      0. günün sermayesi 1'dir. i >= 1. gün için sermaye gece getirisi (s_{i-2} ile; boştaki paranın getirisi de gecededir),
      açılış işlem maliyeti (|s_{i-1}-s_{i-2}| ile; kısmi alımda kaymasıyla) ve gün içi getiri (s_{i-1} ile) bileşimidir.
    """
    if isinstance(cost_bps, pd.Series):
        aligned = cost_bps.reindex(close.index)
        if aligned.isna().any():
            raise ValueError("cost_bps serisi close'un bütün tarihlerini kapsamalıdır.")
        cost_bps = aligned.to_numpy(dtype=float)
        if (cost_bps < 0).any():
            raise ValueError("cost_bps değeri 0'dan küçük olamaz.")
    elif cost_bps < 0:
        raise ValueError("cost_bps değeri 0'dan küçük olamaz.")
    if borrow_bps < 0:
        raise ValueError("borrow_bps değeri 0'dan küçük olamaz.")

    if len(close) != len(positions) or (cash_returns is not None and len(cash_returns) != len(close)):
        raise ValueError("close, positions ve cash_returns uzunlukları aynı olmalıdır.")
    
    if cash_returns is not None:
        # Nakit getirisi konumla (sırayla) kullanılır; tarihleri farklı bir seri sessizce kaymasın.
        if not cash_returns.index.equals(close.index):
            raise ValueError("cash_returns ile close aynı tarihlere sahip olmalıdır.")
        if has_nan(cash_returns):
            raise ValueError("cash_returns NaN içermemelidir.")

    if _outside_unit_range(positions):
        raise ValueError("Pozisyonlar -1 ile 1 arasında olmalı ve NaN içermemelidir.")

    grown = None
    if fx is not None and (positions.to_numpy() < 0).any():
        if not fx.index.equals(close.index):
            raise ValueError("fx ile close aynı tarihlere sahip olmalıdır.")
        close, grown = close / fx, (fx / fx.iloc[0]).to_numpy(dtype=float)
        open_prices = None if open_prices is None else open_prices / fx
        if cash_returns is not None:
            cash_returns = (1.0 + cash_returns) * (fx.shift(1) / fx).fillna(1.0) - 1.0

    # Takvim günleri ödünç maliyeti yokken gerekmez (G-1292). Gün dizini olmayan girdide eskisi gibi baştan
    # hesaplanır: güne çevrilemeyen dizin yine hata verir.
    unused = not borrow_bps > 0 and type(close.index) is pd.DatetimeIndex and close.index.tz is None
    calendar_days = None if unused else _calendar_days(close.index)
    borrow_rate = borrow_bps / 10000.0 / 365.0

    if execution == "close":
        n = len(close)
        close_v = close.to_numpy(dtype=float)
        pos_v = positions.to_numpy(dtype=float)
        cost_rate = cost_bps / 10000.0

        # Her gün iki çarpan: (1) önceki günün pozisyonuyla bugünkü fiyat ve nakit getirisi, (2) bugünkü
        # pozisyon değişiminin maliyeti. Çarpanlar sırayla dizilip np.cumprod ile soldan sağa çarpılır; eski
        # gün gün döngüyle aynı işlemler aynı sırada yapılır (sonuç bit bit aynı, ~100 kat hızlı).
        factors = np.empty(2 * n - 1)
        first_rate = cost_rate[0] if np.ndim(cost_rate) else cost_rate
        rest_rate = cost_rate[1:] if np.ndim(cost_rate) else cost_rate
        factors[0] = 1.0 - first_rate * abs(pos_v[0])  # 0. gün: nakitten ilk pozisyona geçiş maliyeti
        price_ret = close_v[1:] / close_v[:-1] - 1.0
        before_all, held, after = np.concatenate(([0.0], pos_v[:-1])), pos_v[:-1], pos_v[1:]
        if (pos_v < 0).any():
            before_all, held_all = carried_weights(close_v, pos_v)
            held, after = held_all[:-1], held_all[1:]
            growth = price_factors(held, price_ret)
            idle = 0.0 if cash_returns is None else (
                1.0 - (held if short_interest else np.abs(pos_v[:-1]))) * cash_returns.to_numpy(dtype=float)[1:]
            factors[1::2] = np.where(growth > 0, growth + idle, 0.0)
        elif cash_returns is None:
            factors[1::2] = 1.0 + pos_v[:-1] * price_ret
        else:
            cash_v = cash_returns.to_numpy(dtype=float)[1:]
            factors[1::2] = 1.0 + pos_v[:-1] * price_ret + (1.0 - np.abs(pos_v[:-1])) * cash_v
        before = single_before_trade(pos_v, price_ret, factors[1::2], before_all, day_ends(close.index))[1:]
        if borrow_bps > 0:  # 0'da çarpan eklenmez: sonuç eskisiyle bit bit aynı kalır
            factors[1::2] *= 1.0 - np.maximum(-held, 0.0) * borrow_rate * calendar_days
        factors[2::2] = 1.0 - rest_rate * np.abs(after - before)
        if (pos_v < 0).any():  # sermayesi bitmek üzere olan açık pozisyonda maliyet sermayeyi aşabilir
            factors = np.maximum(factors, 0.0)
        equity_values = np.cumprod(factors)[0::2]
    
    elif execution == "next_open":
        if open_prices is None:
            raise ValueError("execution='next_open' için open_prices verilmelidir.")
        if not open_prices.index.equals(close.index):
            raise ValueError("open_prices ile close aynı tarihlere sahip olmalıdır.")
        if has_nan(open_prices):
            raise ValueError("open_prices NaN içermemelidir.")
        if (open_prices.to_numpy() <= 0).any() if open_prices.dtype == np.float64 else (open_prices <= 0).any():
            raise ValueError("open_prices değerleri pozitif olmalıdır.")

        n = len(close)
        close_v = close.to_numpy(dtype=float)
        open_v = open_prices.to_numpy(dtype=float)
        pos_v = positions.to_numpy(dtype=float)
        cost_rate = cost_bps / 10000.0
        nakit_v = cash_returns.to_numpy(dtype=float) if cash_returns is not None else np.zeros(n)

        day_factors = np.ones(n)
        if n > 1:
            # j=1..n-1 için prev_pos=s_{j-1}, pprev_pos=s_{j-2}
            # s_{-1} = 0 varsayıldığı için ilk günlerin pozisyonları 0 ile beslenir.
            prev_pos = np.concatenate(([0.0], pos_v[:-1]))
            pprev_pos = np.concatenate(([0.0, 0.0], pos_v[:-2]))
            
            ov_ret = open_v[1:] / close_v[:-1] - 1.0
            id_ret = close_v[1:] / open_v[1:] - 1.0
            
            # Nakdin getirisi (faiz ve kur farkı) geceyedir: fiyat da kur farkını gece alır; gün içine yazılsaydı işlem günündeki
            # kur farkı satışta iki kez sayılır, alışta hiç sayılmazdı (G-2278).
            overnight = 1.0 + pprev_pos[1:] * ov_ret + (1.0 - np.abs(pprev_pos[1:])) * nakit_v[1:]
            day_rate = cost_rate[1:] if np.ndim(cost_rate) else cost_rate  # açılıştaki işlem o günün değeri
            before = pprev_pos[1:]
            intraday = 1.0 + prev_pos[1:] * id_ret
            held = prev_pos[1:]
            if (pos_v < 0).any():  # fiyat noktaları: c0, o1, c1, o2, c2 …; işlem sadece açılışta
                points = np.concatenate((close_v[:1], np.column_stack((open_v[1:], close_v[1:])).ravel()))
                targets = np.concatenate(([0.0], np.repeat(prev_pos[1:], 2)))
                before_all, after = carried_weights(points, targets)
                held = after[1::2]
                before = before_all[1::2]
                growth = price_factors(after[:-1:2], ov_ret)
                idle = 1.0 - (after[:-1:2] if short_interest else np.abs(pprev_pos[1:]))
                overnight = np.where(growth > 0, growth + idle * nakit_v[1:], 0.0)
                intraday = price_factors(held, id_ret)

            partial = (prev_pos[1:] > 0) & (prev_pos[1:] < 1)
            at_close = 1.0
            if partial.any():
                before, drift = _open_and_close_trades(prev_pos[1:], before, ov_ret, id_ret, overnight, intraday, day_ends(close.index))
                at_close = np.maximum(1.0 - day_rate * np.where(partial, drift, 0.0), 0.0)
            cost = np.maximum(1.0 - day_rate * np.abs(held - before), 0.0) * at_close
            day_factors[1:] = overnight * cost * intraday
            if borrow_bps > 0:  # gün içi taşınan pozisyon s_{i-1}
                day_factors[1:] *= np.maximum(1.0 - np.maximum(-held, 0.0) * borrow_rate * calendar_days, 0.0)
            
        equity_values = np.cumprod(day_factors)
    
    else:
        raise ValueError(f"Bilinmeyen execution yöntemi: {execution}")

    return result_table(equity_values if grown is None else equity_values * grown, close.index)


def run_buy_and_hold(close: pd.Series, **options) -> pd.DataFrame:
    """Al-tut karşılaştırması: hep tam alım (pozisyon 1); seçenekler run_backtest'teki gibi (maliyet, nakit …)."""
    return run_backtest(close, pd.Series(1, index=close.index), **options)

