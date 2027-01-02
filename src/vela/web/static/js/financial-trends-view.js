// Finansallar: geçmiş grafiğinin sayfa kısmı (G-923, G-1888): tek büyük grafik, süre düğmeleri, yakınlaştırma, fareyle
// değer okuma. Hangi geçmişin çizileceğini üstteki rakamlar seçer. Hesap ve SVG financial-trends.js'de.

import { fetchFinancialHistory } from './api.js';
import { $, span, tipMark } from './dom.js';
import { DOLLAR_UNIT_FROM, tableUnit } from './financials.js';
import { DEFAULT_RANGE, ESTIMATED_SERIES, MIN_POINTS, MIN_REPORTS, PANELS, RANGES, formatDay, formatNumber, formatPanelValue,
  longTermStats, nearest, panelSvg, positions, sparklineSvg, visibleRange, wheelRange } from './financial-trends.js';
import { withPercent } from './format.js';
import { state } from './state.js';

const RANGE_KEY = 'vela.finansal.sure';
const view = { symbol: null, day: null, loading: false, history: null, zoom: null, range: DEFAULT_RANGE, panel: 'fk' };
let drawn = null; // ekrandaki grafik: panel, günler, diziler, yatay yerler
let changed = () => {};

export const selectedPanel = () => view.panel;

/** Rakama basınca onun geçmişi açılır; açık olana basınca grafik kayarak kapanır. */
export function selectPanel(key) {
  view.panel = view.panel === key ? null : key;
  renderTrends();
}

function setZoom(zoom) {
  view.zoom = zoom;
  renderTrends();
}

const panelOf = (key) => PANELS.find((panel) => panel.key === key);

/** Oranın son değeri, uzun dönem ortancası ve küçük çizgisi (üstteki rakam için); geçmiş gelmediyse null. */
/** F/K kutusu: geçmiş gelmeden kaynağın farklı hesaplanmış oranı yazılıp değişmesin; zararda da o yazılmasın (G-2329). */
export function peText(shown) {
  if (view.symbol === state.symbol && view.loading) return '…';
  const profit = view.symbol === state.symbol ? view.history?.series.net_income?.at(-1) : null;
  return profit != null && profit <= 0 ? '–' : shown;
}

export function trendFigure(key) {
  if (!view.history || view.symbol !== state.symbol) return null; // önceki şirketin geçmişi
  const { dates, series } = view.history;
  const [from, to] = visibleRange(dates, view.range, view.zoom, panelOf(key));
  const stats = longTermStats(dates, series[key], series[key].at(-1));
  return { value: series[key].at(-1), median: stats?.median ?? null,
    spark: sparklineSvg(dates.slice(from, to + 1), series[key].slice(from, to + 1)) };
}

const inDollars = () => state.financialUsd && view.history.points.some((point) => point.usd != null);

function pointValue(point, key, panel) {
  const value = point.values[key] ?? null;
  if (!panel.amount || value === null || !inDollars()) return value;
  return point.usd == null ? null : value * point.usd;
}

function amountUnit(panel) {
  if (!panel.amount) return { label: '', divisor: 1 };
  const rows = panel.series.map(([key]) => ({ key, values: view.history.points.map((point) => pointValue(point, key, panel)) }));
  return inDollars() ? tableUnit(rows, 'USD', 1e9, DOLLAR_UNIT_FROM) : tableUnit(rows, view.history.currency, 1e9);
}

function renderRangeButtons() {
  $('egilim-aralik').replaceChildren(...RANGES.map(([key, label]) => {
    const el = document.createElement('button');
    el.type = 'button';
    el.textContent = label;
    el.dataset.aralik = key;
    el.setAttribute('aria-pressed', String(!view.zoom && key === view.range));
    el.addEventListener('click', () => {
      view.range = key;
      try { localStorage.setItem(RANGE_KEY, key); } catch { /* saklama kapalı: seçim bu açılışta geçerli */ }
      setZoom(null);
      $('egilim-aralik').querySelector(`[data-aralik="${key}"]`).focus({ preventScroll: true });
    });
    return el;
  }));
  $('egilim-sifirla').hidden = !view.zoom;
  $('egilim-yakin').textContent = view.zoom ? view.zoom.map(formatDay).join(' – ') : '';
}

