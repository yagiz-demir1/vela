"""Sermaye kazancı vergisi ve yıllık fon gideri sonrası sermaye (G-1100).

Girdi motorun vergisiz sermaye eğrisidir (işlem maliyeti ve faiz içinde); bu modül onu değiştirmez, yanına
vergi ve gider düşülmüş bir eğri hesaplar. Kurallar Almanya'daki banka kesintisine göre yazıldı, oranlar serbesttir:

- Kazanç satılınca vergilenir (elde tutulan kazanç vergilenmez). Pozisyon küçülürse kazancın o oranı, kapanır ya da
  yön değiştirirse tamamı gerçekleşir.
- Vergi satış günü kesilir: yılın o güne kadarki net kazancı × oran. Aynı yıl sonradan zarar edilirse fazla kesilen
  geri gelir; yıl zararla biterse zarar sonraki yıllara taşınır.
- `taxable_share`: pozisyon kazancının (ve zararının) vergiye giren payı (Almanya'da hisse fonunda 0,7). Nakitte
  kazanılan faiz tam vergilenir.
- `fund_rate`: yıllık fon gideri; sadece alım pozisyonunun büyüklüğü kadar, takvim gününe göre düşülür.

Basitleştirmeler: yıllık vergisiz tutar (Sparer-Pauschbetrag) ve biriktiren fonların yıllık ön vergisi
(Vorabpauschale) yok; pozisyondayken boşta kalan payın faizi de satışa kadar ertelenmiş sayılır; sonuç başka para
biriminde ölçülüyorsa nakitteyken oluşan kur farkı faiz gibi vergilenir.
"""

import numpy as np
import pandas as pd


def net_of_tax(equity: pd.Series, positions: pd.Series, tax_rate: float = 0.0, taxable_share: float = 1.0,
               fund_rate: float = 0.0, opens: bool = False) -> dict:
    """Döner: `equity` (vergi ve gider düşülmüş eğri; elde tutulan kazancın vergisi ödenmemiş), `final` (son gün her
    şey satılsa kalan sermaye) ve `tax` (son satış dahil ödenen toplam vergi); ikisi de `equity`nin birimiyle, ilk gün
    başlangıçtır.

    `positions[i]`: gün i'nin kapanışından sonra taşınan pozisyon (−1 … 1); `equity` ile aynı günler. `opens`: pozisyon
    günün açılışında değişti ("ertesi gün açılışı"): giriş gününün gün içi getirisi de pozisyon kazancıdır.
    """
    values = equity.to_numpy(dtype=float)
    held = positions.reindex(equity.index).to_numpy(dtype=float)
    years = equity.index.year.to_numpy()
    nights = np.diff(equity.index.to_numpy().astype("datetime64[D]")).astype(float)
    out = values.copy()
    capital = values[0]
    open_gain = 0.0  # açık pozisyonun henüz satılmamış kazancı
    position_gain = interest = 0.0  # yılın gerçekleşen pozisyon kazancı ve faizi
    carried_loss = paid = total_tax = 0.0  # önceki yıllardan taşınan zarar; bu yıl kesilen; bütün dönem

    def due(extra: float = 0.0) -> float:
        return tax_rate * max(taxable_share * (position_gain + extra) + interest - carried_loss, 0.0)

    for i in range(1, len(values)):
        if years[i] != years[i - 1]:
            carried_loss = max(carried_loss - taxable_share * position_gain - interest, 0.0)
            position_gain = interest = paid = 0.0
        before = held[i - 1]
        fee = max(before, 0.0) * fund_rate * nights[i - 1] / 365.0
        growth = values[i] / values[i - 1] if values[i - 1] > 0 else 1.0  # sermaye bittiyse 0'da kalır
        gain = capital * (growth * (1.0 - fee) - 1.0)
        capital += gain
        if before == 0 and not (opens and held[i] != 0):
            interest += gain
        else:
            open_gain += gain
        if before != 0:
            kept = held[i] / before  # ≤ 0: kapandı ya da yön değiştirdi; < 1: küçüldü
            sold = open_gain if kept <= 0 else open_gain * (1.0 - kept) if kept < 1 else 0.0
            position_gain += sold
            open_gain -= sold
        payment = due() - paid  # eksi: aynı yıl sonradan gelen zararın iadesi
        capital -= payment
        paid += payment
        total_tax += payment
        out[i] = capital
    last = due(open_gain) - paid
    return {"equity": pd.Series(out, index=equity.index), "final": float(capital - last),
            "tax": float(total_tax + last)}
