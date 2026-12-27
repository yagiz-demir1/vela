"""Faiz dosyalarının kendiliğinden güncellenmesi (G-128): politika faizleri ECB, New York Fed ve BIS'ten.

Kaynaklar (anahtar gerekmez):
- EUR: ECB `FM` serisi, mevduat imkânı faizi (günlük). BIS'in euro serisi `D.XM` kullanılmaz: 2024'ten önce mevduat
  faizi değil, ana refinansman faizidir.
- USD: New York Fed'in efektif fon faizi tablosundaki Fed hedef aralığı; dosyaya orta nokta yazılır (aralık 25 baz puan).
  Okunamazsa BIS `WS_CBPOL` `D.US` (aralığın orta noktası; G-992).
- TRY: BIS `WS_CBPOL` `D.TR`, TCMB politika faizi (20 Mayıs 2010'dan beri bir hafta repo).
- BIS'in veri API'si okunamazsa aynı serilerin toplu dosyası (`BULK_URL`, başka sunucu) kullanılır (G-1875): API
  23.12.2026'dan beri 503 veriyordu.
- TRY, GBP ve JPY'nin yeni kararları bankanın kendi sayfasından okunur (G-1876, `calendar_fetch`): BIS günler sonra
  günceller. Yalnız var olan dosyaya ekler; dosyayı kuran geçmiş BIS'tendir.
- GBP, JPY (G-426): BIS `WS_CBPOL` `D.GB` (BoE Bank Rate) ve `D.JP` (BoJ politika faizi); geçmiş 1999'dan istenir
  (hizalı tablo 2000'de başlar; ilk değer olay sayılmaz).

FRED 24.12.2026'da bırakıldı (G-1474): şartları içeriği saklamayı yasaklıyor. Dosyalar yeni kaynaklarla karar karar
aynıydı (EUR 1999'dan, USD Temmuz 2000'den beri).

Dosyadaki satırlar değişmez; sadece dosyanın son tarihinden sonraki faiz değişiklikleri eklenir
(`rates_update.merge_rates`). Kaynak dosyanın son gününde başka bir değer veriyorsa uyarı yazılır (kaynaklar elle
girilen geçmişle uyuşmuyor demektir; öneriyi inceleyen bakar). Bir paranın hatası diğerlerini durdurmaz.

Kullanım: `python -m vela.data.rates_fetch` (iş akışı: `.github/workflows/makro-veri.yml`).
"""

import io
import json
import sys
import zipfile
from datetime import date
from http.client import HTTPException
from pathlib import Path
from typing import Callable

import pandas as pd

from vela.data import calendar_fetch, download
from vela.data.atomic import atomic_write_text
from vela.data.macro_update import HEADERS
from vela.data.rates import HISTORY_FOLDER, default_rates_dir
from vela.data.rates_update import change_points, merge_rates, midpoint

NYFED_URL = "https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate={start}&endDate={end}"
BIS_URL = "https://stats.bis.org/api/v1/data/WS_CBPOL/D.{area}?format=csv&startPeriod={start}&detail=dataonly"
BULK_URL = "https://data.bis.org/static/bulk/WS_CBPOL_csv_flat.zip"
BIS_PREFIX = BIS_URL.split("{")[0]
ECB_URL = ("https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?format=csvdata&detail=dataonly"
           "&startPeriod={start}")
