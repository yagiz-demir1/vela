"""POLECAT olay kayıtlarından günlük siyasi olay sayıları (G-801, Yağız 13.12: geçmiş olay arşivleri, "yine de ekle").

Kaynak: POLECAT Weekly Data (Halterman, Bagozzi, Beger, Schrodt, Scarborough 2023), Harvard Dataverse,
https://doi.org/10.7910/DVN/AJGVIT, lisans CC0 1.0 (serbest; atıf `veri/jeopolitik/README.md`'de). ICEWS'in devamıdır:
haber metinlerinden makineyle çıkarılan, PLOVER türleriyle (16 tür) kodlanmış olay kayıtları. Veri seti **dondu**:
son sürüm 62 (2024-08-16), yıl dosyaları `ngecEvents.DV.2018.txt` … `2024.txt` (sekmeyle ayrılmış, 40 sütun, toplam
1,2 GB). ICEWS'in kendisi (1995–2023) ticari kullanıma kapalı olduğu için alınmadı.

Depoya ham kayıt girmez, sadece günlük sayılar (`veri/jeopolitik/polecat.csv`):
- `toplam`: o gün yayımlanan İngilizce haberlerden çıkan olay sayısı (yeri bilinmeyenler dahil); `diger_dil`: öteki
  dillerdeki olaylar (sayılmaz, sadece izlenir).
- Her kapsam (`SCOPES`: dünya, Türkiye, Orta Doğu, Rusya–Ukrayna; olayın yeri, `Country` ISO-3 kodu; GDELT kapsamlarıyla
  aynı ülkeler) ve sınıf (`CLASSES`: PLOVER türünden) için olay sayısı: `<kapsam>_<sınıf>`.
- Gün: `Event Date`. Ölçülen iki dosyada (2019 ve 2023, 703.027 satır) her satırda `Publication Date` ile aynıdır:
  olayın değil **haberin** günüdür, o gün bilinen haber.
- Aynı `Event ID` bir kez sayılır: yıl dosyaları örtüşür ("2023" dosyası 2022-10-13 … 2024-01-02 günlerini taşır).
- **Sadece İngilizce** (`LANGUAGE`): 2019 dosyası tümüyle İngilizcedir, 2023 dosyasında yedi dil vardır (%64 İngilizce;
  İspanyolca, Rusça, Fransızca, Portekizce, Arapça, Çince). Diller eklendiği gün Rusça kaynaklar Rusya–Ukrayna payını,
  İspanyolca kaynaklar Latin Amerika payını kaydırırdı; olay kuralı "kendi son bir yılına göre sıçrama" olduğu için
  böyle bir basamak bir yıl boyunca sahte olay üretirdi.
- "Yaptırım" sınıfı PLOVER'ın SANCTION türüdür ama `convict` (mahkûmiyet) kipi sayılmaz: yaptırım ve ambargo haberi değildir.

Hizalı tabloya giriş (`on_event_days`): `jeopolitik:polecat_<sınıf>_<kapsam>` = binde pay: sınıfın o kapsamdaki olay
sayısı / bütün İngilizce olaylar × 1000 (GDELT serileriyle aynı ölçü). Paya bölmek kaynak sayısındaki değişimi (yılda
343 bin olaydan 217 bine) ve hafta sonu düşüşünü (hafta içinin yaklaşık %45'i) dengeler. Hafta sonu günleri pazartesi
satırına toplanır; pay toplamlardan hesaplanır. Toplamı `MIN_EVENTS`'ten az olan satır boştur.

Gerçek dosyanın ölçümü (18.12.2026; 2018-01-01 … 2024-06-29, 2.372 gün; 2.231.756 tekil olay, 1.728.039'u İngilizce;
öteki diller 2020-04-13'te başlar): günlük İngilizce olay ortancası 769; 1.695 iş günü satırının 38'i `MIN_EVENTS`'in
altında. Olay kuralı "payın günlük artışı kendi son bir yılının en uç %2'si"dir ve her seride yılda yaklaşık 5 gün
verir; bu günlerin gerçek olay mı yoksa az sayıdan doğan örnekleme oynaması mı olduğu ayrıca ölçüldü: artış, örnekleme
hatasının (binom; payın son bir yıllık ortalaması ve iki günün olay toplamından) en az 3 katı mı? **Seri tabloya, günde
ortalama en az 2 olayı varsa ve sıçrama günlerinin en az 30'u bu sınırı geçiyorsa girer** (`PANEL_SERIES`):

| seri | olay/gün | sıçrama günü | 3 katını geçen | GDELT'in aynı serisiyle örtüşme |
|---|---|---|---|---|
| çatışma, dünya | 106 | 37 | 36 | %34 |
| çatışma, Orta Doğu | 16 | 40 | 39 | %56 |
| çatışma, Rusya–Ukrayna | 7,9 | 35 | 32 | %40 |
| protesto, dünya | 31 | 36 | 35 | %32 |
| protesto, Orta Doğu | 2,5 | 40 | 39 | %32 |
| baskı, Rusya–Ukrayna | 2,3 | 34 | 32 | (GDELT'te yok) |
| tehdit, dünya | 50 | 34 | 27 | %9 |
| tehdit, Orta Doğu | 3,6 | 40 | 26 | %31 |
| yaptırım, dünya | 44 | 32 | 11 | %7 |
| baskı, dünya | 59 | 38 | 16 | (GDELT'te yok) |
| baskı, Orta Doğu | 3,6 | 35 | 16 | (GDELT'te yok) |
| seferberlik, dünya | 9,7 | 39 | 16 | (GDELT'te yok) |

Örtüşme: POLECAT sıçrama gününün ±1 iş günü içinde GDELT'in aynı sınıf ve kapsamdaki serisinin de sıçraması (2019-01 …
2024-06; rastlantı beklentisi yaklaşık %7–8). İki ölçüm aynı yöne bakar: gürültü sınırını geçemeyen serilerin (yaptırım
ve tehdit, dünya) GDELT ile örtüşmesi de rastlantı düzeyindedir. Kalan 12 seri (Türkiye'nin altısı, Rusya–Ukrayna ve
Orta Doğu'nun seyrek sınıfları) günde 2 olaydan azdır. Elenen seriler dosyada durur.

Bilinen sınırlar: günde yaklaşık 770 İngilizce olay (GDELT'te yaklaşık 200 bin kök olay). Kaynak karışımı dengesizdir
(en çok olay veren kaynak Hindustan Times; yeri bilinen olayların %12'si Hindistan). Olayların yarısının yeri bilinmez
(`Country` boş; yeri bilinen %48): kapsam sayıları olayların yaklaşık yarısından gelir. Makine kodlamasıdır. Kayıt 2024
ortasında biter: seriler olay kütüphanesinde geçmiş örnek verir, bugünün haberini ölçmez.

Kullanım: `python -m vela.data.polecat` (iş akışı `.github/workflows/polecat-veri.yml`; internete çıkar, yedi dosyayı
indirir). Veri seti donduğu için zamanlanmış güncelleme yoktur; dosya programla birlikte gelir.
"""

