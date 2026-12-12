"""Jeopolitik risk endeksi (GPR) günlük verisi (G-427, olay tabanlı nedensellik: jeopolitik olay geçmişi).

Kaynak: Caldara, Dario ve Matteo Iacoviello (2022), "Measuring Geopolitical Risk", American Economic Review 112(4),
1194–1225; veri https://www.matteoiacoviello.com/gpr.htm (Creative Commons BY: kaynak ve yazarlar belirtilerek
kullanılabilir). Endeks, 10 gazetede jeopolitik gerilimden söz eden yazıların payıdır; günlük dosya her pazartesi
güncellenir. Üç seri alınır: toplam (GPRD), eylemler (GPRD_ACT: savaşın başlaması, tırmanması, terör saldırısı) ve
tehditler (GPRD_THREAT: savaş, nükleer ve terör tehdidi, askeri yığınak).

Dosya (`veri/jeopolitik/gpr.csv`): `date,gprd,gprd_act,gprd_threat`; `date` kaynaktaki gündür (gazetenin günü),
1999'dan beri (hizalı tablo 2000'de başlar, eşik için bir yıl geçmiş gerekir).

Olay gününe hizalama (`on_event_days`): basılı gazete bir önceki günün olaylarını yazar. Bu yüzden gazete günü D'nin
değeri D−1 gününe yazılır (salı gazetesi → pazartesi, cumartesi gazetesi → cuma). Pazar ve pazartesi gazeteleri
(hafta sonu olayları) kullanılmaz; hafta sonu olayı salı gazetesindeki devam haberleriyle pazartesiye düşer.
Değerler ham endeks değil, hafta gününe göre düzeltilmiş orandır (`weekday_adjusted`; 100 = o hafta gününün son bir
yıldaki olağan değeri). Bu sütunlar "o gün bilinen değer" **değildir** (değer ertesi sabah, veri dosyası bir haftaya kadar geç gelir):
sadece olay kütüphanesinde, "o gün ne oldu" sorusu için kullanılır; al-sat kuralına girdi olmaz.

Güvenlik ağları: bağlantı sayfada yoksa, dosya beklenen sütunları taşımıyorsa, negatif değer ya da aynı gün iki kez
varsa, kaynak güncel değilse (son gün 21 günden eski) ya da var olan dosyadan kısaysa dosya yazılmaz.

Kullanım: `python -m vela.data.gpr` (iş akışı: `.github/workflows/makro-veri.yml`; internete çıkar).
"""

from __future__ import annotations

import io
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin

import numpy as np
import pandas as pd

from vela.data import download

PAGE_URL = "https://www.matteoiacoviello.com/gpr.htm"
HEADERS = {"User-Agent": "vela/1.0 (+https://github.com/yagiz-demir1/vela)"}
LINK = re.compile(r"""href\s*=\s*["']([^"']*data_gpr_daily_recent[^"']*\.dta)["']""", re.IGNORECASE)
FILE = "gpr.csv"
START = pd.Timestamp("1999-01-01")
STALE_DAYS = 21
NORM_WEEKS = 52  # hafta günü düzeltmesi: aynı günün önceki bir yılı
SOURCE_COLUMNS = {"gprd": "GPRD", "gprd_act": "GPRD_ACT", "gprd_threat": "GPRD_THREAT"}  # dosya sütunu → kaynak
PANEL_COLUMNS = {"gprd": "jeopolitik:gpr", "gprd_act": "jeopolitik:gpr_eylem", "gprd_threat": "jeopolitik:gpr_tehdit"}
_REPO_DIR = Path(__file__).resolve().parents[3] / "veri" / "jeopolitik"


def default_dir() -> Path:
    """Jeopolitik veri klasörü: `VELA_JEOPOLITIK_DIR` ortam değişkeni, yoksa depo kökündeki `veri/jeopolitik`."""
    env = os.environ.get("VELA_JEOPOLITIK_DIR")
    if env:
        return Path(env)
    if _REPO_DIR.is_dir():
        return _REPO_DIR
    return Path("veri") / "jeopolitik"


