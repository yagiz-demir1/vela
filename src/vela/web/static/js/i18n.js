// Dil (G-160, 11.12; Deutsch G-450, 12.12): Ayarlar → Dil'den Türkçe, English ya da Deutsch. Seçim bu tarayıcıda saklanır; değişince sayfa
// yeniden yüklenir. English varsayılandır (G-1355); kaynak metinler Türkçedir, Türkçede bu dosya hiçbir şeye dokunmaz.
//
// Nasıl çevrilir: metinler kodda Türkçe kalır; English seçiliyse sayfadaki yazılar (metin düğümleri ve title,
// placeholder, aria-label, alt, label nitelikleri) `i18n/<dil>.json` sözlüğüyle (en.json, de.json) yerinde değiştirilir. Sonradan yazılan
// metinleri (sunucudan gelen hata mesajları dahil) MutationObserver yakalar. Böylece her sayfa modülünü tek tek
// değiştirmek gerekmez.
//   - `exact`: birebir metin → çeviri.
//   - `scoped`: aynı Türkçe kelime yerine göre farklı çevrilecekse, CSS seçici → { metin: çeviri } (ör. tema "Açık" =
//     Light, alarmda "Açık" = On). Öğe seçicinin içindeyse önce buraya bakılır.
//   - `patterns`: "{}" yerine değişken olan metinler; çeviride {1}, {2}… sırasıyla yerleşir. Değişken parça da
//     sözlükte varsa o da çevrilir (ör. "Durum: {}" + "Açık" → "Status: Open"). " · " ile ayrılmış satırların
//     her parçası ayrı çevrilir.
// `translate="no"` olan öğelerin içine (şirket adları, haber başlıkları, kullanıcının yazdığı kod) dokunulmaz.
// Sözlükte olmayan metin Türkçe kalır; `tests/test_ceviri.py` index.html'deki her metnin sözlükte olduğunu denetler.

const KEY = 'vela.dil';
export const LANGUAGES = [['tr', 'Türkçe'], ['en', 'English'], ['de', 'Deutsch']];
const LOCALES = { tr: 'tr-TR', en: 'en-US', de: 'de-DE' };
// Dil seçmemiş kullanıcının dili (G-1355, 24.12: İngilizce; sistemin diline bakılmaz). İlk açılışta kalici.js
// bunu yazar; dil seçmeden eskiden beri kullanan Türkçede kalır. Değişirse index.html'deki küçük betik ve
// kalici.js'teki aynı değer de değişir (tests/test_ceviri.py aynı olduklarını denetler).
export const DEFAULT_LANGUAGE = 'en';
const ATTRIBUTES = ['title', 'placeholder', 'aria-label', 'alt', 'label'];
const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'TEXTAREA', 'CODE', 'KBD', 'SAMP']);

function stored() {
  let value = null;
  try { value = localStorage.getItem(KEY); } catch { /* saklama kapalı */ }
  if (LANGUAGES.some(([code]) => code === value)) return value;
  return typeof window === 'undefined' ? 'tr' : DEFAULT_LANGUAGE; // sayfasız (tests/js): kaynak dil
}

const choice = stored();
export const languageChoice = () => choice;
/** Sayı ve tarih biçimleri için (Intl): Türkçede 'tr-TR', İngilizcede 'en-US', Almancada 'de-DE'. */
export const locale = () => LOCALES[choice] ?? 'tr-TR';

// G-215: English (ya da Deutsch) seçiliyse bu sayfanın sunucuya giden her isteği dili `X-Vela-Dil` başlığıyla bildirir; sunucu
// Gemini'den (nedensellik önerisi, ortak neden, "Gemini ile anlat", araştırma) o dilde cevap ister. Türkçede
// istekler değişmez (sunucunun varsayılanı Türkçe; DEFAULT_LANGUAGE English olduğundan yeni kullanıcıda başlık gider). Başka siteye giden isteklere başlık eklenmez.
if (choice !== 'tr' && typeof window !== 'undefined' && window.fetch) {
  const originalFetch = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    const request = input instanceof Request ? input : null;
    let url;
    try { url = new URL(request ? request.url : String(input), location.href); } catch { return originalFetch(input, init); }
    if (url.origin !== location.origin) return originalFetch(input, init);
    const headers = new Headers(init.headers || (request ? request.headers : undefined));
    headers.set('X-Vela-Dil', choice);
    return originalFetch(input, { ...init, headers });
  };
}

