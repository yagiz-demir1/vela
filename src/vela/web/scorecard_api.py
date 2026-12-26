"""İleri test karnesi API'si (G-171; hesap `vela.forward.scorecard`).

- `GET /api/karne`: kağıt işlem takipleri ve GitHub günlüğündeki sabit stratejiler; her satırda gün sayısı, getiri,
  al-tut, yıllık fark aralığı, isabet ve hüküm (erken/iyi/kötü/belirsiz). Veri indirmez, strateji çalıştırmaz.
"""

from fastapi import FastAPI, HTTPException

from vela.forward import paper, scorecard
from vela.web.forward_api import journal_path


def register_scorecard_routes(app: FastAPI) -> None:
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
