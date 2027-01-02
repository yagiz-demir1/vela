"""Şirket verileri: finansal tablolar (G-087), sektör karşılaştırması (G-204) ve grafikteki olaylar (07.12).

13.12 (G-711): `app.py`'deki `create_app`'ten ayrıldı; davranış aynı.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query

from vela.data import dollar_view, fundamentals_pit, ratio_history, report_days
from vela.data.corporate_actions import get_corporate_actions
from vela.data.fundamentals import COMPARE_KEYS, compare_financials, get_financials
from vela.web.candles import known_symbol


def with_dollars(data: dict, info: dict, read_fx, records: list[dict] | None) -> dict:
    """Cevaba dolar görünümünü ekler (G-1886). Kur okunamazsa tablolar kendi parasıyla kalır ve `usd_failed` yazılır."""
    if data.get("available") is False:
        return data
    try:
        return {**data, "usd": dollar_view.tables(data, info.get("currency"), read_fx, records)}
    except ValueError:
        return {**data, "usd": None, "usd_failed": True}


def register_company_routes(app: FastAPI, *, store_root, read_daily, financials_source=None, events_source=None,
                            pit_source=None, read_fx=None) -> None:
    def report_records(data: dict, cache_dir) -> list[dict] | None:
        """Açıklanma günlerinin okunduğu kayıtlar; BIST'te (KAP dosyası) ve tablosu dolar olanda gerekmez."""
        if data["symbol"].upper().endswith(".IS") or data.get("currency") in (None, dollar_view.TARGET):
            return None
        try:
            return fundamentals_pit.on_hand(data["symbol"], cache_dir=cache_dir, source=pit_source).get("records")
        except Exception:  # açıklama günleri okunamadı: günler tahmini yazılır
            return None

    def with_chart_pe(data: dict, info: dict, cache_dir) -> dict:
        """F/K her yerde grafikteki hesaptır (G-2329): bugünkü fiyat × son bilançodaki pay ÷ son 4 çeyreğin kârı. Kaynağın
        hazır oranı yıl içindeki ortalama paya böler, Toyota'da 9,91 yerine 10,51 idi. Hesaplanamıyorsa kaynağınki kalır."""
        if data.get("available") is False:
            return data
        symbol = data["symbol"]
        try:
            record = fundamentals_pit.load(symbol, cache_dir=cache_dir, source=pit_source)
            known, pe = ratio_history.latest_pe(symbol, read_daily(symbol), record, info.get("currency"), read_fx)
        except Exception:  # fiyat ya da dönem kaydı okunamadı: bilanço yine gösterilir
            return data
        return {**data, "stats": {**data["stats"], "pe": pe}} if known else data

    @app.get("/api/financials")
    def financials(  # async değil: indirme sunucunun diğer isteklerini bekletmesin
        symbol: str = Query(...),
        period: str = Query("annual"),
        tum: bool = Query(False),
        grafik_fk: bool = Query(False),
    ) -> dict:
        """Şirketin finansal tablolarını ve özet oranlarını döndürür (G-087). `tum`: bütün dönemler (G-287).
        `grafik_fk`: F/K grafikteki hesapla; fiyat ve dönem kaydı da okunur (Finansallar sayfası onu geçmişle birlikte alır)."""
        info = known_symbol(symbol)

        if period not in ("annual", "quarterly"):
            raise HTTPException(400, f"Geçersiz dönem: {period}. 'annual' veya 'quarterly' olmalıdır.")

        cache_dir = Path(store_root) / "finansallar" if store_root is not None else None
        if financials_source is None and symbol.upper().endswith(".IS"):
            report_days.refresh_later()
        try:
            data = get_financials(
                symbol=symbol,
                period=period,
                source=financials_source,
                cache_dir=cache_dir,
                stale_ok=True,  # G-360: eski kayıt beklemeden gösterilir, arka planda yenilenir
                full_history=tum,
                read_fx=read_fx,
            )
            if grafik_fk:
                data = with_chart_pe(data, info, cache_dir)
            return with_dollars(data, info, read_fx, report_records(data, cache_dir))
        except Exception as exc:
            raise HTTPException(502, f"{symbol} için finansal tablolar alınamadı: {exc}") from exc

    @app.get("/api/financials/history")
    def financial_history(symbol: str = Query(...)) -> dict:  # async değil: ilk açılışta uzun geçmiş indirilebilir
        """F/K, PEG gibi oranların ve son 12 ay toplamlarının gün gün geçmişi (G-923)."""
        info = known_symbol(symbol)
        if info.get("asset_class") != "hisse":
            return {"available": False, "symbol": symbol, "message": "Oran geçmişi sadece hisselerde var."}
        cache_dir = Path(store_root) / "finansallar" if store_root is not None else None
        try:
            data = fundamentals_pit.load(symbol, cache_dir=cache_dir, source=pit_source)
            result = ratio_history.build(symbol, read_daily(symbol), data, info.get("currency"), read_fx)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(502, f"{symbol} için oran geçmişi alınamadı: {exc}") from exc
        return {"symbol": symbol, **result}

    @app.get("/api/financials/peers")
    def financial_peers(  # async değil: şirketler sırayla indirilebilir
        symbol: str = Query(...),
        period: str = Query("annual"),
        extra: str = Query("", description="Virgülle ayrılmış, karşılaştırmaya elle eklenen semboller (en çok 5)"),
    ) -> dict:
        """Şirketi aynı pazar ve sektördeki hisselerle aynı oranlarda karşılaştırır (G-204)."""
        known_symbol(symbol)
        if period not in ("annual", "quarterly"):
            raise HTTPException(400, f"Geçersiz dönem: {period}. 'annual' veya 'quarterly' olmalıdır.")
        cache_dir = Path(store_root) / "finansallar" if store_root is not None else None
        extras = [item.strip().upper() for item in extra.split(",") if item.strip()]
        fx = dollar_view.once(read_fx)

        def shown_stats(data: dict) -> dict:
            info = known_symbol(data["symbol"])
            data = with_chart_pe(data, info, cache_dir)
            view = with_dollars(data, info, fx, report_records(data, cache_dir)).get("usd")
            stats = (view or data).get("stats") or {}
            shown = {key: stats.get(key) for key in ("market_cap", "revenue_growth")}
            if view is None and data.get("currency") != dollar_view.TARGET:
                shown["market_cap"] = None
            return {"usd_stats": shown, "stats": {key: data["stats"].get(key) for key in COMPARE_KEYS}}
        try:
            return compare_financials(symbol, period=period, extra=extras, source=financials_source,
                                      cache_dir=cache_dir, stale_ok=True, read_fx=fx, extend=shown_stats)
        except Exception as exc:
            raise HTTPException(502, f"{symbol} için finansal tablolar alınamadı: {exc}") from exc

    @app.get("/api/events")
    def events(symbol: str = Query(...)) -> dict:  # async değil: indirme diğer istekleri bekletmesin
        """Grafikteki olay işaretleri: temettü, bölünme ve bilanço tarihleri (07.12)."""
        known_symbol(symbol)
        cache_dir = Path(store_root) / "olaylar" if store_root is not None else None
        try:
            return get_corporate_actions(symbol, source=events_source, cache_dir=cache_dir)
        except Exception as exc:
            raise HTTPException(502, f"{symbol} için temettü ve bilanço tarihleri alınamadı: {exc}") from exc