from __future__ import annotations

import io
import os
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from vela.data import download, gpr

FILES = {2018: 10454249, 2019: 10423692, 2020: 10423691, 2021: 10399130, 2022: 10399128, 2023: 10399126,
         2024: 10399129}  # Dataverse dosya numaraları (sürüm 62)
URL = "https://dataverse.harvard.edu/api/access/datafile/{id}"
HEADERS = {"User-Agent": "vela/1.0 (+https://github.com/yagiz-demir1/vela)"}
FILE = "polecat.csv"
SOURCE_COLUMNS = {"Event ID": "id", "Event Date": "day", "Event Type": "type", "Event Mode": "mode", "Country": "country",
                  "Language": "language"}
LANGUAGE = "English"
# Tablo satırına düşen günlerin İngilizce olay toplamı bundan azsa satır boştur (kaynakta eksik gün; küçük payda sahte
# sıçrama üretir: 100 sınırıyla "baskı, Orta Doğu" serisinde 110 olaylı bir günde 2 olay sıçrama sayılıyordu).
MIN_EVENTS = 300
# Sınıf: PLOVER olay türü; `skip`: sayılmayan kipler (`Event Mode`).
CLASSES: dict[str, dict] = {
    "catisma": {"type": "ASSAULT"},  # saldırı, silahlı şiddet
    "protesto": {"type": "PROTEST"},  # gösteri, grev, boykot, ayaklanma
    "tehdit": {"type": "THREATEN"},
    "yaptirim": {"type": "SANCTION", "skip": ("convict",)},  # yaptırım, ambargo, sınır dışı etme
    "baski": {"type": "COERCE"},  # tutuklama, sansür, sokağa çıkma yasağı
    "seferberlik": {"type": "MOBILIZE"},  # asker ya da polis yığma
}
CLASS_TITLES = {"catisma": "silahlı çatışma ve saldırı", "protesto": "protesto ve gösteri", "tehdit": "tehdit",
                "yaptirim": "yaptırım ve ambargo", "baski": "tutuklama ve baskı", "seferberlik": "asker ve polis yığma"}
