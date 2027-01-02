"""G-096: Çizim araçları 1 tarayıcı testleri: trend çizgisi, yatay çizgi, seçme, taşıma, silme, kilitle, gizle,
sembol başına kayıt.

Çizim dosyası her test için geçicidir (tests/conftest.py). Tıklamalar #grafik kutusuna göre piksel konumudur;
ana bölme grafiğin üst kısmıdır (sağda fiyat ekseni, altta zaman ekseni).
"""

SYMBOL = "THYAO.IS"


def chart_box(app):
    return app.page.locator("#grafik").bounding_box()


def at(app, x, y):
    box = chart_box(app)
    return box["x"] + x, box["y"] + y


def settle(app):
    """Grafiğin çizimi yetişsin: fiyat ekseni veri geldikten sonraki ilk karelerde yerleşir.

    Makine yoğunken (CI) tıklama bu yerleşmeden önce gelirse piksel → fiyat dönüşümü eski ölçekle yapılır ve
    çizim sonradan başka bir yüksekliğe kayar; aynı pikselden tutma denemesi boşa düşer (06.12'de görüldü).
    """
    # Kutu boyutu ve tuvallerin içeriği (fiyat ekseni ölçeği dahil) art arda 3 karede aynı kalana kadar beklenir;
    # en çok ~5 sn (sonra yine devam edilir, test kendi bekleyişleriyle sürer).
    app.page.evaluate("""() => new Promise((resolve) => {
      let last = null, stable = 0, frames = 0;
      const check = () => {
        const root = document.getElementById('grafik');
        const box = root.getBoundingClientRect();
        const pictures = [...root.querySelectorAll('canvas')].map((c) => `${c.width}x${c.height}:${c.toDataURL()}`);
        const now = `${box.width}x${box.height}|${pictures.join('|')}`;
        stable = now === last ? stable + 1 : 0;
        last = now;
        frames += 1;
        if (stable >= 3 || frames > 300) resolve(); else requestAnimationFrame(check);
      };
      requestAnimationFrame(check);
    })""")


def click(app, x, y):
    settle(app)
    app.page.mouse.click(*at(app, x, y))


def drag(app, start, end):
    """Basılı sürükleme; grafik kütüphanesi birkaç hareket görmeden kaydırmaya başlamadığı için 10 adım."""
    settle(app)
    app.page.mouse.move(*at(app, *start))
    app.page.mouse.down()
    app.page.mouse.move(*at(app, *end), steps=10)
    app.page.mouse.up()


def wait_count(app, count):
    app._wait("(n) => document.getElementById('grafik').dataset.cizimSayisi === String(n)", count, 10_000,
              f"Grafikte {count} çizim görünmedi")


def saved(app, symbol=SYMBOL, count=None):
    """Sunucuda kayıtlı çizimler; count verilirse o sayıya ulaşana kadar bekler (kayıt eşzamansız)."""
    script = """async ([symbol, count]) => {
      for (let i = 0; i < 50; i += 1) {
        const data = await (await fetch(`/api/drawings?symbol=${encodeURIComponent(symbol)}`)).json();
        if (count === null || data.drawings.length === count) return data.drawings;
        await new Promise((resolve) => setTimeout(resolve, 100));
      }
      return null;
    }"""
    drawings = app.page.evaluate(script, [symbol, count])
    assert drawings is not None, f"Sunucuda {count} çizim olmadı"
    return drawings


def candle_times(app):
    return app.page.evaluate("async () => (await (await fetch('/api/candles?symbol=THYAO.IS')).json())"
                             ".candles.map((c) => c.time)")


def tool(app):
    return app.page.get_attribute("#grafik", "data-cizim-araci")


LINE_TOOLS = {"trend", "isin", "uzatilmis", "yatay", "yatay-isin", "dikey", "kanal", "catal", "ok", "kalem"}
FIB_TOOLS = ["fib", "fib-uzatma", "fib-kanal", "fib-zaman", "fib-yelpaze"]
VOLUME_TOOLS = ["hacim-aralik", "hacim-capa"]
MENU_OF = {**{kind: "cizgi" for kind in LINE_TOOLS}, **{kind: "fib" for kind in FIB_TOOLS},
           **{kind: "hacim" for kind in VOLUME_TOOLS}}


def pick(app, kind):
    """Aracı seçer; çizgi, Fibonacci ve hacim araçları soldaki düğmelerin küçük menülerinde (06.12, 07.12)."""
    menu = MENU_OF.get(kind)
    if menu:
        app.page.click(f"#{menu}-menusu-dugmesi")
        app.page.wait_for_selector(f"#{menu}-menusu", state="visible")
    app.page.click(f'[data-arac="{kind}"]')
    if menu:
        assert app.page.is_hidden(f"#{menu}-menusu")  # seçince menü kapanır