export function setLanguage(code) {
  if (code === choice) return;
  try { localStorage.setItem(KEY, code); } catch { /* saklanamazsa sadece bu açılışta geçerli olmaz */ }
  location.reload();
}

const exact = new Map();
const patterns = []; // { regex, needle, english }
const scoped = []; // [selector, Map]
const cache = new Map();
// G-1407: başka bir hatayı saran kalıplar önce denenir; yoksa içteki "{} için …" kalıbı saran cümleyi de yutardı.
const WRAPPERS = new Set(['Hiçbir sembol ölçülemedi: {}', 'Hiçbir sembol test edilemedi: {}', '{}: {n} sembol ölçülemedi (ör. {}: {})', '{n}. strateji: {}', 'Strateji hiçbir sembolde çalışmadı: {}', 'Strateji çalışırken hata: {}',
  'Kod derlenirken hata: {}', '{}. strateji ({}) hiçbir sembolde çalışmadı: {}', '{}. strateji ({}): geliştirme döneminde veri yok: {}']);
// G-1358: hazır stratejilerin koddaki adları (`names`) ve şirket adının ekleri. Bunlar `translate="no"` öğelerinde de
// görünen metin olarak çevrilir (ad veridir, ama programın verdiği addır); kayıttaki ad değişmez.
export const readyNames = new Set([
  'Ortalama kesişimi', 'RSI dönüşü', 'Momentum 12-1', 'Bollinger kırılımı', 'MACD',
  'Üstel ortalama kesişimi', 'Supertrend', 'ADX trend filtresi', 'Parabolik SAR', 'Bollinger dönüşü',
  'Stokastik dönüşü', 'Donchian kırılımı', 'Keltner kırılımı', 'Ortalama üstü', 'Gün içi her gün',
  'Açılış boşluğu', 'Boşluk ve toparlanma', 'Gecelik', 'Haftanın günü', 'Ay dönümü', 'Kaldıraçlı trend',
  'Oynaklık hedefi', 'Vadeliyle korunma', 'Opsiyonla korunma', 'Yaka', 'Korumalı trend',
  'Stoplu trend', 'Kırılım ve takip eden stop', 'Limitli dip alımı', 'Stoplu boşluk',
]); // çevirileri sözlükte (`exact`)
const SUFFIX = /^(.+?)( \((?:[^()]|\([^()]*\))*\))?$/s;
const COMPANY_NOTE = /^ \((borsadan çıktı|imtiyazlı|battı|eski (?:Beko Elektronik|Dışbank|KarstadtQuelle|Metro AG))\)$/;

export function readyText(text) {
  const match = SUFFIX.exec(normalize(text));
  if (!match) return text;
  const [, name, rest = ''] = match;
  if (readyNames.has(name)) return t(name) + rest;
  return COMPANY_NOTE.test(rest) ? t(normalize(text)) : text;
}

const normalize = (text) => text.replace(/\s+/g, ' ').trim();
const escapeRegex = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

// "{}": herhangi bir parça; "{n}": sayıyla başlayan parça (ör. "Hacim {n}" gösterge adı "Hacim Ağırlıklı…"yı yakalamasın).
function compile(turkish, english) {
  const text = normalize(turkish);
  const parts = text.split(/\{n?\}/);
  const slots = text.match(/\{n?\}/g) || [];
  const regex = new RegExp(`^${parts.map((part, i) => escapeRegex(part)
    + (i < slots.length ? (slots[i] === '{n}' ? '([-+−–]?[\\d%].*?)' : '(.+?)') : '')).join('')}$`, 's');
  const needle = parts.reduce((longest, part) => (part.length > longest.length ? part : longest), '');
  return { regex, needle, english, size: WRAPPERS.has(text) ? Infinity : parts.join('').length };
}