# Kapsam: olayın yeri (ISO-3). None = bütün olaylar (yeri bilinmeyenler dahil). Ülkeler `gdelt.SCOPES` ile aynıdır.
SCOPES: dict[str, frozenset[str] | None] = {
    "dunya": None,
    "tr": frozenset({"TUR"}),
    "ortadogu": frozenset({"ISR", "PSE", "IRN", "IRQ", "SYR", "LBN", "JOR", "SAU", "YEM", "KWT", "ARE", "QAT", "OMN",
                           "BHR", "EGY"}),
    "rusya_ukrayna": frozenset({"RUS", "UKR"}),
}
SCOPE_TITLES = {"dunya": "Dünya", "tr": "Türkiye", "ortadogu": "Orta Doğu", "rusya_ukrayna": "Rusya–Ukrayna"}
COUNT_COLUMNS = [f"{scope}_{name}" for scope in SCOPES for name in CLASSES]
COLUMNS = ["toplam", "diger_dil", *COUNT_COLUMNS]
PANEL_PREFIX = "jeopolitik:polecat_"
# Tabloya ve olay kütüphanesine giren seriler (sınıf, kapsam): modül açıklamasındaki ölçüm. Kalanlar dosyada durur.
PANEL_SERIES = (("catisma", "dunya"), ("catisma", "ortadogu"), ("catisma", "rusya_ukrayna"), ("protesto", "dunya"),
                ("protesto", "ortadogu"), ("baski", "rusya_ukrayna"))


def panel_column(name: str, scope: str) -> str:
    return f"{PANEL_PREFIX}{name}_{scope}"


PANEL_COLUMNS = [panel_column(name, scope) for name, scope in PANEL_SERIES]


def default_dir() -> Path:
    """Jeopolitik veri klasörü (`gpr.default_dir` ile aynı: `VELA_JEOPOLITIK_DIR`, yoksa `veri/jeopolitik`)."""
    return gpr.default_dir()


# --- kaynak -------------------------------------------------------------------------------------------------------------


def read_events(data: bytes) -> pd.DataFrame:
    """Yıl dosyası → (`id`, `day`, `type`, `mode`, `country`, `language`) satırları. Günü okunamayan satır alınmaz;
    beklenen sütun yoksa ValueError."""
    head = data[:8192].split(b"\n", 1)[0].decode("utf-8", "replace").rstrip("\r").split("\t")
    missing = [name for name in SOURCE_COLUMNS if name not in head]
    if missing:
        raise ValueError(f"POLECAT dosyasında beklenen sütun yok: {', '.join(missing)}")
    # Tırnak işlenmez (quoting=3): metin alanlarında eşi olmayan tırnak vardır, satırlar birbirine yapışırdı.
    raw = pd.read_csv(io.BytesIO(data), sep="\t", usecols=list(SOURCE_COLUMNS), dtype=str, keep_default_na=False,
                      quoting=3, encoding="utf-8", encoding_errors="replace", on_bad_lines="skip")
    frame = raw.rename(columns=SOURCE_COLUMNS)[list(SOURCE_COLUMNS.values())]
    frame["day"] = pd.to_datetime(frame["day"].str.slice(0, 10), format="%Y-%m-%d", errors="coerce")
    return frame.dropna(subset=["day"]).reset_index(drop=True)


def combine(parts: list[pd.DataFrame]) -> pd.DataFrame:
    """Yıl dosyalarının birleşimi; aynı olay kimliği bir kez (ilk görülen)."""
    events = pd.concat(parts, ignore_index=True).drop_duplicates("id", keep="first")
    return events.sort_values(["day", "id"], kind="stable").reset_index(drop=True)