/** Grafiğin "?" ipucundaki satırlar: noktaların anlamı, tahmini kısım, hesaplanamayan FAVÖK, PEG'deki boşluk. */
function notes(panel, data, estimated, missing) {
  const lines = [];
  if (panel.single) lines.push('Kesikli çizgi: ortanca (en çok son 10 yıl).', 'Açık bant: günlerin ortadaki yarısı.');
  else {
    lines.push('Her nokta bir bilanço: açıklandığı gün, son 12 ayın toplamıyla.');
    if (panel.amount && inDollars()) lines.push('Tutarlar o günün dolar kuruyla çevrilir.');
    if (drawn.points.some((point) => point.guessed)) lines.push('≈ işaretli gün tahmindir: gerçek açıklanma günü bilinmiyor.');
  }
  const uses = panel.series.map(([key]) => key).filter((key) => ESTIMATED_SERIES.has(key));
  const values = uses.map((key) => data[panel.series.findIndex(([k]) => k === key)]);
  if (uses.some((key, u) => estimated[key]?.some((flag, i) => flag && values[u][i] !== null))) {
    lines.push(panel.single ? 'Noktalı çizgi tahmin: amortisman yalnız yıllık raporda var, arada son yıllık değer eklenir. Dolu nokta kesin değerdir.'
      : 'İçi boş nokta tahmin: amortisman yalnız yıllık raporda var, arada son yıllık değer eklenir.');
  } else if (uses.length && values.every((row) => row.every((value) => value === null)) && missing?.length && missing.every(Boolean)) {
    lines.push('FAVÖK hesaplanamıyor: şirket amortismanı kaynağa standart kalemle vermiyor (sigorta ve finans şirketlerinde olağan).');
  }
  if (panel.key === 'peg') lines.push('PEG = F/K ÷ kâr büyümesi.');
  if (panel.key === 'peg' && data[0].some((value) => value === null) && data[0].some((value) => value !== null)) {
    lines.push('Boşluklar kârın bir yıl öncesine göre artmadığı dönemlerdir: büyüme eksiyken PEG hesaplanmaz. Büyüme sıfıra yaklaşınca PEG sıçrar.');
  }
  if (view.history.note) lines.push(view.history.note);
  lines.push('Yakınlaştır: grafikte sürükle ya da Ctrl + tekerlek');
  return lines;
}

const strong = (text) => {
  const el = document.createElement('b');
  el.textContent = text;
  return el;
};

/** Grafiğin üstündeki satır: `index` gününün değerleri (fare grafikteyken imlecin günü, yoksa son gün). */
function renderLegend(index) {
  const { panel, data, unit, stats, clipped, dates, points } = drawn;
  const items = panel.series.map(([, name, color], s) => {
    const item = span('anahtar');
    const dot = span('tur-noktasi');
    dot.style.setProperty('--renk', `var(--${color})`);
    item.append(dot, span('', name), strong(formatPanelValue(data[s][index], panel, unit.divisor)));
    return item;
  });
  if (panel.amount) items.push(span('soluk', unit.label));
  if (stats) {
    const median = span('anahtar');
    median.append(span('kesik-ornek'), span('', `${stats.years} yılın ortancası`), strong(formatPanelValue(stats.median, panel)));
    items.push(median);
    if (stats.lower !== null) {
      const lower = span('anahtar');
      lower.append(span('', 'daha düşük olduğu günler:'), strong(withPercent(String(stats.lower))));
      items.push(lower);
    }
  }
  if (clipped !== null) items.push(span('soluk', `en yüksek ${formatNumber(clipped)} (grafikte kesildi)`));
  if (points) {
    const when = span('soluk egilim-gun');
    when.append(span('', points[index].period), ' · ', span('', `açıklandı ${points[index].guessed ? '≈ ' : ''}${formatDay(dates[index])}`));
    items.push(when);
  } else items.push(span('soluk egilim-gun', formatDay(dates[index])));
  $('egilim-ozet').replaceChildren(...items);
}

