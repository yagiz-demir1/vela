// Sayfa geçişi (G-101): grafik (ana ekran), yapay zeka araştırması ve tarayıcı; aynı anda biri açıktır.
// Sayfa adı <body data-sayfa> üzerinde durur; CSS ana ekranı ona göre gizler.

// Başlık grupları: birkaç sayfa tek başlık altında; alt başlıkları sayfanın üstündeki şeritte durur. Üstteki düğme
// grubun son açılan alt sayfasını açar.
// - Strateji atölyesi (06.12): geçmiş, ileri test ve araştırma. G-540 (12.12): ileri test sekmesi kalktı,
//   yerine Strateji fikirleri'nin sağında çapraz test. G-830 (19.12): ikisinin arasında parametre arama.
//   G-2025 (28.12): bu üçü atölyenin içinde ikinci bir grup: "Strateji testi"; başlıkları alttaki şeritte.
// - Haberler (07.12): ekonomik takvim; 11.12: başlıklar (resmi duyurular, şirket bildirimleri); G-784 (18.12):
//   haber arşivi. G-1601 (26.12): en solda olaylar.
// - Piyasa bakışı (08.12): genel bakış (piyasa özeti), ısı haritası (G-1110), sektör gezgini (G-380) ve veri sağlığı (G-136).
// - Tarama ve Analiz (G-930, 22.12; adı G-2281): Piyasa bakışının sağında; tarayıcı, faktör testleri, teknik ve temel analiz.
// - Uzun Vade (G-2311): ayrı çalışma alanı; açıkken üst çubukta yalnız onun sekmeleri durur (<body data-alan>).
// G-2280: teknik ve temel analiz şimdilik yalnız "Yakında" yazar.
const GROUPS = {
  atolye: { button: 'sayfa-atolye', nav: 'atolye-sekmeleri', first: 'gecmis', key: 'vela.atolye.sayfa' },
  test: { button: 'sayfa-strateji-testi', nav: 'test-sekmeleri', first: 'arastirma', key: 'vela.test.sayfa' },
  haberler: { button: 'sayfa-haberler', nav: 'haberler-sekmeleri', first: 'takvim', key: 'vela.haberler.sayfa' },
  piyasa: { button: 'sayfa-piyasa-bakisi', nav: 'piyasa-sekmeleri', first: 'piyasa', key: 'vela.piyasa.sayfa' },
  tarama: { button: 'sayfa-tarama-sistemleri', nav: 'tarama-sekmeleri', first: 'tarayici', key: 'vela.tarama.sayfa' },
  uzun: { button: 'sayfa-uzun-vade', nav: 'uzun-sekmeleri', first: 'sepet', key: 'vela.uzun.sayfa' },
};
const PAGES = {
  arastirma: { section: 'arastirma', button: 'sayfa-arastirma', group: 'atolye', inner: 'test' },
  parametre: { section: 'parametre', button: 'sayfa-parametre', group: 'atolye', inner: 'test' }, // G-830: parametre arama
  capraz: { section: 'capraz', button: 'sayfa-capraz', group: 'atolye', inner: 'test' }, // G-540: çapraz test (fikirlerin sağında)
  karma: { section: 'karma', button: 'sayfa-karma', group: 'atolye' }, // G-1430: strateji karması (grafikten taşındı)
  nedensellik: { section: 'nedensellik', button: 'sayfa-nedensellik', group: 'atolye' }, // G-1791: hisseyi ne oynattı, blok blok
  tarayici: { section: 'tarayici', button: 'sayfa-tarayici', group: 'tarama' },
  faktor: { section: 'faktor', button: 'sayfa-faktor', group: 'tarama' }, // faktör testleri (Tarayıcı'nın sağında)
  'teknik-analiz': { section: 'teknik-analiz', button: 'sayfa-teknik-analiz', group: 'tarama' }, // G-2282
  'temel-analiz': { section: 'temel-analiz', button: 'sayfa-temel-analiz', group: 'tarama' },
  sepet: { section: 'sepet', button: 'sayfa-sepet', group: 'uzun' }, // G-2311: Uzun Vade → Sepet
  'sepet-gecmisi': { section: 'sepet-gecmisi', button: 'sayfa-sepet-gecmisi', group: 'uzun' }, // G-2318: Uzun Vade → Geçmiş
  gelecek: { section: 'gelecek', button: 'sayfa-gelecek', group: 'uzun' }, // G-2331: Uzun Vade → Gelecek
  sirketler: { section: 'sirketler', button: 'sayfa-sirketler', group: 'uzun' }, // G-2324: Uzun Vade → Şirketler
  takip: { section: 'takip', button: 'sayfa-takip', group: 'uzun' }, // G-2323: Uzun Vade → Takip
  gecmis: { section: 'gecmis', button: 'sayfa-gecmis', group: 'atolye' }, // G-117: sonuç geçmişi
  piyasa: { section: 'piyasa', button: 'sayfa-piyasa', group: 'piyasa' }, // 06.12: piyasa özeti; 08.12: Piyasa bakışı → Genel bakış
  olaylar: { section: 'olaylar', button: 'sayfa-olaylar', group: 'haberler' }, // G-1601: olaylar cetveli
  takvim: { section: 'takvim', button: 'sayfa-takvim', group: 'haberler' }, // 07.12: ekonomik takvim
  basliklar: { section: 'basliklar', button: 'sayfa-basliklar', group: 'haberler' }, // 11.12: haber başlıkları
  'haber-arsivi': { section: 'haber-arsivi', button: 'sayfa-haber-arsivi', group: 'haberler' }, // G-784: haber arşivi
  gezgin: { section: 'gezgin', button: 'sayfa-gezgin', group: 'piyasa' }, // G-380: sektör gezgini
  'isi-haritasi': { section: 'isi-haritasi', button: 'sayfa-isi-haritasi', group: 'piyasa' }, // G-1110: ısı haritası
  'veri-sagligi': { section: 'veri-sagligi', button: 'sayfa-veri-sagligi', group: 'piyasa' }, // G-136: veri sağlığı
};
const listeners = [];
let strategyPage = null; // Strateji alanında son açık sayfa (null: grafik); Uzun Vade'den oraya dönülür

