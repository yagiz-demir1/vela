"""Veri paketi: gece hazırlanan fiyatların programın (ve ileride sunucunun) indireceği biçimi (G-620, Yağız 12.12).

Yağız: "grafik bilgilerini hep çekmektense indirme tarafına geçelim, server işine geçince oradan çekilebilsin."
Gece iş akışı (`nightly`) her gece bütün sembollerin fiyatını günceller; bu modül aynı fiyatları, değişmeyen kısmı
bir daha indirilmeyecek biçimde yazar:

- `fiyat-<yıl>.parquet`: o yılın bütün sembolleri, DÜZELTİLMEMİŞ (o gün işlem gören) OHLC ve hacim. Düzeltilmiş fiyat
  her temettü ve bölünmede geçmişe doğru değişir; ham fiyat değişmez, kapanmış yılların dosyası aynı kalır.
  Fiyatlar float32 (7 anlamlı basamak), hacim float64.
- `duzeltme.parquet`: sembol başına düzeltme çarpanı adımları (`symbol`, `date`, `factor`): `date` gününden bir
  sonraki adıma kadar düzeltilmiş fiyat = ham fiyat × `factor`. Temettü ve bölünme olunca sadece bu küçük dosya değişir.
- `icerik.json`: içerik listesi. Her dosyanın baytlarının sha256'sı, boyutu, satır sayısı ve içerik özeti (`content`).
  Program içerik listesini indirir, sadece sha256'sı değişen dosyaları alır.

Kurallar:
- Çarpan = düzeltilmiş kapanış / ham kapanış. Ardışık günlerde göreli farkı `FACTOR_TOLERANCE`'tan küçükse aynı adım
  sayılır (kaynaktaki yuvarlama gürültüsü her günü ayrı adım yapmasın); geri kurulan fiyatın hatası en çok bu kadardır.
- Ham kapanışı bilinmeyen gün (kaynak bölünme geçmişini veremedi) komşu günün çarpanını alır; sembolde hiç ham
  kapanış yoksa çarpan 1'dir (ham = düzeltilmiş; ham kapanış gelince o yıllar bir kez değişir).
- Hacim kaynaktaki gibidir (bölünmeye göre düzeltilmiş): bölünme olunca o sembolün yıllarındaki hacim değişir, o yıl
  dosyaları bir kez yeniden iner.
- İçeriği değişmeyen dosya yeniden yazılmaz ve içerik listesindeki kaydı aynı kalır. Gece iş akışında klasörde
  sadece önceki `icerik.json` bulunur; `write` yalnız değişen dosyaları yazar, iş akışı sadece onları yükler.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from vela.data import parquet_file
from vela.data.atomic import atomic_write_text, atomic_write_with

PACK_DIR = "paket"
MANIFEST = "icerik.json"
FACTORS_FILE = "duzeltme.parquet"
VERSION = 1
FACTOR_TOLERANCE = 1e-5
ROW_GROUP_ROWS = 20_000  # semboller sıralı: tek sembol okunurken diğer satır grupları atlanır (yıl başına ~5 ms)
PRICE_COLUMNS = ["open", "high", "low", "close"]
COLUMNS = PRICE_COLUMNS + ["volume"]
RAW_CLOSE = "raw_close"


def year_file(year: int) -> str:
    return f"fiyat-{int(year)}.parquet"


def _factor_series(df: pd.DataFrame) -> pd.Series:
    """Günlük düzeltme çarpanı (düzeltilmiş / ham kapanış); bilinmeyen gün komşusundan, hiç yoksa 1."""
    if RAW_CLOSE not in df.columns:
        return pd.Series(1.0, index=df.index)
    raw = df[RAW_CLOSE].astype("float64")
    factor = df["close"].astype("float64") / raw.where(raw > 0)
    return factor.ffill().bfill().fillna(1.0)


def factor_steps(factor: pd.Series) -> pd.Series:
    """Günlük çarpanı adımlara indirir: adımın ilk günü → çarpan (adım içindeki sapma ≤ `FACTOR_TOLERANCE`)."""
    starts, values = [], []
    current = None
    for day, value in factor.items():
        if current is None or abs(value / current - 1.0) > FACTOR_TOLERANCE:
            current = float(value)
            starts.append(day)
            values.append(current)
    return pd.Series(values, index=pd.DatetimeIndex(starts), dtype="float64")


def to_raw(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Düzeltilmiş OHLCV (+ `raw_close`) → (ham OHLCV, çarpan adımları)."""
    factor = _factor_series(df)
    # Ham kapanışı bilinen gün: OHLC × (ham / düzeltilmiş kapanış). Kaynak OHLC'yi aynı oranla düzelttiği için bu
    # oran sadeleşir; temettüden sonra kapanmış yıllardaki ham fiyat bayt bayt aynı kalır (çarpanla bölmek kalmaz).
    ratio = 1.0 / factor
    if RAW_CLOSE in df.columns:
        known = df[RAW_CLOSE].astype("float64") / df["close"].astype("float64")
        ratio = known.where(known.notna() & (known > 0), ratio)
    raw = df[COLUMNS].astype("float64").copy()
    for col in PRICE_COLUMNS:
        raw[col] = raw[col] * ratio
    if RAW_CLOSE in df.columns:
        raw["close"] = df[RAW_CLOSE].where(df[RAW_CLOSE].notna(), raw["close"])
    return raw, factor_steps(factor)


