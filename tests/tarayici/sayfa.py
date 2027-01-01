"""Tarayıcıyı açma ve sayfayı izleme yardımcıları (G-079): testler ve ekran görüntüsü betiği birlikte kullanır.

Önce bilgisayarda kurulu Chrome denenir (GitHub'ın sunucularında hazır), olmazsa Playwright'ın kendi Chromium'u.
"""

PAGE_SIZE = {"width": 1440, "height": 900}
# Bir öğe ya da koşul için en çok bekleme (Playwright'ın kendi varsayılanı 30 sn). Sayfa sahte veriyle bu
# bilgisayarda çalışır, her şey 1–2 sn'de gelir; ekran bozulunca her test 30 sn beklemesin (01.12: ajanın
# başarısız bir denemesi bu yüzden 28 dakika sürdü).
DEFAULT_TIMEOUT = 10_000

# G-201: ilk açılış rehberi görülmüş sayılır; yoksa her yeni tarayıcı bağlamında açılır ve testlerin tıkladığı
# öğelerin üstünde durur. Rehberin kendi testi bu betiği eklemez (`fresh_app`).
GUIDE_SEEN_SCRIPT = "try { localStorage.setItem('vela.rehber', 'goruldu'); } catch (e) {}"

# Grafik yüklendi ya da hata mesajı çıktı: ikisinden biri olunca sayfa hazırdır.
# Yükleme ve hacim yazıları sayfanın dilinde gelir: üç dil de tanınmazsa bekleyiş sayfa kurulmadan biter ve ilk tıklama boşa gider.
READY_SCRIPT = """() => {
  const LOADING = ['Yükleniyor…', 'Loading…', 'Wird geladen…'];
  const status = document.getElementById('durum')?.textContent ?? '';
  const legend = document.getElementById('mum-bilgisi')?.textContent ?? '';
  return (status && !LOADING.includes(status)) || /Hacim|Volum/.test(legend);
}"""


def launch_browser(playwright):
    """Chromium tabanlı tarayıcıyı başlatır. Açılamazsa RuntimeError (son hatayla)."""
    return launch_chromium(playwright.chromium)


def launch_chromium(chromium, **extra):
    """Önce kurulu Chrome'u, yoksa Playwright'ın Chromium'unu açar. `extra`: `launch` seçenekleri."""
    last_error = None
    for options in ({"channel": "chrome"}, {}):
        try:
            return chromium.launch(**options, **extra)
        except Exception as error:  # kurulu değil ya da açılamadı; sıradakini dene
            last_error = error
    raise RuntimeError(f"Tarayıcı açılamadı: {last_error}")


