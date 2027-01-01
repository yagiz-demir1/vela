"""Risk penceresi: zarar kes, işlem başına risk ve azami düşüş seçilir; sonuçta özet satırı görünür."""

from test_strateji_paneli import run_test


def choose_risk(app, stop_kind="atr", stop="2", risk="1", drawdown="10"):
    app.reveal("#risk-ayarlari")
    app.page.click("#risk-ayarlari")
    app.page.select_option("#risk-zarar-turu", stop_kind)
    app.page.fill("#risk-zarar-deger", stop)
    app.page.fill("#risk-yuzde", risk)
    app.page.fill("#risk-dusus", drawdown)
    app.page.click("#risk-tamam")


def test_risk_rules_are_sent_and_summarised(app):
    app.open()
    assert app.page.inner_text("#risk-ayarlari").strip() == "🛡 Risk"
    choose_risk(app)
    assert not app.page.is_visible("#risk-penceresi")
    assert "✓" in app.page.inner_text("#risk-ayarlari")
    assert "2 ATR" in app.page.get_attribute("#risk-ayarlari", "title")
    assert app.page.inner_text("#test-ayarlari").endswith("· risk ▾")  # 10.12: menü düğmesinin özeti
    run_test(app)
    summary = app.page.inner_text("#strateji-ozet")
    assert "risk %1" in summary and "zarar kes 2 ATR" in summary  # başlıkta hangi kuralla test edildiği
    for label in ("Zarar kesle çıkış", "Ort. boyut", "Kurallarsız getiri"):
        assert label in summary
    assert "kapanışla kontrol" in app.page.inner_text("#strateji-notlar")
    # Seçim saklanır: sayfa yenilenince düğme aynı
    app.page.reload()
    app.page.wait_for_selector("#risk-ayarlari", state="attached")  # 10.12: Test ayarları menüsünde
    assert "2 ATR" in app.page.get_attribute("#risk-ayarlari", "title")
    assert app.problems == []


def test_risk_without_stop_is_refused_and_rules_can_be_cleared(app):
    app.open()
    app.reveal("#risk-ayarlari")
    app.page.click("#risk-ayarlari")
    app.page.fill("#risk-yuzde", "1")
    app.page.click("#risk-tamam")
    assert app.page.is_visible("#risk-penceresi")
    assert "zarar kes" in app.page.inner_text("#risk-hata")
    app.page.click("#risk-temizle")  # G-1172: kuralları kaldırır ve pencereyi kapatır ("Tamam" gerekmez)
    assert not app.page.is_visible("#risk-penceresi")
    assert app.page.inner_text("#risk-ayarlari").strip() == "🛡 Risk"
    run_test(app)
    assert "Zarar kesle çıkış" not in app.page.inner_text("#strateji-ozet")


def test_intraday_orders_are_chosen_and_reported(app):  # G-1412
    app.open()
    app.reveal("#risk-ayarlari")
    app.page.click("#risk-ayarlari")
    assert app.page.is_disabled("#risk-zarar-zamani") and app.page.is_disabled("#risk-limit-gun")
    app.page.select_option("#risk-zarar-turu", "pct")
    app.page.fill("#risk-zarar-deger", "3")
    assert app.page.input_value("#risk-zarar-zamani") == "close"  # eski davranış: günlük kapanışta
    app.page.fill("#risk-kar", "4")
    assert app.page.input_value("#risk-zarar-zamani") == "intraday" and app.page.is_disabled("#risk-zarar-zamani")
    app.page.fill("#risk-limit", "90")
    app.page.click("#risk-tamam")
    assert "Limitli giriş yüzdesi" in app.page.inner_text("#risk-hata")
    app.page.fill("#risk-limit", "0.5")
    app.page.click("#risk-tamam")
    title = app.page.get_attribute("#risk-ayarlari", "title")
    assert "gün içi zarar kes %3 · kâr al %4 · limitli giriş %0.5" in title
    run_test(app)
    summary = app.page.inner_text("#strateji-ozet")
    for label in ("Dolan limit emri", "Sırası bilinmeyen gün", "Kurallarsız getiri"):
        assert label in summary
    assert "gün içinde gerçekleşti" in app.page.inner_text("#strateji-notlar")
    app.page.click("#sekme-sonuc")
    table = app.page.inner_text("#islem-tablosu")
    assert "Çıkış nedeni" in table and "· limit" in table and ("Kâr al" in table or "Zarar kes" in table)
    app.page.reload()
    app.page.wait_for_selector("#risk-ayarlari", state="attached")
    assert "kâr al %4" in app.page.get_attribute("#risk-ayarlari", "title")
    assert app.problems == []
