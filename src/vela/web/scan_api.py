"""Tarayıcı API'si (G-101): formül koşuluyla bir evrendeki bütün sembolleri tarar (G-068 çekirdeği).

`GET /api/scan?condition=&universe=`: evrenin sembolleri önce güncellenir (grafikteki yenileme), sonra koşul her
sembolün son mumunda denenir. Formül dili G-065'tir (AST ile denetlenir, kod çalıştırmaz).
"""

import math
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

import vela.ui.watchlists as watchlists
from vela.data.symbols import load_symbols
from vela.data.fundamentals import peer_symbols
from vela.data.store import read_prices
from vela.data.turn import taking_turns
from vela.indicators import relative
from vela.indicators import sector as sector_peers  # G-630 (run_scan'in `sector` parametresiyle karışmasın)
from vela.scan import natural, presets, scan, valuation
import vela.data.fundamentals_pit as fundamentals_pit

# Her sonuç satırında gösterilen ek sütunlar (formül dilinde).
COLUMNS = {
    "degisim": "change(close) / shift(close, 1)",
    "rsi14": "rsi(close, 14)",
    "sma200_uzaklik": "close / sma(close, 200) - 1",
    "puan": "puan_sistemi()",  # G-603: Kıvanç'ın 69 koşullu puanı, tablonun en sağında
}


class NaturalRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=natural.MAX_TEXT)


class ValuationRequest(BaseModel):
    symbols: list[str] = Field(..., min_length=1, max_length=valuation.MAX_SYMBOLS)


def _value(value):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    return number if math.isfinite(number) else None


def _once_per_scan(loader: Callable) -> Callable:
    """Endeksi bir taramada bir kez okur (G-601): her sembol aynı sonucu ya da aynı hatayı alır."""
    seen: dict = {}

    def load(ticker, timeframe):
        key = (ticker, timeframe)
        if key not in seen:
            try:
                seen[key] = (loader(ticker, timeframe), None)
            except Exception as exc:  # indirme hatası da saklanır: 500 sembolde 500 kez denenmesin
                seen[key] = (None, exc)
        frame, error = seen[key]
        if error is not None:
            raise error
        return frame

    return load


def _sectors() -> list[str]:
    """Hisselerin sektör adları (semboller.csv; G-650 sektör süzgeci), alfabetik."""
    listed = load_symbols()
    names = listed.loc[listed["asset_class"] == "hisse", "sector"]
    return sorted({name.strip() for name in names if isinstance(name, str) and name.strip()})


def _default_ask() -> Callable[..., str]:
    """Strateji fikirleriyle aynı Gemini anahtarı (`anahtarlar.env`, Yağız 12.12)."""
    from vela.research.gemini import GeminiProposer, QuotaExhausted
    from vela.research.keys import load_keys
    try:
        return GeminiProposer(load_keys()).ask
    except QuotaExhausted as error:
        raise HTTPException(400, str(error)) from None


