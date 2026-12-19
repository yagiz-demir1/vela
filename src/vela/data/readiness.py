"""Veri karnesi (G-882, Yağız 19.12): hizalanmış tablonun (`panel`) her sütunu istatistiğe ne kadar hazır?

Her sütun için bir satır: ilk ve son dolu gün, aradaki iş günü, eksik gün ve payı, en uzun boşluk (iş günü), son
değerden tablonun sonuna kadar geçen iş günü (bayatlık), kapanışlarda şüpheli gün sayısı, zamanlama kuralı ve seviye.
Veri değiştirilmez; sadece ölçülür. Sonraki işler (Wikipedia kapsam kayması G-883, şüpheli günler G-884) bu rakamlarla
ölçülür.

Seviyeler (`quality`/`health` ile aynı dil):
- "uyari": sütun tamamen boş; kapanışta `MAX_GAP_DAYS`'ten uzun boşluk ya da `MAX_MISSING_SHARE`'den çok eksik gün;
  şüpheli gün var (ardışık iki işlem günü arasında ×3'ten büyük ya da 1/3'ten küçük hareket, `quality` ile aynı eşik;
  tahvil getirisi serileri `YIELD_SYMBOLS` hariç: sıfıra yakın getiride oran anlamsızdır); son değer `MAX_STALE_DAYS`
  iş gününden eski.
  Boşluk eşiği `panel.MAX_FILL_DAYS` (5) değil 10'dur: gerçek tabloda 5–6 iş günlük boşluklar bayram ve Japonya'nın uzun
  tatilleridir (19.12 ölçümü: 1.200 kapanışın 223'ü); 10'u aşanlar (7 sütun) gerçek veri kesintisidir.
- "bilgi": sonu bilinen kaynaklar (POLECAT 2024 ortasında biter, UCDP sonradan derlenir) bayat; bu beklenen durumdur.
- "tamam": sorun yok.
Karne uyarısı gece işini kırmızı yapmaz: boş ya da bayat seri bir veri sorunudur, işin hatası değil.
"""

from __future__ import annotations

import argparse
import os

import numpy as np
import pandas as pd

from vela.data import panel as panel_module
from vela.data.quality import SUSPICIOUS_RATIO

CARD_FILE = "veri-karnesi.json"
MAX_MISSING_SHARE = 0.15  # kapanışta tatiller yılda ~%4; bundan çok eksik veri seyrektir
MAX_STALE_DAYS = 10
MAX_GAP_DAYS = 10  # iki haftadan uzun boşluk tatil değil, veri kesintisidir
YIELD_SYMBOLS = tuple(f"close:{symbol}" for symbol in panel_module.YIELD_SYMBOLS)
WORST = 10
KNOWN_ENDED = ("jeopolitik:polecat_", "jeopolitik:ucdp_")
LEVELS = ("uyari", "bilgi", "tamam")

# sütun öneki → (tür, zamanlama kuralı). İlk eşleşen geçerli; sıra önemli (uzun önek önce).
TIMING = (
    ("close:", "close", "O günün kapanışı; işlem yoksa boş. Getiri işlem günleri arasında ölçülür; borsalar farklı "
                        "saatte kapanır (aynı gün ABD → BIST karşılaştırmasında bir gün gecikme)."),
    ("faiz:", "dis_seri", "O gün geçerli politika faizi (karar günü dahil)."),
    ("enflasyon:", "dis_seri", "Yayın gününe göre o gün bilinen değer; değer sonradan revize edilmiş olabilir."),
    ("reel:", "dis_seri", "Faiz ve yayınlanmış enflasyondan; yayın gününe göre o gün bilinen değer."),
    ("jeopolitik:", "olay_serisi", "Olay gününe hizalı (o gün bilinen değer değil); neden olarak bir gün kaydırılır."),
    ("olay:", "takvim", "Takvim olayının açıklandığı ilk iş günü 1 (hafta sonu pazartesiye)."),
    ("haber:", "haber", "Haber ve Wikipedia olay sayısı, olay gününe hizalı; tarama boşluğu günleri boş."),
)
MACRO_TIMING = ("makro", "dis_seri", "Yayın gecikmesiyle o gün bilinen değer (OECD); değer sonradan revize edilmiş olabilir.")