export function loadDictionary(dictionary) {
  for (const [turkish, english] of Object.entries(dictionary.exact || {})) exact.set(normalize(turkish), english);
  for (const [turkish, english] of Object.entries(dictionary.patterns || {})) patterns.push(compile(turkish, english));
  patterns.sort((a, b) => (a.size === b.size ? 0 : b.size - a.size)); // önce en özgül kalıp
  for (const [selector, entries] of Object.entries(dictionary.scoped || {})) {
    scoped.push([selector, new Map(Object.entries(entries).map(([tr, en]) => [normalize(tr), en]))]);
  }
  cache.clear();
}

// Türkçe yazılmış sayı: "%44,8", "−%4,6", "0,337", "1.234,5". Ondalık virgülü 3 haneli ve tam kısmı 0 değilse
// ("1,234") İngilizce binlik olabilir: dokunulmaz. Sadece kalıbın değişken parçalarına uygulanır (sözlükten geçen
// Türkçe metin); arayüzün kendi biçimlediği sayılar zaten seçili dildedir.
// Almanca (G-450): ayraçlar Türkçeyle aynı (1.234,5); sadece yüzde işareti boşlukla sona geçer ("44,8 %").
const TURKISH_NUMBER = /(?<![\w.,%])([-+−]?)(%?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(?![\w,%]|\.\d)/gu;

export function localNumbers(text, language = choice) {
  if (language !== 'en' && language !== 'de') return text;
  return text.replace(TURKISH_NUMBER, (whole, sign, percent, integer, fraction) => {
    if (language === 'de') return percent ? `${sign}${integer}${fraction !== undefined ? `,${fraction}` : ''} %` : whole;
    const english = fraction !== undefined && (fraction.length !== 3 || /^0+$/.test(integer));
    if (!percent && !english) return whole;
    const digits = integer.replace(/\./g, '').replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return `${sign}${digits}${fraction !== undefined ? `.${fraction}` : ''}${percent ? '%' : ''}`;
  });
}

/**
 * Metni seçili dile çevirir; Türkçede ya da sözlükte yoksa olduğu gibi döner.
 * `maps`: öğeye uyan `scoped` sözlükleri (önce bunlara bakılır, kalıbın değişken parçaları dahil).
 */
export function t(text, depth = 0, maps = []) {
  if (choice === 'tr' || typeof text !== 'string') return text;
  const key = normalize(text);
  if (!key || !/\p{L}/u.test(key)) return text;
  const cached = !maps.length;
  if (cached && cache.has(key)) {
    const hit = cache.get(key);
    return hit === key ? text : hit; // sözlükte yok: gelen metin aynen (kendi boşluklarıyla) döner
  }
  let result;
  for (const entries of maps) if (result === undefined) result = entries.get(key);
  if (result === undefined) result = exact.get(key);
  if (result === undefined && depth < 6) {
    for (const pattern of patterns) {
      if (pattern.needle && !key.includes(pattern.needle)) continue;
      const match = pattern.regex.exec(key);
      if (!match) continue;
      result = pattern.english.replace(/\{(\d+)\}/g, (_, n) => localNumbers(t(match[Number(n)] ?? '', depth + 1, maps)));
      break;
    }
  }
  // "A · B · C" gibi parçalı satırlar (başlıklar, özetler): bütünü sözlükte yoksa her parça ayrı çevrilir.
  if (result === undefined && key.includes(' · ')) {
    const parts = key.split(' · ');
    const translated = parts.map((part) => t(part, depth + 1, maps));
    if (translated.some((part, i) => part !== parts[i])) result = translated.join(' · ');
  }
  if (cached && depth === 0) {
    if (cache.size > 5000) cache.clear(); // değişen sayılı metinler (ör. tuvaldeki ölçüm) birikmesin
    cache.set(key, result ?? key);
  }
  return result ?? text;
}

function skipped(element) {
  return !element || SKIP_TAGS.has(element.tagName) || element.isContentEditable
    || Boolean(element.closest('[translate="no"]'));
}

// Nitelikler (ipucu, placeholder) metin kutusunda da çevrilir; içerik çevrilmez.
function attributesSkipped(element) {
  return !element || element.tagName === 'SCRIPT' || element.tagName === 'STYLE'
    || Boolean(element.closest('[translate="no"]'));
}

// Seçiciye bağlı çeviri varsa o, yoksa genel çeviri.
function translateIn(element, text) {
  const maps = scoped.length ? scoped.filter(([selector]) => element.closest(selector)).map(([, entries]) => entries) : [];
  return t(text, 0, maps);
}

function translateText(node) {
  const element = node.parentElement;
  if (!element || SKIP_TAGS.has(element.tagName) || element.isContentEditable) return;
  const text = node.data;
  const translated = element.closest('[translate="no"]') ? readyText(text) : translateIn(element, text);
  if (translated === text) return;
  const lead = text.match(/^\s*/)[0];
  const trail = text.match(/\s*$/)[0];
  const value = lead + translated + trail;
  if (value !== text) node.data = value;
}

function translateAttributes(element) {
  if (attributesSkipped(element)) return;
  for (const name of ATTRIBUTES) {
    const value = element.getAttribute(name);
    if (!value) continue;
    const translated = translateIn(element, value);
    if (translated !== value) element.setAttribute(name, translated);
  }
}

export function translateTree(root) {
  if (choice === 'tr' || !root) return;
  if (root.nodeType === Node.TEXT_NODE) { translateText(root); return; }
  if (root.nodeType !== Node.ELEMENT_NODE && root.nodeType !== Node.DOCUMENT_FRAGMENT_NODE) return;
  if (root.nodeType === Node.ELEMENT_NODE) {
    translateAttributes(root);
    if (skipped(root)) {
      for (const child of root.childNodes) if (child.nodeType === Node.TEXT_NODE) translateText(child);
      return;
    }
  }
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
    acceptNode: (node) => {
      if (node.nodeType !== Node.ELEMENT_NODE || !skipped(node)) return NodeFilter.FILTER_ACCEPT;
      translateAttributes(node); // metin kutusunun ipucu çevrilir, içi atlanır
      for (const child of node.childNodes) if (child.nodeType === Node.TEXT_NODE) translateText(child); // yalnız hazır adlar
      return NodeFilter.FILTER_REJECT;
    },
  });
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.nodeType === Node.TEXT_NODE) translateText(node);
    else translateAttributes(node);
  }
}

function observe() {
  new MutationObserver((records) => {
    for (const record of records) {
      if (record.type === 'childList') record.addedNodes.forEach(translateTree);
      else if (record.type === 'characterData') translateText(record.target);
      else if (record.type === 'attributes') translateAttributes(record.target);
    }
  }).observe(document.documentElement, {
    subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTES,
  });
}

// Çeviri dilinde sözlük yüklenip sayfa çevrilene kadar sayfa gizli (index.html'deki küçük betik gizler): Türkçe yazılar
// bir an görünüp değişmesin. Sözlük okunamazsa sayfa Türkçe açılır.
export async function startLanguage() {
  if (typeof document === 'undefined') return; // Node testleri (tests/js) sayfasız çalışır
  document.documentElement.lang = choice;
  if (choice === 'tr') return;
  try {
    const response = await fetch(`/static/i18n/${choice}.json`, { signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    loadDictionary(await response.json());
    translateTree(document.documentElement);
    document.title = t(document.title);
    observe();
  } catch (error) {
    console.warn('Çeviri sözlüğü okunamadı:', error);
  } finally {
    document.documentElement.style.visibility = '';
  }
}

await startLanguage();