def add_level(app, y=250):
    pick(app, "yatay")
    click(app, 500, y)


def test_trend_line_two_clicks_snaps_to_candles_and_survives_reload(app):
    app.open()
    wait_count(app, 0)
    pick(app, "trend")
    assert tool(app) == "trend" and app.page.get_attribute('[data-arac="trend"]', "aria-pressed") == "true"

    click(app, 300, 220)
    app.page.mouse.move(*at(app, 600, 120))  # önizleme
    click(app, 600, 120)
    wait_count(app, 1)
    assert tool(app) == "imlec"  # çizimden sonra imlece döner

    [drawing] = saved(app, count=1)
    assert drawing["type"] == "trend" and len(drawing["points"]) == 2
    first, second = drawing["points"]
    times = set(candle_times(app))
    assert first["time"] in times and second["time"] in times  # noktalar mumun zamanına oturur
    assert first["time"] < second["time"] and second["price"] > first["price"]  # sağa ve yukarı çizildi

    app.open()
    wait_count(app, 1)
    assert app.problems == []


def test_horizontal_line_is_dragged_selected_and_deleted(app):
    app.open()
    add_level(app, 250)
    wait_count(app, 1)
    [before] = saved(app, count=1)
    assert before["type"] == "yatay"

    drag(app, (700, 250), (700, 190))  # yatay çizgi her x'ten tutulur; yukarı = daha yüksek fiyat
    for _ in range(50):  # kayıt eşzamansız: fiyat değişene kadar bekle
        [after] = saved(app, count=1)
        if after["points"][0]["price"] != before["points"][0]["price"]:
            break
        app.page.wait_for_timeout(100)
    assert after["points"][0]["price"] > before["points"][0]["price"]
    assert app.page.get_attribute("#grafik", "data-secili-cizim") == before["id"]

    app.page.keyboard.press("Delete")
    wait_count(app, 0)
    saved(app, count=0)
    assert app.problems == []


def test_escape_cancels_a_trend_line_in_progress(app):
    app.open()
    pick(app, "trend")
    click(app, 300, 220)
    app.page.keyboard.press("Escape")
    assert tool(app) == "imlec"
    click(app, 600, 120)  # imleçle tıklama çizim yapmaz
    wait_count(app, 0)
    assert app.problems == []


def test_locked_drawings_do_not_move_or_delete_and_hidden_ones_are_not_selected(app):
    app.open()
    add_level(app, 250)
    wait_count(app, 1)
    [before] = saved(app, count=1)

    app.page.click("#cizim-kilit")
    assert app.page.get_attribute("#cizim-kilit", "aria-pressed") == "true"
    drag(app, (700, 250), (700, 180))
    click(app, 700, 250)
    app.page.keyboard.press("Delete")
    app.page.wait_for_timeout(300)
    assert saved(app, count=1) == [before]
    app.page.click("#cizim-kilit")  # kilidi aç

    app.page.click("#cizim-gizle")
    assert app.page.get_attribute("#grafik", "data-cizimler-gizli") == "true"
    click(app, 700, 250)
    assert app.page.get_attribute("#grafik", "data-secili-cizim") == ""
    app.page.click("#cizim-gizle")
    assert app.page.get_attribute("#grafik", "data-cizimler-gizli") == "false"
    assert app.problems == []


def test_drawings_are_per_symbol_and_there_is_no_delete_all_button(app):
    app.open()
    add_level(app, 200)
    wait_count(app, 1)
    add_level(app, 300)
    wait_count(app, 2)
    saved(app, count=2)

    app.page.click('#sembol-listesi button:has-text("ASELS")')  # başka sembol: çizimleri yok
    app.wait_for_legend("ASELS")
    wait_count(app, 0)
    assert saved(app, symbol="ASELS.IS") == []

    app.page.click('#sembol-listesi button:has-text("THYAO")')  # geri dönünce çizimler yerinde
    app.wait_for_legend("THYAO")
    wait_count(app, 2)
    assert app.page.locator("#cizim-hepsini-sil").count() == 0  # G-1708: sol çubuktaki çöp kutusu kalktı
    assert app.problems == []


def chart_picture(app):
    app.page.mouse.move(5, 5)  # imleç grafiğin dışında: artı imleci çizilmez
    settle(app)  # sabit bekleme yerine: görüntü yerleşene kadar
    return app.page.locator("#grafik").screenshot()


