"""Çok varlıklı portföy backtest motoru ve ağırlık hesaplama fonksiyonları (G-059, G-121)."""

from typing import Collection

import numpy as np
import pandas as pd

from vela.engine.backtest import has_nan, result_table
from vela.engine.mixed_cash import MixedCash, earned, fill_gaps
from vela.engine.rebalancing import day_ends, single_before_trade, weights_before_trade
from vela.engine.shared import once, same_inputs
from vela.engine.shorting import carried_weights, collateral_gain, fx_moves, price_factors


def align_closes(frames: dict[str, pd.DataFrame], fx: dict[str, pd.Series] | None = None) -> pd.DataFrame:
    """Varlık bazlı fiyat tablolarından kapanışları birleştirir ve tatilleri doldurur.

    Piyasanın kapalı olduğu günlerde (NaN) önceki kapanış fiyatı ileri doldurulur (ffill).
    Varlığın verisi başlamadan önceki günler NaN kalır (geriye doldurma yok). `fx` (G-2286): günün adımlarında
    çevrilen varlıkların kuru (`fill_gaps`).
    """
    closes = {name: df["close"] for name, df in frames.items()}
    # Bütün tarihlerin birleşimini alıp tabloya dizer
    df = pd.DataFrame(closes).sort_index()
    # Tatil günlerini (NaN) önceki kapanışla doldurur (o gün getiri 0 olur)
    return fill_gaps(df, fx)


def cost_rates(cost_bps: "float | dict", closes: pd.DataFrame):
    """Maliyet oranı (bps → kesir): tek sayı → float; varlık başına sözlük → dizi (varlık) ya da gün × varlık matrisi.

    Sözlükte olmayan varlığın maliyeti 0 sayılmaz, hata verir. Sözlük değeri günlük seri de olabilir (hacme göre
    kayma, G-310): tarihle eşlenir, seri başlamadan önceki günlerde ilk değer kullanılır.
    """
    if not isinstance(cost_bps, dict):
        return cost_bps / 10000.0
    missing = [name for name in closes.columns if name not in cost_bps]
    if missing:
        raise ValueError(f"Maliyeti verilmemiş varlık: {', '.join(map(str, missing))}")
    if any(isinstance(cost_bps[name], pd.Series) for name in closes.columns):
        columns = []
        for name in closes.columns:
            value = cost_bps[name]
            if isinstance(value, pd.Series):
                value = value.reindex(value.index.union(closes.index)).ffill().bfill().reindex(closes.index)
                columns.append(value.to_numpy(dtype=float))
            else:
                columns.append(np.full(len(closes), float(value)))
        return np.column_stack(columns) / 10000.0  # gün × varlık
    return np.array([float(cost_bps[name]) for name in closes.columns]) / 10000.0


TOTAL_LIMIT = 1.0 + 1e-12  # satırın toplam mutlak ağırlığının üst sınırı (kayan nokta payıyla)


def _check_weights(closes: pd.DataFrame, weights: pd.DataFrame) -> None:
    """Ağırlık kuralları, sırasıyla: boş değer yok; satırın toplam mutlak ağırlığı en çok 1; her ağırlık -1 ile 1
    arasında; fiyatı olmayan (NaN) varlıkta ağırlık yok. Bozulan ilk kural ValueError verir.

    Düz ondalık tablolarda sayı dizileriyle bakılır (G-1292: tablo işlemleri hesabın kendisinden uzun sürüyordu);
    başka türde tablolar (nesne, float32, boş değerli türler) eski tablo yolundan gider."""
    prices, held = closes.to_numpy(), weights.to_numpy()
    if prices.dtype != np.float64 or held.dtype != np.float64:
        if weights.isna().any().any():
            raise ValueError("Ağırlıklar NaN içeremez.")
        if (weights.abs().sum(axis=1) > TOTAL_LIMIT).any():
            raise ValueError("Toplam mutlak ağırlık 1'den büyük olamaz.")
        if not ((weights >= -1.0) & (weights <= 1.0)).all().all():
            raise ValueError("Ağırlıklar -1 ile 1 arasında olmalıdır.")
        if ((weights != 0) & closes.isna()).any().any():
            raise ValueError("Fiyatı olmayan (NaN) varlığa ağırlık verilemez.")
        return
    if np.isnan(held).any():
        raise ValueError("Ağırlıklar NaN içeremez.")
    totals = np.abs(held).sum(axis=1)
    # Toplama sırası toplamın son bitlerini değiştirebilir: sınıra o kadar yakın satır varsa karar eski tablo
    # toplamıyla verilir, böylece kabul edilen ve reddedilen tablolar eskisiyle aynı kalır.
    doubt = 4 * held.shape[1] * np.finfo(float).eps
    if (np.abs(totals - TOTAL_LIMIT) <= doubt).any():
        over = (weights.abs().sum(axis=1) > TOTAL_LIMIT).any()
    else:
        over = (totals > TOTAL_LIMIT).any()
    if over:
        raise ValueError("Toplam mutlak ağırlık 1'den büyük olamaz.")
    if held.size and (held.min() < -1.0 or held.max() > 1.0):
        raise ValueError("Ağırlıklar -1 ile 1 arasında olmalıdır.")
    missing = np.isnan(prices)
    if missing.any() and (missing & (held != 0)).any():
        raise ValueError("Fiyatı olmayan (NaN) varlığa ağırlık verilemez.")