def daily(events: pd.DataFrame) -> pd.DataFrame:
    """Her takvim günü (ilk … son olay günü) için `COLUMNS`; olaysız gün sıfır satırdır."""
    days = pd.date_range(events["day"].min(), events["day"].max(), freq="D", name="date")
    frame = pd.DataFrame(0, index=days, columns=COLUMNS, dtype="int64")
    english = events["language"] == LANGUAGE

    def per_day(mask) -> np.ndarray:
        return events.loc[mask, "day"].value_counts().reindex(days, fill_value=0).to_numpy(dtype="int64")

    frame["toplam"] = per_day(english)
    frame["diger_dil"] = per_day(~english)
    for name, rule in CLASSES.items():
        kind = english & (events["type"] == rule["type"]) & ~events["mode"].isin(rule.get("skip", ()))
        for scope, countries in SCOPES.items():
            frame[f"{scope}_{name}"] = per_day(kind if countries is None else kind & events["country"].isin(countries))
    return frame


def check(frame: pd.DataFrame, years: list[int]) -> None:
    """Akıl kontrolü; geçmezse ValueError (dosya yazılmaz)."""
    if (frame < 0).any().any():
        raise ValueError("negatif sayı var")
    for scope in SCOPES:
        if (frame[[f"{scope}_{name}" for name in CLASSES]].sum(axis=1) > frame["toplam"]).any():
            raise ValueError(f"{scope}: sınıf sayıları günün toplamını aşıyor")
    empty = [year for year in years if frame.loc[frame.index.year == year, "toplam"].sum() == 0]
    if empty:
        raise ValueError(f"olayı olmayan yıl: {', '.join(map(str, empty))}")


def _text(frame: pd.DataFrame) -> str:
    lines = ["date," + ",".join(COLUMNS)]
    lines += [f"{day:%Y-%m-%d}," + ",".join(str(int(value)) for value in row)
              for day, row in zip(frame.index, frame[COLUMNS].to_numpy(), strict=True)]
    return "\n".join(lines) + "\n"


def fetch_bytes(url: str) -> bytes:
    return download.fetch_bytes(url, HEADERS)


def measure(events: pd.DataFrame, frame: pd.DataFrame) -> list[str]:
    """Kurulan dosyanın ölçümü (iş akışı özetine yazılır): kapsam, diller, eksik günler, serilerin yoğunluğu."""
    english = events["language"] == LANGUAGE
    other = events[~english]
    usable = frame[frame["toplam"] > 0]  # pay için; seri ortalamaları bütün takvim günlerinden
    thin = frame[frame["toplam"] < MIN_EVENTS]
    located = float((events.loc[english, "country"] != "None").mean()) if english.any() else 0.0
    lines = [f"olay {len(events)} (İngilizce {int(english.sum())}, öteki diller {len(other)}); gün {len(frame)} "
             f"({frame.index.min():%Y-%m-%d} … {frame.index.max():%Y-%m-%d}); yeri bilinen İngilizce olay %{100 * located:.1f}",
             "öteki dillerin ilk günü: " + (f"{other['day'].min():%Y-%m-%d}" if len(other) else "yok")
             + "; dil sayıları: " + ", ".join(f"{name} {count}" for name, count in events["language"].value_counts().items()),
             "yıllara göre İngilizce / öteki: " + ", ".join(
                 f"{year}: {int(part['toplam'].sum())} / {int(part['diger_dil'].sum())}"
                 for year, part in frame.groupby(frame.index.year)),
             f"günlük İngilizce olay: ortanca {int(frame['toplam'].median())}, %5 {int(frame['toplam'].quantile(0.05))}, "
             f"%1 {int(frame['toplam'].quantile(0.01))}; {MIN_EVENTS}'den az gün {len(thin)}"
             + (f" (ilk {thin.index.min():%Y-%m-%d}, son {thin.index.max():%Y-%m-%d}; son 20: "
                + " ".join(f"{day:%Y-%m-%d}={int(value)}" for day, value in thin["toplam"].tail(20).items()) + ")"
                if len(thin) else ""),
             "hafta günü ortalaması (pzt…paz): " + " ".join(
                 str(int(value)) for value in usable["toplam"].groupby(usable.index.dayofweek).mean()),
             "seri | günlük ortalama | sıfır gün payı | binde pay ortalaması"]
    for name in CLASSES:
        for scope in SCOPES:
            column = frame[f"{scope}_{name}"]
            share = 1000.0 * usable[f"{scope}_{name}"] / usable["toplam"]
            lines.append(f"{scope}_{name} | {column.mean():.2f} | %{100 * (column == 0).mean():.1f} | {share.mean():.2f}"
                         + (" | SEYREK" if column.mean() < 2 else "")
                         + (" | TABLODA" if (name, scope) in PANEL_SERIES else ""))
    return lines


