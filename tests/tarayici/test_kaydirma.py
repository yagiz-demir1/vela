"""12.12 (Yağız): tam sayfalardaki tablolar alttan kesilmez; uzun listede son satıra kaydırılarak inilir.

Sektör gezgininde şirket tablosu, Strateji fikirlerinde aday tablosu kesiliyordu: tablo çerçevesi (`overflow: hidden`)
dikey flex kolonunda küçülüyor, kolon kaymıyordu. Test her görünen tablonun sonuna 120 satır ekler, kaydırılabilen
(auto/scroll) üst kutuları kaydırır ve son satırın ekranda göründüğünü (üstünde başka öğe olmadan) denetler.
Gerçek pencere boyutu (1920x940, Windows'ta görev çubuğu ve başlıkla) kullanılır.
"""

from sayfa import GUIDE_SEEN_SCRIPT, AppPage

PAGES = [("sayfa-piyasa-bakisi", s) for s in ["piyasa", "gezgin", "veri-sagligi"]] + \
        [("sayfa-tarama-sistemleri", s) for s in ["tarayici", "faktor"]] + \
        [("sayfa-atolye", s) for s in ["gecmis", "arastirma", "capraz", "karma"]] + \
        [("sayfa-haberler", s) for s in ["takvim", "basliklar"]]
LAST_ROWS_REACHABLE = """() => {
  const out = [];
  for (const frame of document.querySelectorAll('.tablo-cercevesi')) {
    if (!frame.offsetParent) continue;
    const body = frame.querySelector('tbody') ?? frame.querySelector('table');
    if (!body) continue;
    for (let i = 0; i < 120; i++) { const tr = document.createElement('tr'); const td = document.createElement('td'); td.textContent = 'x' + i; tr.append(td); body.append(tr); }
    const last = body.lastElementChild;
    for (let e = last.parentElement; e; e = e.parentElement) {
      if (!['auto','scroll'].includes(getComputedStyle(e).overflowY)) continue;
      const box = e.getBoundingClientRect(); e.scrollTop += last.getBoundingClientRect().bottom - Math.min(box.bottom, innerHeight); }
    const r = last.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + 3, r.top + r.height / 2);
    const ok = r.bottom <= innerHeight && hit && last.contains(hit);
    body.querySelectorAll('tr').forEach((tr) => { if (/^x\d+$/.test(tr.textContent)) tr.remove(); });
    if (!ok) out.push(`${frame.parentElement.className} > ${body.closest('table')?.id} bottom=${Math.round(r.bottom)} hit=${hit?.tagName}.${hit?.className}`);
  }
  return out;
}"""


def test_every_full_page_table_scrolls_to_its_last_row(browser, server):
    context = browser.new_context(viewport={"width": 1920, "height": 940}, locale="tr-TR")
    context.add_init_script(GUIDE_SEEN_SCRIPT)
    app = AppPage(context.new_page(), server.url)
    app.open()
    problems = {}
    for parent, name in PAGES:
        if not app.page.is_visible(f"#sayfa-{name}"):
            app.page.click(f"#{parent}")
        if not app.page.is_visible(f"#sayfa-{name}"):  # G-2025: atölyenin içindeki ikinci başlık
            app.page.click("#sayfa-strateji-testi")
        if app.page.get_attribute(f"#sayfa-{name}", "aria-pressed") != "true":
            app.page.click(f"#sayfa-{name}")
        app.page.wait_for_selector(f"#{name}", state="visible")
        if name == "piyasa":  # G-1880: boş depoda yüze yakın sembol üretilir; yavaş makinede 10 saniyeyi aşar
            app.page.wait_for_function("() => document.getElementById('piyasa-durum').dataset.durum === 'tamam'",
                                       timeout=60_000)
        app.page.wait_for_load_state("networkidle")
        if name == "gezgin":
            app.page.wait_for_selector("#gezgin-sektorler [data-sektor]")  # tablosu yok; kayması test_sektor_gezgini.py'de
        if found := app.page.evaluate(LAST_ROWS_REACHABLE):
            problems[name] = found
    context.close()
    assert problems == {}


WORKSHOP = ["gecmis", "arastirma", "parametre", "capraz", "karma"]
RESULT_AREA = """(id) => {
  const page = document.getElementById(id);
  const area = page.querySelector(':scope > :is(.aday-kolonu, .alt-icerik)');
  const scrolls = page.scrollHeight - page.clientHeight;
  page.scrollTop = page.scrollHeight;
  const box = area.getBoundingClientRect();
  const out = { scrolls, height: Math.round(box.height), sideways: page.scrollWidth - page.clientWidth,
                below: Math.round(box.bottom - page.getBoundingClientRect().bottom), room: page.clientHeight };
  page.scrollTop = 0;
  return out;
}"""


def _workshop_areas(browser, server, size, mix_result=False):
    """Her atölye sayfasında (Geriye dönük testte her kaynakta) sonuç bölümünün ölçüleri."""
    context = browser.new_context(viewport=size, locale="tr-TR")
    context.add_init_script(GUIDE_SEEN_SCRIPT)
    # Sunucu testler arasında ortaktır: başka testin bıraktığı arama sonucu sayfayı haklı olarak uzatır, ölçü rastgele değişirdi.
    context.route("**/api/research/sessions", lambda route: route.fulfill(json=[]))
    app = AppPage(context.new_page(), server.url)
    app.open()
    areas = {}
    for name in WORKSHOP:
        app.open_workshop(name)
        app.page.wait_for_load_state("networkidle")
        if name == "karma" and mix_result:  # G-1854: sonuç bölümü ilk testten sonra görünür
            app.page.evaluate("() => { document.getElementById('portfoy-sonuclar').hidden = false; }")
        if name != "arastirma":
            areas[name] = app.page.evaluate(RESULT_AREA, name)
            continue
        for source in ("kendi", "kosul", "yapay"):
            app.page.evaluate("(s) => document.querySelector(`#arastirma-kaynak :is([data-kaynak=${s}], [data-kip=${s}])`).click()", source)
            if source == "kosul":
                app.page.wait_for_selector("#kosul-giris-satirlari .kural-satiri")
            areas[f"{name}-{source}"] = app.page.evaluate(RESULT_AREA, name)
    context.close()
    return areas


def test_workshop_pages_scroll_as_a_whole_in_a_small_window(browser, server):
    """26.12: küçük pencerede üst form sabit kalıp sonucu ince bir şeride sıkıştırmaz; sayfa sonuna kadar kayar."""
    areas = _workshop_areas(browser, server, {"width": 1100, "height": 620}, mix_result=True)
    for name, area in areas.items():
        assert area["height"] >= min(460, area["room"]) - 1, (name, area)
        assert area["below"] <= 1 and area["sideways"] <= 0, (name, area)
    assert areas["arastirma-kendi"]["scrolls"] > 100 and areas["arastirma-kosul"]["scrolls"] > 100


def test_workshop_pages_do_not_scroll_when_there_is_room(browser, server):
    areas = _workshop_areas(browser, server, {"width": 1920, "height": 1080})
    # Kod kutusu ve koşul formu açıkken üst kısım bu pencerede de uzundur; oralarda sayfa biraz kayabilir.
    long_forms = {"arastirma-kendi", "arastirma-kosul"}
    assert {name: area for name, area in areas.items() if area["scrolls"] > 0 and name not in long_forms} == {}
