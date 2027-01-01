"""Makro serileri kaynaktan (BLS, OECD) indirip `veri/makro/` altına yazar (G-118).

Kullanım: `python -m vela.data.macro_update` (GitHub iş akışı çalıştırır; internete çıkar).
Katalog (`seriler.csv`) satırlarından `provider` dolu olanlar indirilir. Yayın günü (`published_days`, G-2121): resmî
açıklama günü `yayin_gunleri.csv`'de varsa o gün; yoksa dönem + `lag_days`, eski dönemlerde `older_lag`. Dosyaya yeni eklenen dönem ayrıca
ilk indirildiği günden önce olamaz (G-2122).

Kaynaklar (ikisi de anahtar istemez; OECD 06.12.2026'da GitHub makinesinden denendi):
- `bls`: `code` BLS seri kodu (ör. `CUSR0000SA0`; G-1474). Anahtarsız sürüm istek başına 10 yıl, günde 25 istek verir:
  son 10 yıl istenir, daha eskisi dosyadan aynen kalır (BLS mevsimsel düzeltmeyi yalnız son 5 yılda değiştirir). FRED
  kullanılmaz: şartları içeriği saklamayı yasaklıyor.
- `oecd`: `code` = `<veri akışı>/<anahtar>` (ör. `DSD_PRICES@DF_PRICES_ALL/DEU.M.N.CPI.IX._T.N._Z`); kurum
  `OECD.SDD.TPS`, sürüm 1.0. Başka kurumdaki akış için `<kurum>,<veri akışı>,<sürüm>/<anahtar>` (G-352: GSYH
  `OECD.SDD.NAD`, güven endeksleri `OECD.SDD.STES`). Çeyreklik dönem (`2026-Q3`) çeyreğin ilk günü olur. Türkiye için COICOP 2018 akışı kullanılır: eski akışta (COICOP 1999) Türkiye 2025-12'de bitiyor.

Güvenlik ağları (yanlış veri sessizce yazılmasın):
- Kaynak beklenen biçimde değilse o seri atlanır, eski dosya kalır.
- Yeni veri eskisinden kısa ise (kaynak boş ya da kesik cevap verdi) yazılmaz.
- Sıfır ya da negatif değer içeren seri yazılmaz (fiyat endeksi, işsizlik oranı, GSYH seviyesi ve güven endeksi
  pozitif olur; büyüme gibi eksi olabilen oranlar dosyaya değil, okunurken seviyeden hesaplanır).
Bir serinin hatası diğerlerini durdurmaz; biri bile başarısızsa çıkış kodu 1 (iş akışı kırmızı olur, öneri yine açılır).
"""

import csv
import io
import json
import sys
from datetime import date
from pathlib import Path
from typing import Callable

import pandas as pd

from vela.data import download, macro

BLS_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
BLS_YEARS = 10  # anahtarsız sürümün bir istekteki sınırı
OECD_URL = "https://sdmx.oecd.org/public/rest/data/{flow}/{key}?format=csvfile"
OECD_DEFAULT = "OECD.SDD.TPS,{flow},1.0"  # kurum ve sürüm yazılmamışsa (TÜFE akışları)
PROVIDERS = ("bls", "oecd")
RELEASES_FILE = "yayin_gunleri.csv"
# Kendini tanıtan ajan adı ve Accept başlığı. İkisi de gerekli (06.12.2026'da GitHub makinesinden ölçüldü):
# OECD Python'ın varsayılan ajan adına 403 veriyor.
HEADERS = {"User-Agent": "vela/1.0 (+https://github.com/yagiz-demir1/vela)", "Accept": "text/csv"}
# OECD çıktısında tek seri beklenir: bu sütunların hepsi bütün satırlarda aynı olmalı (iki seri karışmasın).
OECD_SERIES_COLUMNS = ("REF_AREA", "FREQ", "METHODOLOGY", "MEASURE", "UNIT_MEASURE", "EXPENDITURE", "ADJUSTMENT",
                       "TRANSFORMATION", "BASE_PER",
                       # G-352: işsizlik (SEX, AGE, ACTIVITY), GSYH (SECTOR … PRICE_BASE), güven (TIME_HORIZ)
                       "SEX", "AGE", "ACTIVITY", "SECTOR", "COUNTERPART_SECTOR", "TRANSACTION", "INSTR_ASSET",
                       "PRICE_BASE", "TABLE_IDENTIFIER", "REF_YEAR_PRICE", "TIME_HORIZ", "CURRENCY")


def source_url(provider: str, code: str) -> str:
    if provider == "bls":
        return BLS_URL
    if provider == "oecd":
        flow, separator, key = code.partition("/")
        if not separator or not flow or not key:
            raise ValueError(f"OECD kodu '<veri akışı>/<anahtar>' biçiminde olmalı: {code!r}")
        if "," in flow:
            parts = flow.split(",")
            if len(parts) != 3 or not all(parts):
                raise ValueError(f"OECD kodu '<kurum>,<veri akışı>,<sürüm>/<anahtar>' biçiminde olmalı: {code!r}")
        else:
            flow = OECD_DEFAULT.format(flow=flow)
        return OECD_URL.format(flow=flow, key=key)
    raise ValueError(f"Bilinmeyen kaynak: {provider!r} (geçerli: {', '.join(PROVIDERS)})")


