"""Endeksin genel bilgileri ve üyeleri (G-1620): grafikte endeks açılınca "Bileşenler" sekmesinde görünür.

Hepsi elle yazılmış sabit bilgi ve depodaki listeler: ağ yok. Üyeler `veri/semboller.csv`'deki endeks etiketinden, son
giriş ve çıkışlar `veri/endeks_degisiklikleri.csv`'den gelir. Üye listesi elde olmayan endekste liste boş kalır ve
sayfa bunu yazar; benzer bir fonun ya da sektörün hisseleri üye diye gösterilmez.
Ağırlıklar `index_weights.py`'dedir.
"""

from __future__ import annotations

from typing import Any, NamedTuple

from vela.data.heatmap import SHARE_CLASSES, sector_group
from vela.data.membership import load_events
from vela.data.symbols import get_symbol, load_symbols

FREE_FLOAT = "Halka açık piyasa değeri"
FULL_VALUE = "Toplam piyasa değeri"
MODIFIED = "Düzeltilmiş piyasa değeri"
BY_PRICE = "Hisse fiyatı"
QUARTERLY = "Üç ayda bir"

# Oynaklık ölçüsünün ve para sepetinin hissesi yoktur.
STOCKS, GAUGE, BASKET = "hisse", "olcu", "sepet"


class Info(NamedTuple):
    provider: str
    method: str
    size: int | None = None  # kuralın sabitlediği üye sayısı; değişken olan endekste None
    base_date: str | None = None
    base_value: float | None = None
    review: str | None = None
    tag: str | None = None  # `semboller.csv`'deki etiket; None: üye listesi yok
    kind: str = STOCKS
    note: str | None = None


_CAP_15 = "Bir hissenin ağırlığı üç ayda bir en çok %15'e indirilir."
_GAUGE = "Opsiyon fiyatlarından hesaplanır; hisse bileşeni yoktur."