function drawPanel(panel) {
  const { dates, series, points } = view.history;
  const [from, to] = visibleRange(dates, view.range, view.zoom, panel);
  const axis = dates.slice(from, to + 1);
  // İlk bilanço, günlük oranların başladığı günden birkaç gün önce açıklanmıştır: eksen onu da kapsar.
  if (!panel.single && from === 0 && points[0]?.day < axis[0]) axis.unshift(points[0].day);
  const shown = panel.single ? null : points.filter((point) => point.day >= axis[0] && point.day <= axis.at(-1));
  const days = shown ? shown.map((point) => point.day) : axis;
  const data = panel.series.map(([key]) => (shown ? shown.map((point) => pointValue(point, key, panel)) : series[key].slice(from, to + 1)));
  const flags = shown ? shown.map((point) => point.estimated) : view.history.estimated?.favok?.slice(from, to + 1);
  const estimated = Object.fromEntries(panel.series.filter(([key]) => ESTIMATED_SERIES.has(key)).map(([key]) => [key, flags]));
  const box = $('egilim-grafik');
  const width = Math.max(320, box.clientWidth);
  const unit = amountUnit(panel);
  const stats = panel.single ? longTermStats(dates, series[panel.key], series[panel.key].at(-1)) : null;
  const result = days.length ? panelSvg(panel, days, data, stats, { divisor: unit.divisor, estimated, width, axis }) : null;
  box.dataset.panel = panel.key;
  drawn = { panel, from, to, dates: days, axis, data, unit, stats, points: shown, clipped: result?.clipped ?? null,
    xs: positions(days, width, axis), width };
  if (result) {
    box.innerHTML = result.svg;
    box.firstElementChild.setAttribute('aria-label', `${panel.title} geçmişi`);
    attachPointer(box.firstElementChild);
    renderLegend(days.length - 1);
  } else {
    box.replaceChildren(span('soluk-not', 'Bu aralıkta değer yok.'));
    $('egilim-ozet').replaceChildren();
  }
  const lines = notes(panel, data, estimated, view.history.missing?.favok?.slice(from, to + 1));
  $('egilim-soru').replaceChildren(tipMark(...lines.map((line) => span('', line))));
}

