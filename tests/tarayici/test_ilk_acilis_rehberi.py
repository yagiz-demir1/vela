"""G-201: ilk açılış rehberi. Yeni kullanıcıya Vela'nın ne olduğu, veri, ilk strateji ve ilk test gösterilir.
G-275 (Yağız 11.12): rehber 9 adım; parametre taraması, tarayıcı ve Strateji atölyesi (sonuç geçmişi, strateji
fikirleri, çapraz test ve nedensellik; G-540'tan önce ileri test) de anlatılır. Bu adımlarda rehber ilgili sayfayı açar; bitince grafiğe döner.

Rehber bir kez görünür (tarayıcı saklamasında `vela.rehber`), her adımda "Geç" ile kapanır, Ayarlar → Rehber'den
yeniden açılır. Diğer tarayıcı testlerinde rehber görülmüş sayılır (`conftest.app`).
"""


def step_text(app):
    return app.page.inner_text("#rehber-adim")


STEPS = 11  # 12.12 (Yağız): İlişki istatistiği için iki kart; G-540: iki ileri test kartı yerine çapraz test kartı


def highlighted(app) -> list[str]:
    return app.page.eval_on_selector_all(".rehber-vurgu", "(nodes) => nodes.map((n) => n.id || n.className)")


def open_page(app) -> str:
    return app.page.evaluate("() => document.body.dataset.sayfa || ''")


def test_guide_shows_once_walks_all_steps_and_highlights_the_targets(fresh_app):
    app = fresh_app
    app.open()
    app.page.wait_for_selector("#rehber", state="visible")
    assert step_text(app) == f"1 / {STEPS}"
    text = app.page.inner_text("#rehber")
    assert "yatırım tavsiyesi değildir" in text and "İşlem yapmaz" in text
    assert app.page.is_disabled("#rehber-geri")
    # Her adım bir öğeyi vurgular; atölye ve tarayıcı adımlarında rehber o sayfayı açar.
    expected = [
        (["izleme"], ""),
        (["hazir-stratejiler"], ""),
        (["strateji-test-et"], ""),
        (["param-izgara"], ""),
        (["tarama-kosulu"], "tarayici"),
        (["sayfa-gecmis"], "gecmis"),
        (["sayfa-arastirma"], "arastirma"),
        (["capraz-baslat"], "capraz"),
        (["nd-hazirla"], "nedensellik"),
        (["nd-tek-sor", "nd-tek-zincir"], "nedensellik"),
    ]
    for number, (targets, page) in enumerate(expected, start=2):
        app.page.click("#rehber-ileri")
        assert step_text(app) == f"{number} / {STEPS}"
        found = highlighted(app)
        assert len(found) == len(targets), found
        for target, node in zip(targets, found):
            assert target in node
        assert open_page(app) == page
        for target in targets:  # vurgulanan öğe görünür (gizli sayfada ya da kapalı sekmede değil)
            selector = f"#{target}" if target != "izleme" else ".izleme"
            assert app.page.locator(selector).first.is_visible(), target
        if "param-izgara" in targets:
            assert app.page.is_visible("#alt-param")  # tarama adımı parametre taraması sekmesini açar
    # Geri dönünce grafik ve Kod sekmesi yeniden açılır.
    for _ in range(STEPS - 3):
        app.page.click("#rehber-geri")
    assert step_text(app) == f"3 / {STEPS}"
    assert open_page(app) == ""
    assert app.page.is_visible("#hazir-stratejiler")
    for _ in range(STEPS - 3):
        app.page.click("#rehber-ileri")
    assert app.page.inner_text("#rehber-ileri") == "Bitir"
    app.page.click("#rehber-ileri")
    assert app.page.is_hidden("#rehber")
    assert app.page.locator(".rehber-vurgu").count() == 0
    assert open_page(app) == ""  # bitince grafiğe döner
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_timeout(300)
    assert app.page.is_hidden("#rehber")  # bir kez görünür
    # Vela.exe'nin penceresi localStorage'ı her kapanışta siler: bilgi bilgisayardaki dosyadan okunur (G-275).
    app.page.evaluate("() => localStorage.clear()")
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_timeout(300)
    assert app.page.is_hidden("#rehber")
    assert app.problems == []