# Üye sayısı, yöntem ve başlangıç değerleri endeksi hesaplayan kurumun kurallarından; emin olunmayan alan boş bırakılır.
INFO: dict[str, Info] = {
    "XU100.IS": Info("Borsa İstanbul", FREE_FLOAT, 100, "1986-01-02", 0.01, QUARTERLY, "BIST100",
                     note="Başlangıç değeri bugünkü ölçekte: 27.07.2020'de endeksten iki sıfır atıldı."),
    "XU030.IS": Info("Borsa İstanbul", FREE_FLOAT, 30, "1996-12-27", 9.76, QUARTERLY, "BIST30",
                     note="Başlangıç değeri bugünkü ölçekte: 27.07.2020'de endeksten iki sıfır atıldı."),
    "XBANK.IS": Info("Borsa İstanbul", FREE_FLOAT, review=QUARTERLY),
    "^GDAXI": Info("STOXX", FREE_FLOAT, 40, "1987-12-30", 1000, QUARTERLY, "DAX40", note=_CAP_15),
    "^MDAXI": Info("STOXX", FREE_FLOAT, 50, "1987-12-30", 1000, QUARTERLY, "MDAX", note=_CAP_15),
    "^SDAXI": Info("STOXX", FREE_FLOAT, 70, "1987-12-30", 1000, QUARTERLY, note=_CAP_15),
    "^TECDAX": Info("STOXX", FREE_FLOAT, 30, "1997-12-30", 1000, QUARTERLY, note=_CAP_15),
    "^NDX": Info("Nasdaq", MODIFIED, 100, "1985-01-31", 125, QUARTERLY, "NASDAQ100",
                 note="Üyeler her yıl aralıkta yenilenir. Çok büyük şirketlerin ve halka açık payı az olanların ağırlığı "
                      "sınırlanır. İki pay sınıfı olan şirket iki satırdır."),
    "^GSPC": Info("S&P Dow Jones", FREE_FLOAT, 500, None, None, QUARTERLY, "SP500",
                  note="500 şirket; iki pay sınıfı olan şirket iki satırdır."),
    "^DJI": Info("S&P Dow Jones", BY_PRICE, 30, "1896-05-26", 40.94),
    "^RUT": Info("FTSE Russell", FREE_FLOAT, base_date="1986-12-31", base_value=135),
    "^STOXX50E": Info("STOXX", FREE_FLOAT, 50, "1991-12-31", 1000),
    "^FTSE": Info("FTSE Russell", FREE_FLOAT, 100, "1984-01-03", 1000, QUARTERLY, "FTSE100"),
    "^N225": Info("Nikkei", BY_PRICE, 225, "1949-05-16", 176.21, "Yılda iki kez", "N225",
                  note="Ağırlık şirketin büyüklüğüne değil, katsayıyla düzeltilmiş hisse fiyatına göredir."),
    "^FCHI": Info("Euronext", FREE_FLOAT, 40, "1987-12-31", 1000),
    "^SSMI": Info("SIX", FREE_FLOAT, 20, "1988-06-30", 1500),
    "^AEX": Info("Euronext", FREE_FLOAT, 30),
    "^IBEX": Info("BME", FREE_FLOAT, 35, "1989-12-29", 3000),
    "FTSEMIB.MI": Info("FTSE Russell", FREE_FLOAT, 40),
    "^STOXX": Info("STOXX", FREE_FLOAT, 600, "1991-12-31", 100),
    "^IXIC": Info("Nasdaq", FULL_VALUE, base_date="1971-02-05", base_value=100),
    "^SOX": Info("Nasdaq", MODIFIED, 30),
    "^GSPTSE": Info("S&P Dow Jones", FREE_FLOAT),
    "^BVSP": Info("B3", FREE_FLOAT, base_date="1968-01-02"),
    "^HSI": Info("Hang Seng Indexes", FREE_FLOAT, base_date="1964-07-31", base_value=100),
    "000001.SS": Info("Shanghai Stock Exchange", FULL_VALUE, base_date="1990-12-19", base_value=100),
    "^KS11": Info("Korea Exchange", FULL_VALUE, base_date="1980-01-04", base_value=100),
    "^TWII": Info("Taiwan Stock Exchange", FULL_VALUE),
    "^NSEI": Info("NSE Indices", FREE_FLOAT, 50, "1995-11-03", 1000),
    "^BSESN": Info("BSE", FREE_FLOAT, 30),
    "^AXJO": Info("S&P Dow Jones", FREE_FLOAT, 200),
    "^ATX": Info("Wiener Börse", FREE_FLOAT, 20, "1991-01-02", 1000),
    "^BFX": Info("Euronext", FREE_FLOAT, 20),
    "^OMX": Info("Nasdaq", FREE_FLOAT, 30),
    "OSEBX.OL": Info("Euronext", FREE_FLOAT),
    "^OMXC25": Info("Nasdaq", FREE_FLOAT, 25),
    "^OMXH25": Info("Nasdaq", FREE_FLOAT, 25),
    "PSI20.LS": Info("Euronext", FREE_FLOAT, base_date="1992-12-31", base_value=3000),
    "^FTMC": Info("FTSE Russell", FREE_FLOAT, 250),
    "^DJT": Info("S&P Dow Jones", BY_PRICE, 20),
    "^MXX": Info("S&P Dow Jones", FREE_FLOAT, 35),
    "^STI": Info("FTSE Russell", FREE_FLOAT, 30),
    "^KQ11": Info("Korea Exchange", FULL_VALUE, base_date="1996-07-01", base_value=1000),
    "^NZ50": Info("S&P Dow Jones", FREE_FLOAT, 50),
    "DX-Y.NYB": Info("ICE", "Sabit ağırlık", 6, "1973-03-01", 100, kind=BASKET,
                     note="Doların altı para birimine karşı değeri; ağırlıklar sabittir."),
    "^VIX": Info("Cboe", "S&P 500 opsiyonları (30 gün)", kind=GAUGE, note=_GAUGE),
    "^VIX3M": Info("Cboe", "S&P 500 opsiyonları (3 ay)", kind=GAUGE, note=_GAUGE),
    "^OVX": Info("Cboe", "Petrol fonu opsiyonları (30 gün)", kind=GAUGE, note=_GAUGE),
    "^GVZ": Info("Cboe", "Altın fonu opsiyonları (30 gün)", kind=GAUGE, note=_GAUGE),
    "^MOVE": Info("ICE", "ABD tahvil opsiyonları", kind=GAUGE, note=_GAUGE),
}
# Vadeli sözleşmede dayanak endeksin sayfası açılır.
UNDERLYING = {"ES=F": "^GSPC", "NQ=F": "^NDX", "YM=F": "^DJI", "RTY=F": "^RUT"}
# Dolar endeksinin sabit ağırlıkları (ICE, yüzde) ve listedeki kur sembolleri.
DOLLAR_BASKET = (("EURUSD=X", 57.6), ("JPY=X", 13.6), ("GBPUSD=X", 11.9), ("USDCAD=X", 9.1), ("SEK=X", 4.2),
                 ("USDCHF=X", 3.6))