def test_dragging_a_drawing_does_not_pan_but_empty_area_still_pans(app):
    app.open()
    add_level(app, 250)
    wait_count(app, 1)
    app.page.click("#cizim-kilit")  # kilitli: çizim de yerinden oynamaz, görüntü sadece kayma ile değişir
    click(app, 400, 250)  # seç (seçili çizim kalın çizilir; görüntü sürüklemeden önce bu hâliyle alınır)
    app.page.wait_for_timeout(800)  # sonraki basış çift tıklama sayılmasın (çift tıklamada grafik kaymaz)
    before = chart_picture(app)
    # İkisi de sağa: grafik en yeni mumda durduğu için sola sürükleme zaten kaydırmaz, ölçmez.
    drag(app, (400, 250), (700, 250))  # çizimin üstünden sürükleme: grafik kaymaz
    assert chart_picture(app) == before
    drag(app, (400, 100), (700, 100))  # boş yer: grafik kayar
    assert chart_picture(app) != before
    assert app.problems == []


# --- G-100: çizim araçları 2 ----------------------------------------------------------------------

def test_channel_needs_three_clicks(app):
    app.open()
    pick(app, "kanal")
    click(app, 300, 300)
    click(app, 600, 200)
    wait_count(app, 0)  # iki tıklama: taban çizgisi, kanal henüz bitmedi
    click(app, 450, 330)
    wait_count(app, 1)
    assert tool(app) == "imlec"
    [drawing] = saved(app, count=1)
    assert drawing["type"] == "kanal" and len(drawing["points"]) == 3
    assert app.problems == []


def test_fib_measure_and_rectangle_need_two_clicks(app):
    app.open()
    for number, kind in enumerate(("fib", "olcum", "dikdortgen"), 1):
        pick(app, kind)
        click(app, 250 + 100 * number, 320)
        click(app, 320 + 100 * number, 180)
        wait_count(app, number)
    kinds = [d["type"] for d in saved(app, count=3)]
    assert kinds == ["fib", "olcum", "dikdortgen"]
    assert app.problems == []


def wait_text_box(app):
    """Metin kutusu açılıp odağı alana kadar bekler (odaktan önce yazılan harf kaybolur)."""
    app._wait("() => document.activeElement?.id === 'cizim-metin-girisi'", None, 5_000, "Metin kutusu odak almadı")


def test_text_tool_enter_saves_escape_cancels_and_double_click_edits(app):
    app.open()
    pick(app, "metin")
    click(app, 400, 200)
    wait_text_box(app)
    app.page.keyboard.type("Destek")
    app.page.keyboard.press("Enter")
    wait_count(app, 1)
    assert saved(app, count=1)[0]["text"] == "Destek"
    assert app.page.locator("#cizim-metin-girisi").count() == 0

    pick(app, "metin")
    click(app, 400, 300)
    wait_text_box(app)
    app.page.keyboard.type("iptal")
    app.page.keyboard.press("Escape")
    app.page.wait_for_timeout(200)
    wait_count(app, 1)  # Esc: kaydedilmedi
    assert tool(app) == "imlec"  # Esc araçtan da çıkar

    app.page.wait_for_timeout(600)  # önceki tıklamayla çift tıklama sayılmasın
    app.page.mouse.dblclick(*at(app, 410, 195))  # metnin kutusu
    wait_text_box(app)
    assert app.page.input_value("#cizim-metin-girisi") == "Destek"
    app.page.fill("#cizim-metin-girisi", "Direnç")
    app.page.keyboard.press("Enter")
    for _ in range(50):
        if saved(app, count=1)[0]["text"] == "Direnç":
            break
        app.page.wait_for_timeout(100)
    assert saved(app, count=1)[0]["text"] == "Direnç"
    assert app.problems == []


def test_magnet_snaps_price_to_open_high_low_or_close(app):
    app.open()
    app.page.click("#cizim-miknatis")
    assert app.page.get_attribute("#cizim-miknatis", "aria-pressed") == "true"
    pick(app, "yatay")
    click(app, 640, 237)
    wait_count(app, 1)
    [drawing] = saved(app, count=1)
    point = drawing["points"][0]
    candles = app.page.evaluate("async () => (await (await fetch('/api/candles?symbol=THYAO.IS')).json()).candles")
    bar = next(c for c in candles if c["time"] == point["time"])
    assert point["price"] in (bar["open"], bar["high"], bar["low"], bar["close"])
    app.page.click("#cizim-miknatis")  # kapat (ayar bu tarayıcıda saklanır)
    assert app.problems == []