def register_scan_routes(app: FastAPI, *, refresh_daily: Callable[[str], None], store_root,
                         prefetch: Callable[[list[str]], None] = lambda symbols: None,
                         enrich: Callable | None = None, index_loader: Callable | None = None,
                         ask_factory: Callable[[], Callable[..., str]] | None = None) -> None:
    """Tarayıcı yolunu ekler. refresh_daily(sembol): depodaki günlük veriyi gerekirse indirir ya da yeniler.
    enrich(sembol, tablo) -> (tablo, not): koşulda fk() gibi finansal oran varsa sütunları ekler (G-285).
    ask_factory(): yazıdan formül çeviren model (G-650; istem, şema → metin); testlerde sahte, yoksa Gemini."""
    make_ask = ask_factory or _default_ask

    @app.get("/api/scan/sectors")
    def scan_sectors() -> dict:
        """Sektör süzgecinin seçenekleri (G-650)."""
        return {"sectors": _sectors()}

    @app.post("/api/scan/natural")
    def scan_natural(body: NaturalRequest) -> dict:
        """Yazıyla tarif edilen taramayı formüle çevirir (G-650). Formül denetlenir; geçersizse model bir kez düzeltir,
        yine geçersizse 400. Tarama başlatılmaz: kullanıcı formülü görür, değiştirebilir, sonra tarar."""
        from vela.research.gemini import ModelError, QuotaExhausted
        ask = make_ask()
        try:
            return natural.translate(body.text, ask, sectors=_sectors(),
                                     universes=list(watchlists.load_watchlists()))
        except (QuotaExhausted, ModelError, ValueError) as error:
            raise HTTPException(400, str(error)) from None

    @app.get("/api/scan/presets")
    def scan_presets() -> dict:
        """Hazır koşul menüsü (G-520): gruplar ve her koşulun formül kalıbı, sayıları."""
        return {"groups": presets.catalog()}

    @app.get("/api/scan")
    def run_scan(condition: str = Query(..., min_length=1, max_length=5000), universe: str = Query(...),
                 sector: str = Query("", max_length=100)) -> dict:
        lists = watchlists.load_watchlists()
        if universe not in lists or not lists[universe]:
            raise HTTPException(400, f"Bilinmeyen ya da boş evren: {universe}")
        symbols = lists[universe]
        sector = sector.strip()
        if sector:  # G-650: sadece o sektördeki hisseler
            listed = load_symbols()
            names = listed["sector"].where(listed["sector"].map(lambda v: isinstance(v, str)), "").str.strip()
            in_sector = set(listed.loc[(listed["asset_class"] == "hisse") & (names == sector), "symbol"])
            symbols = [symbol for symbol in symbols if symbol in in_sector]
            if not symbols:
                raise HTTPException(400, f"{universe} evreninde bu sektörde hisse yok: {sector}")
        errors = {}
        prefetch(symbols)  # eskimiş semboller aynı anda indirilir (08.12)
        if "sektor_" in condition:  # G-630: evrende olmayan sektör şirketleri de taramadan önce, aynı anda
            listed_peers = {p for s in symbols for p in sector_peers.peers(s)} - set(symbols)
            if listed_peers:
                prefetch(sorted(listed_peers))
        for symbol in symbols:
            try:
                refresh_daily(symbol)
            except Exception as exc:  # indirilemeyen sembol taramada "veri yok" olarak görünür
                errors[symbol] = getattr(exc, "detail", None) or str(exc)
        prepare = None
        if enrich is not None and fundamentals_pit.want(condition):
            def prepare(symbol, frame):
                return enrich(symbol, frame)[0]
        try:
            # G-601: endeks_fark / goreli_guc taramada da endeksin mumlarını okur (her sembolün tarihine hizalanır)
            loader = _once_per_scan(index_loader) if index_loader is not None else None
            with relative.use_loader(loader) if loader is not None else nullcontext():
                table = scan([s for s in symbols if s not in errors], condition, columns=COLUMNS, root=store_root,
                             prepare=prepare)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        errors.update(table.attrs.get("errors", {}))
        listed = load_symbols()
        names = dict(zip(listed["symbol"], listed["name"]))
        results = [{
            "symbol": row["symbol"], "name": names.get(row["symbol"], ""), "date": row["date"],
            **{key: _value(row[key]) for key in ("close", *COLUMNS)},
        } for row in table.to_dict("records")]
        return {"universe": universe, "sector": sector, "condition": condition, "count": len(results),
                "total": len(symbols),
                "results": results, "errors": errors}

    @app.post("/api/scan/valuation")
    def scan_valuation(body: ValuationRequest) -> dict:
        """Ucuzluk analizi (G-521): her hisse için F/K, PD/DD, FD/FAVÖK; kendi 10 yıllık geçmişindeki yüzdeliği ve
        aynı pazar + sektördeki hisselerin ortancasına oranı. Hisse olmayan ya da verisi okunamayan semboller `errors`'ta."""
        listed = load_symbols()
        info = {row["symbol"]: row for row in listed.to_dict("records")}
        errors: dict[str, str] = {}
        wanted = []
        for symbol in dict.fromkeys(item.strip().upper() for item in body.symbols if item.strip()):
            if symbol not in info:
                errors[symbol] = "Bilinmeyen sembol"
            elif info[symbol].get("asset_class") != "hisse":
                errors[symbol] = "Hisse değil: değerleme oranı yok"
            else:
                wanted.append(symbol)
        peers = {symbol: [p for p in peer_symbols(symbol, limit=valuation.PEER_LIMIT) if p in info]
                 for symbol in wanted}
        everyone = list(dict.fromkeys(wanted))
        for items in peers.values():  # benzerler sırayla eklenir; toplam sınırı aşılmaz
            everyone += [p for p in items if p not in everyone][: max(0, valuation.MAX_TOTAL - len(everyone))]
        peers = {symbol: [p for p in items if p in everyone] for symbol, items in peers.items()}
        prefetch(everyone)

        def summary(symbol):
            def work():
                refresh_daily(symbol)
                frame = read_prices(symbol, timeframe="1d", root=store_root)
                if enrich is not None and not frame.empty:
                    frame = enrich(symbol, frame)[0]
                last = frame.index[-1] if not frame.empty else None
                return {"last": last, **{name: valuation.current(frame, name) for name in valuation.RATIOS}}
            try:
                return fundamentals_pit.run_with(True, work)
            except Exception as exc:  # bir şirket okunamazsa diğerleri yine hesaplanır
                return getattr(exc, "detail", None) or str(exc) or type(exc).__name__

        with ThreadPoolExecutor(max_workers=4) as pool:
            found = dict(zip(everyone, pool.map(taking_turns(summary), everyone)))  # G-1082: hesap sırayla
        # Son mumu en yenisinden STALE_DAYS günden eski şirket (borsadan çıkmış, güncellenemedi) bugünkü oranla sayılmaz.
        lasts = [pd.Timestamp(item["last"]).tz_localize(None) for item in found.values()
                 if isinstance(item, dict) and item["last"] is not None]
        newest = max(lasts) if lasts else None
        for symbol, item in found.items():
            if isinstance(item, dict) and (item["last"] is None or newest is None or
                                           pd.Timestamp(item["last"]).tz_localize(None)
                                           < newest - pd.Timedelta(days=valuation.STALE_DAYS)):
                found[symbol] = "Fiyat verisi güncel değil"
        rows = []
        for symbol in wanted:
            own = found[symbol]
            if isinstance(own, str):
                errors[symbol] = own
                continue
            ratios = {}
            for name in valuation.RATIOS:
                values = [found[p][name]["value"] for p in peers[symbol] if isinstance(found[p], dict)]
                ratios[name] = valuation.with_sector(own[name], values)
            rows.append({"symbol": symbol, "name": info[symbol].get("name", ""),
                         "sector": info[symbol].get("sector") if isinstance(info[symbol].get("sector"), str) else None, "ratios": ratios,
                         "verdict": valuation.verdict(ratios)})
        return {"rows": rows, "errors": errors, "rules": valuation.RULES}