def _moves(c_v: np.ndarray, w_v: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray | None, bool]:
    """Hesabın maliyet ve nakitten bağımsız kısmı: (günün ağırlıkları, varlıkların günlük getirisi, portföyün günlük
    getirisi, tek varlıkta işlemden önceki kaymasız ağırlık [0. gün nakit; çok varlıkta None], tek varlıkta sabit adetli açığa satış mı)."""
    # Günlük varlık getirileri (NaN olan başlangıç günleri 0 getiri verir)
    price_returns = np.nan_to_num(c_v[1:] / c_v[:-1] - 1.0)
    if w_v.shape[1] != 1:  # portföy getirisi: dünkü ağırlıklar * bugünkü varlık getirileri
        return w_v, price_returns, np.sum(w_v[:-1] * price_returns, axis=1), None, False
    fixed_short = bool((w_v < 0).any())
    if fixed_short:
        before, held = carried_weights(c_v[:, 0], w_v[:, 0])
        prev_w, new_w = before[:, None], held[:, None]
        port_returns = price_factors(held[:-1], price_returns[:, 0]) - 1.0
    else:
        prev_w, new_w = np.vstack([np.zeros(1), w_v[:-1]]), w_v
        port_returns = np.sum(w_v[:-1] * price_returns, axis=1)
    return new_w, price_returns, port_returns, prev_w, fixed_short


