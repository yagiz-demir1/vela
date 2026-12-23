"""G-105: sağ panelde kendi listelerim (oluştur, grafikteki sembolü ekle, çıkar, sil, yenileyince dursun)."""

import json

CHIPS = "#liste-secimi"
ROWS = "#sembol-listesi li[data-sembol]"


def chart_symbol(app) -> str:
    return app.page.evaluate("() => decodeURIComponent(location.hash.slice(1).split('/')[0])")


def selected_chip(app) -> str:
    return app.page.inner_text(f'{CHIPS} button[aria-pressed="true"]')


def row_symbols(app) -> list[str]:
    return app.page.eval_on_selector_all(ROWS, "(rows) => rows.map((row) => row.dataset.sembol)")


def create_list(app, name: str) -> None:
    app.page.click("#yeni-liste")
    app.page.wait_for_selector("#yeni-liste-adi", state="visible")
    app.page.fill("#yeni-liste-adi", name)
    app.page.press("#yeni-liste-adi", "Enter")
    app._wait("(n) => document.querySelector('#liste-secimi button[aria-pressed=\"true\"]')?.innerText === n",
              name, 10_000, f"{name} listesi seçilmedi")


def status_has(app, text: str) -> None:
    app._wait("(t) => document.getElementById('durum').innerText.includes(t)", text, 10_000, f"Durumda {text!r} yok")


def server_lists(app) -> dict:
    lists = app.page.evaluate("() => fetch('/api/watchlists').then((r) => r.json())")
    return {item["name"]: item["symbols"] for item in lists if not item["builtin"]}


def test_create_add_remove_and_reload(app):
    app.open()
    first = chart_symbol(app)
    assert app.page.is_hidden("#liste-araclari")  # hazır listede düzenleme düğmeleri yok
    assert app.page.locator("[data-cikar]").count() == 0

    create_list(app, "Bankalar")
    assert app.page.is_hidden("#yeni-liste-adi")
    assert row_symbols(app) == []
    assert "Liste boş" in app.page.inner_text("#sembol-listesi")

    app.page.click("#listeye-ekle")
    app.page.wait_for_selector(f'{ROWS}[data-sembol="{first}"]')
    app.page.fill("#sembol-ara", "GARAN")  # başka sembole geç: kullanıcı listesi seçili kalır
    app.page.press("#sembol-ara", "Enter")
    app.wait_for_legend("GARAN.IS · ")
    assert selected_chip(app) == "Bankalar"
    app.page.click("#listeye-ekle")
    app.page.wait_for_selector(f'{ROWS}[data-sembol="GARAN.IS"]')
    app.page.click("#listeye-ekle")  # ikinci kez eklemez
    status_has(app, "zaten listede")
    assert row_symbols(app) == [first, "GARAN.IS"]

    app.page.click(f'button[data-cikar="{first}"]')
    app.page.wait_for_selector(f'{ROWS}[data-sembol="{first}"]', state="detached")
    assert server_lists(app) == {"Bankalar": ["GARAN.IS"]}

    app.page.reload()
    app.wait_until_ready()
    assert selected_chip(app) == "Bankalar"
    assert row_symbols(app) == ["GARAN.IS"]
    assert app.page.evaluate("() => localStorage.getItem('vela.secili_liste')") == "kullanici:Bankalar"
    assert app.problems == []


def test_new_list_name_is_checked_and_escape_closes(app):
    app.open()
    app.page.click("#yeni-liste")
    app.page.press("#yeni-liste-adi", "Enter")  # boş ad
    status_has(app, "boş olamaz")
    assert app.page.is_visible("#yeni-liste-adi")
    app.page.fill("#yeni-liste-adi", "a/b")
    app.page.press("#yeni-liste-adi", "Enter")
    status_has(app, '"/" olamaz')
    app.page.press("#yeni-liste-adi", "Escape")
    app.page.wait_for_selector("#yeni-liste-adi", state="hidden")
    assert server_lists(app) == {}
    assert selected_chip(app) == "BIST 30"
    assert app.problems == []


def test_delete_needs_two_presses(app):
    app.open()
    create_list(app, "Silinecek")
    app.page.click("#listeyi-sil")
    assert app.page.inner_text("#listeyi-sil") == "Emin misin?"
    assert server_lists(app) == {"Silinecek": []}  # ilk basış silmez
    app.page.click("#listeyi-sil")
    app.page.wait_for_selector(f"{CHIPS} button:text-is('Silinecek')", state="detached")
    assert server_lists(app) == {}
    assert selected_chip(app) == "BIST 30"
    assert app.page.is_hidden("#liste-araclari")
    assert app.problems == []


def test_deleted_list_leaves_no_trace_in_the_tab_setting(app):
    """G-1204: silinen listenin anahtarı `vela.listeSekmeleri`'nde kalıyordu."""
    app.open()
    app.page.evaluate("localStorage.setItem('vela.listeSekmeleri', JSON.stringify(['BIST30']))")
    create_list(app, "Geçici")
    assert "kullanici:Geçici" in app.page.evaluate("localStorage.getItem('vela.listeSekmeleri')")
    app.page.click("#listeyi-sil")
    app.page.click("#listeyi-sil")
    app.page.wait_for_selector(f"{CHIPS} button:text-is('Geçici')", state="detached")
    assert "Geçici" not in app.page.evaluate("localStorage.getItem('vela.listeSekmeleri')")
    assert app.problems == []


