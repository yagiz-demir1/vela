"""Seçili sembolde strateji karşılaştırması (07.12): Karşılaştır… → stratejiler ve al-tut yan yana, Sonuç sekmesinde.

Pencere açılınca editördeki kod ve ilk iki hazır strateji seçili gelir (üç strateji). Kod ayrı süreçte çalışır.
"""

from test_strateji_paneli import RESULT_TIMEOUT, run_test


def run_compare(app):
    app.reveal("#strateji-karsilastir")
    app.page.click("#strateji-karsilastir")
    app.page.wait_for_selector("#karsilastir-secenekleri input:checked")
    assert "grafikteki sembolde" in app.page.inner_text("#karsilastir-not")
    app.page.click("#karsilastir-tamam")
    app._wait("() => document.getElementById('strateji-karsilastir').disabled === false"
              " && document.getElementById('strateji-durum').dataset.durum !== 'calisiyor'",
              None, RESULT_TIMEOUT, "Karşılaştırma bitmedi")


def test_compare_shows_strategies_and_buy_and_hold_side_by_side(app):
    app.open()
    assert app.page.evaluate("() => !document.getElementById('strateji-karsilastir').hidden")
    run_compare(app)
    assert "karşılaştırıldı" in app.page.inner_text("#strateji-durum")
    assert app.page.is_visible("#alt-sonuc")  # sonuç sekmesine geçer
    head = app.page.inner_text("#strateji-metrikler thead")
    for column in ("Getiri", "Sharpe", "Düşüş", "İşlem", "Sonuç"):
        assert column in head
    assert "THYAO.IS" in app.page.inner_text("#strateji-metrikler caption")
    assert app.page.locator("#strateji-metrikler tbody tr").count() == 4  # 3 strateji + al-tut
    assert app.page.locator("#strateji-metrikler tr.karsilastirma-altut").count() == 1
    verdicts = app.page.locator("#strateji-metrikler tr.karsilastirma-strateji td:nth-child(2)").all_inner_texts()
    assert len(verdicts) == 3 and all(text in ("✓ Geçti", "✗ Elendi") for text in verdicts)
    app.page.wait_for_selector("#sermaye-grafigi canvas")
    assert "Al-tut'u geçen" in app.page.inner_text("#strateji-ozet")
    # Sonra tek test: tablo ve özet yine tek stratejinin
    run_test(app)
    assert "Yıllık getiri" in app.page.inner_text("#strateji-metrikler")
    assert app.page.locator("#strateji-metrikler caption").count() == 0
    assert app.problems == []


def test_compare_button_is_hidden_where_it_does_not_apply(app):
    app.open()
    app.strategy_tab("toplu")
    assert not app.page.evaluate("() => !document.getElementById('strateji-karsilastir').hidden")
    app.strategy_tab("kod")
    assert app.page.evaluate("() => !document.getElementById('strateji-karsilastir').hidden")


def test_final_look_count_includes_compared_strategies(app):
    """G-912: finalde karşılaştırılan üç strateji üç bakıştır; uyarıdaki sayı hemen yenilenir."""
    app.open()
    app.reveal("#strateji-donem")
    app.page.select_option("#strateji-donem", "final")
    app.page.wait_for_selector("#final-bakis", state="visible")
    before = int(app.page.text_content("#final-bakis").split("şimdiye kadar ")[1].split(" kez")[0])
    run_compare(app)
    app._wait("(n) => document.getElementById('final-bakis').textContent.includes(`şimdiye kadar ${n} kez`)",
              before + 3, 20_000, "Karşılaştırmadan sonra sayı 3 artmadı")


def test_weekly_strategy_is_marked_among_daily_ones(app):
    """G-1774: haftalık kod günlük hazır stratejilerin yanında kendi mumuyla ölçülür; tabloda hangisi olduğu yazar."""
    app.open()
    app.reveal("#strateji-mum")
    app.page.select_option("#strateji-mum", "1w")
    run_compare(app)
    names = app.page.locator("#strateji-metrikler tr.karsilastirma-strateji td:first-child").all_inner_texts()
    assert len(names) == 3 and sum("haftalık" in name for name in names) == 1
    assert app.problems == []