def test_line_menu_offers_rays_and_vertical_lines(app):
    """06.12: tek "Çizgiler" düğmesi küçük bir menü açar; ışın, uzatılmış çizgi, yatay ışın ve dikey çizgi çizilir."""
    app.open()
    app.page.click("#cizgi-menusu-dugmesi")
    items = app.page.locator("#cizgi-menusu [data-arac]")
    assert [items.nth(i).get_attribute("data-arac") for i in range(items.count())] == [
        "trend", "isin", "uzatilmis", "yatay", "yatay-isin", "dikey", "kanal", "catal", "ok", "kalem"]
    app.page.keyboard.press("Escape")
    assert app.page.is_hidden("#cizgi-menusu")

    pick(app, "isin")
    assert tool(app) == "isin" and app.page.get_attribute("#cizgi-menusu-dugmesi", "aria-pressed") == "true"
    assert app.page.get_attribute("#cizgi-menusu-dugmesi", "data-secim") == "isin"
    click(app, 300, 250)
    click(app, 400, 200)
    wait_count(app, 1)
    pick(app, "uzatilmis")
    click(app, 300, 100)
    click(app, 400, 105)
    pick(app, "yatay-isin")
    click(app, 350, 300)
    pick(app, "dikey")
    click(app, 650, 280)
    wait_count(app, 4)
    kinds = [(d["type"], len(d["points"])) for d in saved(app, count=4)]
    assert kinds == [("isin", 2), ("uzatilmis", 2), ("yatay-isin", 1), ("dikey", 1)]

    # Işın ikinci noktanın ötesine uzanır: çizginin devamından tutulup seçilir.
    app.page.keyboard.press("Escape")  # seçim kalkar
    assert app.page.get_attribute("#grafik", "data-secili-cizim") == ""
    click(app, 480, 160)  # (300,250)→(400,200) doğrusunun devamı
    first = saved(app, count=4)[0]
    assert app.page.get_attribute("#grafik", "data-secili-cizim") == first["id"]
    assert app.problems == []


def test_selected_drawing_color_and_width_can_be_changed(app):
    """06.12: seçili çizimin rengi ve kalınlığı üstteki küçük çubuktan değişir ve kaydedilir."""
    app.open()
    assert app.page.is_hidden("#cizim-stili")
    add_level(app, 250)
    wait_count(app, 1)
    app.page.wait_for_selector("#cizim-stili", state="visible")  # yeni çizim seçili gelir
    app.page.click('#cizim-stili [data-renk="#ef5350"]')
    app.page.click('#cizim-stili [data-kalinlik="4"]')
    for _ in range(50):
        [drawing] = saved(app, count=1)
        if drawing.get("width") == 4 and drawing["color"] == "#ef5350":
            break
        app.page.wait_for_timeout(100)
    assert drawing["color"] == "#ef5350" and drawing["width"] == 4
    assert app.page.get_attribute('#cizim-stili [data-kalinlik="4"]', "aria-pressed") == "true"

    app.page.keyboard.press("Escape")
    assert app.page.is_hidden("#cizim-stili")  # seçim yokken çubuk gizli
    click(app, 700, 250)
    app.page.wait_for_selector("#cizim-stili", state="visible")
    app.page.click("#cizim-stili-sil")
    wait_count(app, 0)
    assert app.page.is_hidden("#cizim-stili")
    assert app.problems == []


# --- 07.12: Fibonacci menüsü ve hacim profili araçları -------------------------------------------------


def menu_items(app, menu):
    items = app.page.locator(f"#{menu}-menusu [data-arac]")
    return [items.nth(i).get_attribute("data-arac") for i in range(items.count())]


def test_fib_menu_offers_five_types_and_each_is_drawn(app):
    app.open()
    app.page.click("#fib-menusu-dugmesi")
    assert menu_items(app, "fib") == FIB_TOOLS
    # Başka menü açılınca bu kapanır; Esc açık menüyü kapatır.
    app.page.click("#cizgi-menusu-dugmesi")
    assert app.page.is_hidden("#fib-menusu") and app.page.is_visible("#cizgi-menusu")
    app.page.keyboard.press("Escape")
    assert app.page.is_hidden("#cizgi-menusu")

    pick(app, "fib-uzatma")
    assert tool(app) == "fib-uzatma" and app.page.get_attribute("#fib-menusu-dugmesi", "aria-pressed") == "true"
    assert app.page.get_attribute("#fib-menusu-dugmesi", "data-secim") == "fib-uzatma"
    assert app.page.get_attribute("#cizgi-menusu-dugmesi", "aria-pressed") == "false"
    click(app, 200, 330)
    click(app, 300, 250)
    wait_count(app, 0)  # üç nokta ister
    click(app, 350, 290)
    wait_count(app, 1)
    pick(app, "fib-kanal")
    click(app, 420, 330)
    click(app, 560, 280)
    click(app, 430, 300)
    wait_count(app, 2)
    pick(app, "fib-zaman")
    click(app, 600, 200)
    click(app, 615, 200)
    wait_count(app, 3)
    pick(app, "fib-yelpaze")
    click(app, 200, 150)
    click(app, 300, 100)
    wait_count(app, 4)
    pick(app, "fib")
    click(app, 700, 320)
    click(app, 760, 220)
    wait_count(app, 5)
    drawings = saved(app, count=5)
    assert [(d["type"], len(d["points"])) for d in drawings] == [
        ("fib-uzatma", 3), ("fib-kanal", 3), ("fib-zaman", 2), ("fib-yelpaze", 2), ("fib", 2)]

    # Zaman bölgesi dikey çizgisinden (her yükseklikte) tutulup seçilir; kalınlığı ince (1) başlar ve değişir.
    app.page.keyboard.press("Escape")
    assert app.page.get_attribute("#grafik", "data-secili-cizim") == ""
    click(app, 600, 60)
    assert app.page.get_attribute("#grafik", "data-secili-cizim") == drawings[2]["id"]
    assert app.page.get_attribute('#cizim-stili [data-kalinlik="1"]', "aria-pressed") == "true"
    app.page.click('#cizim-stili [data-renk="#ff9800"]')
    app._wait("""async () => (await (await fetch('/api/drawings?symbol=THYAO.IS')).json())
              .drawings[2].color === '#ff9800'""", None, 10_000, "Renk kaydedilmedi")
    assert app.problems == []


