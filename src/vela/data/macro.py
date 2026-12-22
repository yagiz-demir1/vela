"""Dış veri katmanı: yayın tarihli makro seriler (G-115).

Enflasyon gibi dış serileri yayın tarihiyle saklar ve geriye dönük
sorgularda geleceğe bakma yanlılığı olmadan (as-of) erişim sağlar.
"""

from __future__ import annotations

import io
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from vela.data.atomic import atomic_write_text

# src/vela/data/macro.py → depo kökü üç klasör yukarıda.
_REPO_MACRO_DIR = Path(__file__).resolve().parents[3] / "veri" / "makro"
_NAME_REGEX = re.compile(r"^[a-z0-9_]{1,40}$")
_REQUIRED_COLUMNS = ["period", "value", "published"]


def default_macro_dir() -> Path:
    """Makro seriler klasörü: VELA_MAKRO_DIR ortam değişkeni, yoksa depo kökündeki veri/makro."""
    env = os.environ.get("VELA_MAKRO_DIR")
    if env:
        return Path(env)
    if _REPO_MACRO_DIR.is_dir():
        return _REPO_MACRO_DIR
    return Path("veri") / "makro"


def _validate_series_name(name: str, for_write: bool = False) -> None:
    """Seri adını regex ile doğrular."""
    if not isinstance(name, str) or not _NAME_REGEX.match(name):
        if for_write:
            raise ValueError(f"Geçersiz seri adı: '{name}'. Ad yalnızca küçük harf, rakam ve alt çizgi içerebilir (1-40 karakter).")
        raise KeyError(f"Geçersiz veya bulunamayan seri adı: '{name}'")


