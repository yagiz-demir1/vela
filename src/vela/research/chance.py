"""Şans testi (G-885, G-960): bütün oturumların adayları ve ekrandan yapılan testler tek ailede (`vela.validation.luck`).

Her adayın aynı piyasa riskindeki al-tut'un üstünde kalan haftalık getirisi eklenirken hesaplanır ve `timing`
sütununda küçük bir ikili kayıt olarak durur. G-885'ten önceki adaylarınki kayıtlı eğrilerinden bir kez hesaplanır;
kod yeniden çalıştırılmaz. Yeni deneme eklendikçe eskilerin p-değeri de değişir.

Tek, toplu, çapraz, karma ve faktör testleri `screen_chance` ile girer (yalnız geliştirme dönemi): liste testi tek
denemedir (eşit paylı portföyü), aynı test ikinci kez sayılmaz. Final testi aileye girmez.
"""

import sqlite3
import threading
from typing import Callable, Iterable

import pandas as pd

from vela.research import store
from vela.research.evaluate import NO_INTEREST_NOTE, weekly_points
from vela.results.db import save_screen_timing, screen_timing_mark, screen_timings
from vela.validation.luck import annual_edge, chance_p_values, timing_returns

# Eski oturumun boştaki parasının haftalık eğrisi: (oturum, ilk gün, son gün) → noktalar; faizsizse None.
# Faiz bulunamazsa ValueError: o adaylar bu sefer ölçülmez, sonraki açılışta yeniden denenir.
OldCash = Callable[[dict, int, int], "list[dict] | None"]

_lock = threading.Lock()
_old_cash: dict[str, OldCash] = {}
_unfilled: dict[str, list[int]] = {}  # ekran testinden önce denenip faizi bulunamayan eski adaylar
_results: dict[str, tuple[tuple, dict[tuple[str, int], dict]]] = {}  # ("aday" ya da "ekran", numara) → sonuç


def _fill_old(db_path: str, old_cash: OldCash) -> None:
    """Haftalık getirisi henüz hesaplanmamış (G-885'ten önceki) adayları kayıtlı eğrilerinden tamamlar."""
    sessions: dict[int, dict] = {}
    cash: dict[tuple, list[dict] | None] = {}
    failed: set[tuple] = set()  # faizi bulunamayan oturum bir açılışta bir kez denenir
    for candidate_id in store.missing_timing(db_path):
        candidate = store.get_candidate(db_path, candidate_id)
        curves = candidate["result"].get("curves")
        if not curves or not curves["equity"]:
            store.set_timing(db_path, candidate_id, None)
            continue
        session_id = candidate["session_id"]
        if session_id not in sessions:
            sessions[session_id] = store.get_session(db_path, session_id)
        key = (session_id, curves["equity"][0]["time"], curves["equity"][-1]["time"])
        without_interest = any(note.startswith(NO_INTEREST_NOTE) for note in candidate["result"].get("notes") or [])
        if not without_interest and key not in cash and key not in failed:
            try:
                cash[key] = old_cash(sessions[session_id], *key[1:])
            except ValueError:
                failed.add(key)
        if not without_interest and key in failed:
            continue
        idle = None if without_interest else cash[key]
        store.set_timing(db_path, candidate_id, timing_returns(curves["equity"], curves["benchmark_equity"], idle))


def _family(db_path: str) -> dict[tuple[str, int], dict]:
    """Ailenin bütün ölçülebilen denemeleri → `{p, edge}`; liste değişmedikçe bellekten. `_lock` tutulurken çağrılır."""
    mark = (store.timing_mark(db_path), screen_timing_mark(db_path))
    if db_path not in _results or _results[db_path][0] != mark:
        rows = [(("aday", number), timing) for number, timing in store.timings(db_path)]
        rows += [(("ekran", number), timing) for number, timing in screen_timings(db_path)]
        p = chance_p_values([timing for _, timing in rows])
        _results[db_path] = (mark, {key: {"p": float(value), "edge": annual_edge(timing)}
                                    for (key, timing), value in zip(rows, p, strict=True)})
    return _results[db_path][1]


