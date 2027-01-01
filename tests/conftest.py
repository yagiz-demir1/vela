"""Bütün testler için ortak ayarlar.

Arayüz her çalıştırmada denemeyi bir veritabanına yazar (G-039); testler depodaki
results/sonuclar.sqlite dosyasına yazmasın diye varsayılan yol geçici klasöre çevrilir.
"""

import os

# Testler çekirdeklere bölünür (`-n auto`); matris çarpımı da her süreçte bütün çekirdekleri isterse birbirini bekletir
# (kalibrasyon 25 sn yerine 4 sn, G-2190). numpy yüklenmeden önce ayarlanmalı.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import pytest  # noqa: E402

from helpers import parse_test_part, temporary_paths, part_of_tests  # noqa: E402


def pytest_collection_modifyitems(config, items):
    """12.12: `VELA_TEST_PARCASI="1/3"` verilirse sadece o parçanın testleri çalışır (GitHub'da testler birkaç
    makineye bölünür, `.github/workflows/test.yml`). Ayar yoksa bütün testler çalışır."""
    try:
        chosen = parse_test_part(os.environ.get("VELA_TEST_PARCASI", ""))
    except ValueError as error:
        raise pytest.UsageError(str(error)) from None
    if chosen is None:
        return
    keep = set(part_of_tests([item.nodeid for item in items], *chosen))
    config.hook.pytest_deselected(items=[item for item in items if item.nodeid not in keep])
    items[:] = [item for item in items if item.nodeid in keep]


@pytest.fixture(autouse=True)
def temporary_results_db(tmp_path, monkeypatch):
    """Programın dosya ayarlarını (deneme veritabanı, önbellek, listeler…) testin geçici klasörüne çevirir.

    Yolların listesi ve nedenleri `helpers.temporary_paths`'tadır.
    """
    paths = temporary_paths(tmp_path)
    for name, value in paths.items():
        monkeypatch.setenv(name, value)
    (tmp_path / "empty_rates").mkdir(exist_ok=True)
    (tmp_path / "test_cache").mkdir(exist_ok=True)
    # G-045: testlerdeki kısa sahte veride sabit final sınırı (2024-11-29) yerine kayan 2 yıl kullanılır.
    monkeypatch.setenv("VELA_HOLDOUT_START", "")
    # G-098: testler gerçek Gemini anahtarlarını görmez (ortam değişkeni ya da depodaki anahtarlar.env).
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_UCRETLI_API_KEY", raising=False)
    return tmp_path / "test_sonuclar.sqlite"


def _no_internet(*args, **kwargs):
    raise RuntimeError(
        "Testler internete çıkmaz: sahte bir kaynak (source=...) verin ya da indirme fonksiyonunu monkeypatch ile değiştirin."
    )


@pytest.fixture(autouse=True)
def fresh_yahoo_limit(monkeypatch):
    """Yahoo istek sınırının beklemesi bir testten diğerine taşınmaz (G-915)."""
    from vela.data import yahoo_errors

    monkeypatch.setattr(yahoo_errors, "gate", yahoo_errors.LimitGate())


@pytest.fixture(autouse=True)
def program_not_closing():
    """Program kapanışını deneyen test sonrakilerin toplu indirmesini durdurmaz (G-1393)."""
    from vela.data import closing

    closing.reset()
    yield
    closing.reset()


@pytest.fixture(autouse=True)
def no_real_account_project(monkeypatch):
    """Testler gerçek Supabase projesine gidemez (G-981); hesap testleri sahte sunucunun adresini kendileri verir."""
    monkeypatch.setattr("vela.sync.account.PROJECT_URL", "")
    monkeypatch.setattr("vela.sync.account.PUBLISHABLE_KEY", "")


@pytest.fixture(autouse=True)
def turkish_launcher(monkeypatch):
    """G-1356: program yazıları varsayılan olarak İngilizce; eski testler Türkçe metni denetler. Dili deneyen testler
    (tests/test_varsayilan_dil.py) kendi dilini seçer."""
    monkeypatch.setattr("vela.web.launcher_language._current", "tr")


@pytest.fixture(autouse=True)
def block_internet_downloads(monkeypatch):
    """Testlerde gerçek fiyat indirmesi yapılamaz (Claude, 2026-11-29).

    G-053'ün bir testi farkında olmadan yfinance'e gidiyordu: yavaş, ağ durumuna bağlı ve sonucu belirsiz.
    Gerçek indirme yolunu test eden test, fonksiyonu kendi içinde monkeypatch ile yeniden değiştirebilir.
    """
    monkeypatch.setattr("vela.data.loader._fetch_yfinance", _no_internet)
    monkeypatch.setattr("vela.data.binance._get", _no_internet)  # G-1471
    monkeypatch.setattr("vela.data.index_weights._fetch", _no_internet)  # G-1621
    monkeypatch.setattr("vela.data.daily_recent.download", _no_internet)  # G-2231
    try:
        import yfinance
    except ImportError:
        return
    monkeypatch.setattr(yfinance, "download", _no_internet)
    # 08.12: yfinance.Ticker da kapalı. BIST finansalları testi (piyasa oranları) farkında olmadan Yahoo'ya gidiyordu.
    monkeypatch.setattr(yfinance, "Ticker", _no_internet)
