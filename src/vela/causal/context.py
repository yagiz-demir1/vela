"""Uzun dönem bağlam (G-750, Yağız 13.12): zincirler sadece son haberlerden değil, son birkaç yılın yapısal
etkenlerinden de kurulsun.

Yağız'ın isteği: "Zincir kur" 48 saatlik başlıklara bakıyordu; zincirler son 5–6 yılın çerçevesindeki etkenleri
(faiz döngüleri, enflasyon, kur, küresel risk, emtia, jeopolitik) de hesaba katsın ve bu çerçevede etkili olan her
şeyin istatistiği, verinin izin verdiği kadar geriye giderek çıkarılsın. Bu modül iki şey üretir:

- **Çerçeve (`frame`):** son `YEARS` yılın kendi verimizden özeti. Seriler: `SERIES` listesindeki yapısal göstergeler
  (+ hedef) için yıl sonu değerleri, en düşük ve en yüksek gün. Etkenler: olay kütüphanesinde son `YEARS` yılda en az
  bir kez yaşanmış her olay türü: yıllara göre sayısı, son tarihi, **bütün geçmişteki** örnek sayısı ve ilk tarihi.
  Bu özet modele zincir kurarken verilir (`prompt_block`); model sayı yazmaz, sadece çerçeveyi görür.
- **Ölçüm (`measure`):** çerçevedeki her etkenin hedefteki geçmiş etkisi, **bütün geçmiş** üzerinde (son 6 yılla
  sınırlı değil): hisse görünümünün ölçümü (`stock_view.view`; bütün türler tek aileyle düzeltilir, Benjamini-Hochberg).
  30'dan az örneği olan tür "örnek az" kalır.

Sınırlar: çerçeve tablodaki serilerle sınırlıdır (haber arşivi 2026-12'de başlar; eski haber yok). Seçim, savaş
gibi siyasi gelişmeler sadece vekil ölçülerle (GPR, GDELT) görünür. Ölçüm tepki ölçümüdür, nedensellik kanıtı değildir.
"""

from __future__ import annotations

import pandas as pd

from vela.causal import events, stock_view, trials

YEARS = 6
# Yapısal göstergeler (tabloda olanlar kullanılır): faiz döngüsü, enflasyon, kur, emtia, küresel risk, jeopolitik.
SERIES = ("faiz:TRY", "faiz:USD", "faiz:EUR", "enflasyon:tufe_tr", "enflasyon:cpi_us", "close:USDTRY=X",
          "close:DX-Y.NYB", "close:^TNX", "close:BZ=F", "close:GC=F", "close:^VIX", "close:^GSPC", "close:XU100.IS",
          "jeopolitik:gpr")
LEVEL_PREFIXES = ("faiz:", "enflasyon:", "reel:", "issizlik:", "buyume:", "is_guveni:", "tuketici_guveni:")
NOTE = ("Çerçeve: son {years} yılın kendi verimizden özeti; zincirleri kuran model bunu da gördü. Etkenlerin etkisi "
        "bütün geçmiş üzerinde ölçüldü (son {years} yılla sınırlı değil) ve bütün olay türleri birlikte şansa göre "
        "düzeltildi. Tepki ölçümüdür, nedensellik kanıtı değildir.")
BLOCK = """
Son {years} yılın çerçevesi ({start} – {end}; kendi verimizden, VERİDİR):
Göstergeler (yıl sonu değerleri; faiz ve enflasyon yüzde, diğerleri fiyat ya da endeks):
{series}
Bu dönemde yaşanan olay türleri (kod: yıllara göre kaç kez; bütün geçmişteki örnek sayısı):
{drivers}
"""


def _number(value: float) -> str:
    return f"{value:,.2f}".rstrip("0").rstrip(".") if abs(value) < 1000 else f"{value:,.0f}"