def test_skipping_inside_the_workshop_returns_to_the_chart(fresh_app):
    app = fresh_app
    app.open()
    app.page.wait_for_selector("#rehber", state="visible")
    for _ in range(8):
        app.page.click("#rehber-ileri")
    assert open_page(app) == "capraz"
    app.page.click("#rehber-gec")
    assert app.page.is_hidden("#rehber")
    assert open_page(app) == ""
    assert app.problems == []


def test_skip_closes_for_good_and_settings_reopen_it(fresh_app):
    app = fresh_app
    app.open()
    app.page.wait_for_selector("#rehber", state="visible")
    app.page.click("#rehber-ileri")
    app.page.click("#rehber-gec")
    assert app.page.is_hidden("#rehber")
    assert app.page.locator(".rehber-vurgu").count() == 0
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_timeout(300)
    assert app.page.is_hidden("#rehber")
    # Ayarlar → Rehber: pencere kapanır, rehber ilk adımdan açılır.
    app.page.click("#ayarlar")
    app.page.click("#ayarlar-rehber")
    assert not app.page.eval_on_selector("#ayarlar-penceresi", "(d) => d.open")
    app.page.wait_for_selector("#rehber", state="visible")
    assert step_text(app) == f"1 / {STEPS}"
    # Escape de geçer.
    app.page.keyboard.press("Escape")
    assert app.page.is_hidden("#rehber")
    assert app.problems == []


def test_guide_does_not_open_when_already_seen(app):
    app.open()
    app.page.wait_for_timeout(300)
    assert app.page.is_hidden("#rehber")


def test_guide_explains_the_cross_test(fresh_app):
    """G-540 (Yağız 12.12): ileri test kartlarının yerine çapraz test kartı: ne sorar, nasıl kullanılır, nasıl okunur."""
    app = fresh_app
    app.open()
    app.page.wait_for_selector("#rehber", state="visible")
    while "çapraz test" not in app.page.inner_text("#rehber-baslik"):
        assert app.page.inner_text("#rehber-ileri") != "Bitir", "çapraz test kartı yok"
        app.page.click("#rehber-ileri")
    text = app.page.inner_text("#rehber-metin")
    for part in ("şansla", "Başka sembollerde test et", "Çapraz test et", "geliştirme dönemi", "etkin sembol sayısı"):
        assert part in text, part
    assert app.page.is_visible("#capraz-baslat")
    assert "İleri test" not in app.page.inner_text("#rehber")
    assert app.problems == []


def test_guide_explains_how_relationship_statistics_work(fresh_app):
    """12.12 (Yağız): "İlişki istatistiği" sekmesinin nasıl çalıştığı tanıtımda anlatılır; kimse kendiliğinden tahmin
    etmez: önce bütün serilerden tek tablo kurulur, sonra olaydan sonraki günler olağan günlerle karşılaştırılır."""
    app = fresh_app
    app.open()
    app.page.wait_for_selector("#rehber", state="visible")
    texts = {}
    while True:
        texts[app.page.inner_text("#rehber-baslik")] = app.page.inner_text("#rehber-metin")
        if app.page.inner_text("#rehber-ileri") == "Bitir":
            break
        app.page.click("#rehber-ileri")
    how = texts.get("İlişki istatistiği nasıl çalışır?")
    assert how is not None, list(texts)
    for part in ("Veriyi hazırla", "tek bir tablo", "faiz", "makro", "takvim", "jeopolitik risk", "2000",
                 "1, 5 ve 20", "olağan günler", "şans", "30", "kanıt değil"):
        assert part in how, part
    use = texts.get("İlişki istatistiği: soru ve zincir")
    assert use is not None, list(texts)
    for part in ("Sor", "Neden", "ikinci kutu", "en uç %10", "artırım", "indirim", "yükseldi", "olay günü",
                 "Zincir kur", "YZ çıkarımı", "yatırım tavsiyesi değildir"):
        assert part in use, part
    assert "nedensellik" not in " ".join(texts.values()).lower().replace("nedensellik değildir", "")
