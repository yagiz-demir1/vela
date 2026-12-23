"""Göstergenin okuduğu yardımcı seri (başka endeks, faiz, makro) testin fiyatlarından geç mi başlıyor? (G-1161)

O günlerde gösterge boştur, ona bağlı sinyal oluşmaz ve strateji sessizce nakitte kalır: 1995'ten koşulan bir strateji,
S&P 500 verisi 2000'de başladığı için ilk 5 yıl hiç işlem yapmamıştı. Göstergeler geç başlayan seriyi `record` ile bildirir,
strateji süreci bunu sonuçla döndürür (`late_series`), ölçen sayfa `late_notes` ile uyarır.
"""

from contextvars import ContextVar

import pandas as pd

LATE_DAYS = 30  # tatil ve başka piyasanın bir gün gecikmesi uyarı değildir
PREFIX = "Eksik veri:"  # sayfalar bu notu uyarı kutusunda gösterir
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
