"""G-1262, G-1263, G-1264: Sonuç geçmişinde satırın ayrıntısı, stratejiyi başka teste gönderme, bağlı testler."""

from test_capraz_test import choose_lists
from test_capraz_test import run as run_cross
from test_dil import open_in, turkish_leftovers
from test_gecmis_sayfasi import clear_history, run_test
from test_parametre_arama import RUN_TIMEOUT

TABLE = "#gecmis-tablosu"
DETAIL = f"{TABLE} .gecmis-ayrinti"
CODE = ('@strateji(ad="Gönderilen kesişim", parametreler={"n": 20})\n'
        'def kesisim(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n')


def open_history(app, *, weak=True):
    app.open_workshop("gecmis")
    app.page.wait_for_selector("#gecmis", state="visible")
    if weak:
        app.page.check("#gecmis-zayiflar")
    app.page.wait_for_selector(f"{TABLE} tr[data-kayit]")


def open_detail(app, row):
    app.page.locator(row).first.click(position={"x": 200, "y": 8})
    app.page.wait_for_selector(DETAIL)


def exam(app, name):
    return app.page.locator(f"{DETAIL} .sinav-tablosu tr", has=app.page.locator("th", has_text=name)).first


def finished(app, status, message):
    app._wait("(id) => ['bitti', 'hata', 'durduruldu'].includes(document.getElementById(id).dataset.durum)", status,
              RUN_TIMEOUT, message)
    assert app.page.get_attribute(f"#{status}", "data-durum") == "bitti", app.page.inner_text(f"#{status}")


def start_with_one_test(app):
    app.open()
    clear_history(app)
    run_test(app, CODE)
    app.page.unroute("**/api/history")  # atölyenin yeni kayıtları da listelensin


def record_key(app):
    return app.page.evaluate("""async () => String((await (await fetch('/api/history?kind=tek')).json())[0].id)""")


def test_row_opens_its_details_without_leaving_the_tab(app):
    start_with_one_test(app)
    open_history(app)
    row = f'{TABLE} tr[data-kayit="{record_key(app)}"]'
    open_detail(app, row)
    assert app.page.is_visible("#gecmis")
    app.page.wait_for_selector(f"{DETAIL} .aday-grafigi canvas")
    text = app.page.inner_text(DETAIL)
    for expected in ("Riske göre al-tut'u geçme", "Geleceğe bakma testi geçti", "En büyük düşüş", "sınavı geçti"):
        assert expected in text, expected
    assert "Ölçülmedi" in exam(app, "Komşu ayarlar").inner_text()
    assert app.page.locator(f"{row} input[type=checkbox]").is_checked() is False  # satır artık seçmez, kutu seçer
    app.page.click(f"{TABLE} th[data-sirala=sharpe]")  # sıralama ayrıntıyı kapatmaz
    assert app.page.is_visible(DETAIL)
    app.page.click(f"{row} button[data-islem=ayrinti]")
    assert app.page.locator(DETAIL).count() == 0
    assert app.problems == []


