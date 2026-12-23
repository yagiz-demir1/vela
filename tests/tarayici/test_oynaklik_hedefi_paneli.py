"""Risk penceresinde oynaklık hedefi (G-333): seçilir, saklanır, sonuçta boyut özeti ve not görünür."""

import os

from test_strateji_paneli import run_test


def test_vol_target_is_sent_and_summarised(app):
    app.open()
    app.reveal("#risk-ayarlari")
    app.page.click("#risk-ayarlari")
    app.page.fill("#risk-oynaklik", "10")
    app.page.click("#risk-tamam")
    assert not app.page.is_visible("#risk-penceresi")  # zarar kes gerekmez
    assert "oynaklık hedefi %10" in app.page.get_attribute("#risk-ayarlari", "title")
    run_test(app)
    summary = app.page.inner_text("#strateji-ozet")
    assert "oynaklık hedefi %10" in summary
    for label in ("Ort. boyut", "Boyut güncelleme", "Kurallarsız getiri"):
        assert label in summary
    assert "Zarar kesle çıkış" not in summary  # zarar kes seçilmedi
    notes = app.page.inner_text("#strateji-notlar")
    assert "Oynaklık hedefi %10" in notes and "kapanışla kontrol" not in notes
    if os.environ.get("VELA_EKRAN"):
        app.page.screenshot(path=os.path.join(os.environ["VELA_EKRAN"], "oynaklik-hedefi-sonuc.png"))
    app.page.reload()
    app.page.wait_for_selector("#risk-ayarlari", state="attached")
    assert "oynaklık hedefi %10" in app.page.get_attribute("#risk-ayarlari", "title")
    app.reveal("#risk-ayarlari")
    app.page.click("#risk-ayarlari")
    assert app.page.input_value("#risk-oynaklik") == "10"
    if os.environ.get("VELA_EKRAN"):
        app.page.screenshot(path=os.path.join(os.environ["VELA_EKRAN"], "oynaklik-hedefi-pencere.png"))
    app.page.fill("#risk-oynaklik", "500")
    app.page.click("#risk-tamam")
    assert "200" in app.page.inner_text("#risk-hata")
    app.page.click("#risk-temizle")  # G-1172: kuralları kaldırır ve pencereyi kapatır ("Tamam" gerekmez)
    assert not app.page.is_visible("#risk-penceresi")
    assert app.page.inner_text("#risk-ayarlari").strip() == "🛡 Risk"
    assert app.problems == []