def test_position_tool_takes_entry_target_stop_and_is_dragged_by_its_box(app):
    """G-2350: üç tıklama (giriş, hedef, stop) bir kutu çizer; içinden tutulup taşınır, yeniden açılınca yerindedir."""
    app.open()
    wait_count(app, 0)
    pick(app, "pozisyon")
    click(app, 400, 220)
    click(app, 600, 120)
    wait_count(app, 0)
    click(app, 600, 260)
    wait_count(app, 1)
    [drawing] = saved(app, count=1)
    entry, target, stop = (point["price"] for point in drawing["points"])
    assert drawing["type"] == "pozisyon" and stop < entry < target
    app.page.keyboard.press("Escape")
    drag(app, (500, 180), (500, 200))
    app._wait("""async (old) => (await (await fetch('/api/drawings?symbol=THYAO.IS')).json())
              .drawings[0].points[0].price < old""", entry, 10_000, "Kutu taşınmadı")
    app.open()
    wait_count(app, 1)
    assert app.problems == []


def candles(app):
    return app.page.evaluate("async () => (await (await fetch('/api/candles?symbol=THYAO.IS')).json()).candles")


def profiles(app, count):
    """Grafikte hesaplanan hacim profilleri (#grafik data-hacim-profilleri): {çizim kimliği: {mum, toplam}}."""
    app._wait("(n) => Object.keys(JSON.parse(document.getElementById('grafik').dataset.hacimProfilleri || '{}'))"
              ".length === n", count, 10_000, f"{count} hacim profili hesaplanmadı")
    return app.page.evaluate("() => JSON.parse(document.getElementById('grafik').dataset.hacimProfilleri)")


def test_volume_profile_fixed_range_and_anchored(app):
    app.open()
    app.page.click("#hacim-menusu-dugmesi")
    assert menu_items(app, "hacim") == VOLUME_TOOLS
    app.page.keyboard.press("Escape")

    pick(app, "hacim-aralik")
    click(app, 300, 250)
    wait_count(app, 0)  # iki nokta ister
    click(app, 600, 260)
    wait_count(app, 1)
    pick(app, "hacim-capa")
    click(app, 500, 200)  # tek tıklama: buradan son muma kadar
    wait_count(app, 2)
    assert tool(app) == "imlec"
    fixed, anchored = saved(app, count=2)
    assert (fixed["type"], len(fixed["points"])) == ("hacim-aralik", 2)
    assert (anchored["type"], len(anchored["points"])) == ("hacim-capa", 1)

    # Profil mumlardan hesaplanır: aralıktaki mum sayısı ve toplam hacim veriyle aynı.
    bars = candles(app)
    start, end = sorted(point["time"] for point in fixed["points"])
    in_range = [bar for bar in bars if start <= bar["time"] <= end]
    from_anchor = [bar for bar in bars if bar["time"] >= anchored["points"][0]["time"]]
    computed = profiles(app, 2)
    assert computed[fixed["id"]]["mum"] == len(in_range) > 5
    assert abs(computed[fixed["id"]]["toplam"] - sum(bar["volume"] for bar in in_range)) <= 1
    assert computed[anchored["id"]]["mum"] == len(from_anchor)
    assert abs(computed[anchored["id"]]["toplam"] - sum(bar["volume"] for bar in from_anchor)) <= 1
    assert from_anchor[-1]["time"] == bars[-1]["time"]  # son muma kadar

    # Sabit aralık profili içinden tutulup seçilir ve silinir.
    app.page.keyboard.press("Escape")
    click(app, 320, 255)
    assert app.page.get_attribute("#grafik", "data-secili-cizim") == fixed["id"]
    app.page.keyboard.press("Delete")
    wait_count(app, 1)
    assert list(profiles(app, 1)) == [anchored["id"]]
    assert app.problems == []


