"""Teknik temel puanlama (G-931, Yağız 22.12): her hisseye 69 üzerinden puan: 46 temel, 23 teknik.

- Temel (46): ucuzluk 23 (F/K, PD/DD, FD/FAVÖK; düşük olan iyi) + kalite 23 (Piotroski, net kâr marjı ve brüt
  kâr / toplam varlık yüksek, borç / özkaynak düşük olan iyi).
- Teknik (23): momentum, yani son 12 ayın getirisi, son ay hariç (12-1).
- Ağırlıklar sabittir; geçmiş getiriye bakılarak ayarlanmaz (geçmişe uydurma olmasın).

Her ölçü 0–1 arası sıraya çevrilir (en iyi 1, en kötü 0): aynı sektörde bu ölçüsü olan en az `MIN_PEERS` hisse varsa
sektör içinde, yoksa bütün listede. Grubun puanı = 23 × ölçülerinin ortalaması. Puan görelidir: listedeki diğer
hisselere göre yeri gösterir, getiri tahmini değildir. Tarayıcı'daki eski "puan sistemi"nden (69 teknik koşul) ayrıdır.

Zarar eden şirketin F/K'sı, FAVÖK'ü eksi olanın FD/FAVÖK'ü hesaplanamaz: o ölçüde en kötü (0) sayılır; yoksa zarar
eden şirket kalan ölçüleriyle olduğundan ucuz görünürdü. Verisi hiç olmayan ölçü ortalamaya girmez.
Özkaynağı eksi şirketin PD/DD'si ve borç / özkaynağı da boştur ve ortalamaya girmez: bu durum zarardan olduğu gibi hisse
geri alımından da doğar (ör. McDonald's), pahalılık ya da ucuzluk göstermez.
Finans şirketlerinde (`FINANCIAL_SECTORS`) ve sağlık hizmetlerinde (`HEALTH_SERVICES`) brüt kâr / varlık kullanılmaz (G-1013).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

GROUP_POINTS = 23
METRICS = {  # ölçü → (grup, düşük olan iyi mi)
    "fk": ("ucuzluk", True), "pddd": ("ucuzluk", True), "fd_favok": ("ucuzluk", True),
    "piotroski": ("kalite", False), "net_marj": ("kalite", False), "brut_varlik": ("kalite", False),
    "borc_ozk": ("kalite", True),
    "momentum": ("teknik", False),
}
MIN_METRICS = {"ucuzluk": 2, "kalite": 1, "teknik": 1}  # bankalarda FD/FAVÖK, çoğu zaman Piotroski yok
LOSS_MARGIN = {"fk": "net_marj", "fd_favok": "favok_marj"}  # oran boşken bu marj eksiyse neden zarardır
# Varlıklarının çoğu müşteri parası: brüt kâr / varlık verimlilik göstermez (22.12 verisi: LSEG %1, CME %3).
FINANCIAL_SECTORS = {"Banka", "Sigorta", "Finansal hizmetler", "Borsa ve finansal hizmetler", "Aracı kurum",
                     "Yatırım ortaklığı", "Finansal teknoloji"}
# Hastane, sağlık sigortası, laboratuvar: çoğu tazminat ve personel giderini satış maliyetine yazmaz, brüt kâr olduğundan
# çok yüksek görünür (22.12 verisi: UNH brüt marj %88, faaliyet marjı %5).
HEALTH_SERVICES = "Sağlık hizmetleri"
NO_GROSS_SECTORS = FINANCIAL_SECTORS | {HEALTH_SERVICES}
MIN_PEERS = 5
MARKET_VALUE = ("fk", "pddd", "fd_favok")  # piyasa değerinden hesaplananlar
LOWEST_PDDD = 0.05  # bunun altı gerçek olamaz: pay sayısı başka hisse sınıfının (gerçek veri: BRK-B PD/DD 0,001)
YEAR, MONTH = 252, 21  # işlem günü
COLUMNS = [*METRICS, "favok_marj"]
PARTS = ("toplam", "temel", "teknik")


def momentum_12_1(close: pd.Series) -> float:
    """Bir yıl önceki kapanıştan bir ay önceki kapanışa getiri (%); 252 günden az geçmişte NaN."""
    close = close.dropna()
    if len(close) <= YEAR:
        return float("nan")
    return float(close.iloc[-1 - MONTH] / close.iloc[-1 - YEAR] - 1) * 100


def _places(values: pd.Series, lower_better: bool) -> pd.Series:
    """Değerlerin 0 (en kötü) – 1 (en iyi) sırası; eşitler aynı yeri paylaşır. Boş değer boş kalır."""
    count = values.notna().sum()
    if count < 2:
        return pd.Series(np.nan, index=values.index)
    return (values.rank(ascending=not lower_better) - 1) / (count - 1)


def _whole_list(column: pd.Series, lower_better: bool, apart: pd.Series | None) -> pd.Series:
    """Bütün listedeki yer. `apart` (ayrı tutulan hisseler, G-952) kendi aralarında, kalanlar kendi aralarında
    sıralanır; bir tarafta tek hisse kalırsa o hisse bütün listeyle karşılaştırılır."""
    whole = _places(column, lower_better)
    if apart is None:
        return whole
    split = _places(column.where(apart), lower_better).fillna(_places(column.where(~apart), lower_better))
    return split.fillna(whole)


def score_table(values: pd.DataFrame, sectors: pd.Series, apart: pd.Series | None = None) -> pd.DataFrame:
    """Sembol × ölçü tablosu (`METRICS` + `favok_marj`) → sembol × (ucuzluk, kalite, temel, teknik, toplam, sektor_ici).

    `sektor_ici`: ölçülerin kaçı sektör içinde karşılaştırıldı (0–1). Grubunda yeterli ölçüsü olmayan hissenin o
    grubu ve toplamı boştur. `apart` (bool): temel ölçülerde listenin kalanıyla karşılaştırılmayan hisseler (BIST
    bankaları: enflasyon muhasebesi yapmazlar); fiyattan gelen teknik ölçüde ayrım yok.
    """
    values = values.astype(float)
    wrong_size = values["pddd"] < LOWEST_PDDD  # piyasa değeri yanlış: ondan hesaplanan üç oran da kullanılmaz
    values.loc[wrong_size, list(MARKET_VALUE)] = np.nan
    values.loc[sectors.isin(NO_GROSS_SECTORS), "brut_varlik"] = np.nan
    places, inside = {}, {}
    for name, (group, lower_better) in METRICS.items():
        column = values[name]
        if name in LOSS_MARGIN:
            loss = column.isna() & (values[LOSS_MARGIN[name]] < 0)
            column = column.mask(loss, np.inf)
        peers = column.notna().groupby(sectors).transform("sum").reindex(column.index).fillna(0)
        by_sector = column.notna() & (peers >= MIN_PEERS)
        own = column.groupby(sectors).transform(_places, lower_better=lower_better).reindex(column.index)
        place = own.where(by_sector, _whole_list(column, lower_better, apart if group != "teknik" else None))
        places[name] = place.mask(np.isinf(column), 0.0)
        inside[name] = by_sector.astype(float).where(column.notna())
    places = pd.DataFrame(places)
    out = pd.DataFrame(index=values.index)
    for group, least in MIN_METRICS.items():
        part = places[[name for name, (owner, _) in METRICS.items() if owner == group]]
        out[group] = (part.mean(axis=1) * GROUP_POINTS).where(part.notna().sum(axis=1) >= least)
    out["temel"] = out["ucuzluk"] + out["kalite"]
    out["toplam"] = out["temel"] + out["teknik"]
    out["sektor_ici"] = pd.DataFrame(inside).mean(axis=1)
    return out


def measures_on(frame: pd.DataFrame, days: pd.DatetimeIndex, prefix: str) -> pd.DataFrame:
    """Hissenin `days` günlerinde bilinen ölçüleri (gün × `COLUMNS`): o günün, işlem yoksa son işlem gününün değeri.
    `prefix`: finansal oran sütunlarının ön eki. Sonraki günlere bakılmaz (G-948)."""
    close = frame["close"].dropna()
    known = {name: frame[prefix + name].astype(float) for name in COLUMNS if prefix + name in frame}
    known["momentum"] = (close.shift(MONTH) / close.shift(YEAR) - 1) * 100
    return pd.DataFrame({name: series.reindex(days, method="ffill") for name, series in known.items()},
                        index=days).reindex(columns=COLUMNS)


def score_history(measures: dict[str, pd.DataFrame], members: pd.DataFrame, sectors: pd.Series,
                  apart: pd.Series | None = None) -> dict[str, pd.DataFrame]:
    """Geçmişteki puanlar (G-948): `PARTS` → gün × sembol. Her gün sadece o gün üye olan hisseler kendi aralarında,
    o gün bilinen ölçülerle puanlanır. Toplamı hesaplanamayan hisse o gün hiçbir parçada yer almaz: üç parça aynı
    hisseleri sıralar. `measures`: sembol → `measures_on`."""
    table = pd.concat(measures, names=["symbol", "day"]).swaplevel().sort_index()
    out = {part: pd.DataFrame(np.nan, index=members.index, columns=members.columns) for part in PARTS}
    for day in members.index:
        names = members.columns[members.loc[day].to_numpy(dtype=bool)]
        if names.empty:
            continue
        scores = score_table(table.loc[day].reindex(names), sectors.reindex(names),
                             apart.reindex(names) if apart is not None else None).dropna(subset="toplam")
        for part in PARTS:
            out[part].loc[day, scores.index] = scores[part]
    return out