def test_strategy_is_sent_to_parameter_search_and_the_result_is_linked(app):
    start_with_one_test(app)
    key = record_key(app)
    row = f'{TABLE} tr[data-kayit="{key}"]'
    open_history(app)
    open_detail(app, row)
    app.page.click(f"{DETAIL} button[data-islem=gonder-parametre]")
    app.page.wait_for_selector("#parametre-gonderilen", state="visible")
    assert "Gönderilen kesişim" in app.page.inner_text("#parametre-gonderilen")
    app.page.wait_for_selector('tr[data-param="n"] input[data-alan="start"]')
    for field, value in (("start", "20"), ("stop", "40"), ("step", "10")):
        app.page.fill(f'tr[data-param="n"] input[data-alan="{field}"]', value)
    symbol = app.page.locator("#parametre-secilenler .secilen-sembol")
    assert symbol.count() == 1  # testin sembolü kendiliğinden seçili
    bodies = []
    app.page.on("request", lambda r: bodies.append(r.post_data_json) if r.url.endswith("/api/research/start") else None)
    app.page.click("#parametre-baslat")
    finished(app, "parametre-durum", "Arama bitmedi")
    assert bodies[0]["origin"] == key and "benchmark" not in bodies[0]["assumptions"]

    app.open_workshop("gecmis")  # ayrıntı açık kalır ve yeni testi gösterir
    child = app.page.locator(f"{DETAIL} .gecmis-bagli li", has_text="Parametre arama")
    child.wait_for()
    assert "parametre aramaya gönder" not in exam(app, "Komşu ayarlar").inner_text()
    assert app.page.evaluate("() => localStorage.getItem('vela.parametre.semboller')") in (None, "[]")  # saklanan seçim aynı
    child.locator("button").click()
    app.page.wait_for_selector(f"{DETAIL} .gecmis-kaynak")
    assert "Gönderilen kesişim" in app.page.inner_text(f"{DETAIL} .gecmis-kaynak")
    assert app.page.locator(f"{DETAIL} .param-harita").count() >= 1

    app.open_workshop("parametre")
    held = []
    app.page.route("**/api/strategies", lambda route: held.append(route))  # liste geç gelir
    app.page.click("#parametre-gonderilen button[data-islem=vazgec]")
    app.page.wait_for_selector("#parametre-gonderilen", state="hidden")
    assert app.page.locator('#parametre-strateji option[value="__gonderilen__"]').count() == 0
    for route in held:
        route.continue_()
    app.page.unroute("**/api/strategies")
    app.page.wait_for_function("() => document.getElementById('parametre-strateji').value !== ''")  # saklanan seçim döner
    assert app.problems == []


def test_strategy_is_sent_to_cross_test_and_recorded_once_per_list(app):
    start_with_one_test(app)
    key = record_key(app)
    open_history(app)
    open_detail(app, f'{TABLE} tr[data-kayit="{key}"]')
    app.page.click(f"{DETAIL} button[data-islem=gonder-capraz]")
    app.page.wait_for_selector("#capraz-gonderilen", state="visible")
    assert app.page.input_value("#capraz-strateji") == "secilen"
    choose_lists(app, {"Emtia"})
    run_cross(app)
    assert app.page.get_attribute("#capraz-durum", "data-durum") == "tamam", app.page.inner_text("#capraz-durum")
    rows = app.page.evaluate("async () => (await (await fetch('/api/history?kind=capraz')).json())")
    assert [(row["target"], row["origin"]) for row in rows] == [("Emtia", key)]
    app.open_workshop("gecmis")
    app.page.wait_for_selector(f"{DETAIL} .gecmis-bagli li")
    assert "Emtia" in exam(app, "Başka semboller").inner_text()
    cross = f'{TABLE} tr[data-kayit="{rows[0]["id"]}"]'
    assert "Çapraz test" in app.page.inner_text(cross) and "↳" in app.page.inner_text(cross)
    open_detail(app, cross)
    app.page.wait_for_selector(f"{DETAIL} .rapor-semboller")
    assert app.problems == []


