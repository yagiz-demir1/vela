// Sayfa geçişi (G-101): grafik (ana ekran), yapay zeka araştırması ve tarayıcı; aynı anda biri açıktır.
// Sayfa adı <body data-sayfa> üzerinde durur; CSS ana ekranı ona göre gizler.

// Başlık grupları: birkaç sayfa tek başlık altında; alt başlıkları sayfanın üstündeki şeritte durur. Üstteki düğme
// grubun son açılan alt sayfasını açar.
// - Strateji atölyesi (06.12): geçmiş, ileri test ve araştırma. G-540 (12.12): ileri test sekmesi kalktı,
//   yerine Strateji fikirleri'nin sağında çapraz test. G-830 (19.12): ikisinin arasında parametre arama.
// - Haberler (07.12): ekonomik takvim; 11.12: başlıklar (resmi duyurular, şirket bildirimleri); G-784 (18.12):
//   haber arşivi. G-1601 (26.12): en solda olaylar.
// - Piyasa bakışı (08.12): genel bakış (piyasa özeti), ısı haritası (G-1110), sektör gezgini (G-380) ve veri sağlığı (G-136).
// - Tarama sistemleri (G-930, 22.12): Piyasa bakışının sağında; tarayıcı ve faktör testleri.
const GROUPS = {
  atolye: { button: 'sayfa-atolye', nav: 'atolye-sekmeleri', first: 'gecmis', key: 'vela.atolye.sayfa' },
  haberler: { button: 'sayfa-haberler', nav: 'haberler-sekmeleri', first: 'takvim', key: 'vela.haberler.sayfa' },
  piyasa: { button: 'sayfa-piyasa-bakisi', nav: 'piyasa-sekmeleri', first: 'piyasa', key: 'vela.piyasa.sayfa' },
  tarama: { button: 'sayfa-tarama-sistemleri', nav: 'tarama-sekmeleri', first: 'tarayici', key: 'vela.tarama.sayfa' },
};
const PAGES = {
  arastirma: { section: 'arastirma', button: 'sayfa-arastirma', group: 'atolye' },
  parametre: { section: 'parametre', button: 'sayfa-parametre', group: 'atolye' }, // G-830: parametre arama
  capraz: { section: 'capraz', button: 'sayfa-capraz', group: 'atolye' }, // G-540: çapraz test (fikirlerin sağında)
  karma: { section: 'karma', button: 'sayfa-karma', group: 'atolye' }, // G-1430: strateji karması (grafikten taşındı)
  nedensellik: { section: 'nedensellik', button: 'sayfa-nedensellik', group: 'atolye' }, // G-1791: hisseyi ne oynattı, blok blok
  tarayici: { section: 'tarayici', button: 'sayfa-tarayici', group: 'tarama' },
  faktor: { section: 'faktor', button: 'sayfa-faktor', group: 'tarama' }, // faktör testleri (Tarayıcı'nın sağında)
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
  for (const [key, page] of Object.entries(PAGES)) {
    const section = document.getElementById(page.section);
    const button = document.getElementById(page.button);
    if (section) section.hidden = key !== name;
    if (button) button.setAttribute('aria-pressed', String(key === name));
  }
  // Gruplar: alt başlık şeridi sadece o grubun sayfalarında görünür; son açılan alt sayfa hatırlanır.
  const group = name ? PAGES[name].group : undefined;
  for (const [key, info] of Object.entries(GROUPS)) {
    const inside = key === group;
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
    const current = currentPage();
    if (current && PAGES[current].group === groupName) return; // G-853: grafiğe sadece "Anasayfa" döndürür
    let last = null;
    try { last = localStorage.getItem(info.key); } catch { /* saklama kapalı */ }
    showPage(Object.hasOwn(PAGES, last ?? '') && PAGES[last].group === groupName ? last : info.first);
  });
}

/** "Strateji atölyesi" düğmesi (06.12). */
export function bindWorkshopButton() {
  bindGroupButton('atolye');
}
