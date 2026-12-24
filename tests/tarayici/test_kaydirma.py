"""12.12 (Yağız): tam sayfalardaki tablolar alttan kesilmez; uzun listede son satıra kaydırılarak inilir.

Sektör gezgininde şirket tablosu, Strateji fikirlerinde aday tablosu kesiliyordu: tablo çerçevesi (`overflow: hidden`)
dikey flex kolonunda küçülüyor, kolon kaymıyordu. Test her görünen tablonun sonuna 120 satır ekler, kaydırılabilen
(auto/scroll) üst kutuları kaydırır ve son satırın ekranda göründüğünü (üstünde başka öğe olmadan) denetler.
Gerçek pencere boyutu (1920x940, Windows'ta görev çubuğu ve başlıkla) kullanılır.
"""

from sayfa import GUIDE_SEEN_SCRIPT, AppPage

PAGES = [("sayfa-piyasa-bakisi", s) for s in ["piyasa", "gezgin", "veri-sagligi"]] + \
        [("sayfa-tarama-sistemleri", s) for s in ["tarayici", "faktor"]] + \
        [("sayfa-atolye", s) for s in ["gecmis", "arastirma", "capraz", "karma", "nedensellik"]] + \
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
        if app.page.get_attribute(f"#sayfa-{name}", "aria-pressed") != "true":
            app.page.click(f"#sayfa-{name}")
        app.page.wait_for_selector(f"#{name}", state="visible")
        app.page.wait_for_load_state("networkidle")
        if name == "gezgin":
            app.page.wait_for_selector("#gezgin-tablosu tbody tr[data-sembol]")
        if found := app.page.evaluate(LAST_ROWS_REACHABLE):
            problems[name] = found
    context.close()
    assert problems == {}
