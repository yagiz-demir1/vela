"""Faiz dosyalarının kendiliğinden güncellenmesi (G-128): politika faizleri FRED ve BIS'ten.

Kaynaklar (06.12.2026'da GitHub makinesinden denendi; anahtar gerekmez):
- EUR: FRED `ECBDFR`, ECB mevduat imkânı faizi (günlük).
- USD: FRED `DFEDTARU` ve `DFEDTARL`, Fed hedef aralığı; dosyaya orta nokta yazılır (aralık 25 baz puan).
- TRY: BIS `WS_CBPOL` `D.TR`, TCMB politika faizi (20 Mayıs 2010'dan beri bir hafta repo).
- GBP, JPY (G-426): BIS `WS_CBPOL` `D.GB` (BoE Bank Rate) ve `D.JP` (BoJ politika faizi); geçmiş 1999'dan istenir
  (hizalı tablo 2000'de başlar; ilk değer olay sayılmaz).

Dosyadaki satırlar değişmez; sadece dosyanın son tarihinden sonraki faiz değişiklikleri eklenir
(`rates_update.merge_rates`). Kaynak dosyanın son gününde başka bir değer veriyorsa uyarı yazılır (kaynaklar elle
girilen geçmişle uyuşmuyor demektir; öneriyi inceleyen bakar). Bir paranın hatası diğerlerini durdurmaz.

Yedek kaynak (G-992): FRED 19–21.12.2026'da GitHub makinelerine 403 verdi ve EUR ile USD güncellenemedi (22.12'de
yine açıktı). FRED okunamazsa EUR `ECB FM` serisinden (mevduat imkânı faizi), USD BIS `WS_CBPOL` `D.US`'den (aralığın
orta noktası) alınır. 22.12'de ikisi de 1999'dan / 2008'den beri dosyalarımızla karar karar aynıydı. BIS'in euro serisi
`D.XM` kullanılmaz: 2024'ten önce mevduat faizi değil, ana refinansman faizidir.

Kullanım: `python -m vela.data.rates_fetch` (iş akışı: `.github/workflows/makro-veri.yml`).
"""

import io
import sys
from datetime import date
from http.client import HTTPException
from pathlib import Path
from typing import Callable

import pandas as pd

from vela.data import download
from vela.data.atomic import atomic_write_text
from vela.data.macro_update import HEADERS
from vela.data.rates import HISTORY_FOLDER, default_rates_dir
from vela.data.rates_update import change_points, merge_rates, midpoint

FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}"
BIS_URL = "https://stats.bis.org/api/v1/data/WS_CBPOL/D.{area}?format=csv&startPeriod={start}&detail=dataonly"
ECB_URL = ("https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?format=csvdata&detail=dataonly"
           "&startPeriod={start}")
FIRST_DAYS = {"EUR": "1999-01-01", "USD": "2008-12-16"}  # dosya hiç yokken istenen ilk gün (G-991; yedek kaynak buna uyar)
STALE_DAYS = 45  # kaynağın son günü bundan eskiyse seri güncel değil sayılır (yazılmaz)
LOW, HIGH = -2.0, 150.0  # akıl kontrolü: politika faizi (yüzde) bu aralıkta olmalı
SOURCES = {  # para birimi → kaynak açıklaması (özette ve README'de)
    "EUR": "FRED ECBDFR",  # okunamazsa ECB (`backup_rates`)
    "USD": "FRED DFEDTARU/DFEDTARL orta noktası",  # okunamazsa BIS D.US
    "TRY": "BIS WS_CBPOL D.TR",
    "GBP": "BIS WS_CBPOL D.GB",
    "JPY": "BIS WS_CBPOL D.JP",
    # G-1512: yeni ülke endekslerinin paraları. Tayvan için kaynak eklenmedi: testte "TWD için faiz verisi yok" yazar.
    "CHF": "BIS WS_CBPOL D.CH",
    "HKD": "BIS WS_CBPOL D.HK",
    "KRW": "BIS WS_CBPOL D.KR",
    "INR": "BIS WS_CBPOL D.IN",
    "CNY": "BIS WS_CBPOL D.CN",
    "CAD": "BIS WS_CBPOL D.CA",
    "AUD": "BIS WS_CBPOL D.AU",
    "BRL": "BIS WS_CBPOL D.BR",
}
# G-743: ana dosyanın ilk gününden önceki kararlar (`veri/faiz/gecmis/<PARA>.csv`; sadece nedensellik tablosu okur).
# USD: 2008'den önce aralık yoktu, tek hedef vardı (FRED DFEDTAR). GBP ve JPY dosyaları zaten 1999'dan başlar.
HISTORY_START = "1999-01-01"  # hizalı tablo 2000'de başlar; ilk satır o gün geçerli değerdir (olay sayılmaz)
HISTORY_SOURCES = {"TRY": "BIS WS_CBPOL D.TR", "EUR": "FRED ECBDFR", "USD": "FRED DFEDTAR"}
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
                 "BRL": "BR"}.items()}}  # alan, ilk gün