def chances(db_path: str, old_cash: OldCash | None = None) -> dict[int, dict]:
    """Aday id → `{p, edge}`: bütün denemeler hesaba katılmış şans olasılığı ve yıllık avantaj. Ölçülemeyen aday yoktur."""
    with _lock:
        if old_cash is not None:
            _fill_old(db_path, old_cash)
        return {number: row for (kind, number), row in _family(db_path).items() if kind == "aday"}


def family_size(db_path: str) -> int:
    """Şans hesabına giren deneme sayısı (adaylar ve ekran testleri)."""
    with _lock:
        return len(_family(db_path))


def cash_curve(returns: pd.Series | None) -> list[dict] | None:
    """Boştaki paranın haftalık eğrisi; ilk günün faizi motordaki gibi sayılmaz (işlem o günün kapanışında başlar)."""
    return None if returns is None else weekly_points((1.0 + returns).cumprod() / (1.0 + returns.iloc[0]))


def use_old_cash(db_path: str, old_cash: OldCash) -> None:
    """Eski adayların faizini bulan işlev: araştırma sayfası açılmadan yapılan ekran testinde de aile eksiksiz olsun."""
    _old_cash[db_path] = old_cash


def _complete(db_path: str) -> None:
    """Ekran testinden önce eski adayları ölçer; faizi bulunamayanlar her testte yeniden aranmaz (sayfaları açılınca denenir)."""
    missing = store.missing_timing(db_path)
    if missing and db_path in _old_cash and _unfilled.get(db_path) != missing:
        _fill_old(db_path, _old_cash[db_path])
        _unfilled[db_path] = store.missing_timing(db_path)


def latest_chances(db_path: str, numbers: Iterable[int]) -> dict[int, dict]:
    """Ekran testlerinin bütün denemelerle şu anki şansı: numara (`screen_chance`in `id`si) → `{id, p, edge, trials}`."""
    with _lock:
        family = _family(db_path)
    return {number: {"id": number, **family["ekran", number], "trials": len(family)}
            for number in numbers if ("ekran", number) in family}


def screen_chance(db_path: str, identity: dict, equity: list[dict], benchmark: list[dict],
                  cash: pd.Series | list[dict] | None = None, others: Iterable[tuple] = ()) -> dict | None:
    """Ekrandan yapılan testi aileye ekler → `{id, p, edge, trials}`; `trials`: hesaba giren deneme sayısı.

    `identity`: testi tanımlayan her şey (kod, ayar, semboller, aralık, maliyet, varsayımlar). Eğriler haftalık
    (`weekly_points`), `benchmark` aynı varlıkların al-tut'u, `cash` boştaki paranın günlük getirisi ya da haftalık eğrisi.
    `others`: aynı testte denenen öteki eğriler (karmanın kolları; aynı dörtlü), yalnız aileye eklenir.
    Ölçülecek fark yoksa ya da test kısaysa `p` None'dır ve test saklanmaz; sonuç dosyası okunamıyor ya da
    yazılamıyorsa (ya da o arada yedekten değiştiyse) None."""
    def measured(own: list[dict], hold: list[dict], idle: pd.Series | list[dict] | None):
        return timing_returns(own, hold, cash_curve(idle) if isinstance(idle, pd.Series) else idle)

    timing = measured(equity, benchmark, cash)
    try:
        with _lock:
            _complete(db_path)
        for key, *curves in others:
            if (other := measured(*curves)) is not None:
                save_screen_timing(db_path, key, other)
        if timing is None:
            return {"id": None, "p": None, "edge": None, "trials": family_size(db_path)}
        number = save_screen_timing(db_path, identity, timing)
        return latest_chances(db_path, [number]).get(number)
    except (sqlite3.Error, OSError):
        return None
