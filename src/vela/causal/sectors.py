"""Sektör serileri: aynı borsadaki aynı sektörün hisselerinden eşit ağırlıklı endeks (G-143, nedensellik 4. parça).

Neden: Yağız makro etkilerin (petrol, faiz) varsayılan olarak sektör düzeyinde gösterilmesini istedi; hisse düzeyi
sadece açık soruda. Sektör serisi deneme sayısını yüzlerce kat düşürür (737 sütun yerine ~140 sektör).

- Sektör = borsa + `veri/semboller.csv`'deki `sector` sütunu; en az `MIN_MEMBERS` hissesi olan sektörler alınır.
- Günlük sektör getirisi = o gün fiyatı olan üyelerin basit getirilerinin ortalaması (eşit ağırlık). Hiçbir üyenin
  fiyatı yoksa gün boş kalır (tatil). Seri 100'den başlayan bir düzeydir; adı `close:sektor:BIST/Banka` olduğu için
  tek adım ve zincir motorunda kapanış gibi (getiri, endeksten arındırma) kullanılır.
- Bilinen sınır: bugünkü üyelik geçmişe uygulanır (hayatta kalma yanlılığı, `HEDEF.md`); sektör etiketleri elle.
"""

from __future__ import annotations

import pandas as pd

from vela.data.symbols import former_bist

PREFIX = "close:sektor:"
MIN_MEMBERS = 2


def column(sector: str) -> str:
    """"BIST/Banka" → "close:sektor:BIST/Banka"."""
    return PREFIX + sector


def sector_members(symbols: pd.DataFrame, min_members: int = MIN_MEMBERS) -> dict[str, list[str]]:
    """{"BORSA/Sektör": [semboller]}; sadece hisseler, boş sektör ve küçük sektörler dışarıda (dosya sırasıyla)."""
    stocks = symbols[(symbols["asset_class"] == "hisse") & symbols["sector"].fillna("").ne("")]
    groups: dict[str, list[str]] = {}
    for row in stocks.itertuples(index=False):
        groups.setdefault(f"{row.exchange}/{row.sector}", []).append(row.symbol)
    return {name: members for name, members in groups.items() if len(members) >= min_members}


def sector_returns(panel: pd.DataFrame, members: list[str]) -> pd.Series:
    """Üyelerin eşit ağırlıklı günlük getirisi; o gün hiçbir üye işlem görmediyse NaN."""
    present = [f"close:{s}" for s in members if f"close:{s}" in panel.columns]
    if not present:
        return pd.Series(float("nan"), index=panel.index)
    rets = pd.concat([panel[c].pct_change() for c in present], axis=1)
    return rets.mean(axis=1)


def add_sector_series(panel: pd.DataFrame, symbols: pd.DataFrame, min_members: int = MIN_MEMBERS) -> pd.DataFrame:
    """Tabloya sektör sütunlarını ekler (kopya döner); mevcut sütunlar aynen kalır."""
    if panel.empty:
        return panel.copy()
    # Endeksten çıkmış BIST hisseleri katalogda durur ama tabloya bilerek konmaz (G-995, `symbols.former_bist`);
    # sayılırlarsa tek hisseli sektörler eşiği geçerdi.
    absent = former_bist(symbols) - {c.removeprefix("close:") for c in panel.columns}
    groups = sector_members(symbols[~symbols["symbol"].isin(absent)], min_members)
    added = {}
    for name, members in groups.items():
        rets = sector_returns(panel, members)
        level = 100 * (1 + rets.fillna(0)).cumprod()
        added[column(name)] = level.where(rets.notna() | (rets.isna() & (rets.index == rets.index[0])))
    if not added:
        return panel.copy()
    return pd.concat([panel, pd.DataFrame(added, index=panel.index)], axis=1)


def sector_columns(panel: pd.DataFrame) -> list[str]:
    return [c for c in panel.columns if c.startswith(PREFIX)]