FIRST_DAYS = {"EUR": "1999-01-01", "USD": "2008-12-16"}  # dosya hiç yokken istenen ilk gün (G-991)
STALE_DAYS = 45  # kaynağın son günü bundan eskiyse seri güncel değil sayılır (yazılmaz)
SLOW_DAYS = {"INR": 120}  # G-1877: BIS Hindistan'ı aylar geriden yayımlar
LOW, HIGH = -2.0, 150.0  # akıl kontrolü: politika faizi (yüzde) bu aralıkta olmalı
SOURCES = {  # para birimi → kaynak açıklaması (özette ve README'de)
    "EUR": "ECB FM DFR",
    "USD": "New York Fed hedef aralığı orta noktası",  # okunamazsa BIS D.US
    "TRY": "BIS WS_CBPOL D.TR + TCMB",
    "GBP": "BIS WS_CBPOL D.GB + BoE",
    "JPY": "BIS WS_CBPOL D.JP + BoJ",
    # G-1512: yeni ülke endekslerinin paraları. Tayvan için kaynak eklenmedi: testte "TWD için faiz verisi yok" yazar.
    "CHF": "BIS WS_CBPOL D.CH",
    "HKD": "BIS WS_CBPOL D.HK",
    "KRW": "BIS WS_CBPOL D.KR",
    "INR": "BIS WS_CBPOL D.IN",
    "CNY": "BIS WS_CBPOL D.CN",
    "CAD": "BIS WS_CBPOL D.CA",
    "AUD": "BIS WS_CBPOL D.AU",
    "BRL": "BIS WS_CBPOL D.BR",
    # G-1571. Singapur'un politika faizi yoktur (merkez bankası kuru yönetir).
    "SEK": "BIS WS_CBPOL D.SE",
    "NOK": "BIS WS_CBPOL D.NO",
    "DKK": "BIS WS_CBPOL D.DK",
    "MXN": "BIS WS_CBPOL D.MX",
    "ZAR": "BIS WS_CBPOL D.ZA",
    "PLN": "BIS WS_CBPOL D.PL",
    "NZD": "BIS WS_CBPOL D.NZ",
}
# G-743: ana dosyanın ilk gününden önceki kararlar (`veri/faiz/gecmis/<PARA>.csv`; sadece nedensellik tablosu okur).
# USD: BIS D.US (2008'den önce aralık yoktu, tek hedef vardı; New York Fed tablosu Temmuz 2000'de başlar). GBP ve JPY dosyaları zaten 1999'dan başlar.
HISTORY_START = "1999-01-01"  # hizalı tablo 2000'de başlar; ilk satır o gün geçerli değerdir (olay sayılmaz)
HISTORY_SOURCES = {"TRY": "BIS WS_CBPOL D.TR", "EUR": "ECB FM DFR", "USD": "BIS WS_CBPOL D.US"}
# ECB 8 Ekim 2008'de faizi indirdi, 9 Ekim'de faiz koridorunu daralttı: mevduat faizi bir günlüğüne 3,25 → 2,75 → 3,25
# oldu. İkinci hareket artırım değildi; iki satır da alınmaz (indirim 12 Kasım 2008 satırıyla görünür).
HISTORY_SKIP = {"EUR": ("2008-10-08", "2008-10-09")}
# G-1033: 1999'dan önceki kararlar, 2000 öncesi fiyatı olan endekslerin nakit getirisi için (`data.history`): DAX'ta euro
# yoktu, boştaki mark Almanya'nın politika faizini kazanır (BIS D.DE, 1998 sonunda biter). (BIS alanı, istenen ilk gün)
EARLY_AREAS = {"EUR": ("DE", "1987-12-01"), "USD": ("US", "1985-09-01"),
               "GBP": ("GB", "1985-09-01"), "JPY": ("JP", "1985-09-01")}  # G-1161: FTSE 100 ve Nikkei 225
HISTORY_GAP_DAYS = 45  # kaynak ana dosyanın ilk gününe bu kadar yaklaşmıyorsa eksik sayılır (yazılmaz)
BIS_AREAS = {"TRY": ("TR", "2010-05-20"), "GBP": ("GB", "1999-01-01"), "JPY": ("JP", "1999-01-01"),
             **{currency: (area, "1999-01-01") for currency, area in  # G-1512
                {"CHF": "CH", "HKD": "HK", "KRW": "KR", "INR": "IN", "CNY": "CN", "CAD": "CA", "AUD": "AU",
                 "BRL": "BR", "SEK": "SE", "NOK": "NO", "DKK": "DK", "MXN": "MX", "ZAR": "ZA", "PLN": "PL",
                 "NZD": "NZ"}.items()}}  # alan, ilk gün


