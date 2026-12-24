"""Göstergenin okuduğu yardımcı seri (başka endeks, faiz, makro) testin fiyatlarından geç mi başlıyor? (G-1161)

O günlerde gösterge boştur, ona bağlı sinyal oluşmaz ve strateji sessizce nakitte kalır: 1995'ten koşulan bir strateji,
S&P 500 verisi 2000'de başladığı için ilk 5 yıl hiç işlem yapmamıştı. Göstergeler geç başlayan seriyi `record` ile bildirir,
strateji süreci bunu sonuçla döndürür (`late_series`), ölçen sayfa `late_notes` ile uyarır.
"""

from collections.abc import Iterable, Mapping
from contextvars import ContextVar

import numpy as np
import pandas as pd

LATE_DAYS = 30  # tatil ve başka piyasanın bir gün gecikmesi uyarı değildir
FLAT_RUN = 60  # art arda bu kadar düz mum "kaynakta yalnız kapanış var" demektir (tavan/taban serisi ve az işlem değil)
WARM_UP = pd.Timedelta(days=365)  # göstergelerin ısındığı süre: ölçümden önceki düz mumlar da değeri bozar
FLAT_TEXT = ("mumları {first:%d.%m.%Y} ile {last:%d.%m.%Y} arasında düz: kaynakta yalnız kapanış var. Yüksek ve düşük fiyat "
             "kullanan göstergeler (ATR, stokastik, Donchian, Supertrend) ve zarar kes orada güvenilmez; ertesi gün "
             "açılışındaki işlem o günün kapanışından dolar. Güvenilir sonuç için başlangıç gününü {safe:%d.%m.%Y} ya da "
             "sonrası seçip yeniden test et.")
PREFIX = "Eksik veri:"  # sayfalar bu notu uyarı kutusunda gösterir
ROLL_PREFIX = "Vadeli seri:"  # bu not da uyarı kutusunda görünür (G-1520)
# G-1520: Yahoo'nun sürekli vadelisi en yakın sözleşmeleri düzeltmeden uç uca ekler. Sembol → aynı malın gerçek fonu,
# ortak dönemin ilk yılı, serinin 2024 sonuna kadar yılda kaç puan fazla (eksi: az) getiri gösterdiği. 24.12.2026'da
# Yahoo'dan ölçüldü (fonun gideri ve nakit faizi içinde). Altın, gümüş, platin ve bakırda fark en çok 1 puan: uyarı yok.
ROLL_GAPS = {"CL=F": ("USO", 2006, 10), "BZ=F": ("BNO", 2010, -1), "NG=F": ("UNG", 2007, 25),
             "ZC=F": ("CORN", 2010, 4), "ZW=F": ("WEAT", 2011, 10)}
_LATE: ContextVar[dict[str, str | None] | None] = ContextVar("vela_late_series", default=None)


def start_recording() -> dict[str, str | None]:
    """Bundan sonra bildirilen geç başlayan seriler: ad → ilk gün (hiç değeri yoksa None)."""
    late: dict[str, str | None] = {}
    _LATE.set(late)
    return late


def record(name: str, values: pd.Series, first_day: pd.Timestamp | None = None) -> None:
    """`values`: serinin fiyat günlerindeki değerleri. İlk gün boşsa seri geç başlıyordur; `first_day` serinin kendi ilk
    günüdür, verilmezse ilk dolu gün."""
    late = _LATE.get()
    if late is None or not len(values) or pd.notna(values.iloc[0]):
        return
    day = first_day if first_day is not None else values.first_valid_index()
    text = None if day is None else pd.Timestamp(day).date().isoformat()
    known = late.get(name)
    late[name] = min(filter(None, (known, text)), default=None)


def late_notes(late: dict[str, str | None] | None, start: pd.Timestamp | str) -> list[str]:
    """`start` gününde başlayan ölçümde eksik kalan seriler için uyarılar."""
    first = pd.Timestamp(start)
    notes = []
    for name, day in sorted((late or {}).items()):
        if day is None:
            notes.append(f"{PREFIX} {name} serisi için bu dönemde veri yok; ona bağlı sinyal oluşmaz, strateji nakitte kalabilir.")
        elif pd.Timestamp(day) > first + pd.Timedelta(days=LATE_DAYS):
            notes.append(f"{PREFIX} {name} serisi {pd.Timestamp(day):%d.%m.%Y} gününde başlıyor, test {first:%d.%m.%Y} gününde. "
                         "Aradaki günlerde ona bağlı sinyal oluşmaz, strateji nakitte kalabilir. Başlangıç gününü daha "
                         "geç seçip yeniden test et.")
    return notes