/** Sayfa bu grupta mı (`inner`: atölyenin içindeki grup)? */
const belongs = (name, group) => isPage(name) && (PAGES[name].group === group || PAGES[name].inner === group);

/** Açık sayfa: 'arastirma', 'tarayici' ya da null (grafik). */
export function currentPage() {
  return document.body.dataset.sayfa || null;
}

/** Bu adda bir sayfa var mı? */
export function isPage(name) {
  return Object.hasOwn(PAGES, name ?? '');
}

/** Sayfayı açar (null: grafiğe döner), dinleyicilere bildirir ve açılan sayfanın açılış işini çalıştırır. */
export function showPage(name) {
  // G-106: ad artık tarayıcı geçmişinden de gelir (history.state); bilinmeyen ad boş ekran bırakmasın, grafik açılsın.
  if (!isPage(name)) name = null;
  const previous = currentPage();
  document.body.dataset.sayfa = name ?? '';
  const longTerm = belongs(name, 'uzun');
  document.body.dataset.alan = longTerm ? 'uzun' : 'strateji';
  document.getElementById('alan-strateji')?.setAttribute('aria-pressed', String(!longTerm));
  if (!longTerm) strategyPage = name;
  for (const [key, page] of Object.entries(PAGES)) {
    const section = document.getElementById(page.section);
    const button = document.getElementById(page.button);
    if (section) section.hidden = key !== name;
    if (button) button.setAttribute('aria-pressed', String(key === name));
  }
  // Gruplar: alt başlık şeridi sadece o grubun sayfalarında görünür; son açılan alt sayfa hatırlanır.
  for (const [key, info] of Object.entries(GROUPS)) {
    const inside = belongs(name, key);
    const nav = document.getElementById(info.nav);
    if (nav) nav.hidden = !inside;
    document.getElementById(info.button)?.setAttribute('aria-pressed', String(inside));
    if (inside) {
      try { localStorage.setItem(info.key, name); } catch { /* saklama kapalı */ }
    }
  }
  if (previous === name) return;
  for (const listener of listeners) listener(name, previous);
  // G-106: açılış işi (ör. araştırmada anahtar ve oturum okuma) sayfa nasıl açılırsa açılsın çalışır:
  // düğmeyle de, tarayıcının geri/ileri tuşuyla da. Sıra eskisi gibi: önce dinleyiciler, sonra açılış işi.
  if (name) PAGES[name].onOpen?.();
}

/** Sayfa değişince çağrılır: listener(yeni, önceki). */
export function onPageChange(listener) {
  listeners.push(listener);
}

/** Düğme sayfayı açar; o sayfa açıkken basılırsa sayfa açık kalır (G-853, 19.12: grafiğe sadece üst çubuktaki
 * "Anasayfa" düğmesi döndürür). `onOpen`: sayfa her açıldığında çalışır. */
export function bindPageButton(name, onOpen) {
  PAGES[name].onOpen = onOpen; // G-106: showPage çağırır; burada ayrıca çağrılmaz (tek basışta iki kez çalışmasın)
  document.getElementById(PAGES[name].button).addEventListener('click', () => {
    showPage(name);
  });
}

/** Grup düğmesi (ör. "Strateji atölyesi", "Haberler"): grubun son açılan alt sayfasını açar; grup açıkken basılırsa
 * açık sayfa yerinde kalır (G-853: grafiğe dönmez). */
export function bindGroupButton(groupName) {
  const info = GROUPS[groupName];
  document.getElementById(info.button).addEventListener('click', () => {
    if (belongs(currentPage(), groupName)) return; // G-853: grafiğe sadece "Anasayfa" döndürür
    let last = null;
    try { last = localStorage.getItem(info.key); } catch { /* saklama kapalı */ }
    showPage(belongs(last, groupName) ? last : info.first);
  });
}

/** "Strateji atölyesi" düğmesi (06.12) ve içindeki "Strateji testi" (G-2025). */
export function bindWorkshopButton() {
  bindGroupButton('atolye');
  bindGroupButton('test');
}

/** "Strateji | Uzun Vade" seçimi (G-2311). Strateji, o alanda son açık sayfaya döner. */
export function bindWorkspaceSwitch() {
  bindGroupButton('uzun');
  document.getElementById('alan-strateji').addEventListener('click', () => {
    if (belongs(currentPage(), 'uzun')) showPage(strategyPage);
  });
}