def _day(value) -> str:
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def frame(panel: pd.DataFrame, library: pd.DataFrame, labels: dict[str, str], *, focus: str | None = None,
          years: int = YEARS) -> dict:
    """Son `years` yılın özeti: {start, end, years, series, drivers}. `series` satırı {column, label, level, points
    [{year, value}] (yıl sonu; son nokta tablonun son günü), low {value, date}, high {value, date}, change (fiyat
    serisinde dönem başından sona oran, düzey serisinde puan farkı)}. `drivers` satırı {type, title, group, count,
    years {yıl: sayı}, last, n, first}: n ve first bütün geçmişten. Çok yaşanandan aza sıralı."""
    end = panel.index.max()
    start = end - pd.DateOffset(years=years)
    columns = [c for c in (*SERIES, *([focus] if focus else [])) if c in panel.columns]
    rows = []
    for column in dict.fromkeys(columns):
        values = panel.loc[panel.index >= start, column].dropna()
        if len(values) < 2:
            continue
        level = column.startswith(LEVEL_PREFIXES)
        yearly = values.groupby(values.index.year).last()
        points = [{"year": str(year), "value": float(value)} for year, value in yearly.items()]
        points[-1]["year"] = _day(values.index[-1])
        first, last = float(values.iloc[0]), float(values.iloc[-1])
        rows.append({"column": column, "label": labels.get(column, column), "level": level, "points": points,
                     "low": {"value": float(values.min()), "date": _day(values.idxmin())},
                     "high": {"value": float(values.max()), "date": _day(values.idxmax())},
                     "change": last - first if level else (last / first - 1 if first else None)})
    whole = {row["type"]: row for row in events.summary(library)}
    part = library[library["date"] > start]
    drivers = []
    for kind, group in part.groupby("type", sort=True):
        counts = group["date"].dt.year.value_counts().sort_index()
        drivers.append({"type": kind, "title": group["title"].iloc[0], "group": group["group"].iloc[0],
                        "count": int(len(group)), "years": {str(y): int(n) for y, n in counts.items()},
                        "last": _day(group["date"].max()), "n": whole[kind]["n"], "first": whole[kind]["first"]})
    drivers.sort(key=lambda row: (-row["count"], row["type"]))
    return {"start": _day(start), "end": _day(end), "years": years, "series": rows, "drivers": drivers}


def prompt_block(summary: dict) -> str:
    """Çerçevenin model istemindeki metni (sayılar bizim verimizden; model bunları tekrar yazmaz)."""
    series = []
    for row in summary["series"]:
        points = " · ".join(f"{p['year']}: {_number(p['value'])}" for p in row["points"])
        series.append(f"- {row['column']} ({row['label']}): {points} (en düşük {_number(row['low']['value'])} "
                      f"{row['low']['date']}, en yüksek {_number(row['high']['value'])} {row['high']['date']})")
    drivers = [f"- {row['type']} ({row['title']}): "
               + ", ".join(f"{year}: {count}" for year, count in row["years"].items())
               + f"; bütün geçmişte {row['n']} ({row['first'][:4]}'ten)" for row in summary["drivers"]]
    return BLOCK.format(years=summary["years"], start=summary["start"], end=summary["end"],
                        series="\n".join(series) or "- (yok)", drivers="\n".join(drivers) or "- (yok)")


def measure(panel: pd.DataFrame, library: pd.DataFrame, summary: dict, target: str,
            register: trials.Register) -> dict:
    """Çerçevedeki her etkenin `target`'taki geçmiş etkisi (bütün geçmiş). Döner {target, tests, found, rows, note}:
    satır = sürücü + {status: "ölçüldü" | "örnek az" | "kendisi", verdict, best, size}. Belirginler önce."""
    view = stock_view.view(panel, library, target, register)
    measured = {entry["type"]: entry for entry in view["direct"]}
    symbol = target[len("close:"):]
    rows = []
    for driver in summary["drivers"]:
        entry = measured.get(driver["type"])
        row = {**driver, "verdict": None, "best": None, "size": None}
        if driver["type"].partition(":")[2] == symbol:
            row["status"] = "kendisi"
        elif entry is None:
            row["status"] = "örnek az"
        else:
            row.update(status="ölçüldü", verdict=entry["verdict"], best=entry["best"], size=entry["size"])
        rows.append(row)
    clear = [r for r in rows if r["status"] == "ölçüldü"
             and (r["verdict"] != stock_view.NONE or r["size"]["verdict"] != stock_view.NONE)]
    rows.sort(key=lambda r: (r not in clear, r["status"] != "ölçüldü", -r["count"]))
    return {"target": target, "tests": view["tests"], "found": len(clear), "rows": rows,
            "note": NOTE.format(years=summary["years"])}