/** Fare: üstünde gezince değer, sürükleyince aralık seçimi, Ctrl + tekerlekle yakınlaştırma, çift tıkla geri alma. */
function attachPointer(svg) {
  const { dates, xs, width, from, axis, points } = drawn;
  const all = view.history.dates;
  const selection = svg.querySelector('.secim');
  const cursor = svg.querySelector('.imlec');
  let start = null;
  const at = (event) => {
    const box = svg.getBoundingClientRect();
    return nearest(((event.clientX - box.left) / box.width) * width, xs);
  };
  const leave = () => {
    cursor.setAttribute('visibility', 'hidden');
    renderLegend(dates.length - 1);
  };
  const stop = () => {
    start = null;
    selection.setAttribute('width', 0);
  };
  svg.addEventListener('pointerdown', (event) => {
    if (event.button !== 0 || event.pointerType === 'touch') return; // dokunma sayfayı kaydırır
    start = at(event);
    svg.setPointerCapture(event.pointerId);
  });
  svg.addEventListener('pointermove', (event) => {
    const index = at(event);
    const x = xs[index];
    cursor.setAttribute('x1', x);
    cursor.setAttribute('x2', x);
    cursor.setAttribute('visibility', 'visible');
    if (start !== null) {
      selection.setAttribute('x', Math.min(x, xs[start]));
      selection.setAttribute('width', Math.abs(x - xs[start]));
    }
    renderLegend(index);
  });
  svg.addEventListener('pointerup', (event) => {
    if (start === null) return;
    const [a, b] = [start, at(event)].sort((p, q) => p - q);
    stop();
    if (b - a + 1 >= (points ? MIN_REPORTS : MIN_POINTS)) setZoom([dates[a], dates[b]]);
  });
  svg.addEventListener('pointercancel', () => { stop(); leave(); });
  svg.addEventListener('pointerleave', leave);
  svg.addEventListener('dblclick', () => setZoom(null));
  svg.addEventListener('wheel', (event) => {
    if (!event.ctrlKey) return; // düz tekerlek sayfayı kaydırır
    event.preventDefault();
    const day = dates[at(event)];
    const index = points ? from + Math.max(0, axis.findIndex((item) => item >= day)) : from + at(event);
    const shared = visibleRange(all, view.range, view.zoom, PANELS.find((item) => item.single));
    const [a, b] = wheelRange(...shared, index, event.deltaY < 0 ? 0.7 : 1 / 0.7, all.length);
    if (b - a + 1 >= MIN_POINTS) setZoom([all[a], all[b]]);
  }, { passive: false });
}

/** Grafiği seçili rakama, süreye ve para birimine göre yeniden çizer. */
export function renderTrends() {
  const panel = panelOf(view.panel);
  $('egilim-kayan').classList.toggle('acik', Boolean(panel));
  if (view.history && panel) {
    renderRangeButtons();
    drawPanel(panel);
  }
  changed();
}

function showMessage(text) {
  $('egilim-mesaj').textContent = text;
  $('egilim-icerik').hidden = Boolean(text);
}

/** Seçili şirketin oran geçmişi; aynı şirkette yıllık/çeyreklik değişince yeniden istenmez, gün değişince yenilenir. */
export async function loadTrends() {
  const { symbol } = state;
  $('finansal-egilim').hidden = false;
  const day = new Date().toDateString();
  if (view.symbol === symbol && (view.loading || (view.history && view.day === day))) {
    if (view.history) renderTrends(); // para birimi değişmiş ya da sekme gizliyken genişlik ölçülememiş olabilir
    return;
  }
  Object.assign(view, { symbol, day, loading: true, history: null, zoom: null });
  changed();
  showMessage('Oran geçmişi yükleniyor… (ilk açılışta uzun sürebilir)');
  try {
    const history = await fetchFinancialHistory(symbol);
    if (view.symbol !== symbol) return;
    if (!history.available) {
      showMessage(history.message);
      return;
    }
    view.history = { ...history, points: history.points ?? [] };
    showMessage('');
    renderTrends();
  } catch (error) {
    if (view.symbol !== symbol) return;
    showMessage('Oran geçmişi alınamadı: ' + error.message); // geçmiş boş kaldığı için sonraki açılışta yeniden denenir
  } finally {
    if (view.symbol === symbol) {
      view.loading = false;
      changed();
    }
  }
}

/** `onChange`: geçmiş gelince ya da seçim değişince üstteki rakamlar yeniden çizilir. */
export function setupTrends(onChange) {
  changed = onChange;
  try {
    const saved = localStorage.getItem(RANGE_KEY);
    if (RANGES.some(([key]) => key === saved)) view.range = saved;
  } catch { /* saklama kapalı: varsayılan süre */ }
  $('egilim-sifirla').addEventListener('click', () => setZoom(null));
  let width = 0;
  new ResizeObserver(() => {
    const now = $('egilim-grafik').clientWidth;
    if (!now || now === width) return;
    width = now;
    if (view.history && panelOf(view.panel)) drawPanel(panelOf(view.panel));
  }).observe($('egilim-grafik'));
}
