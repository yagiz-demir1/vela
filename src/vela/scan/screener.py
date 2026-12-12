"""Bütün sembollerde koşul arama ve tarayıcı mantığı (G-068)."""

import pandas as pd
from vela.data.store import read_prices
from vela.indicators.formula import evaluate, parse_formula


# Ek sütunlar sadece son değeri gösterir: son 1000 mumla hesaplanır (G-603: 69 koşullu puan uzun geçmişte yavaş).
# 200 günlük ortalama ve 500 günlük ortalamalı puan koşulu için yeter; üstel ortalamalar 1000 mumda yakınsar.
COLUMN_BARS = 1000


class _NotBoolean(Exception):
    """Koşul formülü mantıksal sonuç vermedi (bütün taramayı durdurur)."""


def scan(symbols, condition, columns=None, asof=None, timeframe="1d", root=None, prepare=None) -> pd.DataFrame:
    """Seçilen sembollerde verilen koşulu ve ek sütunları hesaplar.

    Her sembol için depodan asof gününe kadar (dahil) veri okunur. Koşul son mumda doğruysa
    sembol sonuç tablosuna eklenir. Formülü veya verisi hatalı olanlar `attrs['errors']` içine kaydedilir.
    `prepare(sembol, tablo)`: okunan tabloya sütun ekler (G-285: finansal oranlar, `fk() < 10`).
    """
    results = []
    errors = {}

    # read_prices [start, end) aralığını okuduğu için asof dahil olması için +1 gün
    end_date = None
    if asof:
        end_date = (pd.Timestamp(asof) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")

    try:
        parsed_condition = parse_formula(condition)
        parsed_cols = {}
        if columns:
            for name, form_text in columns.items():
                parsed_cols[name] = parse_formula(form_text)
    except ValueError as e:
        # Ana formüllerden biri bile ayrıştırılamazsa bütün tarama iptal olur.
        raise ValueError(f"Formül ayrıştırma hatası: {e}") from e

    for symbol in sorted(symbols):
        try:
            df = read_prices(symbol, end=end_date, timeframe=timeframe, root=root)
            if df.empty:
                errors[symbol] = "Veri bulunamadı"
                continue
            if prepare is not None:
                df = prepare(symbol, df)
            df.attrs.update(symbol=symbol, timeframe=timeframe)  # G-601: endeksli göstergeler hangi hisse olduğunu bilsin

            # Koşulu değerlendir
            cond_series = evaluate(parsed_condition, df)
            if cond_series.dtype != bool:
                # Koşul formülü mantıksal olmalı ("close + 1" sembol hatası değil, formül hatası: tarama durur).
                raise _NotBoolean(f"Koşul mantıksal (doğru/yanlış) olmalı: {condition}")
            if cond_series.empty or not bool(cond_series.iloc[-1]):
                continue

            # Satır verilerini topla
            row = {
                "symbol": symbol,
                "date": df.index[-1].strftime("%Y-%m-%d"),
                "close": float(df["close"].iloc[-1])
            }

            # Ek sütunları hesapla; biri hesaplanamazsa boş kalır, koşulu sağlayan satır düşmez (G-603)
            recent = df.iloc[-COLUMN_BARS:]
            recent.attrs.update(df.attrs)
            for name, p_formula in parsed_cols.items():
                try:
                    col_series = evaluate(p_formula, recent)
                except Exception:  # noqa: BLE001 - sütun hatası satırı silmesin
                    row[name] = None
                    continue
                if col_series.empty:
                    row[name] = None
                else:
                    val = col_series.iloc[-1]
                    # Numpy tiplerini Python tiplerine çevir (JSON ve serileştirme uyumu için)
                    if hasattr(val, "item"):
                        val = val.item()
                    row[name] = val

            results.append(row)

        except _NotBoolean as e:
            raise ValueError(str(e)) from None
        except Exception as e:  # bir sembolün verisi ya da hesabı diğerlerini durdurmasın (görev tanımı)
            errors[symbol] = str(e)

    res_df = pd.DataFrame(results)
    if res_df.empty:
        # Boş tabloda bile beklenen sütunlar olsun
        cols = ["symbol", "date", "close"] + list(parsed_cols.keys())
        res_df = pd.DataFrame(columns=cols)

    res_df = res_df.sort_values("symbol").reset_index(drop=True)
    res_df.attrs["errors"] = errors  # sıralamadan sonra: attrs her işlemde korunmayabilir
    return res_df