class AppPage:
    """Uygulama sayfası ve sayfada görülen sorunlar (konsol hataları, JavaScript hataları, 4xx/5xx cevaplar)."""

    def __init__(self, page, base_url: str):
        self.page = page
        self.base_url = base_url
        self.problems: list[str] = []
        page.set_default_timeout(DEFAULT_TIMEOUT)
        page.on("console", lambda msg: self.problems.append(f"konsol: {msg.text}") if msg.type == "error" else None)
        page.on("pageerror", lambda error: self.problems.append(f"JavaScript hatası: {error}"))
        page.on("response", lambda response: self.problems.append(f"{response.status} {response.url}")
                if response.status >= 400 else None)

    def open(self, address: str = "") -> None:
        """Sayfayı açar (ör. address="#AAPL/1w") ve grafik ya da hata mesajı gelene kadar bekler."""
        self.page.goto(self.base_url + address)
        self.wait_until_ready()

    def open_workshop(self, name: str) -> None:
        """Strateji atölyesinin alt sayfasını açar (06.12): 'gecmis', 'ileri', 'arastirma' ya da 'capraz'.

        Alt başlıklar ancak atölye açıkken görünür; atölye son açılan alt sayfayla açılır.
        """
        if not self.page.is_visible("#atolye-sekmeleri"):
            self.page.click("#sayfa-atolye")
        if name in ("arastirma", "parametre", "capraz") and not self.page.is_visible("#test-sekmeleri"):
            self.page.click("#sayfa-strateji-testi")  # G-2025: üç test tek başlık altında
        if self.page.get_attribute(f"#sayfa-{name}", "aria-pressed") != "true":
            self.page.click(f"#sayfa-{name}")
        self.wait_for_entrance()

    def open_market(self, name: str) -> None:
        """Piyasa bakışının ('piyasa', 'gezgin', 'veri-sagligi') ya da Tarama sistemlerinin (G-930: 'tarayici',
        'faktor') alt sayfasını açar."""
        nav, group = (("#tarama-sekmeleri", "#sayfa-tarama-sistemleri") if name in ("tarayici", "faktor")
                      else ("#piyasa-sekmeleri", "#sayfa-piyasa-bakisi"))
        if not self.page.is_visible(nav):
            self.page.click(group)
        if self.page.get_attribute(f"#sayfa-{name}", "aria-pressed") != "true":
            self.page.click(f"#sayfa-{name}")
        self.wait_for_entrance()

    def wait_for_entrance(self) -> None:
        """G-1040: sayfa aşağıdan gelerek açılır; ölçüm yapmadan önce gelme animasyonu bitmiş olmalı."""
        self.page.evaluate("""() => Promise.all(document.getAnimations()
            .filter((a) => a.animationName?.startsWith('adi')).map((a) => a.finished.catch(() => {})))""")

    # 10.12 (Yağız): strateji çubuğu sadeleşti; test ayarları "⚙ Test ayarları ▾" menüsünde.
    MENU_BUTTONS = {"test-ayar-menusu": "#test-ayarlari"}

    def reveal(self, selector: str) -> None:
        """Öğe strateji çubuğundaki bir açılır menünün içindeyse ve menü kapalıysa menüyü açar."""
        menu = self.page.evaluate("(s) => document.querySelector(s)?.closest('.menu')?.id ?? null", selector)
        if menu in self.MENU_BUTTONS and not self.page.is_visible(f"#{menu}"):
            self.page.click(self.MENU_BUTTONS[menu])

    def strategy_tab(self, name: str) -> None:
        """Strateji panelinin sekmesini açar."""
        selector = f'[data-alt-sekme="{name}"]'
        self.reveal(selector)
        self.page.click(selector)

    def open_list(self, label: str) -> None:
        """Sağ paneldeki listeyi açar: üstteki düğmeden ya da (G-895) "Daha fazla" menüsünden."""
        button = self.page.locator(f'#liste-secimi button[data-liste]:text-is("{label}")')
        if button.count():
            button.click()
        else:
            self.page.click("#liste-daha-fazla")
            self.page.click(f'#liste-menusu button:text-is("{label}")')
        self._wait("(l) => document.querySelector('#liste-secimi button[aria-pressed=\"true\"]')?.innerText === l",
                   label, 10_000, f"{label} seçilmedi")

    def wait_until_ready(self, timeout: float = 20_000) -> None:
        self._wait(READY_SCRIPT, None, timeout, "Sayfa hazır olmadı (grafik ya da hata mesajı gelmedi)")

    def _wait(self, script: str, arg, timeout: float, what: str) -> None:
        """Bekler; zaman aşımında sayfadaki hataları (JavaScript, konsol, 4xx/5xx) mesaja ekler.

        Neden: sayfa bir JavaScript hatasıyla hiç açılmazsa "20 saniye doldu" demek yetmez; asıl hata
        (ör. içe aktarılan fonksiyon yok) mesajda olmalı ki düzeltilebilsin (G-081'de üç deneme boşa gitti).
        """
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError  # kurulu değilse testler atlanır

        try:
            self.page.wait_for_function(script, arg=arg, timeout=timeout)
        except PlaywrightTimeoutError:
            problems = "\n".join(f"  - {problem}" for problem in self.problems[:10]) or "  (sayfada hata görülmedi)"
            raise AssertionError(f"{what}: {timeout / 1000:g} saniye doldu. Sayfadaki sorunlar:\n{problems}") from None

    def wait_for_legend(self, text: str, timeout: float = 20_000) -> None:
        """Sol üstteki mum bilgisinde `text` görünene ve mumların değerleri (Hacim satırı) gelene kadar bekler.

        Neden ikisi birden: yükleme sırasında başlık hemen değişir, değerler veri gelince yazılır.
        """
        self._wait(
            """(text) => {
              const legend = document.getElementById('mum-bilgisi')?.textContent ?? '';
              return legend.includes(text) && legend.includes('Hacim');
            }""",
            text, timeout, f"Mum bilgisinde {text!r} ve değerler görünmedi")

    def legend(self) -> str:
        return self.page.inner_text("#mum-bilgisi")

    def status(self) -> str:
        return self.page.inner_text("#durum")
