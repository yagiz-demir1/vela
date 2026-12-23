"""Nakit getirisi serileri (G-119).

Strateji testinde boşta duran paranın kazandığı getiriyi ve karşılaştırma için 
risksiz getiriyi ölçüm para birimi cinsinden hazırlar.
"""

import pandas as pd
from vela.data.rates import daily_cash_returns, load_history, load_rates

def cash_series(index, asset_currency, measure_currency=None, usd_per_unit=None, rates_dir=None,
                history=True) -> dict:
    """Nakit ve risksiz getiri serilerini döndürür.

    Ölçüm parası varlık parasından farklıysa yerel nakit getirisi kur değişimiyle ölçüm parasına çevrilir.
    `usd_per_unit`: 1 birim varlık parasının ölçüm parası karşılığı (adı eski: ilk hâli sadece USD içindi; G-341'den
    beri TRY ve EUR ölçümü de). Faiz verisi eksikse 'notes' alanına eklenir.
    `history=False`: `gecmis/` dosyalarındaki eski kararlar sayılmaz (G-1031'den önceki hesap).
    """
    index = pd.DatetimeIndex(index)
    if measure_currency is None:
        measure_currency = asset_currency

    needs_fx = measure_currency != asset_currency
    if needs_fx:
        if usd_per_unit is None:
            raise ValueError(f"{measure_currency} ölçümü için usd_per_unit (kur) verilmelidir.")
        if not usd_per_unit.index.equals(index):
            raise ValueError("usd_per_unit indeksi index ile aynı olmalıdır.")
        if usd_per_unit.isna().any() or (usd_per_unit <= 0).any():
            raise ValueError("usd_per_unit geçerli (NaN olmayan ve pozitif) değerler içermelidir.")

    notes = []
    if len(index) == 0:
        return {
            "idle": pd.Series(dtype=float, index=index, name="idle"),
            "risk_free": pd.Series(dtype=float, index=index, name="risk_free"),
            "notes": []
        }

    load = load_history if history else load_rates
    seen_currencies = []

    def get_with_note(curr):
        if curr in seen_currencies:
            return load(curr, rates_dir)
        seen_currencies.append(curr)
        r = load(curr, rates_dir)
        if r.empty:
            notes.append(f"{curr} için faiz verisi yok; nakit getirisi 0 sayıldı.")
        elif index[0] < r.index[0]:
            notes.append(f"{curr} faiz verisi {r.index[0].strftime('%Y-%m-%d')} tarihinde başlıyor; daha eski günlerde nakit getirisi 0 sayıldı.")
        return r

    # Önce varlık parası
    asset_rates = get_with_note(asset_currency)
    local_ret = daily_cash_returns(index, asset_rates)

    if not needs_fx:
        idle = local_ret
        risk_free = local_ret
    else:
        # Sonra ölçüm parası
        measure_rates = get_with_note(measure_currency)
        fx_ratio = (usd_per_unit / usd_per_unit.shift(1)).fillna(1.0)
        idle = (1 + local_ret) * fx_ratio - 1
        risk_free = daily_cash_returns(index, measure_rates)

    return {
        "idle": pd.Series(idle, index=index, name="idle"),
        "risk_free": pd.Series(risk_free, index=index, name="risk_free"),
        "notes": notes
    }
