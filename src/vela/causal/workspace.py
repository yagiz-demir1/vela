"""Nedensellik sekmesinin verisi: hizalanmış tabloyu bu bilgisayarda kurar ve saklar (G-146, nedensellik 7. parça).

Yağız'ın seçimi bekleniyor; varsayılan (önerilen) yol: token gerekmez, uygulama tabloyu kendisi kurar. Bu yol
topluluğa açılınca da aynen çalışır (her kullanıcı kendi bilgisayarında kurar).

- Kurulum (`build`): sembol dosyasındaki bütün semboller depodan okunur (eskiyse önce indirilir, `prefetch`), takvim
  ve dış serilerle `data.panel.build` ile hizalanır, sektör serileri eklenir; `veri/nedensellik/hizali.parquet`'e
  yazılır. İlk kurulum birkaç dakika sürer (2000'den bu yana ~700 sembol); sonrakiler sadece eskiyenleri indirir.
- Kurulum arka planda çalışır (`start`); durum `status()` ile okunur (kaçıncı sembolde, hata, son kurulum).
- Okunamayan sembol atlanır ve `failed`'de listelenir; tablo yine kurulur.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from vela.causal import sectors, trials
from vela.data import pack_sync
from vela.data import panel as panel_mod
from vela.data.atomic import atomic_write_text

PANEL_FILE = "hizali.parquet"
META_FILE = "tablo.json"
# Tablonun içerik sürümü (G-746): `panel.build`e yeni seri grubu eklendiğinde artırılır. Daha eski sürümle kurulmuş
# tablo `outdated` sayılır ve sayfa onu yeniden kurar (2: GDELT olay serileri ve uzun faiz geçmişi, 13.12; 3: GDELT
# ticaret ve ekonomik baskı serileri, G-747; 4: UCDP çatışma can kaybı serileri, G-797; 5: POLECAT olay payları, G-801;
# 6: haber olay türleri `haber:<tür>`, G-782; 7: boşluk günleri boş, G-804; 8: vekilli türlerin haber sütunları, G-881;
# 9: hatalı kapanışlar boş, G-884; 10: haber sütunları sadece Wikipedia kaydından, G-1380;
# 11: kurların kapanışı kendi gününde, G-1596).
SCHEMA = 11
RECORD_END = "2200-01-01"  # `news_gaps`: kaydın son gününden sonrası (açık uçlu dönem)


def folder() -> Path:
    return Path(os.environ.get("VELA_NEDENSELLIK_DIR") or trials.DEFAULT_DIR)


class Workspace:
    """read_daily(sembol) → günlük mumlar (saat dilimsiz tarih); prefetch(semboller): eskiyenleri aynı anda indirir;
    calendar_rows() → takvim satırları; symbols: sembol tablosu (`veri/semboller.csv`)."""

    def __init__(self, *, symbols: pd.DataFrame | Callable[[], pd.DataFrame], read_daily: Callable[[str], pd.DataFrame],
                 prefetch: Callable[[list[str]], None] | None = None,
                 calendar_rows: Callable[[], list[dict]] | None = None, root: str | os.PathLike | None = None):
        self._symbols = symbols  # tablo ya da her seferinde okuyan işlev (sembol dosyası uygulama açıkken değişebilir)
        self.read_daily = read_daily
        self.prefetch = prefetch or (lambda names: None)
        self.calendar_rows = calendar_rows or (lambda: [])
        self._root = Path(root) if root else None  # verilmezse her seferinde ayardan (testler klasörü değiştirir)
        self._lock = threading.Lock()
        self._state = {"building": False, "done": 0, "total": 0, "error": None, "phase": None}
        self._cache: tuple[float, pd.DataFrame] | None = None

    @staticmethod
    def news_events() -> pd.DataFrame | None:
        """G-782: indirilmiş olay kütüphanesinin Wikipedia satırları (veri anahtarı yoksa, paket inmediyse ya da
        okunamıyorsa None: tablo bu türler olmadan kurulur). Haber başlığı satırları (G-1380) girmez: 13.12.2026'da
        başlayan o kayıt olay günlerinin payını %21–25'ten %71'e çıkarıyordu, geçmiş ve bugün ayrı şeyi sayıyordu."""
        from vela.causal import event_pack
        from vela.data import pack_sync

        try:
            library = event_pack.read(pack_sync.default_dir())
        except Exception:  # noqa: BLE001 — bozuk paket tabloyu durdurmasın
            return None
        part = library[library["source"] == event_pack.WIKI]
        return part[["date", "type"]] if len(part) else None

    @staticmethod
    def news_gaps(news: pd.DataFrame | None) -> list[tuple[str, str]]:
        """G-1380: Wikipedia kaydı haftada bir büyür; son olay gününden sonrası henüz bilinmiyor ("olay yok" değil).
        Son gün de içindedir: hafta sonu maddesi pazartesiye yazılır, pazartesinin kendi maddeleri gelmemiş olabilir."""
        if news is None or news.empty:
            return []
        return [(f"{pd.to_datetime(news['date']).max():%Y-%m-%d}", RECORD_END)]

    @property
    def symbols(self) -> pd.DataFrame:
        return self._symbols() if callable(self._symbols) else self._symbols

    @property
    def root(self) -> Path:
        return self._root or folder()

    @property
    def panel_path(self) -> Path:
        return self.root / PANEL_FILE

    def _meta(self) -> dict:
        try:
            return json.loads((self.root / META_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def status(self) -> dict:
        with self._lock:
            state = dict(self._state)
        meta = self._meta() if self.panel_path.is_file() else {}
        ready = self.panel_path.is_file()
        rates = pack_sync.rates_version() if ready else ""  # G-1596: kurlar düzeltilmeden kurulan tablo paket gelince yenilenir
        outdated = ready and (int(meta.get("schema") or 1) < SCHEMA or bool(rates and meta.get("rates") != rates))
        return {"ready": ready, "outdated": outdated, **state,
                **{k: meta.get(k) for k in
                   ("built_at", "rows", "columns", "first_date", "last_date", "sectors", "failed", "news_gap_days")}}

    def _claim(self) -> bool:
        """Kurulumu başlatma hakkı (kilit altında): zaten sürüyorsa False."""
        with self._lock:
            if self._state["building"]:
                return False
            self._state = {"building": True, "done": 0, "total": 0, "error": None, "phase": "indiriliyor"}
            return True

    def build(self, *, claimed: bool = False) -> dict:
        """Tabloyu kurar (bekletir). Aynı anda ikinci kurulum başlamaz."""
        if not claimed and not self._claim():
            raise RuntimeError("Tablo zaten kuruluyor")
        try:
            symbols = self.symbols
            names = list(dict.fromkeys(symbols["symbol"]))
            rates = pack_sync.rates_version()  # okumadan önce: arada yeni paket gelirse tablo yine eski sayılır
            with self._lock:
                self._state["total"] = len(names)
            self.prefetch(names)
            with self._lock:
                self._state["phase"] = "okunuyor"
            prices, failed = {}, []
            for number, name in enumerate(names, 1):
                try:
                    frame = self.read_daily(name)
                except Exception:  # indirilemeyen sembol atlanır
                    frame = None
                if frame is None or frame.empty or "close" not in frame:
                    failed.append(name)
                else:
                    prices[name] = frame[["close"]]
                with self._lock:
                    self._state["done"] = number
            if not prices:
                raise RuntimeError("Hiç sembolün verisi okunamadı (internet bağlantısını kontrol et)")
            with self._lock:
                self._state["phase"] = "hizalanıyor"
            news = self.news_events()
            table = panel_mod.build(prices, calendar_rows=self.calendar_rows(), news=news, news_gaps=self.news_gaps(news))
            if table.empty:
                raise RuntimeError("Tablo boş: okunan sembollerin verisi 2000'den önce bitiyor")
            table = sectors.add_sector_series(table, symbols, min_members=3)
            self.root.mkdir(parents=True, exist_ok=True)
            panel_mod.write(table, self.panel_path)
            meta = {"built_at": datetime.now(UTC).isoformat(timespec="seconds"), "rows": int(len(table)),
                    "columns": int(len(table.columns)),
                    "first_date": table.index.min().strftime("%Y-%m-%d"),
                    "last_date": table.index.max().strftime("%Y-%m-%d"),
                    "sectors": len(sectors.sector_columns(table)), "failed": failed, "schema": SCHEMA,
                    "rates": rates,
                    "news_gap_days": panel_mod.news_gap_days(table)}  # G-804, G-1380: olay kaydının henüz bilmediği günler
            atomic_write_text(self.root / META_FILE, json.dumps(meta, ensure_ascii=False), newline="")
            return meta
        except Exception as error:
            with self._lock:
                self._state["error"] = str(error)
            raise
        finally:
            with self._lock:
                self._state["building"] = False
                self._state["phase"] = None

    def start(self) -> bool:
        """Kurulumu arka planda başlatır; zaten sürüyorsa False."""
        if not self._claim():
            return False

        def run():
            try:
                self.build(claimed=True)
            except Exception:  # hata durumda (`status()["error"]`)
                pass

        threading.Thread(target=run, daemon=True).start()
        return True

    def load(self) -> pd.DataFrame:
        """Kurulmuş tablo (dosya değişmedikçe bellekten). Yoksa FileNotFoundError."""
        path = self.panel_path
        mtime = path.stat().st_mtime
        if self._cache is None or self._cache[0] != mtime:
            table = panel_mod.read(path)
            if not sectors.sector_columns(table):
                table = sectors.add_sector_series(table, self.symbols, min_members=3)
            self._cache = (mtime, table)
        return self._cache[1]