# --- kaynak -------------------------------------------------------------------------------------------------------------


def find_link(html: str) -> str:
    """Sayfadaki günlük Stata dosyasının tam adresi (dosya adı her hafta değişir)."""
    match = LINK.search(html)
    if not match:
        raise ValueError("günlük GPR dosyasının (data_gpr_daily_recent….dta) bağlantısı sayfada bulunamadı")
    return urljoin(PAGE_URL, match.group(1))


def parse_stata(data: bytes) -> pd.DataFrame:
    """Kaynağın Stata dosyası → gün dizinli tablo (`gprd`, `gprd_act`, `gprd_threat`)."""
    raw = pd.read_stata(io.BytesIO(data))
    by_upper = {str(column).upper(): column for column in raw.columns}
    missing = [name for name in SOURCE_COLUMNS.values() if name not in by_upper]
    if missing:
        raise ValueError(f"GPR dosyasında beklenen sütun yok: {', '.join(missing)} (olanlar: {', '.join(by_upper)})")
    if "DATE" in by_upper and pd.api.types.is_datetime64_any_dtype(raw[by_upper["DATE"]]):
        days = pd.DatetimeIndex(raw[by_upper["DATE"]])
    elif "DAY" in by_upper:
        days = pd.DatetimeIndex(pd.to_datetime(raw[by_upper["DAY"]].astype("int64").astype(str), format="%Y%m%d"))
    else:
        raise ValueError(f"GPR dosyasında gün sütunu (date ya da DAY) yok (olanlar: {', '.join(by_upper)})")
    frame = pd.DataFrame({name: pd.to_numeric(raw[by_upper[source]], errors="coerce").to_numpy(dtype=float)
                          for name, source in SOURCE_COLUMNS.items()}, index=days.normalize())
    frame.index.name = "date"
    return frame.dropna(how="all")


def check(frame: pd.DataFrame, today: date, existing_rows: int) -> None:
    """Akıl kontrolü; geçmezse ValueError (dosya yazılmaz)."""
    if frame.empty:
        raise ValueError("kaynak boş veri döndürdü")
    if frame.index.has_duplicates:
        raise ValueError("kaynakta aynı gün birden fazla kez var")
    if frame.isna().any().any() or (frame < 0).any().any():
        raise ValueError("kaynakta boş ya da negatif değer var")
    last = frame.index.max().date()
    if (today - last).days > STALE_DAYS:
        raise ValueError(f"kaynak güncel değil: son gün {last}")
    if len(frame) < existing_rows:
        raise ValueError(f"kaynak var olan dosyadan kısa ({len(frame)} < {existing_rows} satır)")


def _text(frame: pd.DataFrame) -> str:
    lines = ["date," + ",".join(frame.columns)]
    lines += [f"{day:%Y-%m-%d}," + ",".join(f"{value:.2f}" for value in row)
              for day, row in zip(frame.index, frame.to_numpy(), strict=True)]
    return "\n".join(lines) + "\n"


def fetch_text(url: str) -> str:
    return download.fetch_text(url, HEADERS, errors="replace")


def fetch_bytes(url: str) -> bytes:
    return download.fetch_bytes(url, HEADERS)


