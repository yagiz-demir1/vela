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


def _places(values: pd.Series, keys: np.ndarray, lower_better: bool) -> tuple[pd.Series, pd.Series]:
    """Aynı anahtarı taşıyan satırlar arasında değerlerin 0 (en kötü) – 1 (en iyi) sırası ve anahtardaki dolu değer
    sayısı; eşitler aynı yeri paylaşır. Boş değer boş kalır; ikiden az değeri olan anahtarda yer de boştur."""
    grouped = values.groupby(keys)
    count = grouped.transform("count")
    return ((grouped.rank(ascending=not lower_better) - 1) / (count - 1)).where(count >= 2), count


def _score_rows(values: pd.DataFrame, sectors: np.ndarray, apart: np.ndarray | None, day: np.ndarray) -> pd.DataFrame:
    """Puanlama kuralının tek yeri (G-1083). Satır × ölçü tablosu (`METRICS` + `favok_marj`, sıra numaralı satırlar)
    → satır × (ucuzluk, kalite, temel, teknik, toplam, sektor_ici). `day`: satırın liste numarası; her liste (gün)
    sadece kendi içinde karşılaştırılır, böylece bütün günler tek seferde puanlanır. `sectors` ve `apart` satır
    sırasındadır; sektörü bilinmeyen hisse (boş) bütün listeyle karşılaştırılır.

    `apart` (ayrı tutulan hisseler, G-952) bütün liste karşılaştırmasında kendi aralarında, kalanlar kendi aralarında
    sıralanır; bir tarafta tek hisse kalırsa o hisse bütün listeyle karşılaştırılır. Teknik ölçüde ayrım yok."""
    values = values.astype(float)
    wrong_size = values["pddd"] < LOWEST_PDDD  # piyasa değeri yanlış: ondan hesaplanan üç oran da kullanılmaz
    values.loc[wrong_size, list(MARKET_VALUE)] = np.nan
    values.loc[pd.Series(sectors).isin(NO_GROSS_SECTORS).to_numpy(), "brut_varlik"] = np.nan
    sector, _ = pd.factorize(sectors)  # boş sektör: -1
    known = sector >= 0
    day_sector = day * (sector.max(initial=-1) + 2) + sector
    places, inside = {}, {}
    for name, (group, lower_better) in METRICS.items():
        column = values[name]
        if name in LOSS_MARGIN:
            loss = column.isna() & (values[LOSS_MARGIN[name]] < 0)
            column = column.mask(loss, np.inf)
        own, peers = _places(column.where(known), day_sector, lower_better)
        by_sector = column.notna() & (peers >= MIN_PEERS)
        whole, _ = _places(column, day, lower_better)
        if apart is not None and group != "teknik":
            whole = _places(column, day * 2 + apart, lower_better)[0].fillna(whole)
        places[name] = own.where(by_sector, whole).mask(np.isinf(column), 0.0)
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


def score_table(values: pd.DataFrame, sectors: pd.Series, apart: pd.Series | None = None) -> pd.DataFrame:
    """Sembol × ölçü tablosu (`METRICS` + `favok_marj`) → sembol × (ucuzluk, kalite, temel, teknik, toplam, sektor_ici).

    `sektor_ici`: ölçülerin kaçı sektör içinde karşılaştırıldı (0–1). Grubunda yeterli ölçüsü olmayan hissenin o
    grubu ve toplamı boştur. `apart` (bool): temel ölçülerde listenin kalanıyla karşılaştırılmayan hisseler (BIST
    bankaları: enflasyon muhasebesi yapmazlar); fiyattan gelen teknik ölçüde ayrım yok.
    """
    names = values.index
    rows = _score_rows(values.reset_index(drop=True), sectors.reindex(names).to_numpy(),
                       apart.reindex(names, fill_value=False).to_numpy(dtype=bool) if apart is not None else None,
                       np.zeros(len(names), dtype=np.int64))
    return rows.set_axis(names)


def _rows_on(index: pd.Index, days: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """Her gün için o günün, işlem yoksa son işlem gününün satır konumu: (konumlar, satırı olan günler).
    Hizalamayı pandas yapar (sırasız ya da tekrarlı günlerde aynı hata)."""
    place = pd.Series(np.arange(len(index), dtype=float), index=index).reindex(days, method="ffill").to_numpy()
    found = ~np.isnan(place)
    return place[found].astype(np.intp), found


def measures_on(frame: pd.DataFrame, days: pd.DatetimeIndex, prefix: str) -> pd.DataFrame:
    """Hissenin `days` günlerinde bilinen ölçüleri (gün × `COLUMNS`): o günün, işlem yoksa son işlem gününün değeri.
    `prefix`: finansal oran sütunlarının ön eki. Sonraki günlere bakılmaz (G-948).

    G-1088: günler tabloya bir kez hizalanır, ölçüler o satırlardan okunur (önce her ölçü ayrı hizalanıyor, momentum
    bütün günler için hesaplanıyordu); sonuç aynıdır (`tests/test_hiz_g1088.py`)."""
    prices = frame["close"].to_numpy(dtype=float)
    values = np.full((len(days), len(COLUMNS)), np.nan)
    rows, found = _rows_on(frame.index, days)
    for position, name in enumerate(COLUMNS):
        if name != "momentum" and prefix + name in frame:
            values[found, position] = frame[prefix + name].to_numpy(dtype=float)[rows]
    traded = ~np.isnan(prices)
    if not traded.all():  # arada boş kapanış: momentum kapanışı olan günlerle sayılır
        prices = prices[traded]
        rows, found = _rows_on(frame.index[traded], days)
    ready = rows >= YEAR  # bir yıldan kısa geçmişte momentum yok
    day = np.flatnonzero(found)[ready]
    with np.errstate(divide="ignore", invalid="ignore"):
        values[day, COLUMNS.index("momentum")] = (prices[rows[ready] - MONTH] / prices[rows[ready] - YEAR] - 1) * 100
    return pd.DataFrame(values, index=days, columns=COLUMNS, copy=False)


def score_history(measures: dict[str, pd.DataFrame], members: pd.DataFrame, sectors: pd.Series,
                  apart: pd.Series | None = None) -> dict[str, pd.DataFrame]:
    """Geçmişteki puanlar (G-948): `PARTS` → gün × sembol. Her gün sadece o gün üye olan hisseler kendi aralarında,
    o gün bilinen ölçülerle puanlanır. Toplamı hesaplanamayan hisse o gün hiçbir parçada yer almaz: üç parça aynı
    hisseleri sıralar. `measures`: sembol → `measures_on`.

    Bütün günler tek tabloda puanlanır (G-1083): satırlar (gün, o gün üye olan hisse), anahtar gün."""
    days, names = members.index, members.columns
    day_at, name_at = np.nonzero(members.to_numpy(dtype=bool))
    known = np.full((len(days), len(names), len(COLUMNS)), np.nan)
    for at, name in enumerate(names):
        if name in measures:
            known[:, at] = measures[name].reindex(index=days, columns=COLUMNS).to_numpy(dtype=float)
    side = apart.reindex(names, fill_value=False).to_numpy(dtype=bool)[name_at] if apart is not None else None
    scores = _score_rows(pd.DataFrame(known[day_at, name_at], columns=COLUMNS),
                         sectors.reindex(names).to_numpy()[name_at], side, day_at)
    scored = scores["toplam"].notna().to_numpy()
    out = {}
    for part in PARTS:
        block = np.full(members.shape, np.nan)
        block[day_at[scored], name_at[scored]] = scores[part].to_numpy()[scored]
        out[part] = pd.DataFrame(block, index=days, columns=names)
    return out
