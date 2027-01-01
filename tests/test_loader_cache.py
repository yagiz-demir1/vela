"""Varlık başına artımlı fiyat önbelleği testleri (G-046)."""

import pandas as pd
import pytest

from vela.data.loader import load_prices


class CallCounterSource:
    """Çağrıları kaydeden sahte kaynak; yfinance gibi bitiş gününü dahil etmez."""

    def __init__(self, df: pd.DataFrame):
        self.df = df
        self.calls = []

    def __call__(self, ticker: str, start: str, end: str) -> pd.DataFrame:
        self.calls.append((start, end))
        return self.df.loc[(self.df.index >= pd.Timestamp(start)) & (self.df.index < pd.Timestamp(end))]


@pytest.fixture
def sample_df():
    """2024-01-01 – 2024-04-30 iş günleri; kapanış her gün 1 artar (tarihleri ayırt etmek için)."""
    dates = pd.bdate_range("2024-01-01", "2024-04-30")
    close = [100.0 + i for i in range(len(dates))]
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1000}, index=dates)


def _expected(df, start, end):
    """Kaynağın [start, end) aralığındaki günleri."""
    return df.loc[(df.index >= pd.Timestamp(start)) & (df.index < pd.Timestamp(end))]


def test_incremental_cache_behavior(tmp_path, sample_df):
    """Görevdeki sıra: 1 çağrı, 0 çağrı, sadece eksik son kısım için 1 çağrı, alt aralıkta 0 çağrı."""
    cache_dir = str(tmp_path / "cache")
    source = CallCounterSource(sample_df)

    res1 = load_prices("TEST", "2024-01-01", "2024-03-01", source=source, cache_dir=cache_dir)
    assert source.calls == [("2024-01-01", "2024-03-01")]
    assert list(res1.index) == list(_expected(sample_df, "2024-01-01", "2024-03-01").index)

    load_prices("TEST", "2024-01-01", "2024-03-01", source=source, cache_dir=cache_dir)
    assert len(source.calls) == 1

    res3 = load_prices("TEST", "2024-01-01", "2024-04-01", source=source, cache_dir=cache_dir)
    # Eksik son kısım + ölçek kontrolü için önbellekteki son gün (29 Şubat) yeniden indirilir.
    assert source.calls[1] == ("2024-02-29", "2024-04-01")
    assert list(res3["close"]) == list(_expected(sample_df, "2024-01-01", "2024-04-01")["close"])

    res4 = load_prices("TEST", "2024-02-01", "2024-03-01", source=source, cache_dir=cache_dir)
    assert len(source.calls) == 2
    assert list(res4.index) == list(_expected(sample_df, "2024-02-01", "2024-03-01").index)


def test_earlier_start_downloads_only_missing_head(tmp_path, sample_df):
    """Önbellekten önceki tarih istenince sadece eksik baş kısım indirilir."""
    cache_dir = str(tmp_path / "cache")
    source = CallCounterSource(sample_df)
    load_prices("TEST", "2024-02-01", "2024-03-01", source=source, cache_dir=cache_dir)
    res = load_prices("TEST", "2024-01-01", "2024-03-01", source=source, cache_dir=cache_dir)
    # Eksik baş kısım + ölçek kontrolü için önbellekteki ilk gün (1 Şubat; bitiş hariç → 2 Şubat).
    assert source.calls[1] == ("2024-01-01", "2024-02-02")
    assert list(res["close"]) == list(_expected(sample_df, "2024-01-01", "2024-03-01")["close"])


def test_weekend_end_date_does_not_trigger_download(tmp_path, sample_df):
    """Bitiş hafta sonuna denk gelse de aynı istek ikinci kez kaynağı çağırmaz (istenen aralık kaydedilir)."""
    cache_dir = str(tmp_path / "cache")
    source = CallCounterSource(sample_df)
    load_prices("TEST", "2024-01-01", "2024-03-03", source=source, cache_dir=cache_dir)  # 3 Mart Pazar
    load_prices("TEST", "2024-01-01", "2024-03-03", source=source, cache_dir=cache_dir)
    assert len(source.calls) == 1