def update(text: Callable[[str], str] = fetch_text, binary: Callable[[str], bytes] = fetch_bytes,
           folder: str | Path | None = None, today: date | None = None) -> dict:
    """Dosyayı kaynaktan yeniden kurar. Döner: `{status, rows, last_date, changed, message}`; `changed`: var olan
    satırlardan değeri değişenlerin sayısı (kaynak geçmişi düzeltmiş olabilir)."""
    entry = {"status": "hata", "rows": 0, "last_date": None, "changed": 0, "message": ""}
    try:
        root = Path(folder) if folder is not None else default_dir()
        path = root / FILE
        old = load(root)
        frame = parse_stata(binary(find_link(text(PAGE_URL)))).sort_index()
        frame = frame[frame.index >= START].round(2)
        check(frame, today or date.today(), len(old))
        common = old.index.intersection(frame.index)
        changed = int((~np.isclose(old.loc[common].to_numpy(), frame.loc[common].to_numpy(), atol=0.005)).any(axis=1).sum())
        entry.update(rows=len(frame), last_date=frame.index.max().strftime("%Y-%m-%d"), changed=changed)
        new_text = _text(frame)
        if path.is_file() and path.read_text(encoding="utf-8") == new_text:
            entry["status"] = "ayni"
            return entry
        root.mkdir(parents=True, exist_ok=True)
        path.write_text(new_text, encoding="utf-8")
        entry["status"] = "guncellendi"
    except Exception as exc:  # hata öteki güncellemeleri (makro, faiz) durdurmaz; iş akışı kırmızı olur
        entry["message"] = f"{type(exc).__name__}: {exc}"
    return entry


# --- okuma ---------------------------------------------------------------------------------------------------------------


def load(folder: str | os.PathLike | None = None) -> pd.DataFrame:
    """Dosyadaki günlük endeksler (dizin: gazete günü). Dosya yoksa boş tablo."""
    path = (Path(folder) if folder is not None else default_dir()) / FILE
    if not path.is_file():
        return pd.DataFrame(columns=list(SOURCE_COLUMNS), index=pd.DatetimeIndex([], name="date"), dtype=float)
    frame = pd.read_csv(path, parse_dates=["date"]).set_index("date")
    return frame[list(SOURCE_COLUMNS)].astype(float).sort_index()


def weekday_adjusted(frame: pd.DataFrame) -> pd.DataFrame:
    """Her değer, aynı hafta gününün önceki `NORM_WEEKS` değerinin medyanına oranlanır (100 = o günün olağanı).

    Neden: gazetelerin hafta sonu baskıları daha az jeopolitik haber taşır (cumartesi ortalaması hafta içinin
    yaklaşık dörtte üçü). Düzeltilmezse cuma (cumartesi gazetesi) hep düşük, pazartesi (salı gazetesi) hep yüksek
    görünür ve "sıçrama" günlerinin çoğu pazartesiye düşer (gerçek veride 182 olayın 128'i; 12.12.2026 ölçümü).
    Oran sadece geçmiş değerlerden hesaplanır."""
    adjusted = pd.DataFrame(index=frame.index, columns=frame.columns, dtype=float)
    for weekday in range(7):
        part = frame[frame.index.dayofweek == weekday]
        norm = part.rolling(NORM_WEEKS, min_periods=NORM_WEEKS).median().shift(1)
        adjusted.loc[part.index] = (100 * part / norm.where(norm > 0)).to_numpy()
    return adjusted


def on_event_days(index, folder: str | os.PathLike | None = None) -> pd.DataFrame:
    """Her iş gününe ertesi takvim gününün (hafta gününe göre düzeltilmiş) gazete değeri; yoksa boş (NaN).
    Hizalama modül açıklamasında."""
    days = pd.DatetimeIndex(index)
    if days.tz is not None:
        days = days.tz_localize(None)
    days = days.normalize()
    papers = weekday_adjusted(load(folder)).reindex(days + pd.Timedelta(days=1))
    return pd.DataFrame({PANEL_COLUMNS[name]: papers[name].to_numpy(dtype=float) for name in SOURCE_COLUMNS},
                        index=pd.DatetimeIndex(index))


def main() -> int:
    entry = update()
    if entry["message"]:
        detail = entry["message"]
    else:
        detail = f"{entry['rows']} gün, son gün {entry['last_date']}, değişen eski satır {entry['changed']}"
    print(f"jeopolitik risk endeksi (GPR): {entry['status']} ({detail})")
    return 1 if entry["status"] == "hata" else 0


if __name__ == "__main__":
    sys.exit(main())