# Kararı BIS'ten önce veren kendi kaynakları: para → (takvimdeki adres, sayfa → {yürürlük günü: faiz}).
OWN_SOURCES = {
    "TRY": ("tcmb_faiz", calendar_fetch.parse_tcmb_repo),
    "GBP": ("boe_faiz", calendar_fetch.parse_boe_rate),
    "JPY": ("boj_faiz", lambda page: dict([calendar_fetch.parse_boj_rate(page)])),
}


def fetch_text(url: str) -> str:
    """Adresin metni (zip ise içindeki ilk dosyanınki); geçici hatada birkaç kez dener."""
    if url in {calendar_fetch.URLS[event] for event, _ in OWN_SOURCES.values()}:
        return calendar_fetch.fetch_text(url)  # banka sayfaları: takvimin başlıkları, bozuk harf okumayı durdurmaz
    if not url.endswith(".zip"):
        return download.fetch_text(url, HEADERS)
    with zipfile.ZipFile(io.BytesIO(download.fetch_bytes(url, HEADERS))) as archive:
        return archive.read(archive.namelist()[0]).decode("utf-8-sig")


def parse_bulk(text: str) -> pd.DataFrame:
    """BIS'in toplu faiz dosyası → günlük satırlar (`area`, `TIME_PERIOD`, `OBS_VALUE`). Sütun adları ve kodlar
    "REF_AREA:Reference area", "JP: Japan" biçimindedir; iki noktadan öncesi alınır."""
    wanted = {"FREQ", "REF_AREA", "TIME_PERIOD", "OBS_VALUE"}
    frame = pd.read_csv(io.StringIO(text), dtype=str, usecols=lambda name: name.split(":")[0].strip() in wanted)
    frame.columns = [name.split(":")[0].strip() for name in frame.columns]
    if missing := wanted - set(frame.columns):
        raise ValueError(f"BIS toplu dosyasında sütun yok: {', '.join(sorted(missing))}")
    code = {name: frame[name].str.split(":").str[0].str.strip() for name in ("FREQ", "REF_AREA")}
    return frame.assign(area=code["REF_AREA"])[code["FREQ"] == "D"]


def with_bulk(fetch: Callable[[str], str]) -> Callable[[str], str]:
    """`fetch`, BIS API'si okunamayınca toplu dosyaya geçen hâliyle. Cevap API'nin biçimindedir. API üst üste
    iki kez okunamayınca o çalışmada yeniden denenmez (20 para, her biri üç deneme); dosya da en çok bir kez istenir."""
    failures: list[str] = []
    bulk: list[pd.DataFrame] = []
    bulk_errors: list[Exception] = []

    def get(url: str) -> str:
        if not url.startswith(BIS_PREFIX):
            return fetch(url)
        if len(failures) < 2:
            try:
                text = fetch(url)
                failures.clear()
                return text
            except (OSError, HTTPException) as error:
                failures.append(str(error))
        area, query = url[len(BIS_PREFIX):].split("?")
        start = query.split("startPeriod=")[1].split("&")[0]
        if not bulk and not bulk_errors:
            try:
                bulk.append(parse_bulk(fetch(BULK_URL)))
            except (OSError, HTTPException, ValueError, zipfile.BadZipFile) as error:
                bulk_errors.append(error)
        if bulk_errors:
            raise OSError(f"D.{area}: {failures[-1]}; toplu dosya da okunamadı: {bulk_errors[0]}") from bulk_errors[0]
        rows = bulk[0][(bulk[0]["area"] == area) & (bulk[0]["TIME_PERIOD"] >= start)]
        return rows[["TIME_PERIOD", "OBS_VALUE"]].to_csv(index=False)

    return get


