"""Araştırma adaylarının şans testi (G-885): bütün oturumların adayları tek ailede (`vela.validation.luck`).

Her adayın aynı piyasa riskindeki al-tut'un üstünde kalan haftalık getirisi eklenirken hesaplanır ve `timing`
sütununda küçük bir ikili kayıt olarak durur. G-885'ten önceki adaylarınki kayıtlı eğrilerinden bir kez hesaplanır;
kod yeniden çalıştırılmaz. Yeni aday eklendikçe eskilerin p-değeri de değişir.
"""

import threading
from typing import Callable

from vela.research import store
from vela.research.evaluate import NO_INTEREST_NOTE
from vela.validation.luck import annual_edge, chance_p_values, timing_returns

# Eski oturumun boştaki parasının haftalık eğrisi: (oturum, ilk gün, son gün) → noktalar; faizsizse None.
# Faiz bulunamazsa ValueError: o adaylar bu sefer ölçülmez, sonraki açılışta yeniden denenir.
OldCash = Callable[[dict, int, int], "list[dict] | None"]

_lock = threading.Lock()
_results: dict[str, tuple[tuple, dict[int, dict]]] = {}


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


def chances(db_path: str, old_cash: OldCash | None = None) -> dict[int, dict]:
    """Aday id → `{p, edge}`: bütün adaylar hesaba katılmış şans olasılığı ve yıllık avantaj. Ölçülemeyen aday yoktur.

    Aday listesi değişmedikçe sonuç bellekten verilir."""
    with _lock:
        if old_cash is not None:
            _fill_old(db_path, old_cash)
        mark = store.timing_mark(db_path)
        if db_path not in _results or _results[db_path][0] != mark:
            rows = store.timings(db_path)
            p = chance_p_values([timing for _, timing in rows])
            _results[db_path] = (mark, {candidate_id: {"p": float(value), "edge": annual_edge(timing)}
                                        for (candidate_id, timing), value in zip(rows, p, strict=True)})
        return _results[db_path][1]