def _flat_span(frame: pd.DataFrame, start: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """`start`tan bir yıl öncesinden sona kadarki en az `FLAT_RUN` günlük düz mum dizilerinin ilk ve son günü.

    Dizinin tamamına bakılır, yoksa pencereye son 3 haftası giren uzun bir dizi kaçardı."""
    if not {"open", "high", "low", "close"} <= set(frame.columns) or len(frame) < FLAT_RUN:
        return None
    prices = frame[["open", "high", "low", "close"]].to_numpy(float)
    flat = (prices == prices[:, 3:]).all(axis=1)
    edges = np.flatnonzero(np.diff(np.concatenate(([False], flat, [False])).astype(np.int8)))
    runs = [(frame.index[a], frame.index[b - 1]) for a, b in zip(edges[::2], edges[1::2], strict=True)
            if b - a >= FLAT_RUN and frame.index[b - 1] >= start - WARM_UP]
    return (runs[0][0], runs[-1][1]) if runs else None


def flat_notes(frames: Mapping[str, pd.DataFrame], start: pd.Timestamp | str) -> list[str]:
    """`start` gününde başlayan ölçümde ya da ondan önceki bir yılda dört fiyatı aynı olan mumlar için uyarı (G-1240).

    ^GDAXI 1988–1993 ve ^N225 1985–1988 Yahoo'da böyle: ATR 0'a iner, stokastik ve kanallar kapanıştan hesaplanır.
    `frames`: ölçüm başlangıcından öncesi kesilmemiş mumlar. Göstergeler kapanıştan hesaplanıyorsa sonuç etkilenmez."""
    first, spans = pd.Timestamp(start), {}
    for symbol, frame in frames.items():
        if span := _flat_span(frame, first):
            spans.setdefault(span, []).append(symbol)
    return [f"{PREFIX} {', '.join(symbols)} " + FLAT_TEXT.format(first=span[0], last=span[1], safe=span[1] + WARM_UP
                                                                + pd.Timedelta(days=1))
            for span, symbols in sorted(spans.items())]


def _roll_gap(symbol: str) -> tuple[str, int, str]:
    fund, year, points = ROLL_GAPS[symbol]
    return fund, year, f"yılda yaklaşık {abs(points)} puan {'fazla' if points > 0 else 'az'}"


def roll_notes(symbols: Iterable[str]) -> list[str]:
    """Sözleşme geçişi getiriyi saptıran vadeliler için tek uyarı; birden çok sembol aynı notta toplanır (G-1520)."""
    asked = set(symbols)
    found = [symbol for symbol in ROLL_GAPS if symbol in asked]  # hep aynı sırada
    if not found:
        return []
    if len(found) == 1:
        fund, year, gap = _roll_gap(found[0])
        measured = f"{year}–2024 arasında gerçek fondan ({fund}) {gap} getiri gösterdi."
    else:
        gaps = ", ".join(f"{symbol} {ROLL_GAPS[symbol][2]:+d}".replace("-", "−") for symbol in found)
        measured = f"2024 sonuna kadar gerçek fonlara göre yıllık fark (puan): {gaps}."
    return [f"{ROLL_PREFIX} {', '.join(found)} Yahoo'da en yakın sözleşmelerin birleşimidir; sözleşme geçişindeki fiyat farkı "
            f"getiri gibi görünür. {measured} Stratejinin ve al-tut'un getirisi gerçekte alınandan sapar."]


def roll_short_note(symbol: str) -> str | None:
    """Grafiğin üstündeki kısa uyarı; sapma ölçülmemiş ya da küçükse None."""
    if symbol not in ROLL_GAPS:
        return None
    fund, year, gap = _roll_gap(symbol)
    return (f"{ROLL_PREFIX} sözleşme geçişleri düzeltilmemiş, uzun dönem getirisi yanıltıcı "
            f"({year}–2024: gerçek fondan ({fund}) {gap}).")
