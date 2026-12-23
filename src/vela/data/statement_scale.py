"""Kaynaktaki yanlış ölçekli bilanço dönemlerini onarır (G-1090).

SEC kayıtlarında ve Yahoo'da bir dönemin kalemleri bazen bin ya da milyon kat küçük gelir (şirket "bin dolar" yerine
"dolar" yazmış), bazen de dönem şirketin kuruluş bilançosudur (toplam varlık 111 dolar). `share_counts` yalnız pay
sayısını onarır; burada para kalemleri onarılır.

Ölçü: toplam varlık ve ciro komşu dönemlerde az değişir. Bir dönemin toplam varlığı (ya da cirosu) iki yanındaki
dönemlerin yüzde birinden küçükse ve bin ya da milyonla çarpılınca komşularına oturuyorsa dönem o katla çarpılır;
oturmuyorsa dönem yer tutucudur, para kalemleri boşaltılır. Tek bir kalemi küçük kalan dönemde yalnız bilanço yapısına
bağlı kalemler (dönen varlık, kısa vadeli borç, toplam borç) onarılır: kâr ve nakit akışı gerçekten sıfıra yakın olabilir.

Komşular iki yandadır; bu stratejiye gelecek bilgisi vermez: gerçek sayı o gün zaten biliniyordu, düzeltilen kaynağın
yazım hatasıdır.
"""

from __future__ import annotations

import math
import statistics

UNITS = (1e3, 1e6)
SMALL = 0.01  # komşuların yüzde birinden küçük: ölçek hatası ya da yer tutucu adayı
FIT = (0.6, 1 / 0.6)  # çarpılınca komşuların ortalamasına bu kadar yakın düşmeli
AGREE = 5.0  # iki komşu birbirinden en çok bu kadar ayrı olabilir
ASSETS, EQUITY, REVENUE = "total_assets", "equity", "revenue"  # dönemin ölçeğini bunlar gösterir (bilanço, gelir tablosu)
STRUCTURE = ("current_assets", "current_liabilities", "total_liabilities")  # tek başına da onarılan kalemler
STOCKS = ("equity", "total_debt", "cash", "current_assets", "current_liabilities", "total_liabilities",
          "retained_earnings", "operating_lease")  # kuruluş bilançosunda toplam varlıkla birlikte boşaltılır
KEPT = ("shares", "share_level")  # para değil
TINY = 1e-5  # şirketin ortanca değerinin bu kadarından küçük tutar komşusu ne olursa olsun şüphelidir
LOOSE = 3.0  # özkaynak ve toplam borç çarpılınca komşularına en çok bu kadar uzak olabilir
WITHIN = 3.0  # küçük birimle yazılmış kalem, çapanın ham değerinin en çok bu katıdır


def _neighbours(series: list[tuple[str, float]], end: str) -> float | None:
    """`end` döneminin iki yanındaki en yakın değerlerin geometrik ortalaması; yoksa ya da tutmuyorlarsa None.
    Uçtaki dönem için aynı yandaki iki dönem kullanılır."""
    before = [abs(v) for e, v in series if e < end][-2:]
    after = [abs(v) for e, v in series if e > end][:2]
    pair = [before[-1], after[0]] if before and after else (before or after)
    if len(pair) < 2 or min(pair) <= 0 or max(pair) / min(pair) > AGREE:
        return None
    return math.sqrt(pair[0] * pair[1])


def _placeholder(value: float) -> bool:
    """1, 100, 1000, 46000: kuruluş bilançosundaki simgesel tutar. Milyon dolar cinsinden yazılmış 18997 değildir."""
    return abs(value) < 1e6 and value == int(value) and len(str(abs(int(value))).rstrip("0")) <= 2


def _unit(value: float, level: float | None) -> float | None:
    """1.0: değer yerinde; 1e3/1e6: o katla çarpılmalı; None: yer tutucu ya da yanlış kalem (hiçbir kat oturmuyor)."""
    if level is None or not value or abs(value) >= level * SMALL:
        return 1.0
    if _placeholder(value):
        return None
    return next((unit for unit in UNITS if FIT[0] <= abs(value) * unit / level <= FIT[1]), None)


def _suspect(sizes: list[float]) -> bool:
    """Dönem sırasındaki değerlerden biri en yakın dört komşusunun en büyüğünün yüzde birinden küçük mü? Onarılacak
    her dönem bunu sağlar; sağlamayan seride aramaya gerek yoktur."""
    return any(size < SMALL * max(sizes[max(i - 2, 0):i] + sizes[i + 1:i + 3], default=0.0) for i, size in enumerate(sizes))


def _level(points: list[tuple[str, float]], end: str) -> float | None:
    return _neighbours([point for point in points if point[0] != end], end)