def _validate_and_normalize_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Makro serisi tablosunu doğrular ve tiplerini datetime64/float olarak ayarlar."""
    missing = [c for c in _REQUIRED_COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"Tabloda eksik sütun var: {', '.join(missing)}")

    # Yalnızca gerekli üç sütunu kopyalayarak çalış
    df = frame[_REQUIRED_COLUMNS].copy()

    # Tarihleri ayrıştır
    try:
        period_dt = pd.to_datetime(df["period"], format="%Y-%m-%d", errors="raise")
        pub_dt = pd.to_datetime(df["published"], format="%Y-%m-%d", errors="raise")
    except Exception as exc:
        raise ValueError(f"Tarih sütunları YYYY-AA-GG biçiminde olmalıdır: {exc}") from exc

    if period_dt.isna().any() or pub_dt.isna().any():
        raise ValueError("period veya published sütununda boş tarih var")

    # Değerleri sayıya çevir
    try:
        values = pd.to_numeric(df["value"], errors="raise").astype(float)
    except Exception as exc:
        raise ValueError(f"value sütunu geçerli sayı olmalıdır: {exc}") from exc

    if values.isna().any():
        raise ValueError("value sütununda boş sayı var")

    # Doğrulamalar
    # 1. period artan sırada olmalı ("sıralı")
    if not period_dt.is_monotonic_increasing:
        raise ValueError("period sütunu artan sıralı olmalıdır")

    # 2. Aynı period iki kez olamaz ("iki kez")
    if period_dt.duplicated().any():
        raise ValueError("Aynı period iki kez yer alamaz")

    # 3. published >= period olmalı ("yayın tarihi")
    if (pub_dt < period_dt).any():
        raise ValueError("yayın tarihi (published) dönemden (period) önce olamaz")

    df["period"] = period_dt
    df["value"] = values
    df["published"] = pub_dt
    df = df.reset_index(drop=True)
    return df


def load_series(name: str, macro_dir: str | os.PathLike | None = None) -> pd.DataFrame:
    """Makro serisini dosyadan okur, doğrular ve sıralı DataFrame olarak döndürür."""
    _validate_series_name(name, for_write=False)
    folder = Path(macro_dir) if macro_dir is not None else default_macro_dir()
    path = folder / f"{name}.csv"
    if not path.is_file():
        raise KeyError(f"Seri dosyası bulunamadı: {name}")
    stat = path.stat()
    return _read_series(path.absolute(), (stat.st_mtime_ns, stat.st_size, stat.st_ino)).copy()


@lru_cache(maxsize=64)
def _read_series(path: Path, version: tuple[int, int, int]) -> pd.DataFrame:
    """Dosyayı okuyup doğrular; dosya değişmedikçe (`version`) bellekten verir. Çağıran kopyasını alır.

    G-1000: reel getiri her strateji testinde kataloğu, katalog da 20 seri dosyasının hepsini yeniden okuyordu (~75 ms).
    """
    try:
        raw = pd.read_csv(path)
    except Exception as exc:
        raise ValueError(f"{path.stem} dosyası okunamadı: {exc}") from exc
    return _validate_and_normalize_frame(raw)


def save_series(name: str, frame: pd.DataFrame, macro_dir: str | os.PathLike | None = None) -> None:
    """Makro serisini doğrular ve atomik olarak CSV dosyasına yazar."""
    _validate_series_name(name, for_write=True)
    valid_df = _validate_and_normalize_frame(frame)

    folder = Path(macro_dir) if macro_dir is not None else default_macro_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target_path = folder / f"{name}.csv"

    # CSV içeriğini oluştur: period,value,published formatında ve repr(float) tarzında sayılarla
    lines = ["period,value,published\n"]
    for _, row in valid_df.iterrows():
        p_str = row["period"].strftime("%Y-%m-%d")
        v_val = float(row["value"])
        # float'ın repr biçimi (ör. 310.0, 311.5)
        v_str = repr(v_val)
        pub_str = row["published"].strftime("%Y-%m-%d")
        lines.append(f"{p_str},{v_str},{pub_str}\n")
    content = "".join(lines)

    atomic_write_text(target_path, content, newline="\n")


def as_of(
    series: str | pd.DataFrame,
    index: pd.DatetimeIndex | list[Any],
    macro_dir: str | os.PathLike | None = None,
) -> pd.Series:
    """Verilen tarihler için o gün veya öncesinde yayımlanmış en son dönem değerini döndürür."""
    dt_index = pd.DatetimeIndex(index)
    series_name: str | None = None
    if isinstance(series, str):
        series_name = series
        df = load_series(series, macro_dir=macro_dir)
    else:
        df = _validate_and_normalize_frame(series)

    if len(dt_index) == 0:
        return pd.Series(dtype=float, index=dt_index, name=series_name)

    if df.empty:
        return pd.Series(np.nan, index=dt_index, name=series_name)

    normalized_index = dt_index.tz_localize(None) if dt_index.tz is not None else dt_index
    normalized_index = normalized_index.normalize()

    pub_dates = pd.to_datetime(df["published"]).dt.tz_localize(None).dt.normalize()
    period_dates = pd.to_datetime(df["period"]).dt.tz_localize(None).dt.normalize()
    values = df["value"].to_numpy(dtype=float)

    result = np.full(len(normalized_index), np.nan, dtype=float)
    for i, current_day in enumerate(normalized_index):
        mask = (pub_dates <= current_day).to_numpy()
        if np.any(mask):
            valid_periods = period_dates[mask].to_numpy()
            valid_values = values[mask]
            max_p_idx = np.argmax(valid_periods)
            result[i] = valid_values[max_p_idx]

    return pd.Series(result, index=dt_index, name=series_name)


def list_series(macro_dir: str | os.PathLike | None = None) -> list[dict[str, Any]]:
    """seriler.csv kataloğundaki makro serileri ve durumlarını listeler."""
    folder = Path(macro_dir) if macro_dir is not None else default_macro_dir()
    catalog_path = folder / "seriler.csv"
    if not catalog_path.is_file():
        return []

    catalog = pd.read_csv(catalog_path, dtype=str).fillna("")
    catalog_cols = ["name", "title", "unit", "frequency", "source"]
    missing = set(catalog_cols) - set(catalog.columns)
    if missing:
        raise ValueError(f"Katalogda eksik sütun: {', '.join(sorted(missing))}")

    result: list[dict[str, Any]] = []
    for _, row in catalog.iterrows():
        name = str(row["name"]).strip()
        item: dict[str, Any] = {
            "name": name,
            "title": str(row["title"]).strip(),
            "unit": str(row["unit"]).strip(),
            "frequency": str(row["frequency"]).strip(),
            "source": str(row["source"]).strip(),
            "rows": 0,
            "last_period": None,
            "last_published": None,
        }

        series_path = folder / f"{name}.csv"
        if series_path.is_file():
            try:
                df = load_series(name, macro_dir=folder)
                if not df.empty:
                    item["rows"] = len(df)
                    last_row = df.iloc[-1]
                    item["last_period"] = last_row["period"].strftime("%Y-%m-%d")
                    item["last_published"] = last_row["published"].strftime("%Y-%m-%d")
            except Exception:
                # Dosya bozuksa ya da okunamıyorsa rows=0 kalır
                pass

        result.append(item)
    return result


def parse_fred_csv(text: str, lag_days: int) -> pd.DataFrame:
    """FRED CSV çıktısını doğrular ve yayın gecikmesiyle DataFrame'e dönüştürür."""
    if lag_days < 0:
        raise ValueError("lag_days sıfırdan küçük olamaz")

    try:
        raw = pd.read_csv(io.StringIO(text))
    except Exception as exc:
        raise ValueError(f"FRED verisi okunamadı: {exc}") from exc

    if raw.shape[1] < 2 or raw.columns[0] != "observation_date":
        raise ValueError("FRED verisi 'observation_date' sütunu ile başlamalıdır")

    val_col = raw.columns[1]
    # Eksik değerleri ('.' veya NaN) filtrele
    raw = raw[raw[val_col] != "."].dropna(subset=[val_col, "observation_date"])

    periods = pd.to_datetime(raw["observation_date"], errors="coerce")
    raw = raw[periods.notna()].copy()
    periods = periods.dropna()

    values = pd.to_numeric(raw[val_col], errors="coerce")
    valid_mask = values.notna()
    periods = periods[valid_mask]
    values = values[valid_mask]

    published = periods + pd.to_timedelta(lag_days, unit="D")

    res = pd.DataFrame({
        "period": periods,
        "value": values.astype(float),
        "published": published,
    }).reset_index(drop=True)

    return res