def fetch_source(provider: str, code: str) -> str:
    """Kaynaktan serinin CSV metni. Geçici hatada birkaç kez dener."""
    url, headers, body = source_url(provider, code), HEADERS, None
    if provider == "bls":
        year = date.today().year
        headers = {**HEADERS, "Accept": "application/json", "Content-Type": "application/json"}
        body = json.dumps({"seriesid": [code], "startyear": str(year - BLS_YEARS + 1), "endyear": str(year)}).encode()
    return download.fetch_text(url, headers, label=f"{provider} kaynağı", data=body)


def parse_bls_json(text: str, code: str, lag_days: int) -> pd.DataFrame:
    """BLS API cevabı → `period,value,published` tablosu. Yıllık ortalama (M13) ve yayımlanmamış ay ("-") atlanır."""
    try:
        answer = json.loads(text)
        found = [item for item in answer["Results"]["series"] if item["seriesID"] == code]
        rows = [(f"{row['year']}-{row['period'][1:]}-01", float(row["value"])) for item in found for row in item["data"]
                if "M01" <= row["period"] <= "M12" and row["value"].strip() != "-"]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"BLS çıktısı beklenen biçimde değil: {text[:200]!r}") from exc
    if answer.get("status") != "REQUEST_SUCCEEDED":  # ör. günlük istek sınırı
        raise ValueError(f"BLS isteği yerine getirmedi: {answer.get('status')} {answer.get('message')}")
    frame = pd.DataFrame(sorted(rows), columns=["period", "value"])
    frame["period"] = pd.to_datetime(frame["period"])
    frame["value"] = frame["value"].astype(float)
    frame["published"] = frame["period"] + pd.Timedelta(days=lag_days)
    return frame


def _with_older_rows(frame: pd.DataFrame, old: pd.DataFrame | None) -> pd.DataFrame:
    """Kaynağın verdiği son yılların önüne dosyadaki daha eski satırlar."""
    if old is None or old["period"].iloc[-1] < frame["period"].iloc[0]:
        raise ValueError("dosyada bu yıllardan önceki değerler yok; seri eksik kalırdı, yazılmadı")
    return pd.concat([old[old["period"] < frame["period"].iloc[0]], frame], ignore_index=True)


def parse_oecd_csv(text: str, lag_days: int) -> pd.DataFrame:
    """OECD'nin `format=csvfile` çıktısını `period,value,published` tablosuna çevirir.

    Satırlar sırasız gelir; döneme göre sıralanır. Değeri boş satırlar atlanır. Çıktıda birden fazla seri
    (farklı ülke, ölçü ya da baz yılı) varsa hata verir.
    """
    if lag_days < 0:
        raise ValueError("lag_days negatif olamaz")
    rows = list(csv.DictReader(io.StringIO(text)))
    columns = set(rows[0].keys()) if rows else set((text.splitlines() or [""])[0].split(","))
    if not {"TIME_PERIOD", "OBS_VALUE"} <= columns:
        raise ValueError("OECD çıktısı beklenen biçimde değil (TIME_PERIOD ve OBS_VALUE sütunları yok)")
    for column in OECD_SERIES_COLUMNS:
        values = {row.get(column, "") for row in rows}
        if len(values) > 1:
            raise ValueError(f"OECD çıktısında birden fazla seri var ({column}: {', '.join(sorted(values))})")
    records = []
    for row in rows:
        value = (row["OBS_VALUE"] or "").strip()
        if not value:
            continue
        text_period = row["TIME_PERIOD"].strip()
        if "-Q" in text_period:  # çeyreklik: "2026-Q3" → 2026-07-01
            period = pd.Period(text_period, freq="Q").start_time
        else:
            period = pd.to_datetime(text_period, format="%Y-%m")  # aylık: "2026-10"
        records.append({"period": period, "value": float(value)})
    frame = pd.DataFrame(records, columns=["period", "value"]).sort_values("period").reset_index(drop=True)
    frame["period"] = pd.to_datetime(frame["period"])
    frame["value"] = frame["value"].astype(float)
    frame["published"] = frame["period"] + pd.Timedelta(days=lag_days)
    return frame


def release_days(folder: str | Path) -> dict[str, pd.Series]:
    """Resmî açıklama günleri (`yayin_gunleri.csv`): seri adı → dönemden güne tablo. Dosya yoksa boş."""
    path = Path(folder) / RELEASES_FILE
    if not path.is_file():
        return {}
    table = pd.read_csv(path, parse_dates=["period", "published"])
    return {name: rows.set_index("period")["published"] for name, rows in table.groupby("name")}