# --- 08.12 (Yağız): dikdörtgen kesik çizgi; çizgi türü ve görünürlük seçimi ----------------------------


def test_rectangle_is_dashed_and_line_style_and_visibility_can_be_changed(app):
    app.open()
    pick(app, "dikdortgen")
    click(app, 300, 150)
    click(app, 500, 300)
    wait_count(app, 1)
    app.page.wait_for_selector("#cizim-stili", state="visible")
    # Dikdörtgen varsayılan olarak kesik çizgiyle: çubukta "Kesik" seçili, görünürlük %100.
    assert app.page.get_attribute('#cizim-stili [data-cizgi-turu="kesik"]', "aria-pressed") == "true"
    assert app.page.get_attribute('#cizim-stili [data-saydamlik="1"]', "aria-pressed") == "true"

    app.page.click('#cizim-stili [data-cizgi-turu="noktali"]')
    app.page.click('#cizim-stili [data-saydamlik="0.5"]')
    for _ in range(50):
        [drawing] = saved(app, count=1)
        if drawing.get("style") == "noktali" and drawing.get("opacity") == 0.5:
            break
        app.page.wait_for_timeout(100)
    assert drawing["style"] == "noktali" and drawing["opacity"] == 0.5
    assert app.page.get_attribute('#cizim-stili [data-cizgi-turu="noktali"]', "aria-pressed") == "true"
    assert app.page.get_attribute('#cizim-stili [data-saydamlik="0.5"]', "aria-pressed") == "true"

    # Yeniden yükleyince seçimler durur.
    app.page.reload()
    app.wait_until_ready()
    wait_count(app, 1)
    [drawing] = saved(app, count=1)
    assert drawing["style"] == "noktali" and drawing["opacity"] == 0.5
    assert app.problems == []


def test_trend_line_can_be_dashed(app):
    app.open()
    pick(app, "trend")
    click(app, 300, 200)
    click(app, 600, 260)
    wait_count(app, 1)
    app.page.wait_for_selector("#cizim-stili", state="visible")
    assert app.page.get_attribute('#cizim-stili [data-cizgi-turu="duz"]', "aria-pressed") == "true"
    app.page.click('#cizim-stili [data-cizgi-turu="kesik"]')
    for _ in range(50):
        [drawing] = saved(app, count=1)
        if drawing.get("style") == "kesik":
            break
        app.page.wait_for_timeout(100)
    assert drawing["style"] == "kesik"
    assert app.problems == []


# --- 12.12 (Yağız): hacim profilinde satır (çubuk) sayısı ayarlanır -------------------------------------


def wait_saved(app, check, count):
    for _ in range(50):
        drawings = saved(app, count=count)
        if check(drawings):
            return drawings
        app.page.wait_for_timeout(100)
    raise AssertionError(f"Kaydedilmedi: {drawings}")


def test_volume_profile_row_count_can_be_changed(app):
    app.open()
    pick(app, "hacim-aralik")
    click(app, 300, 250)
    click(app, 600, 260)
    wait_count(app, 1)
    app.page.wait_for_selector("#cizim-stili", state="visible")
    # Varsayılan 24 satır; alan sadece hacim profilinde görünür.
    assert app.page.is_visible("#cizim-satir")
    assert app.page.input_value("#cizim-satir") == "24"
    [fixed] = saved(app, count=1)
    assert profiles(app, 1)[fixed["id"]]["satir"] == 24

    app.page.fill("#cizim-satir", "120")
    app.page.press("#cizim-satir", "Enter")
    wait_saved(app, lambda d: d[0].get("rows") == 120, 1)
    app._wait("(id) => JSON.parse(document.getElementById('grafik').dataset.hacimProfilleri)[id].satir === 120",
              fixed["id"], 10_000, "Profil 120 satırla çizilmedi")

    # Sınır dışı değer 10–200 aralığına çekilir.
    app.page.fill("#cizim-satir", "999")
    app.page.press("#cizim-satir", "Enter")
    wait_saved(app, lambda d: d[0].get("rows") == 200, 1)
    assert app.page.input_value("#cizim-satir") == "200"

    # Yeni profil son seçilen satır sayısıyla başlar; yeniden yüklenince de durur.
    pick(app, "hacim-capa")
    click(app, 500, 200)
    wait_count(app, 2)
    drawings = wait_saved(app, lambda d: d[1].get("rows") == 200, 2)
    app.page.reload()
    app.wait_until_ready()
    computed = profiles(app, 2)
    assert [computed[d["id"]]["satir"] for d in drawings] == [200, 200]

    # Hacim dışı çizimde alan gizli.
    app.page.keyboard.press("Escape")
    pick(app, "trend")
    click(app, 300, 120)
    click(app, 600, 140)
    wait_count(app, 3)
    app.page.wait_for_selector("#cizim-stili", state="visible")
    assert app.page.is_hidden("#cizim-satir")
    assert "rows" not in saved(app, count=3)[2]
    assert app.problems == []


