"""Kaynaktaki yanlış ölçekli bilanço dönemlerini onarır (G-1090).

SEC kayıtlarında ve Yahoo'da bir dönemin kalemleri bazen bin ya da milyon kat küçük gelir (şirket "bin dolar" yerine
"dolar" yazmış), bazen de dönem şirketin kuruluş bilançosudur (toplam varlık 111 dolar). `share_counts` yalnız pay
sayısını onarır; burada para kalemleri onarılır.

Ölçü: toplam varlık ve ciro komşu dönemlerde az değişir. Bilanço ve gelir tablosu ayrı ayrı yargılanır:
- Toplam varlık iki yanındaki dönemlerin yüzde birinden küçükse ve bin ya da milyonla çarpılınca komşularına oturuyorsa,
  özkaynak ve toplam borç da aynı katla komşularına benziyorsa bilanço kalemleri çarpılır. Oturmuyorsa dönem kuruluş
  bilançosudur: küçük kalan bilanço kalemleri boşaltılır.
- Ciro (yoksa brüt kâr) aynı ölçüyle küçükse ve gelir tablosunun bütün kalemleri onunla birlikte küçükse hepsi çarpılır.
  Yalnız ciro küçükse ve aynı kayıttaki kâr cirodan büyükse (olamaz) ciro çarpılır ya da boşaltılır.
Tek başına küçük kalan kâr, nakit akışı, nakit ve borç gerçek olabilir (zarar eden ya da tasfiye olan şirket), dokunulmaz.
Serinin ucundaki dönem (tek yanında komşu var) hiç çarpılmaz; yalnız açıkça simgesel olan bilanço boşaltılır.

Komşular iki yandadır; bu stratejiye gelecek bilgisi vermez: gerçek sayı o gün zaten biliniyordu, düzeltilen kaynağın
yazım hatasıdır.
"""

from __future__ import annotations

import math
import statistics
from datetime import date

UNITS = (1e3, 1e6)
SMALL = 0.01  # komşuların yüzde birinden küçük: ölçek hatası ya da yer tutucu adayı
FIT = (0.6, 1 / 0.6)  # çarpılınca komşuların ortalamasına bu kadar yakın düşmeli
LOOSE = 3.0  # özkaynak ve toplam borç çarpılınca komşularına en çok bu kadar uzak olabilir
START = 1e-3  # ilk dönem sonrakilerin bu kadarından küçükse birleşme öncesi kabuk şirkettir
AGREE = 5.0  # iki komşu birbirinden en çok bu kadar ayrı olabilir
TINY = 1e-5  # şirketin ortanca değerinin bu kadarından küçük tutar komşusu ne olursa olsun şüphelidir
WITHIN = 3.0  # küçük birimle yazılmış kalem, çapanın ham değerinin en çok bu katıdır
TOKEN_ASSETS, TOKEN_EQUITY, TOKEN_CASH = 1e6, 1e5, 1e3  # kuruluş bilançosu: toplam varlık, özkaynak ya da nakit bundan küçük
SAME_END_DAYS = 7  # yıllık kayıtla son çeyreğin dönem sonu en çok bu kadar ayrı olabilir (52/53 haftalık yıl)
ASSETS, EQUITY, LIABILITIES, REVENUE = "total_assets", "equity", "total_liabilities", "revenue"
BALANCE = (ASSETS, EQUITY, LIABILITIES, "total_debt", "cash", "current_assets", "current_liabilities",
           "retained_earnings", "operating_lease")
FLOW_ANCHORS = (REVENUE, "gross_profit")  # gelir tablosunun ölçeğini gösteren kalem (ciro yoksa brüt kâr)
PROFITS = ("gross_profit", "operating_income", "ebitda", "net_income")  # cirodan büyük olamaz
KEPT = ("shares", "share_level")  # para değil
TRACKED = (ASSETS, EQUITY, LIABILITIES, *FLOW_ANCHORS)