def test_one_file_per_ticker(tmp_path, sample_df):
    """Farklı tarih aralıkları aynı varlık için tek önbellek dosyası kullanır."""
    cache_dir = tmp_path / "cache"
    source = CallCounterSource(sample_df)
    load_prices("TEST", "2024-01-01", "2024-02-01", source=source, cache_dir=str(cache_dir))
    load_prices("TEST", "2024-01-01", "2024-04-01", source=source, cache_dir=str(cache_dir))
    assert sorted(p.name for p in cache_dir.iterdir()) == ["TEST.csv", "TEST.json"]


def test_cached_prices_equal_source_prices_exactly(tmp_path):
    """Önbellekten okunan fiyatlar kaynaktan ilk gelenlerle birebir aynıdır (son basamak dahil, G-049)."""
    import numpy as np

    dates = pd.bdate_range("2020-01-01", "2020-12-31")
    close = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.01, len(dates)))), index=dates)

    def source(ticker, start, end):
        return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1000})

    first = load_prices("X", "2020-01-01", "2021-01-01", source=source, cache_dir=str(tmp_path))
    second = load_prices("X", "2020-01-01", "2021-01-01", source=source, cache_dir=str(tmp_path))
    assert (first["close"].to_numpy() == second["close"].to_numpy()).all()


def test_cache_file_is_read_once_per_process_and_reread_after_change(tmp_path, monkeypatch):
    """Aynı önbellek dosyası tekrar okunmaz; dosya değişince yeniden okunur; dönen veri kopyadır."""
    import numpy as np

    from vela.data import loader

    dates = pd.bdate_range("2020-01-01", "2021-12-31")
    close = pd.Series(np.linspace(100, 200, len(dates)), index=dates)

    def source(ticker, start, end):
        mask = (close.index >= pd.Timestamp(start)) & (close.index < pd.Timestamp(end))
        part = close[mask]
        return pd.DataFrame({"open": part, "high": part, "low": part, "close": part, "volume": 1000})

    reads = []
    # G-1081: önbellek dosyasını diskten okuyan tek işlev sayılır. Önce `pd.read_csv` sayılıyordu: dosya artık Arrow ile
    # okunuyor, ayrıca sembol kataloğunun okunması da sayıya giriyordu (test tek başına çalışınca düşüyordu).
    real_parse = loader._parse_cache_csv
    monkeypatch.setattr(loader, "_parse_cache_csv", lambda path: reads.append(path) or real_parse(path))

    load_prices("Y", "2020-01-01", "2021-01-01", source=source, cache_dir=str(tmp_path))  # kaynaktan, dosya yazılır
    first = load_prices("Y", "2020-01-01", "2021-01-01", source=source, cache_dir=str(tmp_path))
    first["close"] = -1.0  # dönen veriyi değiştirmek sonraki çağrıyı etkilemez
    second = load_prices("Y", "2020-01-01", "2021-01-01", source=source, cache_dir=str(tmp_path))
    assert len(reads) == 1
    assert (second["close"] > 0).all()

    extended = load_prices("Y", "2020-01-01", "2021-07-01", source=source, cache_dir=str(tmp_path))  # dosya büyür
    again = load_prices("Y", "2020-01-01", "2021-07-01", source=source, cache_dir=str(tmp_path))
    assert len(reads) == 2  # büyütme çağrısı bellekteki eski hâli kullandı; büyüyen dosya bir kez yeniden okundu
    assert again.index.max() == extended.index.max() >= pd.Timestamp("2021-06-30")


# --- Düzeltilmiş fiyatlarda dikiş hatası (Claude, 2026-11-29) ---
# yfinance auto_adjust=True geçmiş fiyatları her yeni temettü ve bölünmede yeniden ölçekler. Önbellekteki
# eski parça eski ölçekte, yeni indirilen parça yeni ölçekte kalırsa birleşme gününde sahte bir fiyat
# sıçraması oluşur (2'ye 1 bölünmede −%50). Yükleyici bu durumda bütün aralığı yeniden indirmelidir.


class SwitchableSource(CallCounterSource):
    """İlk indirmeden sonra veri sağlayıcının geçmişi yeniden ölçeklediği (temettü/bölünme) sahte kaynak."""

    def rescale_before(self, day: str, factor: float):
        df = self.df.copy()
        mask = df.index < pd.Timestamp(day)
        for col in ("open", "high", "low", "close"):
            df.loc[mask, col] = df.loc[mask, col] * factor
        self.df = df


