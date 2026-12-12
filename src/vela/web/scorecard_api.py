"""İleri test karnesi API'si (G-171; hesap `vela.forward.scorecard`).

- `GET /api/karne`: kağıt işlem takipleri ve GitHub günlüğündeki sabit stratejiler; her satırda gün sayısı, getiri,
  al-tut, yıllık fark aralığı, isabet ve hüküm (erken/iyi/kötü/belirsiz). Veri indirmez, strateji çalıştırmaz.
- `GET /api/karne/zincirler`: nedensellik zincirlerinin ileri kaydı, kaynağa göre. Tablo kurulmadıysa
  `available: False` ve ne yapılacağı (`message`); hata sayılmaz, sayfa açılışında her zaman sorulur.
"""

from typing import Callable

from fastapi import FastAPI, HTTPException

from vela.forward import paper, scorecard
from vela.web.forward_api import journal_path


NO_TABLE = ("İlişki istatistiği veri tablosu henüz kurulmadı (Strateji atölyesi → İlişki istatistiği → \"Veriyi hazırla\"). "
            "Zincirlerin ileri sonucu bu tabloyla ölçülür.")


def workspace_chain_rows(work) -> Callable[[], list[dict] | None]:
    """Uygulamanın nedensellik tablosundan zincirlerin ileri kayıt ölçümü (Nedensellik sekmesiyle aynı hesap)."""
    from vela.causal import forward, workspace

    def rows() -> list[dict] | None:
        try:
            panel = work.load()
        except FileNotFoundError:
            return None
        log = forward.ForwardLog(workspace.folder() / forward.FILE)
        return forward.check_all(panel, log, symbols=work.symbols)

    return rows


def register_scorecard_routes(app: FastAPI, *, chain_rows: Callable[[], list[dict] | None]) -> None:
    """`chain_rows()`: zincirlerin ileri kayıt ölçümü (`causal.forward.check_all`); tablo yoksa None."""

    @app.get("/api/karne")
    def karne() -> dict:  # async değil: dosya okuma sunucuyu bekletmesin
        try:
            trackings, journal = paper.list_trackings(), paper.read_journal()
        except ValueError as exc:  # bozuk takip dosyası
            raise HTTPException(500, f"Kağıt işlem kaydı okunamadı: {exc}") from None
        try:
            return scorecard.scorecard(trackings, journal, journal_path())
        except (OSError, ValueError, KeyError) as exc:
            raise HTTPException(500, f"Karne hesaplanamadı: {exc}") from None

    @app.get("/api/karne/zincirler")
    def karne_chains() -> dict:
        rows = chain_rows()
        if rows is None:
            return {**scorecard.chain_summary([]), "available": False, "message": NO_TABLE}
        return {**scorecard.chain_summary(rows), "available": True, "message": None}