RECENT_CHANGES = 10
_PAIR = {symbol: len(pair) for pair in SHARE_CLASSES for symbol in pair}


def members(symbol: str) -> list[dict[str, Any]]:
    """Endeksin bugünkü üyeleri (ada göre); üye listesi yoksa boş."""
    info = INFO.get(symbol)
    if info is None:
        return []
    if info.kind == BASKET:
        return [{"symbol": pair, "name": get_symbol(pair)["name"], "sector": "Döviz", "group": "Döviz", "classes": 1}
                for pair, _ in DOLLAR_BASKET]
    if info.tag is None:
        return []
    table = load_symbols()
    own = table[table["indices"].map(lambda tags: info.tag in tags) & (table["asset_class"] == "hisse")]
    rows = [{"symbol": row["symbol"], "name": row["name"], "sector": row["sector"] or "Diğer",
             "group": sector_group(row["sector"]), "classes": _PAIR.get(row["symbol"], 1)}
            for row in own.to_dict("records")]
    return sorted(rows, key=lambda row: row["name"].casefold())


def recent_changes(tag: str | None) -> list[dict[str, str]]:
    """Endekse son girenler ve çıkanlar, yeniden eskiye. Listede artık olmayan şirketin adı yerine sembolü yazılır."""
    if tag is None:
        return []
    events = load_events()
    own = events[events["index"] == tag].sort_values(["date", "change"], ascending=False, kind="stable")  # günde önce girenler
    shown = own.head(RECENT_CHANGES)
    if len(own) > len(shown):  # gün ortadan bölünmez: sığmayan gün gösterilmez, en yeni gün her zaman bütün
        shown = own[(own["date"] > own["date"].iloc[RECENT_CHANGES]) | (own["date"] == own["date"].iloc[0])]
    names = dict(load_symbols()[["symbol", "name"]].itertuples(index=False, name=None))
    return [{"date": row.date.date().isoformat(), "symbol": row.symbol, "name": names.get(row.symbol, row.symbol),
             "known": row.symbol in names, "change": row.change} for row in shown.itertuples()]


def index_page(symbol: str, total_return: frozenset[str] | set[str] = frozenset()) -> dict[str, Any]:
    """Sayfanın ağ gerektirmeyen kısmı. Bilinmeyen sembolde KeyError, endeks olmayanda ValueError."""
    entry = get_symbol(symbol)
    if entry["asset_class"] != "endeks":
        raise ValueError(f"{symbol} bir endeks değil.")
    base = UNDERLYING.get(symbol, symbol)
    info = INFO.get(base)
    page: dict[str, Any] = {"symbol": symbol, "index": base, "name": get_symbol(base)["name"],
                            "currency": get_symbol(base)["currency"], "future": base != symbol,
                            "members": members(base), "changes": recent_changes(info.tag if info else None)}
    if info is None:
        return {**page, "kind": STOCKS, "facts": None}
    return {**page, "kind": info.kind, "facts": {
        "provider": info.provider, "method": info.method, "size": info.size, "base_date": info.base_date,
        "base_value": info.base_value, "review": info.review, "note": info.note,
        "total_return": base in total_return if info.kind == STOCKS else None}}