def build(prices: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """{sembol: düzeltilmiş tablo} → {dosya adı: tablo} (yıl dosyaları ve düzeltme dosyası)."""
    rows, steps = [], []
    for symbol in sorted(prices):
        df = prices[symbol]
        if df.empty:
            continue
        raw, factor = to_raw(df.sort_index())
        part = raw.copy()
        part.insert(0, "date", pd.DatetimeIndex(part.index))
        part.insert(0, "symbol", symbol)
        rows.append(part.reset_index(drop=True))
        steps.append(pd.DataFrame({"symbol": symbol, "date": factor.index, "factor": factor.to_numpy()}))
    files: dict[str, pd.DataFrame] = {}
    if rows:
        long = pd.concat(rows, ignore_index=True)
        long = long.astype({col: "float32" for col in PRICE_COLUMNS} | {"volume": "float64", "symbol": "object"})
        for year, part in long.groupby(long["date"].dt.year, sort=True):
            files[year_file(year)] = part.reset_index(drop=True)
    factors = (pd.concat(steps, ignore_index=True) if steps else
               pd.DataFrame({"symbol": pd.Series(dtype="object"), "date": pd.Series(dtype="datetime64[ns]"),
                             "factor": pd.Series(dtype="float64")}))
    files[FACTORS_FILE] = factors.astype({"factor": "float64", "symbol": "object"})
    return files


def content_hash(table: pd.DataFrame) -> str:
    """Tablonun içerik özeti (dosya baytlarından bağımsız): değişmediyse dosya yeniden yazılmaz."""
    digest = hashlib.sha256("|".join(f"{c}:{t}" for c, t in table.dtypes.astype(str).items()).encode())
    digest.update(pd.util.hash_pandas_object(table, index=False).to_numpy().tobytes())
    return digest.hexdigest()


def _write_table(path: Path, table: pd.DataFrame) -> None:
    floats = [c for c in table.columns if c not in ("symbol", "date")]
    atomic_write_with(path, lambda temp: table.to_parquet(
        temp, index=False, engine="pyarrow", compression="zstd", compression_level=9,
        use_dictionary=["symbol", "date"], use_byte_stream_split=floats, row_group_size=ROW_GROUP_ROWS))


def read_manifest(pack_dir: str | Path, name: str = MANIFEST) -> dict:
    path = Path(pack_dir) / name
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": VERSION, "files": {}}
    return manifest if isinstance(manifest.get("files"), dict) else {"version": VERSION, "files": {}}


def write(pack_dir: str | Path, prices: dict[str, pd.DataFrame], today: pd.Timestamp,
          spliced: dict[str, str] | None = None) -> tuple[dict, list[str]]:
    """Paketi yazar: (içerik listesi, yazılan dosyalar). İçeriği önceki listedekiyle aynı dosya yazılmaz.

    `spliced`: ikinci kaynakla düzeltilen semboller → düzeltmenin sürümü (G-990); listeye yazılır, program önbelleğini yeniler."""
    pack_dir = Path(pack_dir)
    pack_dir.mkdir(parents=True, exist_ok=True)
    old = read_manifest(pack_dir)["files"]
    entries, written = {}, []
    for name, table in build(prices).items():
        content = content_hash(table)
        if old.get(name, {}).get("content") == content:
            entries[name] = old[name]
            continue
        path = pack_dir / name
        _write_table(path, table)
        data = path.read_bytes()
        entries[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "rows": int(len(table)),
                         "content": content}
        written.append(name)
    manifest = {"version": VERSION, "date": pd.Timestamp(today).strftime("%Y-%m-%d"),
                "symbols": len([s for s, df in prices.items() if not df.empty]), "files": entries,
                "spliced": spliced or {}}
    atomic_write_text(pack_dir / MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True),
                      newline="")
    return manifest, written


