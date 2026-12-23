"""G-1084 (7. hız turu, 5. parça): finansal oran sütunları mum tablosuna tek seferde eklenir.

Ölçüm (23.12.2026): liste okuyan her istekte (puan sıralaması, faktör testi, değerleme taraması, puan geçmiş testi)
sembol başına `fundamentals_pit.attach` 17 oran sütununu tabloya tek tek yazıyordu: 25 yıllık günlük tabloda 4,7 ms;
tek seferde 0,6 ms. 90 hisseli listede okumanın 1,5 sn'sinin 0,4 sn'si buydu.

Ölçülenler:

1. Sonuç eski yolla (tablonun kopyası + sütun sütun yazma) son basamağa kadar aynı: değerler, sütun sırası, indeks,
   tipler, tablo notları (`attrs`); verilen tablo değişmez ve sonuçtan bağımsızdır.
2. Oran sütunları tabloya tek tek yazılmaz (0 yazma; önce 17).
3. Tabloda oran sütunu zaten varsa eski yoldaki gibi yerinde güncellenir; hisse olmayan ya da kaydı olmayan
   sembolde tablo olduğu gibi döner.
4. Uygulama üzerinden: puan sıralamasının cevabı eski yolla aynı.

Eski yol bu dosyada referans olarak durur (`reference_with_ratios`: G-1084 öncesi `attach` içindeki döngü).
"""

import numpy as np
import pandas as pd
import pytest

from tests.test_factor_api import OWN, SCORED, fundamentals, make, prices  # noqa: F401 (make: pytest fixture)
from vela.data import fundamentals_pit as pit

SYMBOL = "GARAN.IS"


def reference_with_ratios(daily: pd.DataFrame, ratios: pd.DataFrame) -> pd.DataFrame:
    """G-1084 öncesi: tablonun kopyasına oran sütunları tek tek yazılır."""
    daily = daily.copy()
    for column in pit.COLUMNS:
        daily[column] = ratios[column].to_numpy()
    return daily


def daily_table() -> pd.DataFrame:
    table = prices(SYMBOL, None, None)
    table.attrs["veri_uyarilari"] = ["örnek uyarı"]
    return table


def attach(daily: pd.DataFrame, cache_dir, symbol: str = SYMBOL, is_stock: bool = True) -> pd.DataFrame:
    """Uygulamanın okuması gibi: finansal veri istenmiş sayılır (kayıt yoksa kaynaktan gelir)."""
    return pit.run_with(True, lambda: pit.attach(symbol, daily, is_stock, cache_dir=cache_dir, source=fundamentals)[0])


def old_attach(daily: pd.DataFrame, cache_dir, monkeypatch) -> pd.DataFrame:
    with monkeypatch.context() as patch:
        patch.setattr(pit, "_with_ratios", reference_with_ratios)
        return attach(daily, cache_dir)


def variants() -> dict[str, pd.DataFrame]:
    table = daily_table()
    doubled = pd.concat([table.iloc[:300], table.iloc[250:]])  # aynı gün iki kez
    plain = prices(SYMBOL, None, None)  # tablo notu yok
    return {
        "olagan": table,
        "notsuz": plain,
        "sutun sirasi ve ek sutun": table[["close", "raw_close", "volume", "open", "high", "low"]].assign(ek=1),
        "tam sayi hacim": table.astype({"volume": "int64"}),
        "tekrarli gun": doubled,
        "sirasiz": table.iloc[::-1],
        "kisa": table.iloc[-5:],
        "ham kapanis yok": table.drop(columns="raw_close"),
        "saat dilimli": table.tz_localize("Europe/Istanbul"),
    }


# ---------- 1. Sonuç aynı ----------

