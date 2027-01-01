"""Olayları konuda toplama (G-2221, Yağız 01.01.2027: "aynı olayları tek sayıp, tam aynı değilse aynı bölüme toplamalı").

Model her başlığa bir olay anahtarı yazar, ama aynı gelişmeyi iki ayrı anahtarla da yazabilir ve uzun süren konu her hafta yeni
olay açar. Burada olaylar, model yeniden sorulmadan, sözlerinin benzerliğiyle konulara bağlanır: olay anahtarının sözleri tam,
başlıklarının çoğunda geçen sözler `TITLE_WEIGHT` ağırlıktadır; seyrek söz ağır sayılır. Olay, son `GAP_DAYS` günde haberi olan
konunun çekirdek olaylarından birine en az `ALIKE` benziyorsa o konuya girer, yoksa yeni konu açar. Çekirdek ilk olaydır; ona çok
benzeyen (`CORE_ALIKE`) birkaç olay daha eklenir, böylece konu zincirleme benzerlikle büyüyüp ilgisiz olayları yutmaz.
Konusunda tek olan ve kaydı bulunmayan olaya, başlıkları çoğaldıkça her taramada yeniden bakılır; öbürlerinin konusu değişmez.

Durum (`state`, JSON'a yazılır): {"events": {olay: [anahtar sözleri, başlık sözleri]}, "topics": [{"core": [olay], "events": [olay],
"last": gün, "rows": [[gün, neden]]}]}. `rows` arşive giren satırlardır (`headline_rule`).
"""

from __future__ import annotations

import copy
import math
from collections import Counter

import pandas as pd

from vela.causal import prefilter

ALIKE = 0.35  # gerçek kayıt, 11.12.2026–01.01.2027: bölünmüş olaylar birleşiyor, ilgisiz olay seyrek karışıyor
CORE_ALIKE = 0.45
CORE = 4  # çekirdekteki en çok olay
GAP_DAYS = 4
TITLE_WEIGHT = 0.7
TITLE_SHARE = 0.25  # söz, olayın başlıklarının en az bu payında geçmeli
STEM = 7  # sözün ilk harfleri: Türkçe ekler ayırmasın
KEEP_DAYS = 10  # son haberi bundan eski konu unutulur
COMMON = frozenset(
    "the and for with after over from says said new its into will that this has have been are amid not more than set first last news "
    "live updates president minister government world trump trumps usa abd ile icin bir olarak sonra gore yeni olan daha".split())


def _stems(text: str) -> set[str]:
    return {word[:STEM] for word in prefilter.fold(text.replace("-", " ")).split()
            if len(word) > 2 and word not in COMMON and not word.isdigit()}


def words(event: str, titles: list[str]) -> list[list[str]]:
    """Olayın [anahtar sözleri, başlık sözleri]; başlık sözü anahtardakini yinelemez."""
    key = _stems(event.partition("-")[2])
    count = Counter(word for title in titles for word in _stems(title))
    least = 1 if len(titles) == 1 else max(2, TITLE_SHARE * len(titles))
    return [sorted(key), sorted(word for word, n in count.items() if n >= least and word not in key)]


class Topics:
    def __init__(self, state: dict | None, moment: pd.Timestamp):
        state = copy.deepcopy(state or {})  # karar yarıda kalırsa önceki durum bozulmasın
        oldest = str((moment - pd.Timedelta(days=KEEP_DAYS)).date())
        self.topics = [topic for topic in state.get("topics", []) if topic["last"] >= oldest]
        self.where = {event: topic for topic in self.topics for event in topic["events"]}
        self.events = {event: found for event, found in state.get("events", {}).items() if event in self.where}

    def state(self) -> dict:
        return {"events": self.events, "topics": self.topics}

    def _vector(self, event: str, count: Counter) -> tuple[dict[str, float], float]:
        size = max(len(self.events), 1)
        key, title = self.events[event]
        vector = {word: weight * (math.log(size / count[word]) + 0.3)
                  for group, weight in ((key, 1.0), (title, TITLE_WEIGHT)) for word in group}
        return vector, math.sqrt(sum(value * value for value in vector.values())) or 1.0

    def add(self, found: list[tuple[str, str, str, list[str]]]) -> None:
        """`found`: (olay, ilk günü, son günü, başlıkları), eskiden yeniye. Yeni olay bir konuya bağlanır,
        bilinenin sözleri ve son günü yenilenir."""
        for event, _, _, titles in found:
            self.events[event] = words(event, titles)
            topic = self.where.get(event)
            if topic and topic["events"] == [event] and not topic["rows"]:  # henüz yalnız ve kaydı yok: yeniden bakılır
                self.topics.remove(topic)
                del self.where[event]
        fresh = [item for item in found if item[0] not in self.where]
        count = Counter(word for group in self.events.values() for part in group for word in part)
        vectors: dict[str, tuple[dict[str, float], float]] = {}

        def vector(event: str) -> tuple[dict[str, float], float]:
            if event not in vectors:
                vectors[event] = self._vector(event, count)
            return vectors[event]

        def alike(one: str, other: str) -> float:
            (left, a), (right, b) = vector(one), vector(other)
            return sum(value * right.get(word, 0.0) for word, value in left.items()) / (a * b)

        for event, _, last, _ in found:
            if event in self.where:
                self.where[event]["last"] = max(self.where[event]["last"], last)
        for event, first, last, _ in fresh:
            oldest = str((pd.Timestamp(first) - pd.Timedelta(days=GAP_DAYS)).date())
            near = [(max(alike(event, core) for core in topic["core"]), -place, topic)
                    for place, topic in enumerate(self.topics) if topic["last"] >= oldest]
            best = max(near, key=lambda item: item[:2], default=None)
            if best is None or best[0] < ALIKE:
                topic = {"core": [event], "events": [], "last": last, "rows": []}
                self.topics.append(topic)
            else:
                topic = best[2]
                topic["last"] = max(topic["last"], last)
                if best[0] >= CORE_ALIKE and len(topic["core"]) < CORE:
                    topic["core"].append(event)
            topic["events"].append(event)
            self.where[event] = topic