def _sides(points: list[tuple[str, float]], end: str) -> tuple[list[float], list[float]]:
    return [v for e, v in points if e < end][-2:], [v for e, v in points if e > end][:2]


def _level(points: list[tuple[str, float]], end: str, both: bool = True) -> float | None:
    """`end` döneminin çevresindeki en yakın dönemlerin (her yandan en çok iki) ortancası, işaretiyle; ortadaki değerler
    birbirini tutmuyorsa None. `both`: iki yanda da dönem olmalı; değilse uçtaki dönem aynı yandaki iki dönemle ölçülür."""
    before, after = _sides(points, end)
    near = sorted(before + after, key=abs)
    if len(near) < 2 or (both and not (before and after)):
        return None
    low, high = near[(len(near) - 1) // 2], near[len(near) // 2]
    if low * high <= 0 or abs(high) / abs(low) > AGREE:
        return None
    return math.copysign(math.sqrt(low * high), low)


def _unit(value: float | None, level: float | None) -> float | None:
    """1.0: değer yerinde (ya da yargılanamıyor); 1e3/1e6: o katla çarpılmalı; None: küçük ama hiçbir kat oturmuyor."""
    if level is None or not value or abs(value) >= abs(level) * SMALL:
        return 1.0
    return next((unit for unit in UNITS if FIT[0] <= value * unit / level <= FIT[1]), None)


def _suspect(sizes: list[float]) -> bool:
    """Dönem sırasındaki değerlerden biri en yakın dört komşusunun en büyüğünün yüzde birinden küçük mü (ya da işareti
    ters mi)? Onarılacak her dönem bunu sağlar; sağlamayan seride aramaya gerek yoktur."""
    return any(size < SMALL * max(map(abs, sizes[max(i - 2, 0):i] + sizes[i + 1:i + 3]), default=0.0)
               for i, size in enumerate(sizes))


def _token(values: dict) -> bool:
    """Kuruluş bilançosunun izleri: simgesel toplam varlık ya da özkaynak, varlığın tamamı nakit ya da özkaynak."""
    assets, equity = values.get(ASSETS) or 0.0, values.get(EQUITY)
    return (0 < assets < TOKEN_ASSETS or (equity is not None and abs(equity) < TOKEN_EQUITY)
            or 0 < (values.get("cash") or 0.0) < TOKEN_CASH or assets in (values.get("cash"), equity))


def _balance_unit(values: dict, sound: dict, end: str) -> float | None:
    """Bilançonun katı: 1.0 dokunma, 1e3/1e6 çarp, None boşalt (kuruluş bilançosu)."""
    assets = values.get(ASSETS)
    if not assets:
        return 1.0
    unit = _unit(assets, _level(sound[ASSETS], end))
    if unit == 1.0:  # iki yanlı komşu yok ya da değer yerinde; uçtaki dönem yalnız simgeselse boşaltılır
        edge = _level(sound[ASSETS], end, both=False)
        first = not _sides(sound[ASSETS], end)[0]  # serinin başı: bin kat küçük başlayıp bir dönemde büyüyen kabuktur
        return None if edge and assets < edge * SMALL and (_token(values) or (first and assets < edge * START)) else 1.0
    if unit is None:
        return None
    seen = 0
    for key in (EQUITY, LIABILITIES):  # aynı katla özkaynak ve toplam borç da komşularına benzemeli (işaretiyle)
        value, level = values.get(key), _level(sound[key], end)
        if value and level:
            seen += 1
            if not 1 / LOOSE <= value * unit / level <= LOOSE:
                return None
    return unit if seen and not (assets < TOKEN_ASSETS and assets in (values.get("cash"), values.get(EQUITY))) else None


def _repair_flows(values: dict, new: dict, sound: dict, end: str, no_balance: bool) -> None:
    anchor = next((key for key in FLOW_ANCHORS if values.get(key)), None)
    if anchor is None:
        return
    raw, level = values[anchor], _level(sound[anchor], end)
    unit = _unit(raw, level) if raw > 0 and level and level > 0 else 1.0
    flows = [key for key, value in values.items() if value and key not in KEPT and key not in BALANCE]
    if unit not in (1.0, None) and len(flows) > 1 and all(abs(values[key]) <= raw * WITHIN for key in flows):
        new.update({key: values[key] * unit for key in flows})  # gelir tablosunun tamamı küçük birimle yazılmış
        if no_balance:  # bilançosu olmayan kayıtta (önceki yılın karşılaştırma sütunu) nakit de aynı birimdedir
            new.update({key: values[key] * unit for key in BALANCE
                        if values.get(key) and abs(values[key]) <= raw * WITHIN})
    elif anchor == REVENUE and raw > 0 and any((values.get(key) or 0.0) > raw for key in PROFITS):
        # Kâr cirodan büyük olamaz: ciro yanlış. Bu kanıt varken uçtaki dönem de (en yeni yıl) onarılır.
        edge = _level(sound[REVENUE], end, both=False)
        unit = _unit(raw, edge) if edge and edge > 0 else 1.0
        if unit != 1.0:
            new[REVENUE] = raw * unit if unit else None


def _lone_equity(values: dict, sound: dict, end: str) -> bool:
    """Özkaynak iki yanındaki dönemlerin yüzde birinden küçük mü (iki yan birbirini tutuyorsa)? Bilançonun geri kalanı
    yerindeyse ayrıca varlık − borç de bunu söylemeli (VST 2018-03-31: özkaynak 4 milyon, varlık − borç 6 milyar dolar);
    sıfıra gerçekten yaklaşan özkaynak (geri alım yapan şirket) böyle ayrılır."""
    level = _level(sound[EQUITY], end)
    if level is None or abs(values[EQUITY]) >= SMALL * abs(level):
        return False
    assets, debts = values.get(ASSETS), values.get(LIABILITIES)
    if assets and debts:
        return abs(assets - debts) > abs(level) / AGREE
    # Varlığı olmayan kayıt ancak borcu da küçükse kabuktur; borcu yerindeyse özkaynak gerçekten küçülmüş olabilir.
    return not assets and (not debts or abs(debts) < SMALL * abs(level))


def repair(records: list[dict]) -> list[dict]:
    """Ölçeği onarılmış kayıtlar. Değişmeyen kayıt aynı nesnedir; hiçbiri değişmediyse liste de aynıdır."""
    fixed: dict[int, dict] = {}
    for kind in {r.get("kind") for r in records}:
        own = [r for r in records if r.get("kind") == kind]
        series = {key: sorted({(r["end"], float(v)) for r in own if (v := r["values"].get(key))}) for key in TRACKED}
        if not any(_suspect([v for _, v in points]) for points in series.values()):
            continue  # en sık durum: bütün dönemler birbirini tutuyor
        # Yanlış dönemler komşu sayılmaz: önce şirketin kendi ölçeğinden çok uzak olanlar (art arda gelen kuruluş
        # bilançoları birbirini doğrulamasın), sonra komşularına uymayanlar ayrılır.
        floor = {key: statistics.median(abs(v) for _, v in points) * TINY if points else 0.0 for key, points in series.items()}
        sound = {key: [(e, v) for e, v in points if abs(v) >= floor[key]] for key, points in series.items()}
        sound = {key: [(e, v) for e, v in points if _unit(v, _level(points, e, both=False)) == 1.0]
                 for key, points in sound.items()}
        for record in own:
            values, end = record["values"], record["end"]
            near = {key: [point for point in sound[key] if point[0] != end] for key in sound}
            new = dict(values)
            unit = _balance_unit(values, near, end)
            if unit != 1.0:  # yerinde duran (büyük) kalem dokunulmaz: aynı kayıtta şirketin gerçek sayıları da olabilir
                limit = abs(values[ASSETS]) * WITHIN
                new.update({key: (values[key] * unit if unit and values[key] else None) for key in BALANCE
                            if key in values and values[key] is not None and abs(values[key]) <= limit})
            elif not values.get(ASSETS) and (equity := values.get(EQUITY)) and abs(equity) < min(TOKEN_EQUITY, floor[EQUITY]):
                new.update({key: None for key in (EQUITY, "cash") if values.get(key) == equity})  # yalnız özkaynağı olan kabuk
            if new.get(EQUITY) is not None and new[EQUITY] == values[EQUITY] and _lone_equity(new, near, end):
                # G-1099: yalnız özkaynağı yanlış dönem. Varlığı da olmayan kabuk kayıtta (MDT 2015-01-23: yeni kurulan
                # Medtronic plc) toplam borç ve sıfır ciro da o kabuğundur.
                shell = not new.get(ASSETS)  # hiç yok ya da kuruluş bilançosu diye az önce boşaltıldı
                new.update({key: None for key in ((EQUITY, LIABILITIES) if shell else (EQUITY,)) if key in new})
                if shell and values.get(REVENUE) == 0:
                    new[REVENUE] = None
            _repair_flows(values, new, near, end, no_balance=not values.get(ASSETS))
            if new != values:
                fixed[id(record)] = {**record, "values": new}
    _rederive_last_quarter(records, fixed)
    return [fixed.get(id(r), r) for r in records] if fixed else records


def _rederive_last_quarter(records: list[dict], fixed: dict[int, dict]) -> None:
    """Onarılan kayıtlardan türetilmiş son çeyrek yeniden hesaplanır (yıllık − ilk üç çeyrek). Yalnız yıl ya da çeyreği
    onarılmış yılda, yalnız cirosu yerinde durmayan son çeyrek için ve yalnız sonuç komşu çeyreklere oturuyorsa."""
    now = [fixed.get(id(r), r) for r in records]
    quarters = [(old, new) for old, new in zip(records, now) if old.get("kind") == "Q"]
    points = sorted({(new["end"], float(v)) for _, new in quarters if (v := new["values"].get(REVENUE)) and v > 0})
    for old_year, year in [(old, new) for old, new in zip(records, now) if old.get("kind") == "A"]:
        close = date.fromisoformat(year["end"])
        gap = {id(old): (close - date.fromisoformat(old["end"])).days for old, _ in quarters}
        last = [old for old, _ in quarters if abs(gap[id(old)]) <= SAME_END_DAYS and id(old) not in fixed]
        first = {new["end"]: (old, new) for old, new in quarters if SAME_END_DAYS < gap[id(old)] < 365 - SAME_END_DAYS}
        if not (id(old_year) in fixed or any(id(old) in fixed for old, _ in first.values())):
            continue

        def derive(key: str, value: float) -> float | None:
            parts = [new["values"].get(key) for _, new in first.values()]
            if len(parts) == 3 and None not in parts and year["values"].get(key) is not None:
                return year["values"][key] - sum(parts)
            # Çeyreklerden biri eksik: türetmede kullanılan sayı bilinmez, onarımların getirdiği değişim taşınır
            moved = [(new["values"].get(key), old["values"].get(key)) for old, new in [(old_year, year), *first.values()]]
            if any((after is None) != (before is None) for after, before in moved):
                return None
            steps = [after - before for after, before in moved if after is not None]
            return value + steps[0] - sum(steps[1:])

        for quarter in last:
            values, level = quarter["values"], _level(points, quarter["end"], both=False)
            derived = {key: new for key, value in values.items() if value is not None and key not in BALANCE
                       and key not in KEPT and (new := derive(key, value)) is not None}
            value = values.get(REVENUE)
            if value is None or not level or REVENUE not in derived or FIT[0] <= value / level <= FIT[1] or not (
                    FIT[0] <= derived[REVENUE] / level <= FIT[1]):
                continue
            fixed[id(quarter)] = {**quarter, "values": {**values, **derived}}