def test_split_after_cache_triggers_full_redownload(tmp_path, sample_df):
    """Önbellekten sonra 2'ye 1 bölünme: sonuç kaynağın yeni (tutarlı) serisiyle aynı, dikişte sıçrama yok."""
    cache_dir = str(tmp_path / "cache")
    source = SwitchableSource(sample_df)
    load_prices("TEST", "2024-01-01", "2024-03-01", source=source, cache_dir=cache_dir)

    source.rescale_before("2024-03-15", 0.5)  # bölünme yeni dönemde; geçmiş yarıya iner
    res = load_prices("TEST", "2024-01-01", "2024-04-01", source=source, cache_dir=cache_dir)

    expected = _expected(source.df, "2024-01-01", "2024-04-01")
    assert list(res["close"]) == list(expected["close"])
    seam = res["close"].loc["2024-03-01"] / res["close"].loc["2024-02-29"] - 1
    assert abs(seam) < 0.02  # birleşme gününde sahte −%50 yok
    assert source.calls[-1] == ("2024-01-01", "2024-04-01")  # bütün aralık yeniden indirildi

    # Sonraki istekler yeni (tutarlı) önbellekten gelir.
    again = load_prices("TEST", "2024-01-01", "2024-04-01", source=source, cache_dir=cache_dir)
    assert list(again["close"]) == list(expected["close"])


def test_dividend_before_head_fetch_triggers_full_redownload(tmp_path, sample_df):
    """Önbellekten önceki tarih istendiğinde de ölçek değiştiyse bütün aralık yeniden indirilir."""
    cache_dir = str(tmp_path / "cache")
    source = SwitchableSource(sample_df)
    load_prices("TEST", "2024-02-01", "2024-03-01", source=source, cache_dir=cache_dir)

    source.rescale_before("2024-04-10", 0.98)  # temettü: önceki bütün fiyatlar %2 düşer
    res = load_prices("TEST", "2024-01-01", "2024-03-01", source=source, cache_dir=cache_dir)

    expected = _expected(source.df, "2024-01-01", "2024-03-01")
    assert list(res["close"]) == list(expected["close"])
    assert source.calls[-1] == ("2024-01-01", "2024-03-01")


def test_unchanged_history_does_not_redownload_everything(tmp_path, sample_df):
    """Ölçek değişmediyse sadece eksik kısım (ve doğrulama için önbellekteki son gün) indirilir."""
    cache_dir = str(tmp_path / "cache")
    source = SwitchableSource(sample_df)
    load_prices("TEST", "2024-01-01", "2024-03-01", source=source, cache_dir=cache_dir)
    load_prices("TEST", "2024-01-01", "2024-04-01", source=source, cache_dir=cache_dir)
    assert len(source.calls) == 2
    assert source.calls[1][1] == "2024-04-01"
    assert pd.Timestamp(source.calls[1][0]) >= pd.Timestamp("2024-02-20")


def test_forget_latest_day_refetches_only_the_tail(tmp_path, sample_df):
    """Ayarlar → Şimdi güncelle (10.12): aynı gün ikinci istek kaynağa gitmez; unutulunca son gün ve sonrası gider."""
    from vela.data.loader import forget_latest_day

    cache_dir = str(tmp_path / "cache")
    source = CallCounterSource(sample_df)
    load_prices("TEST", "2024-01-01", "2024-03-01", source=source, cache_dir=cache_dir)
    load_prices("TEST", "2024-01-01", "2024-03-01", source=source, cache_dir=cache_dir)
    assert len(source.calls) == 1  # önbellek aralığı kapsıyor
    assert forget_latest_day("TEST", cache_dir=cache_dir) is True
    res = load_prices("TEST", "2024-01-01", "2024-03-01", source=source, cache_dir=cache_dir)
    assert source.calls[1] == ("2024-02-29", "2024-03-01")  # sadece son geçerli gün yeniden
    pd.testing.assert_frame_equal(res, _expected(sample_df, "2024-01-01", "2024-03-01"), check_freq=False,
                                  check_dtype=False)
    assert forget_latest_day("YOK", cache_dir=cache_dir) is False  # önbellekte olmayan sembol