def run_portfolio(
    closes: pd.DataFrame, weights: pd.DataFrame, cost_bps: "float | dict[str, float]" = 0.0,
    cash_returns: "pd.Series | MixedCash | None" = None, short_interest: Collection[str] = (),
    shared: dict | None = None, fx: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Çok varlıklı portföy için getiri ve sermaye eğrisi hesaplar.

    Ağırlıklar t kapanışında belirlenir ve t+1 getirisine uygulanır.
    Maliyet, günün kapanışında alınan ve satılan tutar üzerinden hesaplanır. cost_bps tek sayı ya da varlık başına sözlük olabilir
    (piyasaya göre maliyet, 07.12); sözlükte olmayan varlığın maliyeti 0 sayılmaz, hata verir. Sözlük değeri günlük
    seri de olabilir (hacme göre kayma, G-310): tarihle eşlenir, seri başlamadan önceki günlerde ilk değer kullanılır.
    Pozisyonun kullanılmayan kısmı (1 - Σ|w|) nakit kabul edilir ve varsa cash_returns oranında getiri kazanır (G-121).
    Para birimleri karışıksa `MixedCash`: her varlığın boştaki payı kendi faizini kazanır (G-1400).
    `short_interest`: açığa satışı vadeliyle yapılan varlıklar (endeks, emtia). Onlarda teminat ve satış tutarı da faiz
    kazanır: boştaki pay 1 - Σ|w| yerine 1 - Σw sayılır, -1'de günlük faizin iki katı (G-1038).
    Ağırlıklar her gün hedefte tutulur (günlük yeniden dengeleme); fiyatın kaydırdığı payı geri çekmek de maliyet öder
    (G-2129, `vela.engine.rebalancing`; gün içi adımlarda günde bir kez). Tabloda tek varlık varsa hesap `run_backtest`
    ile aynıdır: kısmi alım pozisyonu da böyle dengelenir (G-2249), açığa satılan adet hedef değişene kadar sabittir (G-1070).
    `fx` (G-2279): fiyatlar ve nakit başka paraya çevrilmişse varlıkların kuru (gün × varlık); açığa satışın teminatı da varlığın
    parasında durur. Yalnız `cash_returns` ile verilir: faiz kapalıyken boştaki para da kur farkı kazanmaz.
    `shared` (G-1295): aynı `closes` ve `weights` tablolarıyla art arda yapılan çağrılara (ör. başka maliyet ya da
    nakitle) verilen sözlük (`vela.engine.shared`). Maliyet ve nakitten bağımsız kısım (ağırlık kontrolleri, günlük
    getiri, tek varlıkta ağırlık değişimleri) ilk çağrıda oraya yazılır, sonrakiler yeniden hesaplamaz; başka tabloyla ValueError.
    """
    same_inputs(shared, "tables", (closes, weights, fx))
    if not closes.index.equals(weights.index) or not closes.columns.equals(weights.columns):
        raise ValueError("closes ve weights indeks ve sütunları aynı olmalıdır.")

    once(shared, "checked", lambda: _check_weights(closes, weights))

    cash_returns = earned(cash_returns, weights, short_interest)
    if cash_returns is not None:
        if not cash_returns.index.equals(closes.index):
            raise ValueError("cash_returns ile closes aynı tarihlere sahip olmalıdır.")
        if has_nan(cash_returns):
            raise ValueError("cash_returns NaN içermemelidir.")

    n = len(closes)
    if n == 0:
        return pd.DataFrame(index=closes.index, columns=["returns", "equity"])

    c_v = closes.to_numpy(dtype=float)
    w_v = weights.to_numpy(dtype=float)
    cost_rate = cost_rates(cost_bps, closes)
    rates = None if fx is None or not (w_v < 0).any() else fx.to_numpy(dtype=float)
    grown = None
    if rates is not None and w_v.shape[1] == 1:  # tek varlık: `run_backtest`'teki gibi yerel parada, sonra kurla çarpılır
        c_v, grown = c_v / rates, rates[:, 0] / rates[0, 0]
        cash_returns = (1.0 + cash_returns) / np.concatenate(([1.0], 1.0 + fx_moves(rates)[:, 0])) - 1.0
    new_w, price_returns, port_returns, prev_w, fixed_short = once(shared, "moves", lambda: _moves(c_v, w_v))

    # Sermaye hesaplama (backtest.py logic: faktörlerin kümülatif çarpımı)
    # 1.0'dan başlar. Her gün: (1 + Ri) getirisi ve (1 - Ci) maliyeti.
    factors = np.empty(2 * n - 1)
    if n > 1:
        if cash_returns is not None:
            cash_v = cash_returns.to_numpy(dtype=float)
            used = np.abs(w_v[:-1])
            if names := list(short_interest):  # vadeli sembol yoksa sütun adları aranmaz (G-1295)
                futures = closes.columns.isin(names)
                used[:, futures] = new_w[:-1][:, futures]
            idle_v = 1.0 - np.sum(used, axis=1)
            factors[1::2] = 1.0 + port_returns + idle_v * cash_v[1:]
        else:
            factors[1::2] = 1.0 + port_returns
        if rates is not None and grown is None:  # vadeliyle satışta (`short_interest`) kur farkı faizin içindedir
            factors[1::2] += (collateral_gain(w_v, w_v, fx_moves(rates)) * ~closes.columns.isin(list(short_interest))).sum(axis=1)
        if fixed_short:  # zarar sermayeyi bitirdiyse faiz geri getirmez
            factors[1::2][port_returns <= -1.0] = 0.0

    # İşlem maliyetleri (0. gün: nakitten ilk ağırlıklara geçiş)
    drifts = prev_w is None
    if not np.any(cost_rate):
        moved = np.zeros(w_v.shape)
    elif drifts:
        moved = np.abs(w_v - weights_before_trade(w_v, price_returns, factors[1::2], day_ends(closes.index)))
    else:
        before = single_before_trade(w_v[:, 0], price_returns[:, 0], factors[1::2], prev_w[:, 0], day_ends(closes.index))
        moved = np.abs(new_w - before[:, None])
    costs = np.sum(cost_rate * moved, axis=1) if np.ndim(cost_rate) else cost_rate * np.sum(moved, axis=1)
    factors[0] = 1.0 - costs[0]
    # Açığa satışta sermaye bitmek üzereyken geri alım sermayeden pahalı olabilir: sermaye 0'ın altına inmez
    factors[2::2] = np.maximum(1.0 - costs[1:], 0.0) if fixed_short or drifts else 1.0 - costs[1:]

    equity = np.cumprod(factors)[0::2]
    return result_table(equity if grown is None else equity * grown, closes.index)


def equal_weight(closes: pd.DataFrame) -> pd.DataFrame:
    """Her gün fiyatı olan varlıklar arasında eşit ağırlık (toplamı 1) dağıtır."""
    mask = closes.notna()
    count = mask.sum(axis=1)
    # Fiyatı olan varlıklara 1/N, olmayanlara 0 verir. 0/0 -> fillna(0)
    weights = mask.divide(count, axis=0).fillna(0.0)
    return weights