def test_open_chart_does_not_remove_drawings_that_arrived_meanwhile(app):
    """G-980: sayfa açıkken (başka bilgisayardan) gelen çizim, burada çizince ya da silince kaybolmaz."""
    from vela.ui.drawings import change_drawings

    app.open()
    wait_count(app, 0)
    pick(app, "yatay")
    click(app, 400, 200)
    wait_count(app, 1)
    [own] = saved(app, count=1)
    change_drawings(SYMBOL, [{**own, "id": "uzaktan"}], [])
    pick(app, "yatay")
    click(app, 400, 120)
    wait_count(app, 2)
    assert {own["id"], "uzaktan"} < {drawing["id"] for drawing in saved(app, count=3)}
    app.page.keyboard.press("Delete")  # son çizim seçili kalır
    wait_count(app, 1)
    assert {drawing["id"] for drawing in saved(app, count=2)} == {own["id"], "uzaktan"}
    assert app.problems == []


def test_drawing_before_the_saved_ones_are_loaded_does_not_delete_them(app):
    """G-980: sembole geri dönünce kayıtlı çizimler okunamadıysa, o sırada çizilen onların yerine geçmez."""
    def choose(symbol, legend):
        app.page.fill("#sembol-ara", symbol)
        app.page.press("#sembol-ara", "Enter")
        app.wait_for_legend(legend)

    app.open()
    wait_count(app, 0)
    symbol = app.page.evaluate("() => decodeURIComponent(location.hash.slice(1).split('/')[0])")
    pick(app, "yatay")
    click(app, 400, 200)
    [own] = saved(app, symbol, count=1)
    choose("GARAN", "GARAN.IS · ")
    wait_count(app, 0)
    fail = "**/api/drawings?*"
    app.page.route(fail, lambda route: route.abort() if route.request.method == "GET" else route.continue_())
    choose(symbol.removesuffix(".IS"), f"{symbol} · ")
    app.page.wait_for_selector("#grafik[data-cizim-hatasi]")
    pick(app, "yatay")
    click(app, 400, 120)
    wait_count(app, 1)
    app.page.unroute(fail)
    assert own["id"] in {drawing["id"] for drawing in saved(app, symbol, count=2)}


# --- G-2181: hacim profili sağa yaslanabilir -------------------------------------------------------------


def bar_pixels(app, x):
    """Profil çubuklarının (yeşil ya da kırmızı, mumdan soluk) x sütununda kapladığı piksel sayısı."""
    return app.page.evaluate("""(x) => {
      let found = 0;
      for (const canvas of document.querySelectorAll('#grafik canvas')) {
        const box = canvas.getBoundingClientRect();
        const host = document.getElementById('grafik').getBoundingClientRect();
        const at = Math.round((host.left + x - box.left) * canvas.width / box.width);
        if (at < 0 || at >= canvas.width) continue;
        const data = canvas.getContext('2d').getImageData(at, 0, 1, canvas.height).data;
        for (let i = 0; i < data.length; i += 4) {
          if (data[i + 3] > 80 && data[i + 3] < 220 && Math.abs(data[i] - data[i + 1]) > 60) found += 1;
        }
      }
      return found;
    }""", x)


def test_volume_profile_can_lean_right(app):
    app.open()
    pick(app, "hacim-aralik")
    click(app, 300, 250)
    click(app, 600, 260)
    wait_count(app, 1)
    app.page.wait_for_selector("#cizim-stili", state="visible")
    [fixed] = saved(app, count=1)
    assert "side" not in fixed
    assert profiles(app, 1)[fixed["id"]]["yon"] == "sol"
    assert app.page.get_attribute("[data-profil-yonu=sol]", "aria-pressed") == "true"
    left_before, right_before = bar_pixels(app, 306), bar_pixels(app, 594)
    assert left_before > right_before

    app.page.click("[data-profil-yonu=sag]")
    wait_saved(app, lambda d: d[0].get("side") == "sag", 1)
    app._wait("(id) => JSON.parse(document.getElementById('grafik').dataset.hacimProfilleri)[id].yon === 'sag'",
              fixed["id"], 10_000, "Profil sağa yaslanmadı")
    app.page.wait_for_timeout(200)
    assert bar_pixels(app, 594) > bar_pixels(app, 306)

    # Yeni profil son seçilen kenarla başlar; yeniden yüklenince de durur, sola dönünce alan silinir.
    pick(app, "hacim-capa")
    click(app, 500, 200)
    wait_count(app, 2)
    drawings = wait_saved(app, lambda d: d[1].get("side") == "sag", 2)
    app.page.reload()
    app.wait_until_ready()
    computed = profiles(app, 2)
    assert [computed[d["id"]]["yon"] for d in drawings] == ["sag", "sag"]
    assert app.problems == []