def fetch_text(url: str) -> str:
    """Adresin metni; geçici hatada birkaç kez dener."""
    return download.fetch_text(url, HEADERS)


def parse_fred(text: str) -> pd.Series:
    """FRED grafik CSV'si (ilk sütun tarih, ikinci sütun değer; eksik değer "." ya da boş) → günlük seri."""
    frame = pd.read_csv(io.StringIO(text), dtype=str)
    if frame.shape[1] < 2:
        raise ValueError("FRED çıktısında iki sütun yok")
    values = pd.to_numeric(frame.iloc[:, 1], errors="coerce")
    return pd.Series(values.to_numpy(), index=pd.to_datetime(frame.iloc[:, 0]), dtype=float).dropna()


def parse_bis(text: str) -> pd.Series:
    """BIS `detail=dataonly` CSV'si (`TIME_PERIOD`, `OBS_VALUE`; hafta sonları "NaN") → günlük seri."""
    frame = pd.read_csv(io.StringIO(text), dtype=str)
    if "TIME_PERIOD" not in frame or "OBS_VALUE" not in frame:
        raise ValueError("BIS çıktısında TIME_PERIOD ya da OBS_VALUE sütunu yok")
    values = pd.to_numeric(frame["OBS_VALUE"], errors="coerce")
    return pd.Series(values.to_numpy(), index=pd.to_datetime(frame["TIME_PERIOD"]), dtype=float).dropna()


def backup_rates(currency: str, fetch: Callable[[str], str], start: str) -> pd.Series:
    """FRED okunamazsa EUR ve USD için ikinci kaynak (G-992); ikisinin CSV'si de `TIME_PERIOD`, `OBS_VALUE` taşır."""
    if currency == "EUR":
        return parse_bis(fetch(ECB_URL.format(start=start)))
    return parse_bis(fetch(BIS_URL.format(area="US", start=start)))


def daily_rates(currency: str, fetch: Callable[[str], str], start: str,
                check: Callable[[pd.Series], None] = lambda series: None) -> pd.Series:
    """Paranın günlük politika faizi serisi (kaynaktan). `start`: BIS ve ECB'de istenen ilk gün (YYYY-AA-GG).
    `check`: FRED'in serisi bundan geçmezse (boş, eski, akla yatkın değil) de yedeğe gidilir."""
    if currency in ("EUR", "USD"):
        try:
            if currency == "EUR":
                daily = parse_fred(fetch(FRED_URL.format(code="ECBDFR")))
            else:
                upper = parse_fred(fetch(FRED_URL.format(code="DFEDTARU")))
                lower = parse_fred(fetch(FRED_URL.format(code="DFEDTARL")))
                daily = midpoint(upper, lower)
            check(daily)
            return daily
        except (OSError, HTTPException, ValueError) as error:
            try:
                return backup_rates(currency, fetch, start)
            except (OSError, HTTPException, ValueError) as second:
                raise OSError(f"{error}; yedek kaynak da okunamadı: {second}") from second
    if currency in BIS_AREAS:
        return parse_bis(fetch(BIS_URL.format(area=BIS_AREAS[currency][0], start=start)))
    raise ValueError(f"Bilinmeyen para birimi: {currency}")


def history_daily(currency: str, fetch: Callable[[str], str]) -> pd.Series:
    """Paranın eski günlük politika faizi (kaynaktan, `HISTORY_START`'tan beri)."""
    if currency == "USD":
        return parse_fred(fetch(FRED_URL.format(code="DFEDTAR")))
    return daily_rates(currency, fetch, HISTORY_START)


def format_rate(value: float) -> str:
    """Dosyadaki biçim: en az iki ondalık (36.00, 2.50), gerekirse dört (3.875, 0.125)."""
    text = f"{value:.2f}"
    if abs(float(text) - value) > 1e-9:
        text = f"{value:.4f}".rstrip("0")
    return text


def check_daily(series: pd.Series, today: date) -> None:
    """Akıl kontrolü; geçmezse ValueError (dosya yazılmaz)."""
    if series.empty:
        raise ValueError("kaynak boş veri döndürdü")
    if ((series < LOW) | (series > HIGH)).any():
        bad = series[(series < LOW) | (series > HIGH)]
        raise ValueError(f"akla yatkın olmayan değer: {bad.index[0].date()} → {bad.iloc[0]:g}")
    last = series.index.max().date()
    if (today - last).days > STALE_DAYS:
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
        daily = daily_rates(currency, fetch, start, lambda series: check_daily(series, today))
        check_daily(daily, today)
        merged, notes = merge_rates(existing, change_points(daily))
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
    return [early_currency(currency, root, fetch) for currency in EARLY_AREAS]


def update_rates(fetch: Callable[[str], str] = fetch_text, folder: str | Path | None = None,
                 today: date | None = None) -> list[dict]:
    """Faiz dosyalarını (`SOURCES`) günceller; para başına bir rapor satırı."""
    root = Path(folder) if folder is not None else default_rates_dir()
    day = today or date.today()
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