def _timing(column: str) -> tuple[str, str]:
    for prefix, kind, text in TIMING:
        if column.startswith(prefix):
            return kind, text
    if ":" in column:  # makro seriler `<tür>:<ülke>` (issizlik:tr, buyume:us …)
        return MACRO_TIMING[1], MACRO_TIMING[2]
    return "diger", "Bilinmeyen sütun türü."


def _longest_run(missing: np.ndarray) -> int:
    longest = run = 0
    for flag in missing:
        run = run + 1 if flag else 0
        longest = max(longest, run)
    return longest


def _suspicious(values: pd.Series) -> int:
    traded = values.dropna()
    traded = traded[traded > 0]
    if len(traded) < 2:
        return 0
    ratio = traded / traded.shift(1)
    return int(((ratio > SUSPICIOUS_RATIO) | (ratio < 1 / SUSPICIOUS_RATIO)).sum())


def _row(column: str, values: pd.Series) -> dict:
    kind, timing = _timing(column)
    filled = np.flatnonzero(values.notna().to_numpy())
    row = {"column": column, "kind": kind, "timing": timing, "first": None, "last": None, "days": 0, "missing": 0,
           "missing_share": 1.0, "longest_gap": 0, "stale": len(values), "suspicious": 0, "notes": []}
    if len(filled) == 0:
        row["notes"].append("sütun tamamen boş")
        row["level"] = "uyari"
        return row
    first, last = filled[0], filled[-1]
    inside = values.isna().to_numpy()[first:last + 1]
    row.update(first=values.index[first].date().isoformat(), last=values.index[last].date().isoformat(),
               days=int(last - first + 1), missing=int(inside.sum()),
               missing_share=round(float(inside.mean()), 4), longest_gap=_longest_run(inside),
               stale=int(len(values) - 1 - last))
    warn, info = [], []
    if kind == "close":
        row["suspicious"] = 0 if column in YIELD_SYMBOLS else _suspicious(values)
        if row["longest_gap"] > MAX_GAP_DAYS:
            warn.append(f"en uzun boşluk {row['longest_gap']} iş günü (> {MAX_GAP_DAYS})")
        if row["missing_share"] > MAX_MISSING_SHARE:
            warn.append(f"günlerin %{row['missing_share'] * 100:.0f}'i eksik")
        if row["suspicious"]:
            warn.append(f"{row['suspicious']} şüpheli gün (tek günde ×{SUSPICIOUS_RATIO:g} ya da ÷{SUSPICIOUS_RATIO:g})")
    if row["stale"] > MAX_STALE_DAYS:
        text = f"son değer {row['stale']} iş günü eski"
        (info if column.startswith(KNOWN_ENDED) else warn).append(text + (" (kaynak bitti ya da gecikmeli)"
                                                                          if column.startswith(KNOWN_ENDED) else ""))
    row["notes"] = warn + info
    row["level"] = "uyari" if warn else "bilgi" if info else "tamam"
    return row


def card(panel: pd.DataFrame) -> list[dict]:
    """Tablonun her sütunu için karne satırı (sütun sırasıyla)."""
    return [_row(column, panel[column]) for column in panel.columns]


def _badness(row: dict) -> tuple:
    return (LEVELS.index(row["level"]), -row["missing_share"], -row["stale"], -row["suspicious"], row["column"])


def summary(rows: list[dict]) -> dict:
    """Gece özeti için: sütun sayısı, seviye sayıları, en kötü `WORST` sütun (uyarılı ve bilgili olanlardan)."""
    levels = {level: sum(row["level"] == level for row in rows) for level in ("tamam", "uyari", "bilgi")}
    worst = [{"column": row["column"], "level": row["level"], "notes": row["notes"]}
             for row in sorted(rows, key=_badness) if row["level"] != "tamam"][:WORST]
    return {"columns": len(rows), "levels": levels, "worst": worst}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hizalanmış tablonun veri karnesi: uyarılı sütunları yazar.")
    parser.add_argument("tablo", help=f"hizalanmış tablo ({panel_module.PANEL_FILE})")
    args = parser.parse_args(argv)
    rows = card(panel_module.read(os.fspath(args.tablo)))
    info = summary(rows)
    print(f"{info['columns']} sütun · " + ", ".join(f"{k}: {v}" for k, v in info["levels"].items()))
    for row in sorted(rows, key=_badness):
        if row["level"] != "tamam":
            print(f"{row['level']:5} {row['column']}: {'; '.join(row['notes'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