def price_years(pack_dir: str | Path) -> list[int]:
    """Pakette fiyat dosyası olan yıllar (sıralı)."""
    names = [Path(n).stem for n in read_manifest(pack_dir)["files"] if n.startswith("fiyat-")]
    return sorted(int(name.removeprefix("fiyat-")) for name in names if name.removeprefix("fiyat-").isdigit())


def is_whole(pack_dir: str | Path) -> bool:
    """Paketin yılları kesintisiz mi, listedeki fiyat dosyaları ve düzeltme çarpanları diskte mi (G-1390)? Eksik yıl
    fiyat geçmişinde sessiz bir boşluk, eksik çarpan bölünme gününde sahte düşüş olurdu."""
    pack_dir, years = Path(pack_dir), price_years(pack_dir)
    names = [year_file(year) for year in years] + [FACTORS_FILE]
    return FACTORS_FILE in read_manifest(pack_dir)["files"] and all((pack_dir / name).is_file() for name in names) \
        and (not years or len(years) == years[-1] - years[0] + 1)


def read_symbol(pack_dir: str | Path, symbol: str, since: int | None = None) -> pd.DataFrame:
    """Paketten tek sembol: düzeltilmiş OHLCV + `raw_close` (tarih indeksli); sembol yoksa boş tablo.

    `since`: sadece bu yıl ve sonrasının dosyaları okunur (G-1081: son günler istenirken 27 yıl dosyasının hepsi
    okunuyordu). Dönen günler bütün okumanın o yıllarıyla son basamağa kadar aynıdır: düzeltme çarpanı adımların
    hepsinden bulunur, her gün kendi çarpanıyla çarpılır."""
    pack_dir = Path(pack_dir)
    names = sorted(n for n in read_manifest(pack_dir)["files"] if n.startswith("fiyat-"))
    if since is not None:
        names = [n for n in names if not Path(n).stem.removeprefix("fiyat-").isdigit()
                 or int(Path(n).stem.removeprefix("fiyat-")) >= since]
    parts = []
    for name in names:
        path = pack_dir / name
        if path.is_file():
            part = parquet_file.read(path, filters=[("symbol", "==", symbol)])
            if not part.empty:
                parts.append(part)
    if not parts:
        return pd.DataFrame({col: pd.Series(dtype="float64") for col in COLUMNS + [RAW_CLOSE]},
                            index=pd.DatetimeIndex([]))
    raw = pd.concat(parts, ignore_index=True).sort_values("date")
    days = pd.DatetimeIndex(raw["date"]).as_unit("ns")
    factors = parquet_file.read(pack_dir / FACTORS_FILE, filters=[("symbol", "==", symbol)])
    steps = pd.Series(factors["factor"].to_numpy(), index=pd.DatetimeIndex(factors["date"]).as_unit("ns")).sort_index()
    factor = steps.reindex(steps.index.union(days)).ffill().bfill().fillna(1.0).reindex(days).to_numpy()
    out = pd.DataFrame(index=days)
    for col in PRICE_COLUMNS:
        out[col] = raw[col].astype("float64").to_numpy() * factor
    out["volume"] = raw["volume"].astype("float64").to_numpy()
    out[RAW_CLOSE] = raw["close"].astype("float64").to_numpy()
    out.index.name = None
    return out


def read_closes(pack_dir: str | Path, symbols) -> pd.DataFrame:
    """Birçok sembolün düzeltilmiş kapanışı tek tabloda (gün × sembol; işlem yoksa boş), G-1500. Yıl dosyaları bir kez okunur:
    600 hissede ~1 sn (sembol sembol okumak dakikalar sürer). Değerler `read_symbol`'ünkiyle aynıdır."""
    pack_dir, wanted = Path(pack_dir), sorted(set(symbols))
    parts = []
    for year in price_years(pack_dir):
        table = parquet_file.read(pack_dir / year_file(year), columns=["symbol", "date", "close"])
        parts.append(table[table["symbol"].isin(wanted)])
    if not parts:
        return pd.DataFrame(index=pd.DatetimeIndex([]))
    wide = pd.concat(parts, ignore_index=True).pivot(index="date", columns="symbol", values="close").astype("float64")
    wide.index, wide.columns.name = pd.DatetimeIndex(wide.index).as_unit("ns"), None
    wide.index.name = None
    steps = parquet_file.read(pack_dir / FACTORS_FILE)
    days = wide.index.to_numpy()
    for symbol, own in steps[steps["symbol"].isin(wide.columns)].sort_values("date").groupby("symbol"):
        at = pd.DatetimeIndex(own["date"]).as_unit("ns").to_numpy().searchsorted(days, side="right") - 1
        wide[symbol] = wide[symbol].to_numpy() * own["factor"].to_numpy()[at.clip(min=0)]
    return wide