def update(fetch: Callable[[str], bytes] | None = None, folder: str | Path | None = None) -> dict:
    """Dosyayı kaynaktan yeniden kurar. Döner: `{status, rows, last_date, events, measure, message}` (`events`:
    tekilleştirilmiş olay sayısı, bütün diller; `measure`: `measure` satırları)."""
    entry = {"status": "hata", "rows": 0, "last_date": None, "events": 0, "measure": [], "message": ""}
    try:
        fetch = fetch or fetch_bytes
        root = Path(folder) if folder is not None else default_dir()
        path = root / FILE
        parts = []
        for year, number in FILES.items():
            part = read_events(fetch(URL.format(id=number)))
            if part.empty:
                raise ValueError(f"{year} dosyası boş")
            parts.append(part)
        events = combine(parts)
        frame = daily(events)
        check(frame, sorted(FILES))
        entry.update(rows=len(frame), last_date=frame.index.max().strftime("%Y-%m-%d"), events=len(events),
                     measure=measure(events, frame))
        text = _text(frame)
        if path.is_file() and path.read_text(encoding="utf-8") == text:
            entry["status"] = "ayni"
            return entry
        root.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        entry["status"] = "guncellendi"
    except Exception as exc:  # noqa: BLE001 — her hata özet satırına yazılır; iş akışı kırmızı olur
        entry["message"] = f"{type(exc).__name__}: {exc}"
    return entry


# --- okuma ---------------------------------------------------------------------------------------------------------------


def load(folder: str | os.PathLike | None = None) -> pd.DataFrame:
    """Dosyadaki günlük sayılar (dizin: takvim günü). Dosya yoksa boş tablo."""
    path = (Path(folder) if folder is not None else default_dir()) / FILE
    if not path.is_file():
        return pd.DataFrame(columns=COLUMNS, index=pd.DatetimeIndex([], name="date"), dtype="int64")
    frame = pd.read_csv(path, parse_dates=["date"]).set_index("date")
    return frame[COLUMNS].astype("int64").sort_index()


def on_event_days(index, folder: str | os.PathLike | None = None) -> pd.DataFrame:
    """Hizalı tablo sütunları (`PANEL_COLUMNS`, binde pay; modül açıklaması). Dosya yoksa, gün dosyanın dışındaysa ya
    da güne düşen takvim günlerinin olay toplamı `MIN_EVENTS`'ten azsa boş (NaN)."""
    table = pd.DatetimeIndex(index)
    days = (table.tz_localize(None) if table.tz is not None else table).normalize()
    out = pd.DataFrame(np.nan, index=table, columns=PANEL_COLUMNS)
    frame = load(folder)
    if frame.empty or len(days) == 0:
        return out
    # Takvim günü kendisinden sonraki (ya da kendisi olan) ilk tablo gününe yazılır: cumartesi ve pazar pazartesiye.
    # Tablonun ilk gününden önceki geçmiş ilk satıra, dosyanın son gününden sonraki satıra yarım hafta sonu yığılmaz.
    stamps = frame.index.to_numpy(dtype="datetime64[ns]")
    target = np.searchsorted(days.to_numpy(dtype="datetime64[ns]"), stamps, side="left")
    inside = (target < len(days)) & (stamps > np.datetime64(days[0] - pd.offsets.BDay(1)))
    sums = frame[inside].groupby(target[inside]).sum()
    sums = sums[np.asarray(days[sums.index] <= frame.index.max()) & (sums["toplam"] >= MIN_EVENTS).to_numpy()]
    total = sums["toplam"].to_numpy(dtype=float)
    for name, scope in PANEL_SERIES:
        out.iloc[sums.index, out.columns.get_loc(panel_column(name, scope))] = (
            1000.0 * sums[f"{scope}_{name}"].to_numpy(dtype=float) / total)
    return out


def main() -> int:
    entry = update()
    detail = entry["message"] or f"{entry['rows']} gün, son gün {entry['last_date']}, {entry['events']} olay"
    print(f"siyasi olaylar (POLECAT): {entry['status']} ({detail})")
    print("\n".join(entry["measure"]))
    return 1 if entry["status"] == "hata" else 0


if __name__ == "__main__":
    sys.exit(main())