def newest_rates(currency: str, fetch: Callable[[str], str], start: str, today: date, notes: list[str]) -> pd.Series:
    """Dosyası olan paranın günlük faizi: BIS, üstüne bankanın kendi kaynağı (`OWN_SOURCES`). Banka okunamazsa BIS
    yeter (uyarı yazılır), BIS okunamazsa banka yeter; ikisi de okunamazsa OSError. BIS, bankanın son gününden sonra
    başka bir karara geçmişse banka kaynağı geride kalmıştır: BIS'in kararı alınır, uyarı yazılır."""
    event, parse = OWN_SOURCES[currency]
    own = None
    try:
        steps = parse(fetch(calendar_fetch.URLS[event]))
        own = pd.Series(steps, dtype=float).rename(index=pd.Timestamp).sort_index()
        own = own[own.index <= pd.Timestamp(today)]  # yürürlüğe girmemiş karar o gün gelince yazılır
        check_daily(own, own.index[-1].date() if len(own) else today)
    except (OSError, HTTPException, ValueError) as error:
        own, failure = None, error
        notes.append(f"Bankanın kendi kaynağı okunamadı, BIS kullanıldı: {error}")
    try:
        daily = daily_rates(currency, fetch, start)
        check_daily(daily, today)
    except (OSError, HTTPException, ValueError) as error:
        if own is None:
            raise OSError(f"{error}; bankanın kendi kaynağı da okunamadı: {failure}") from error
        notes.append(f"BIS okunamadı, bankanın kendi kaynağı kullanıldı: {error}")
        if len(own) == 1:
            notes.append("Banka yalnız son kararını veriyor: dosyanın son satırıyla arasında başka karar var mı bakılmalı.")
        daily = own
    if own is None:
        return daily
    changes = daily[daily != daily.shift()].iloc[1:]
    newer = changes[(changes.index > own.index[-1]) & (changes != own.iloc[-1])]
    if len(newer):
        notes.append(f"Bankanın kendi kaynağı geride: BIS'te {newer.index[0].date()} kararı {newer.iloc[0]:g}, BIS kullanıldı.")
        return pd.concat([daily[daily.index < own.index[0]], own, daily[daily.index >= newer.index[0]]])
    now = pd.Series([own.iloc[-1]], index=[max(pd.Timestamp(today), own.index[-1])])  # son değer bugün de geçerli
    parts = pd.concat([daily[daily.index < own.index[0]], own, now])
    return parts[~parts.index.duplicated()]


def parse_nyfed(text: str) -> pd.Series:
    """New York Fed'in efektif fon faizi JSON'u → Fed hedef aralığının günlük orta noktası (2008'den önce tek hedef)."""
    try:
        rows = [row for row in json.loads(text)["refRates"] if row.get("targetRateFrom") is not None]
        days = pd.to_datetime([row["effectiveDate"] for row in rows])
        lower = pd.Series([row["targetRateFrom"] for row in rows], index=days, dtype=float)
        upper = pd.Series([row.get("targetRateTo") for row in rows], index=days, dtype=float).fillna(lower)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"New York Fed çıktısı beklenen biçimde değil: {exc}") from exc
    return midpoint(upper, lower).sort_index()


def parse_bis(text: str) -> pd.Series:
    """BIS ve ECB'nin `detail=dataonly` CSV'si (`TIME_PERIOD`, `OBS_VALUE`; hafta sonları "NaN") → günlük seri."""
    frame = pd.read_csv(io.StringIO(text), dtype=str)
    if "TIME_PERIOD" not in frame or "OBS_VALUE" not in frame:
        raise ValueError("Kaynağın çıktısında TIME_PERIOD ya da OBS_VALUE sütunu yok")
    values = pd.to_numeric(frame["OBS_VALUE"], errors="coerce")
    return pd.Series(values.to_numpy(), index=pd.to_datetime(frame["TIME_PERIOD"]), dtype=float).dropna()