def _same_company(values: dict, unit: float, sound: dict, end: str) -> bool:
    """Küçük yazılmış bilanço mu, yoksa rastlantıyla bin katı komşusuna benzeyen bir kuruluş bilançosu mu? Kuruluş
    bilançosunda varlığın tamamı nakittir; özkaynak ve toplam borç da çarpılınca komşularına benzemez."""
    if values.get("cash") and values.get("cash") == values.get(ASSETS):
        return False
    for key in (EQUITY, "total_liabilities"):
        value, level = values.get(key), _level(sound[key], end)
        if value and level and not (value > 0 and 1 / LOOSE <= value * unit / level <= LOOSE):
            return False
    return True


def repair(records: list[dict]) -> list[dict]:
    """Ölçeği onarılmış kayıtlar. Değişmeyen kayıt aynı nesnedir; hiçbiri değişmediyse liste de aynıdır."""
    fixed: dict[int, dict] = {}
    for kind in {r.get("kind") for r in records}:
        own = [r for r in records if r.get("kind") == kind]
        series = {key: sorted({(r["end"], float(v)) for r in own if (v := r["values"].get(key))})
                  for key in (ASSETS, EQUITY, REVENUE, *STRUCTURE)}
        if not any(_suspect([abs(v) for _, v in points]) for points in series.values()):
            continue  # en sık durum: bütün dönemler birbirini tutuyor
        # Yanlış dönemler komşu sayılmaz: önce şirketin kendi ölçeğinden çok uzak olanlar (art arda gelen kuruluş
        # bilançoları birbirini doğrulamasın), sonra komşularına uymayanlar ayrılır.
        floor = {key: statistics.median(abs(v) for _, v in points) * TINY if points else 0.0 for key, points in series.items()}
        sound = {key: [(e, v) for e, v in points if abs(v) >= floor[key]] for key, points in series.items()}
        sound = {key: [(e, v) for e, v in points if _unit(v, _neighbours(points, e)) == 1.0] for key, points in sound.items()}
        for record in own:
            values, end = record["values"], record["end"]
            stock = ASSETS if values.get(ASSETS) else EQUITY
            units = {}
            for key in (stock, REVENUE, *STRUCTURE):
                value = values.get(key) or 0.0
                level = _level(sound[key], end)
                units[key] = None if value and abs(value) < floor[key] and level is None else _unit(value, level)
            new = dict(values)
            assets, level = units[stock], _level(sound[stock], end)
            if assets not in (1.0, None) and not _same_company(values, assets, sound, end):
                assets = None
            if assets == 1.0 and stock == ASSETS and level:
                for key in STRUCTURE:  # tek başına küçük kalan yapı kalemi; toplam varlığı aşamaz
                    if units[key] not in (1.0, None) and abs(values[key]) * units[key] <= abs(values[ASSETS]):
                        new[key] = values[key] * units[key]
            for anchor, unit, others in ((REVENUE, units[REVENUE], ()), (stock, assets, (ASSETS, *STOCKS))):
                if unit is None:  # kuruluş bilançosu ya da yanlış satırdan okunmuş ciro: sayı şirketin kendisi değil
                    new.update({key: None for key in (anchor, *others) if key in values})
                    if anchor != EQUITY and (own_equity := values.get(EQUITY) or 0) > 0 and (
                            equity_level := _level(sound[EQUITY], end)) and _unit(own_equity, equity_level) == 1.0:
                        new[EQUITY] = own_equity  # aynı kayıtta şirketin gerçek özkaynağı duruyorsa kalır
                elif unit != 1.0:  # dönemin bütün kalemleri küçük birimle yazılmış; yerinde duran kalem dokunulmaz
                    limit = abs(values[anchor]) * WITHIN
                    new.update({key: value * unit for key, value in values.items()
                                if value and key not in KEPT and abs(value) <= limit})
            if new != values:
                fixed[id(record)] = {**record, "values": new}
    _rederive_last_quarter(records, fixed)
    return [fixed.get(id(r), r) for r in records] if fixed else records


def _rederive_last_quarter(records: list[dict], fixed: dict[int, dict]) -> None:
    """Yıllık ciro onarıldıysa ondan türetilmiş son çeyrek (yıllık − ilk üç çeyrek) de onarılır: fark aynen eklenir.
    Yalnız yerinde durmayan çeyrek ve yalnız sonuç komşu çeyreklere oturuyorsa."""
    quarters = [r for r in records if r.get("kind") == "Q"]
    points = sorted({(r["end"], float(v)) for r in quarters if (v := r["values"].get(REVENUE)) and v > 0})
    for year in [r for r in records if r.get("kind") == "A" and id(r) in fixed]:
        before, after = year["values"].get(REVENUE), fixed[id(year)]["values"].get(REVENUE)
        if not before or not after or before == after:
            continue
        for quarter in quarters:
            value, level = quarter["values"].get(REVENUE), _level(points, quarter["end"])
            if quarter["end"] != year["end"] or value is None or not level or id(quarter) in fixed:
                continue
            moved = value + after - before
            if not FIT[0] <= value / level <= FIT[1] and FIT[0] <= moved / level <= FIT[1]:
                fixed[id(quarter)] = {**quarter, "values": {**quarter["values"], REVENUE: moved}}
