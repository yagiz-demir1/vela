// Ortak DOM yardımcıları (G-110): bütün sayfa modülleri aynı küçük fonksiyonları buradan alır.

export const $ = (id) => document.getElementById(id);

/** Yeni öğe: sınıfı ve metni isteğe bağlı. Metin `textContent` ile yazılır (HTML olarak yorumlanmaz). */
export function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export function span(className, text) {
  return element('span', className, text);
}

/** Üzerine gelince açıklamayı gösteren "?" işareti; içi tek metin ya da alt alta satırlar (öğeler). */
export function tipMark(...content) {
  const mark = span('soru', '?');
  mark.tabIndex = 0;
  const tip = span('soru-metin');
  tip.append(...content);
  tip.setAttribute('role', 'tooltip');
  mark.append(tip);
  return mark;
}

/** Yeni SVG öğesi, nitelikleriyle. */
export function svgNode(tag, attributes = {}) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, String(value));
  return node;
}

/** Test sonucunun notu; "Eksik veri:" ya da "Vadeli seri:" ile başlayan not uyarı kutusunda görünür (G-1161, G-1520). */
export function resultNote(text) {
  return element('p', isDataWarning(text) ? 'uyari-kutusu' : 'not', text);
}

const DATA_WARNING = /^(Eksik veri|Vadeli seri): /;

export function isDataWarning(text) {
  return DATA_WARNING.test(text);
}

/** Uyarının başlığı ve metni ayrı: durum satırında ["Vadeli seri", "CL=F …"]. */
export function splitDataWarning(text) {
  return [text.match(DATA_WARNING)?.[1] ?? 'Eksik veri', text.replace(DATA_WARNING, '')];
}

/** G-1162: "Test varsayılan olarak 01.01.1995'te başladı…" notu (`history.DEFAULT_START_NOTE`). */
export function isDefaultStart(text) {
  return text.startsWith('Test varsayılan olarak ');
}

/** Özet kartı: küçük etiket ve büyük değer (strateji testi, toplu test). */
export function card(label, value, className = '') {
  const node = element('div', 'kart');
  node.append(element('span', 'etiket', label), element('span', `deger ${className}`.trim(), value));
  return node;
}

/** Grafiğin altındaki durum satırı (#durum). Mesaj 4 saniye, hata 8 saniye sonra kendiliğinden silinir;
 *  `retry` ya da `keep` verilmişse kalır (G-1494).
 *  `retry` verilirse mesajın altında "Yeniden dene" düğmesi çıkar (G-909). */
export function setStatus(text, isError = false, retry = null, keep = false) {
  const box = $('durum');
  if (!box) return;
  box.textContent = text ?? '';
  box.classList.remove('yukleniyor');
  if (retry) {
    const button = element('button', 'yeniden-dene', 'Yeniden dene');
    button.type = 'button';
    button.addEventListener('click', retry);
    box.append(button);
  }
  box.classList.toggle('hata', Boolean(isError));
  // G-160: İngilizcede metin çevrildiği için yazı değil sıra numarası karşılaştırılır.
  const turn = String(Number(box.dataset.sira || 0) + 1);
  box.dataset.sira = turn;
  if (text && !retry && !keep) setTimeout(() => { if (box.dataset.sira === turn) box.textContent = ''; }, isError ? 8000 : 4000);
}

/** Fiyat bölmesinin yüksekliği değişince (alt bölme eklenince, ayraç sürüklenince) `callback` çağrılır (G-1494). */
export function onPricePaneResize(chart, callback) {
  const observer = new ResizeObserver(callback);
  const attach = () => { // bölmenin öğesi grafiğin ilk çiziminden sonra oluşur
    const pane = chart.panes()[0]?.getHTMLElement();
    if (pane) observer.observe(pane); else requestAnimationFrame(attach);
  };
  attach();
}

/** Grafik verisi beklenirken: aynı satır, başında dönen simge (G-1180). */
export function setLoading() {
  setStatus('Yükleniyor…', false, null, true); // cevap gelene kadar kalır
  $('durum')?.classList.add('yukleniyor');
}

/**
 * Bir sayfanın kendi durum satırı (ör. #alarm-durum): metin ve `data-durum` (bos, calisiyor, bilgi, tamam, uyari,
 * hata; renk app.css'te). G-440: 18 sayfadaki aynı kopya buraya taşındı.
 */
export function setBoxStatus(id, text, kind = 'bos') {
  const box = $(id);
  box.textContent = text;
  box.dataset.durum = kind;
}

/** G-1680: sayı hapı (etiket ve değer yan yana). "0" sönüktür; renk `kind` ile gelir: hata, uyari, tamam, sifir. */
export function statBox(label, value, kind = '') {
  const box = element('span', `sayi-kutusu ${String(value) === '0' ? 'sifir' : kind}`.trim());
  box.append(element('small', '', label), element('b', '', String(value)));
  return box;
}