def published_days(periods: pd.Series, lag_days: int, older_lag: str = "", exact: pd.Series | None = None) -> pd.Series:
    """Her dönemin değerinin bilindiği gün. `older_lag`: "<gün>:<gecikme>" çiftleri, eskiden yeniye, boşlukla ayrılır;
    dönemi o günden önce olanlara o gecikme uygulanır (kurum eskiden daha geç açıklıyordu). `exact` hepsinin önündedir."""
    lags = pd.Series(lag_days, index=periods.index)
    try:
        steps = [(pd.Timestamp(day), int(lag)) for day, lag in (part.split(":") for part in older_lag.split())]
    except ValueError as exc:
        raise ValueError(f"older_lag '<YYYY-AA-GG>:<gün>' biçiminde olmalı: {older_lag!r}") from exc
    if any(lag < 0 for _, lag in steps) or steps != sorted(steps, key=lambda step: step[0]):
        raise ValueError(f"older_lag eskiden yeniye sıralı ve artı sayılı olmalı: {older_lag!r}")
    for day, lag in reversed(steps):
        lags[periods < day] = lag
    days = periods + pd.to_timedelta(lags, unit="D")
    return days if exact is None else periods.map(exact).fillna(days)


def _first_seen(frame: pd.DataFrame, old: pd.DataFrame | None, today: pd.Timestamp, exact: pd.Series | None) -> pd.Series:
    """G-2122: resmî günü bilinmeyen dönemin yayın günü, dosyada yazandan; dönem yeni eklendiyse bugünden önce olamaz."""
    days = frame["published"]
    if old is None:  # serinin ilk dosyası: geçmişin ne zaman açıklandığını indirme günü göstermez
        return days
    seen = frame["period"].map(old.set_index("period")["published"])
    seen[seen.isna() & (frame["period"] > old["period"].iloc[0])] = today  # sonradan dolan ara dönem de yenidir
    later = days.where(seen.isna() | (days >= seen), seen)
    return later if exact is None else days.where(frame["period"].isin(exact.index), later)


def parse_source(provider: str, code: str, text: str, lag_days: int) -> pd.DataFrame:
    if provider == "bls":
        return parse_bls_json(text, code, lag_days=lag_days)
    return parse_oecd_csv(text, lag_days=lag_days)


def update_all(fetch: Callable[[str, str], str] = fetch_source, folder: str | Path | None = None,
               today: str | pd.Timestamp | None = None) -> list[dict]:
    """Katalogdaki serileri günceller. Döner: seri başına `{name, status, rows, first_period, last_period, message}`.

    status: "guncellendi" (dosya değişti), "ayni" (değişiklik yok), "hata" (yazılmadı; eski dosya duruyor).
    """
    root = Path(folder) if folder is not None else macro.default_macro_dir()
    catalog_path = root / "seriler.csv"
    if not catalog_path.is_file():
        raise FileNotFoundError(f"Katalog yok: {catalog_path}")
    catalog = pd.read_csv(catalog_path, dtype=str).fillna("")
    exact = release_days(root)
    today = pd.Timestamp(today if today is not None else date.today())
    report = []
    for row in catalog.to_dict("records"):
        name, provider, code = row["name"].strip(), row.get("provider", "").strip(), row.get("code", "").strip()
        if not provider:
            continue
        entry = {"name": name, "status": "hata", "rows": 0, "first_period": None, "last_period": None, "message": ""}
        report.append(entry)
        try:
            if provider not in PROVIDERS:
                raise ValueError(f"bilinmeyen kaynak: {provider!r}")
            lag_days = int(row.get("lag_days") or 0)
            frame = parse_source(provider, code, fetch(provider, code), lag_days)
            if frame.empty:
                raise ValueError("kaynak boş veri döndürdü")
            if (frame["value"] <= 0).any():
                raise ValueError("sıfır ya da negatif değer var; seviye serisi pozitif olmalı")
            try:
                old = macro.load_series(name, macro_dir=root)
                old = None if old.empty else old
            except KeyError:
                old = None
            if provider == "bls":
                frame = _with_older_rows(frame, old)
            frame["published"] = published_days(frame["period"], lag_days, row.get("older_lag", ""), exact.get(name))
            frame["published"] = _first_seen(frame, old, today, exact.get(name))
            if old is not None and len(frame) < len(old):
                raise ValueError(f"yeni veri eskisinden kısa ({len(frame)} < {len(old)} satır); yazılmadı")
            entry.update(rows=len(frame), first_period=frame["period"].iloc[0].date().isoformat(),
                         last_period=frame["period"].iloc[-1].date().isoformat())
            if old is not None and old.equals(frame):
                entry["status"] = "ayni"
                continue
            macro.save_series(name, frame, macro_dir=root)
            entry["status"] = "guncellendi"
        except Exception as exc:  # bir serinin hatası diğerlerini durdurmaz
            entry["message"] = f"{type(exc).__name__}: {exc}"
    return report


def main() -> int:
    report = update_all()
    for entry in report:
        detail = entry["message"] or f"{entry['rows']} satır, {entry['first_period']} … {entry['last_period']}"
        print(f"{entry['name']}: {entry['status']} ({detail})")
    return 1 if any(entry["status"] == "hata" for entry in report) else 0


if __name__ == "__main__":
    sys.exit(main())