@pytest.mark.parametrize("name", list(variants()))
def test_attached_table_equals_the_old_column_by_column_table(name, tmp_path, monkeypatch):
    daily = variants()[name]
    before = daily.copy()
    new, old = attach(daily, tmp_path), old_attach(daily, tmp_path, monkeypatch)
    pd.testing.assert_frame_equal(new, old, check_exact=True)
    assert list(new.columns) == [*daily.columns, *pit.COLUMNS] and new.index.equals(daily.index)
    assert new.attrs == old.attrs == daily.attrs
    assert name != "olagan" or new[pit.COLUMNS].notna().to_numpy().sum() > 1000  # karşılaştırma boş değil
    pd.testing.assert_frame_equal(daily, before, check_exact=True)  # verilen tablo değişmedi
    assert list(daily.columns) == list(before.columns)


def test_attached_table_is_independent_of_the_given_table(tmp_path):
    daily = daily_table()
    result = attach(daily, tmp_path)
    result.iloc[0, result.columns.get_loc("close")] = -1.0
    result.attrs["veri_uyarilari"].append("sonradan")
    assert daily["close"].iloc[0] > 0 and daily.attrs["veri_uyarilari"] == ["örnek uyarı"]
    daily.iloc[1, daily.columns.get_loc("close")] = -2.0
    assert result["close"].iloc[1] > 0


# ---------- 2. Yapılan iş ----------

def column_writes(run) -> int:
    """`run` çalışırken tabloya tek tek yazılan oran sütunu sayısı."""
    written = []
    real = pd.DataFrame.__setitem__

    def counting(self, key, value):
        if isinstance(key, str) and key in pit.COLUMNS:
            written.append(key)
        return real(self, key, value)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pd.DataFrame, "__setitem__", counting)
        run()
    return len(written)


def test_ratio_columns_are_not_written_one_by_one(tmp_path, monkeypatch):
    daily = daily_table()
    attach(daily, tmp_path)  # kayıt önbelleğe girsin
    assert column_writes(lambda: attach(daily, tmp_path)) == 0
    assert column_writes(lambda: old_attach(daily, tmp_path, monkeypatch)) == len(pit.COLUMNS) == 17  # önce


# ---------- 3. Sınır durumları ----------

def test_existing_ratio_columns_are_updated_in_place_as_before(tmp_path, monkeypatch):
    daily = daily_table()
    daily.insert(2, "fin_roe", 0.0)  # eski bir oran sütunu, ortada
    daily["fin_net_marj"] = np.nan
    new, old = attach(daily, tmp_path), old_attach(daily, tmp_path, monkeypatch)
    pd.testing.assert_frame_equal(new, old, check_exact=True)
    assert list(new.columns)[2] == "fin_roe" and (new["fin_roe"].dropna() != 0.0).any()
    assert new["fin_net_marj"].notna().any() and sorted(new.columns) == sorted({*daily.columns, *pit.COLUMNS})
    assert (daily["fin_roe"] == 0.0).all() and daily["fin_net_marj"].isna().all()  # verilen tablo değişmedi


def test_table_is_returned_as_it_is_without_a_stock_or_records(tmp_path):
    daily = daily_table()
    assert attach(daily, tmp_path, is_stock=False) is daily
    nothing = pit.run_with(True, lambda: pit.attach("YOK.IS", daily, True, cache_dir=tmp_path,
                                                    source=lambda symbol, first: ({}, []))[0])
    assert nothing is daily and not set(pit.COLUMNS) & set(daily.columns)
    empty = daily.iloc[:0]
    assert attach(empty, tmp_path) is empty


# ---------- 4. Uygulama üzerinden ----------

def test_score_ranking_answer_is_the_same_as_with_the_old_path(make, monkeypatch):  # noqa: F811
    client, _ = make({"Altılı": SCORED})
    new = client.post("/api/factor/score", json={"universe": "Altılı"}, headers=OWN).json()
    monkeypatch.setattr(pit, "_with_ratios", reference_with_ratios)
    old = client.post("/api/factor/score", json={"universe": "Altılı"}, headers=OWN).json()
    assert len(new["rows"]) >= 5 and new == old