/** "Durum: bitti" gibi bir satır; `translate` false: değer veridir (strateji ya da evren adı), çevrilmez. */
export function statusItem(label, value, translate = true) {
  const item = element('span', '', `${label}: `);
  const strong = element('strong', '', value);
  strong.translate = translate;
  item.append(strong);
  return item;
}

/** Metni üzerine gelince (ve klavyeyle odaklanınca okuyucuda) çıkan küçük uyarı işareti. */
export function warningSign(text) {
  const sign = element('span', 'uyari-isareti', '⚠');
  sign.title = text;
  sign.tabIndex = 0;
  sign.setAttribute('role', 'img');
  sign.setAttribute('aria-label', text);
  return sign;
}

/** Büyük rakam (G-1852): adı, değeri, altında küçük satırlar (metin ya da öğe); `notes` varsa adın yanında "?".
 * `tag` "button": basılınca süzen rakam. `warnings`: sonucu şişiren ya da eksik bırakan şeyler, adın yanında ⚠. */
export function bigFigure(name, value, details, notes = [], tag = 'div', warnings = []) {
  const box = element(tag, 'buyuk-rakam');
  if (tag === 'button') box.type = 'button';
  const label = element('span', 'rakam-adi', name);
  if (notes.length) label.append(tipMark(...notes));
  label.append(...warnings.map(warningSign));
  box.append(label, element('strong', '', value), ...details.map((text) => (typeof text === 'string' ? element('small', '', text) : text)));
  return box;
}

/** Sonuç satırı: düz yazı parçaları ve sayı kutuları yan yana; boş parçalar atlanır. */
export function setBoxStats(id, parts, kind = 'bos') {
  const box = $(id);
  box.replaceChildren(...parts.filter(Boolean).map((part) => (typeof part === 'string' ? element('span', '', part) : part)));
  box.dataset.durum = kind;
}

/** Tablonun bütün sütunlarını kaplayan tek bilgi satırı (boş liste, yükleniyor, hata). */
export function messageRow(text, columns) {
  const cell = element('td', 'soluk-not', text);
  cell.colSpan = columns;
  const row = element('tr');
  row.append(cell);
  return row;
}

/** Formda sadece seçili türün alanları (`data-alan`) görünür (alarm ve kağıt işlem formları). */
export function showFieldsOf(formId, selectId) {
  const kind = $(selectId).value;
  for (const label of $(formId).querySelectorAll('[data-alan]')) label.hidden = label.dataset.alan !== kind;
}

const CONFIRM_MS = 3500;

/**
 * İki basışlı onay (silme, üstüne yazma): ilk basış düğmeyi kırmızı yapar ve metnini değiştirir, false döner;
 * süre dolmadan ikinci basış true döner. `prompt`/`confirm` kullanılmaz (tarayıcı testlerini kilitler).
 */
export function confirmFirst(button, text) {
  if (button.dataset.onay === 'bekliyor') {
    clearTimeout(Number(button.dataset.zamanlayici));
    delete button.dataset.onay;
    button.textContent = button.dataset.eskiMetin;
    return true;
  }
  button.dataset.eskiMetin = button.textContent;
  button.dataset.onay = 'bekliyor';
  button.textContent = text;
  button.dataset.zamanlayici = String(setTimeout(() => {
    delete button.dataset.onay;
    button.textContent = button.dataset.eskiMetin;
  }, CONFIRM_MS));
  return false;
}

/** Bekleyen onayı geri alır: düğme başka bir kayda geçtiğinde. */
export function resetConfirm(button) {
  if (button.dataset.onay !== 'bekliyor') return;
  clearTimeout(Number(button.dataset.zamanlayici));
  delete button.dataset.onay;
  button.textContent = button.dataset.eskiMetin;
}

/** Liste (evren) seçeneklerini doldurur: boş liste seçilemez. Saklanan seçim, yoksa `fallback`, o da yoksa ilk dolu
 * liste seçilir (Toplu test ve Bugünkü durum aynı kuralı kullanır). */
export function fillUniverses(select, universes, storageKey, fallback) {
  let saved = null;
  try { saved = localStorage.getItem(storageKey); } catch { /* saklama kapalı: varsayılan liste */ }
  select.replaceChildren(...universes.map((universe) => {
    const option = new Option(`${universe.name} (${universe.count})`, universe.name);
    option.disabled = universe.count === 0;
    return option;
  }));
  const names = universes.filter((universe) => universe.count > 0).map((universe) => universe.name);
  select.value = names.includes(saved) ? saved : (names.includes(fallback) ? fallback : names[0] ?? '');
}

/** Kartların altında tek dar satır (reel getiri satırı, G-118): [etiket, değer, sınıf] üçlülerinden. */
export function statRow(items) {
  const row = element('div', 'kart reel-satiri');
  for (const [label, value, className = ''] of items) {
    const box = span('reel-oge');
    box.append(span('etiket', label), span(`deger ${className}`.trim(), value));
    row.append(box);
  }
  return row;
}