def test_strategy_is_sent_to_backtest_and_own_code_comes_back(app):
    start_with_one_test(app)
    key = record_key(app)
    app.open_workshop("arastirma")
    app.page.click('#arastirma-kaynak button[data-kaynak="kendi"]')
    app.page.fill("#arastirma-kodu", "# benim kodum")
    open_history(app)
    open_detail(app, f'{TABLE} tr[data-kayit="{key}"]')
    app.page.click(f"{DETAIL} button[data-islem=gonder-test]")
    app.page.wait_for_selector("#arastirma-gonderilen", state="visible")
    assert "Gönderilen kesişim" in app.page.input_value("#arastirma-kodu")
    assert app.page.evaluate("() => localStorage.getItem('vela.arastirma.kod')") == "# benim kodum"
    app.page.click("#arastirma-baslat")
    app._wait("() => document.getElementById('arastirma-durum').dataset.durum === 'calisiyor'", None, 10_000, "Başlamadı")
    finished(app, "arastirma-durum", "Test bitmedi")
    app.page.click("#arastirma-gonderilen button[data-islem=vazgec]")
    assert app.page.is_hidden("#arastirma-gonderilen") and app.page.input_value("#arastirma-kodu") == "# benim kodum"
    trial = app.page.evaluate("async () => (await (await fetch('/api/history?kind=atolye')).json())[0]")
    assert trial["origin"] == key
    open_history(app)
    open_detail(app, f'{TABLE} tr[data-kayit="{trial["id"]}"]')
    app.page.wait_for_selector(f"{DETAIL} #gecmis-raporu")
    app.page.wait_for_selector(f"{DETAIL} .aday-grafigi canvas")
    assert "Ölçülmedi" not in exam(app, "İki kat maliyet").inner_text()
    assert app.problems == []


def test_details_and_sent_banner_have_no_turkish_text_in_english(app):
    open_in(app, "en")
    clear_history(app)
    run_test(app)
    open_history(app, weak=False)
    app.page.locator(f"{TABLE} tr[data-id]").first.click(position={"x": 200, "y": 8})
    app.page.wait_for_selector(DETAIL)
    app.page.wait_for_timeout(300)
    assert turkish_leftovers(app) == []
    app.page.click(f"{DETAIL} button[data-islem=gonder-capraz]")
    app.page.wait_for_selector("#capraz-gonderilen", state="visible")
    app.page.wait_for_timeout(300)
    assert turkish_leftovers(app) == []
    assert app.problems == []


def test_hourly_result_keeps_its_candle_and_stays_out_of_the_cross_test(app):
    """G-1774: saatlik sonuç kendi mumuyla gönderilir; çapraz test saatlik ölçemez, düğmesi nedenini yazar."""
    app.open("#BTCUSDT/1d")
    clear_history(app)
    app.reveal("#strateji-mum")
    app.page.select_option("#strateji-mum", "1h")
    run_test(app, CODE)
    app.page.unroute("**/api/history")
    open_history(app)
    open_detail(app, f'{TABLE} tr[data-kayit="{record_key(app)}"]')
    assert app.page.locator(f"{DETAIL} button[data-islem=gonder-capraz]").is_disabled()
    assert "saatlik mumla çalışmaz" in app.page.inner_text(DETAIL)
    app.page.click(f"{DETAIL} button[data-islem=gonder-test]")
    app.page.wait_for_selector("#arastirma-gonderilen", state="visible")
    assert app.page.input_value("#arastirma-kodu").startswith("# Mum: 1h\n")
    app.page.wait_for_selector('#arastirma-mum button[data-mum="1h"][aria-pressed="true"]')  # sembol listesi gelince kripto tanınır
    assert app.problems == []


def test_history_strategy_that_cross_test_cannot_measure_is_told_on_arrival(app):
    """G-1700: açılışla işlem yapan sonuç Çapraz teste gönderilince uyarı hemen görünür, test başlatılamaz."""
    app.open()
    clear_history(app)
    run_test(app, '@strateji(ad="Açılışta alan", zaman="gun_ici")\ndef al(f, g, p):\n    return f.open < f.dun.close\n')
    app.page.unroute("**/api/history")
    open_history(app)
    open_detail(app, f'{TABLE} tr[data-kayit="{record_key(app)}"]')
    app.page.click(f"{DETAIL} button[data-islem=gonder-capraz]")
    app._wait("() => document.getElementById('capraz-durum').dataset.durum === 'uyari'", None, 10_000, "Uyarı gelmedi")
    assert "burada ölçülemez" in app.page.inner_text("#capraz-durum")
    assert app.page.is_disabled("#capraz-baslat") and app.page.is_hidden("#capraz-ozet")
    assert app.problems == []
