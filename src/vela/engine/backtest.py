"""Tek varlık backtest motoru hesaplama fonksiyonları (G-044, G-051, G-056, G-057)."""

import numpy as np
import pandas as pd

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


def run_backtest(
    close: pd.Series,
    positions: pd.Series,
    cost_bps: "float | pd.Series" = 0.0,
    cash_returns: pd.Series | None = None,
    open_prices: pd.Series | None = None,
    execution: str = "close",
    borrow_bps: float = 0.0,
    short_interest: bool = False,
) -> pd.DataFrame:
    """Tek varlık için komisyon, spread ve nakit getirili günlük backtest hesaplar.

    Pozisyonlar -1 (açığa satış) ile 1 (tam alım) arasında olabilir. Pozisyonun kullanılmayan
    kısmı (1 - |p|) nakit kabul edilir ve varsa cash_returns oranında getiri kazanır. `short_interest` ise (endeks ve
    emtia: açığa satış vadeliyle yapılır) teminat ve satış tutarı da faiz kazanır: nakit 1 - p, yani -1'de iki kat (G-1038).
    Açığa satışta satılan adet hedef değişene kadar sabittir (G-1070, `engine/shorting.py`): -1'de tutulan pozisyonun
    getirisi işlem listesindekiyle aynıdır, kapanışında o günkü gerçek büyüklüğü kadar maliyet ödenir. Zarar sermayeyi
    bitirirse sermaye 0'da kalır.
    Maliyet = cost_bps / 10000 * |pozisyon_degisimi|. cost_bps tek sayı ya da günlük seri olabilir (hacme göre
    kayma, G-310): seri tarihle eşlenir; gün i'deki işlem (kapanışta ya da açılışta) gün i'nin değerini öder.
    Ödünç maliyeti (G-057): gün i'de taşınan açık pozisyon p < 0 ise sermaye ayrıca
    1 − max(−p, 0) · borrow_bps / 10000 · takvim_günü / 365 ile çarpılır (takvim_günü: gün i ile önceki
    işlem günü arası). "close"da taşınan pozisyon p_{i-1}, "next_open"da gün içi s_{i-1}.

    Yöntemler (execution):
    - "close" (varsayılan): Sinyal ve işlem aynı günün kapanış fiyatından yapılır.
      Sermaye eğrisi 1.0'dan başlar; 0. günde pozisyon alınıyorsa başlangıç maliyeti düşülür.
    - "next_open": Sinyal kapanışta oluşur, işlem ertesi günün açılış fiyatından yapılır.
      0. günün sermayesi 1'dir. i >= 1. gün için sermaye gece getirisi (s_{i-2} ile), 
      açılış işlem maliyeti (|s_{i-1}-s_{i-2}| ile) ve gün içi getiri (s_{i-1} ile) bileşimidir.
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
        before, held, after = pos_v[:-1], pos_v[:-1], pos_v[1:]
        if (pos_v < 0).any():
            before_all, held_all = carried_weights(close_v, pos_v)
            before, held, after = before_all[1:], held_all[:-1], held_all[1:]
            growth = price_factors(held, price_ret)
            idle = 0.0 if cash_returns is None else (
                1.0 - (held if short_interest else np.abs(pos_v[:-1]))) * cash_returns.to_numpy(dtype=float)[1:]
            factors[1::2] = np.where(growth > 0, growth + idle, 0.0)
        elif cash_returns is None:
            factors[1::2] = 1.0 + pos_v[:-1] * price_ret
        else:
            cash_v = cash_returns.to_numpy(dtype=float)[1:]
            factors[1::2] = 1.0 + pos_v[:-1] * price_ret + (1.0 - np.abs(pos_v[:-1])) * cash_v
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
            
            overnight = 1.0 + pprev_pos[1:] * ov_ret
            day_rate = cost_rate[1:] if np.ndim(cost_rate) else cost_rate  # açılıştaki işlem o günün değeri
            cost = 1.0 - day_rate * np.abs(prev_pos[1:] - pprev_pos[1:])
            intraday = 1.0 + prev_pos[1:] * id_ret + (1.0 - np.abs(prev_pos[1:])) * nakit_v[1:]
            held = prev_pos[1:]
            if (pos_v < 0).any():  # fiyat noktaları: c0, o1, c1, o2, c2 …; işlem sadece açılışta
                points = np.concatenate((close_v[:1], np.column_stack((open_v[1:], close_v[1:])).ravel()))
                targets = np.concatenate(([0.0], np.repeat(prev_pos[1:], 2)))
                before, after = carried_weights(points, targets)
                held = after[1::2]
                overnight = price_factors(after[:-1:2], ov_ret)
                cost = np.maximum(1.0 - day_rate * np.abs(held - before[1::2]), 0.0)
                growth = price_factors(held, id_ret)
                idle = 1.0 - (held if short_interest else np.abs(prev_pos[1:]))
                intraday = np.where(growth > 0, growth + idle * nakit_v[1:], 0.0)

            day_factors[1:] = overnight * cost * intraday
            if borrow_bps > 0:  # gün içi taşınan pozisyon s_{i-1}
                day_factors[1:] *= np.maximum(1.0 - np.maximum(-held, 0.0) * borrow_rate * calendar_days, 0.0)
            
        equity_values = np.cumprod(day_factors)
    
    else:
        raise ValueError(f"Bilinmeyen execution yöntemi: {execution}")

    return result_table(equity_values, close.index)


def run_buy_and_hold(close: pd.Series, **options) -> pd.DataFrame:
    """Al-tut karşılaştırması: hep tam alım (pozisyon 1); seçenekler run_backtest'teki gibi (maliyet, nakit …)."""
    return run_backtest(close, pd.Series(1, index=close.index), **options)