def test_volume_profile_goes_back_to_the_left(app):
    app.open()
    pick(app, "hacim-aralik")
    click(app, 300, 250)
    click(app, 600, 260)
    wait_count(app, 1)
    app.page.click("[data-profil-yonu=sag]")
    wait_saved(app, lambda d: d[0].get("side") == "sag", 1)
    app.page.click("[data-profil-yonu=sol]")
    wait_saved(app, lambda d: "side" not in d[0], 1)
    assert app.problems == []


def test_volume_profile_moves_to_the_right_of_the_last_candle(app):
    """G-2340, yalnız çapalı profil: çubuklar son mumun sağındaki boşlukta durur, mumların üstünde çubuk kalmaz; yenilemede yeri korunur."""
    app.open()
    pick(app, "hacim-aralik")
    click(app, 300, 250)
    click(app, 600, 260)
    wait_count(app, 1)
    assert app.page.locator("[data-profil-yonu]:visible").count() == 2  # sabit aralıkta bu yer yok
    app.page.keyboard.press("Delete")
    wait_count(app, 0)
    pick(app, "hacim-capa")
    click(app, 300, 250)
    wait_count(app, 1)
    width = app.page.evaluate("() => document.querySelector('#grafik canvas').clientWidth")
    app.page.wait_for_timeout(300)  # profil çizilsin
    before, over_candles = bar_pixels(app, width - 25), bar_pixels(app, 330)
    assert over_candles > 0
    app.page.click("[data-profil-yonu=son]")
    [drawing] = wait_saved(app, lambda d: d[0].get("side") == "son", 1)
    for _ in range(2):
        app._wait("(id) => JSON.parse(document.getElementById('grafik').dataset.hacimProfilleri)[id]?.yon === 'son'",
                  drawing["id"], 10_000, "Profil son mumun sağına taşınmadı")
        app.page.wait_for_timeout(300)
        assert bar_pixels(app, 330) < over_candles / 4
        assert bar_pixels(app, width - 25) > max(before + 100, 2 * bar_pixels(app, width - 150))  # sağdan mumlara doğru uzar
        app.page.reload()
        app.wait_until_ready()

    # Çubuklara tıklamak profili seçer.
    app.page.wait_for_timeout(300)
    click(app, width - 130, app.page.locator("#grafik").bounding_box()["height"] * 0.45)
    app._wait("(id) => document.getElementById('grafik').dataset.seciliCizim === id", drawing["id"], 5_000,
              "Çubuklara tıklayınca profil seçilmedi")
    app.page.click("[data-profil-yonu=sol]")
    wait_saved(app, lambda d: "side" not in d[0], 1)
    assert app.problems == []


def test_pitchfork_arrow_and_free_pen(app):
    """G-2355: çatal üç, ok iki tıklama; kalem basılı tutarak art arda çizer, Esc bırakır, iz gövdesinden taşınır."""
    app.open()
    wait_count(app, 0)
    pick(app, "catal")
    for x, y in ((300, 300), (360, 200), (420, 280)):
        click(app, x, y)
    wait_count(app, 1)
    pick(app, "ok")
    click(app, 600, 120)
    click(app, 660, 160)
    wait_count(app, 2)
    pick(app, "kalem")
    for top in (100, 140):
        app.page.mouse.move(*at(app, 150, top))
        app.page.mouse.down()
        app.page.mouse.move(*at(app, 190, top + 30), steps=8)
        app.page.mouse.move(*at(app, 230, top), steps=8)
        app.page.mouse.up()
    wait_count(app, 4)
    assert app.page.get_attribute("#grafik", "data-cizim-araci") == "kalem"
    app.page.keyboard.press("Escape")
    drawings = saved(app, count=4)
    assert [d["type"] for d in drawings] == ["catal", "ok", "kalem", "kalem"]
    assert 3 <= len(drawings[3]["points"]) <= 12
    app.page.keyboard.press("Escape")
    app.page.mouse.move(*at(app, 170, 155))
    app.page.mouse.down()
    app.page.mouse.move(*at(app, 170, 215), steps=5)
    app.page.mouse.up()
    moved = wait_saved(app, lambda d: d[3]["points"][0]["price"] < drawings[3]["points"][0]["price"], 4)[3]
    assert len(moved["points"]) == len(drawings[3]["points"])
    assert app.problems == []
