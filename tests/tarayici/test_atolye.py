"""Strateji atölyesi (Yağız, 06.12): sayfalar tek başlık altında, alt başlık olarak. G-540: ileri test yerine çapraz test."""


def test_workshop_groups_three_pages_under_one_heading(app):
    app.open()
    assert app.page.is_hidden("#atolye-sekmeleri") and app.page.is_hidden("#sayfa-gecmis")
    app.page.click("#sayfa-atolye")  # ilk açılış: sonuç geçmişi
    app.page.wait_for_selector("#gecmis", state="visible")
    assert app.page.get_attribute("#sayfa-atolye", "aria-pressed") == "true"
    names = app.page.locator("#atolye-sekmeleri button").all_text_contents()
    assert names == ["Sonuç geçmişi", "Geriye dönük test", "Parametre arama", "Çapraz test", "Strateji karması", "İlişki istatistiği"]  # G-146; G-412; 12.12; G-540; G-830; G-842

    app.page.click("#sayfa-capraz")
    app.page.wait_for_selector("#capraz", state="visible")
    assert app.page.is_hidden("#gecmis") and app.page.is_visible("#atolye-sekmeleri")
    assert app.page.get_attribute("#sayfa-capraz", "aria-pressed") == "true"
    assert app.page.get_attribute("#sayfa-gecmis", "aria-pressed") == "false"

    app.page.click("#sayfa-atolye")  # G-853: atölye açıkken başlığa basmak grafiğe döndürmez
    assert app.page.is_visible("#capraz")
    app.page.click("#sayfa-anasayfa")  # grafiğe "Anasayfa" döndürür
    app.page.wait_for_selector("#capraz", state="hidden")
    assert app.page.is_visible("#grafik") and app.page.is_hidden("#atolye-sekmeleri")
    assert app.page.get_attribute("#sayfa-atolye", "aria-pressed") == "false"
    app.page.click("#sayfa-atolye")  # son açılan alt sayfa hatırlanır
    app.page.wait_for_selector("#capraz", state="visible")

    app.open_market("piyasa")  # atölye dışı sayfada alt başlıklar gizlenir
    app.page.wait_for_selector("#piyasa", state="visible")
    assert app.page.is_hidden("#atolye-sekmeleri")
    assert app.page.get_attribute("#sayfa-atolye", "aria-pressed") == "false"
    app.page.go_back()  # tarayıcının geri tuşu atölyeye döner
    app.page.wait_for_selector("#capraz", state="visible")
    assert app.page.is_visible("#atolye-sekmeleri")
    assert app.problems == []


def test_strategy_ideas_page_says_what_it_does_and_points_to_causality(app):
    """G-412 (Yağız, 12.12): eski "Yapay zeka araştırması" nedensellik bulur sanılıyordu; ad ve not bunu ayırır."""
    app.open()
    app.page.click("#sayfa-atolye")
    app.page.click("#sayfa-arastirma")
    app.page.wait_for_selector("#arastirma", state="visible")
    assert app.page.get_attribute("#arastirma", "aria-label") == "Geriye dönük test"
    hint = app.page.inner_text("#arastirma-amac-notu")
    assert "al-sat stratejisi" in hint and "İlişki istatistiği" in hint
    assert "araştırma" not in app.page.inner_text("#arastirma .arastirma-ust").lower()


def test_relationship_statistics_tab_name(app):
    """12.12 (Yağız): sekme nedenselliği kanıtlamaz, olaydan sonraki tepkinin istatistiğini tutar: adı "İlişki istatistiği"."""
    app.open()
    app.open_workshop("nedensellik")
    app.page.wait_for_selector("#nedensellik", state="visible")
    assert app.page.inner_text("#sayfa-nedensellik") == "İlişki istatistiği"
    assert app.page.get_attribute("#nedensellik", "aria-label") == "İlişki istatistiği"
    assert app.page.text_content("#nedensellik .arastirma-baslik-satiri .kucuk-baslik") == "İlişki istatistiği"
    assert "nedensellik" not in app.page.get_attribute("#sayfa-nedensellik", "title").lower()