def daily_rates(currency: str, fetch: Callable[[str], str], start: str,
                check: Callable[[pd.Series], None] = lambda series: None, today: date | None = None) -> pd.Series:
    """Paranın günlük politika faizi serisi (kaynaktan). `start`: istenen ilk gün (YYYY-AA-GG).
    `check`: New York Fed'in serisi bundan geçmezse (boş, eski, akla yatkın değil) de yedeğe gidilir."""
    if currency == "EUR":
        return parse_bis(fetch(ECB_URL.format(start=start)))
    if currency == "USD":
        try:
            daily = parse_nyfed(fetch(NYFED_URL.format(start=start, end=(today or date.today()).isoformat())))
            check(daily)
            return daily
        except (OSError, HTTPException, ValueError) as error:
            try:
                return parse_bis(fetch(BIS_URL.format(area="US", start=start)))
            except (OSError, HTTPException, ValueError) as second:
                raise OSError(f"{error}; yedek kaynak da okunamadı: {second}") from second
    if currency in BIS_AREAS:
        return parse_bis(fetch(BIS_URL.format(area=BIS_AREAS[currency][0], start=start)))
    raise ValueError(f"Bilinmeyen para birimi: {currency}")


def history_daily(currency: str, fetch: Callable[[str], str]) -> pd.Series:
    """Paranın eski günlük politika faizi (kaynaktan, `HISTORY_START`'tan beri)."""
    if currency == "USD":
        return parse_bis(fetch(BIS_URL.format(area="US", start=HISTORY_START)))
    return daily_rates(currency, fetch, HISTORY_START)


def format_rate(value: float) -> str:
    """Dosyadaki biçim: en az iki ondalık (36.00, 2.50), gerekirse dört (3.875, 0.125)."""
    text = f"{value:.2f}"
    if abs(float(text) - value) > 1e-9:
        text = f"{value:.4f}".rstrip("0")
    return text


def check_daily(series: pd.Series, today: date, stale_days: int = STALE_DAYS) -> None:
    """Akıl kontrolü; geçmezse ValueError (dosya yazılmaz)."""
    if series.empty:
        raise ValueError("kaynak boş veri döndürdü")
    if ((series < LOW) | (series > HIGH)).any():
        bad = series[(series < LOW) | (series > HIGH)]
        raise ValueError(f"akla yatkın olmayan değer: {bad.index[0].date()} → {bad.iloc[0]:g}")
    last = series.index.max().date()
    if (today - last).days > stale_days:
        raise ValueError(f"kaynak güncel değil: son gün {last}")


