// Tema (10.12): koyu, açık, beş renkli tema (G-1810) ya da sistemin seçimi. Ayarlar penceresinden seçilir, bu tarayıcıda saklanır.
// Renkler CSS değişkenlerinde (`:root[data-tema="acik"]`); grafikler (lightweight-charts) değişkenleri okur ve
// tema değişince `themedChart` ile kaydedilenler yeniden boyanır. Açılışta yanıp sönmesin diye index.html'deki küçük
// betik de aynı anahtarı okuyup `data-tema`'yı ilk çizimden önce koyar: yeni tema oradaki listeye de eklenir.
const KEY = 'vela.tema';
export const THEMES = [['koyu', 'Koyu'], ['acik', 'Açık'], ['gece', 'Gece mavisi'], ['grafit', 'Grafit'], ['kahve', 'Kahve'],
  ['krem', 'Krem'], ['buz', 'Buz mavisi'], ['sistem', 'Sistemle aynı']];
// G-1180 (23.12): üst menü çizgisi, satır şeridi ve yüklenme simgesinin rengi (CSS `--cizgi`).
const LINE_KEY = 'vela.cizgiRengi';
export const LINE_COLORS = [['beyaz', 'Beyaz (açık temada siyah)'], ['mavi', 'Mavi'], ['yesil', 'Yeşil'], ['turuncu', 'Turuncu'], ['mor', 'Mor'], ['sari', 'Sarı']];
const knownLine = (value) => (LINE_COLORS.some(([code]) => code === value) ? value : 'beyaz');

export function lineColorChoice() {
  try { return knownLine(localStorage.getItem(LINE_KEY)); } catch { return 'beyaz'; }
}

export function setLineColor(value) {
  const color = knownLine(value);
  try { localStorage.setItem(LINE_KEY, color); } catch { /* saklama kapalı: bu oturumda geçerli */ }
  document.documentElement.dataset.cizgi = color;
}

const systemLight = window.matchMedia?.('(prefers-color-scheme: light)');
const charts = new Set();

function stored() {
  try {
    const value = localStorage.getItem(KEY);
    return THEMES.some(([code]) => code === value) ? value : 'koyu';
  } catch {
    return 'koyu';
  }
}

let choice = stored();
export const themeChoice = () => choice;

function resolved() {
  if (choice === 'sistem') return systemLight?.matches ? 'acik' : 'koyu';
  return choice;
}

export function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

// lightweight-charts seçenekleri: zemin, yazı, ızgara ve eksen kenarları temadan.
export function chartTheme({ background = '--zemin' } = {}) {
  const grid = cssVar('--izgara');
  const border = cssVar('--kenar');
  return {
    layout: { background: { type: 'solid', color: cssVar(background) }, textColor: cssVar('--ikincil'),
      panes: { separatorColor: border } }, // G-2188: bölme ayırıcısı da temadan
    grid: { vertLines: { color: grid }, horzLines: { color: grid } },
    rightPriceScale: { borderColor: border },
    timeScale: { borderColor: border },
  };
}

// Grafiği kaydeder: tema değişince `options()` (ör. chartTheme) yeniden uygulanır. Kaldırılan grafik atılır.
export function themedChart(chart, options = () => chartTheme()) {
  charts.add([chart, options]);
  return chart;
}

/** Sermaye eğrisini baştan sona sığdırır (G-1492). Kütüphanenin varsayılanı bir güne en az yarım piksel verir: 25 yıllık
 * eğri dar alana sığmaz, başı ya da sonu görünmez. Alan büyüyüp küçülünce aynı dönem görünür kalır. */
export function fitCurve(chart) {
  chart.timeScale().applyOptions({ minBarSpacing: 0.001, lockVisibleTimeRangeOnResize: true });
  chart.timeScale().fitContent();
}

function repaint() {
  for (const entry of [...charts]) {
    try {
      entry[0].applyOptions(entry[1]());
    } catch {
      charts.delete(entry); // chart.remove() sonrası
    }
  }
  window.dispatchEvent(new Event('vela:tema'));
}

export function applyTheme() {
  const name = resolved();
  if (document.documentElement.dataset.tema !== name) {
    document.documentElement.dataset.tema = name;
    repaint();
  }
}

export function setTheme(value) {
  choice = THEMES.some(([code]) => code === value) ? value : 'koyu';
  try { localStorage.setItem(KEY, choice); } catch { /* saklama kapalı: bu oturumda geçerli */ }
  applyTheme();
}

systemLight?.addEventListener?.('change', () => { if (choice === 'sistem') applyTheme(); });
applyTheme();