def test_save_error_keeps_server_state(app):
    app.open()
    create_list(app, "Hatalı")

    def fail(route):
        if route.request.method == "PUT":
            route.fulfill(status=500, content_type="application/json", body=json.dumps({"detail": "Disk dolu"}))
        else:
            route.continue_()

    app.page.route("**/api/watchlists/**", fail)
    app.page.click("#listeye-ekle")
    status_has(app, "Disk dolu")
    assert row_symbols(app) == []
    app.page.unroute("**/api/watchlists/**")
    assert server_lists(app) == {"Hatalı": []}
    assert all(problem.startswith("500 ") or "500" in problem for problem in app.problems), app.problems


# --- G-114: son fiyat ve günlük değişim ---------------------------------------------------------------

def quotes_filled(app, count):
    app._wait("""(n) => [...document.querySelectorAll('#sembol-listesi li[data-sembol]')]
                   .filter((li) => li.querySelector('.fiyat').textContent.trim() !== '').length >= n""",
              count, 30_000, f"En az {count} satırda fiyat görünmedi")


def test_list_rows_show_last_price_and_daily_change(app):
    app.open()
    total = app.page.locator(ROWS).count()
    assert total >= 10  # satırlar fiyatlar gelmeden çizilir
    quotes_filled(app, total)
    first = app.page.locator(ROWS).first
    symbol = first.get_attribute("data-sembol")
    quote = app.page.evaluate("(s) => fetch('/api/quotes?symbols=' + encodeURIComponent(s)).then((r) => r.json())", symbol)[0]
    price = first.locator(".fiyat").inner_text()
    change = first.locator(".degisim").inner_text()
    assert price == f"{quote['close']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")  # 1.234,56
    assert change.startswith("+%" if quote["change"] > 0 else "-%" if quote["change"] < 0 else "%")
    expected_tone = "yukari" if quote["change"] > 0 else "asagi" if quote["change"] < 0 else ""
    assert expected_tone in (first.locator(".degisim").get_attribute("class") or "")

    create_list(app, "Fiyatlı")  # kullanıcı listesinde de görünür
    app.page.click("#listeye-ekle")
    app.page.wait_for_selector(f'{ROWS}[data-sembol="{chart_symbol(app)}"]')
    quotes_filled(app, 1)
    app.open_list("BIST 30")  # listeye dönünce fiyatlar hemen (bellekten) yazılır
    app.page.wait_for_selector(f'{ROWS}[data-sembol="{symbol}"]')
    assert app.page.locator(ROWS).first.locator(".fiyat").inner_text() == price
    app.page.click(f"{CHIPS} button:text-is('Fiyatlı')")
    app.page.click("#listeyi-sil")
    app.page.click("#listeyi-sil")
    assert app.problems == []


# --- 08.12 (Yağız): sütun çizgileri; endeks seçimi ile "+ Yeni liste" düğmesi ayrı görünür ------------


def test_watchlist_has_column_lines_and_distinct_new_list_button(app):
    app.open()
    app.page.wait_for_selector(ROWS)
    style = "([sel, prop]) => getComputedStyle(document.querySelector(sel))[prop]"
    # Son ve Günlük sütunlarının solunda çizgi (satırda ve başlıkta).
    for selector in (f"{ROWS} .fiyat", f"{ROWS} .degisim", ".liste-baslik .son-baslik", ".liste-baslik .degisim-baslik"):
        assert app.page.evaluate(style, [selector, "borderLeftWidth"]) == "1px", selector
    # "+ Yeni liste" düğmesi endeks düğmelerinden farklı: kenar rengi ve yazı ağırlığı başka.
    chip_border = app.page.evaluate(style, ['#liste-secimi button[aria-pressed="false"]', "borderColor"])
    new_border = app.page.evaluate(style, ["#yeni-liste", "borderColor"])
    assert chip_border != new_border
    assert app.page.evaluate(style, ["#yeni-liste", "fontWeight"]) in ("600", "700", "bold")
    assert app.page.inner_text("#yeni-liste").startswith("+")
    # Sütun çizgisi satırın tam yüksekliğinde: satırlar arasında kopmaz (08.12, Yağız).
    assert app.page.evaluate("""() => [...document.querySelectorAll('#sembol-listesi li[data-sembol]')].every((li) => {
      const row = li.querySelector('button').getBoundingClientRect();
      const cell = li.querySelector('.fiyat').getBoundingClientRect();
      return Math.abs(cell.top - row.top) < 1 && Math.abs(cell.bottom - row.bottom) < 1;
    })""")
    assert app.page.evaluate(style, [f"{ROWS} .ad", "textOverflow"]) == "ellipsis"  # uzun ad yine "…" ile kesilir
    # Kendi listem endeks düğmelerinden ayrı renkte.
    create_list(app, "Benim")
    assert app.page.get_attribute('#liste-secimi button[aria-pressed="true"]', "class") == "kullanici-listesi"
    assert app.problems == []


def test_open_list_does_not_remove_symbols_that_arrived_meanwhile(app):
    """G-980: sayfa açıkken (başka bilgisayardan) listeye gelen sembol, burada ekleyip çıkarınca kaybolmaz."""
    from vela.ui.watchlists import change_watchlist

    app.open()
    first = chart_symbol(app)
    create_list(app, "Bankalar")
    change_watchlist("Bankalar", ["AKBNK.IS"], [])
    app.page.click("#listeye-ekle")
    app.page.wait_for_selector(f'{ROWS}[data-sembol="{first}"]')
    assert row_symbols(app) == ["AKBNK.IS", first]
    assert server_lists(app)["Bankalar"] == ["AKBNK.IS", first]