def update_currency(currency: str, folder: Path, fetch: Callable[[str], str], today: date) -> dict:
    """Bir paranın dosyasını günceller. Döner: `{currency, status, added, last_date, notes, message}`."""
    entry = {"currency": currency, "status": "hata", "added": 0, "last_date": None, "notes": [], "message": ""}
    try:
        path = folder / f"{currency}.csv"
        existing = pd.read_csv(path, dtype={"date": str}) if path.is_file() else pd.DataFrame(
            columns=["date", "annual_pct"])
        if not existing.empty:  # BIS'ten son tarihten bir yıl öncesi istenir: son günün değeri de karşılaştırılır
            start = (pd.Timestamp(existing["date"].iloc[-1]) - pd.Timedelta(days=365)).date().isoformat()
        else:
            start = FIRST_DAYS.get(currency) or BIS_AREAS[currency][1]
        warnings: list[str] = []
        limit = SLOW_DAYS.get(currency, STALE_DAYS)
        if currency in OWN_SOURCES and not existing.empty:
            daily = newest_rates(currency, fetch, start, today, warnings)
        else:
            daily = daily_rates(currency, fetch, start, lambda series: check_daily(series, today, limit), today)
        check_daily(daily, today, limit)
        merged, notes = merge_rates(existing, change_points(daily))
        if not existing.empty and daily.index.max() < pd.Timestamp(existing["date"].iloc[-1]):
            notes = []  # kaynak dosyanın son kararına henüz gelmedi: farklı değer uyuşmazlık değil (G-1877)
        notes += warnings
        added = merged.iloc[len(existing):]
        entry.update(notes=notes, added=len(added), last_date=daily.index.max().date().isoformat())
        if added.empty:
            entry["status"] = "ayni"
            return entry
        lines = [f"{row.date},{format_rate(float(row.annual_pct))}" for row in added.itertuples(index=False)]
        if existing.empty:
            path.write_text("date,annual_pct\n" + "\n".join(lines) + "\n", encoding="utf-8")
        else:
            text = path.read_text(encoding="utf-8")
            path.write_text(text.rstrip("\n") + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
        entry["status"] = "guncellendi"
    except Exception as exc:  # bir paranın hatası diğerlerini durdurmaz
        entry["message"] = f"{type(exc).__name__}: {exc}"
    return entry


def backfill_currency(currency: str, folder: Path, fetch: Callable[[str], str]) -> dict:
    """Bir paranın eski kararlarını `gecmis/<PARA>.csv`'ye yazar (dosya varsa dokunmaz: geçmiş değişmez).

    Sadece ana dosyanın ilk gününden önceki değişiklikler yazılır; ilk satır `HISTORY_START` günü geçerli değerdir.
    Akla yatkın olmayan bir değer (ör. 2001 krizindeki gecelik faizler) varsa geçmiş o günden sonra başlar.
    """
    entry = {"currency": currency, "status": "hata", "added": 0, "last_date": None, "notes": [], "message": ""}
    try:
        target = folder / HISTORY_FOLDER / f"{currency}.csv"
        main = folder / f"{currency}.csv"
        if not main.is_file():
            raise ValueError(f"ana dosya yok: {main.name}")
        if target.is_file():
            entry.update(status="ayni", message="dosya var, dokunulmadı")
            return entry
        first = str(pd.read_csv(main, dtype={"date": str})["date"].iloc[0])
        daily = history_daily(currency, fetch).sort_index()
        if daily.empty or (pd.Timestamp(first) - daily.index.max()).days > HISTORY_GAP_DAYS:
            raise ValueError(f"kaynak dosyanın ilk gününe ({first}) ulaşmıyor")
        daily = daily[daily.index < pd.Timestamp(first)]
        bad = daily[(daily < LOW) | (daily > HIGH)]
        if not bad.empty:
            daily = daily[daily.index > bad.index.max()]
            entry["notes"].append(f"{bad.index.max().date()} ve öncesi alınmadı (akla yatkın olmayan değer: "
                                  f"{bad.iloc[-1]:g}).")
        if daily.empty:
            raise ValueError("kaynakta dosyanın ilk gününden önce veri yok")
        start = pd.Timestamp(HISTORY_START)
        if daily.index[0] < start:  # başlangıçtan önceki kararlar yerine o gün geçerli değer
            daily = pd.concat([pd.Series([daily[daily.index <= start].iloc[-1]], index=[start]),
                               daily[daily.index > start]])
        points = change_points(daily)
        points = points[~points["date"].isin(HISTORY_SKIP.get(currency, ()))]
        lines = [f"{row.date},{format_rate(float(row.annual_pct))}" for row in points.itertuples(index=False)]
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(target, "date,annual_pct\n" + "\n".join(lines) + "\n")
        entry.update(status="guncellendi", added=len(lines), last_date=points["date"].iloc[-1])
    except Exception as exc:  # bir paranın hatası diğerlerini durdurmaz
        entry["message"] = f"{type(exc).__name__}: {exc}"
    return entry


def backfill(fetch: Callable[[str], str] = fetch_text, folder: str | Path | None = None) -> list[dict]:
    """Eski faiz kararlarını (`HISTORY_SOURCES`) bir kez indirir; para başına bir rapor satırı."""
    root = Path(folder) if folder is not None else default_rates_dir()
    fetch = with_bulk(fetch)
    return [backfill_currency(currency, root, fetch) for currency in HISTORY_SOURCES]


def early_currency(currency: str, folder: Path, fetch: Callable[[str], str]) -> dict:
    """`gecmis/<PARA>.csv`'nin başına `HISTORY_START`'tan önceki kararları bir kez ekler; dosyadaki satırlar değişmez."""
    entry = {"currency": currency, "status": "hata", "added": 0, "last_date": None, "notes": [], "message": ""}
    try:
        target = folder / HISTORY_FOLDER / f"{currency}.csv"
        if target.is_file():
            header, *rows = target.read_text(encoding="utf-8").splitlines()
        elif currency in HISTORY_SOURCES:
            raise ValueError(f"geçmiş dosyası yok: {target.name}")
        else:  # GBP, JPY: ana dosya zaten 1999'dan başlar, geçmişte sadece bu kararlar durur
            header, rows = "date,annual_pct", []
        if rows and rows[0] < HISTORY_START:
            entry.update(status="ayni", message="eski kararlar var, dokunulmadı")
            return entry
        area, start = EARLY_AREAS[currency]
        daily = parse_bis(fetch(BIS_URL.format(area=area, start=start))).sort_index()
        daily = daily[daily.index < pd.Timestamp(HISTORY_START)]
        if daily.empty or (pd.Timestamp(HISTORY_START) - daily.index.max()).days > HISTORY_GAP_DAYS:
            raise ValueError(f"kaynak {HISTORY_START} gününe ulaşmıyor")
        if ((daily < LOW) | (daily > HIGH)).any():
            raise ValueError("akla yatkın olmayan değer")
        points = change_points(daily)
        lines = [f"{row.date},{format_rate(float(row.annual_pct))}" for row in points.itertuples(index=False)]
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(target, "\n".join([header, *lines, *rows]) + "\n")
        entry.update(status="guncellendi", added=len(lines), last_date=points["date"].iloc[-1])
    except Exception as exc:  # bir paranın hatası diğerlerini durdurmaz
        entry["message"] = f"{type(exc).__name__}: {exc}"
    return entry


def early(fetch: Callable[[str], str] = fetch_text, folder: str | Path | None = None) -> list[dict]:
    """1999 öncesi faiz kararları (`EARLY_AREAS`); para başına bir rapor satırı."""
    root = Path(folder) if folder is not None else default_rates_dir()
    fetch = with_bulk(fetch)
    return [early_currency(currency, root, fetch) for currency in EARLY_AREAS]


def update_rates(fetch: Callable[[str], str] = fetch_text, folder: str | Path | None = None,
                 today: date | None = None) -> list[dict]:
    """Faiz dosyalarını (`SOURCES`) günceller; para başına bir rapor satırı."""
    root = Path(folder) if folder is not None else default_rates_dir()
    day = today or date.today()
    fetch = with_bulk(fetch)
    return [update_currency(currency, root, fetch, day) for currency in SOURCES]


def main() -> int:
    report = [(SOURCES, entry, "yeni karar, kaynağın son günü") for entry in update_rates()]
    report += [(HISTORY_SOURCES, entry, "eski karar, sonuncusu") for entry in backfill()]
    report += [({cur: f"BIS WS_CBPOL D.{area}" for cur, (area, _) in EARLY_AREAS.items()}, entry,
                "1999 öncesi karar, sonuncusu") for entry in early()]
    for sources, entry, word in report:
        if entry["message"]:
            detail = entry["message"]
        else:
            detail = f"{entry['added']} {word} {entry['last_date']}"
        label = "faiz" if sources is SOURCES else "faiz geçmişi"
        print(f"{label} {entry['currency']} ({sources[entry['currency']]}): {entry['status']} ({detail})")
        for note in entry["notes"]:
            print(f"  UYARI: {note}")
    return 1 if any(entry["status"] == "hata" for _, entry, _ in report) else 0


if __name__ == "__main__":
    sys.exit(main())
