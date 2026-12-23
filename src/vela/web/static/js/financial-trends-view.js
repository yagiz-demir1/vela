// Finansallar: oran grafiklerinin sayfa kısmı (G-923): süre düğmeleri, yakınlaştırma, fareyle değer okuma.
// Hesap ve SVG financial-trends.js'de. Aralık bütün panellerde ortaktır.

import { fetchFinancialHistory } from './api.js';
import { $, span } from './dom.js';
import { tableUnit } from './financials.js';
import { DEFAULT_RANGE, ESTIMATED_SERIES, MIN_POINTS, PANELS, RANGES, WIDTH, formatDay, formatNumber, formatPanelValue, indexAt, longTermStats,
  panelSvg, visibleRange, wheelRange, xAt } from './financial-trends.js';
import { withPercent } from './format.js';
import { state } from './state.js';

const RANGE_KEY = 'vela.finansal.sure';
const view = { symbol: null, day: null, loading: false, history: null, zoom: null, range: DEFAULT_RANGE };

function button(text, onClick) {
  const el = document.createElement('button');
  el.type = 'button';
  el.className = 'dugme';
  el.textContent = text;
  el.addEventListener('click', onClick);
  return el;
}

function setZoom(zoom) {
  view.zoom = zoom;
  render();
}

function renderRangeButtons() {
  $('egilim-aralik').replaceChildren(...RANGES.map(([key, label]) => {
    const el = button(label, () => {
      view.range = key;
      try { localStorage.setItem(RANGE_KEY, key); } catch { /* saklama kapalı: seçim bu açılışta geçerli */ }
      setZoom(null);
    });
    el.dataset.aralik = key;
    el.setAttribute('aria-pressed', String(!view.zoom && key === view.range));
    return el;
  }));
  $('egilim-yakin').textContent = view.zoom ? view.zoom.map(formatDay).join(' – ') : 'Yakınlaştır: grafikte sürükle ya da Ctrl + tekerlek';
  $('egilim-sifirla').hidden = !view.zoom;
}

/** Oranlarda büyük değer ve 10 yıla göre yeri; çok serili panelde renk anahtarı ve son değerler. */
function summary(panel, data, stats, divisor, clipped) {
  const box = document.createElement('div');
  box.className = 'egilim-ozet';
  if (panel.single) {
    box.append(span('simdi', formatPanelValue(data[0].at(-1), panel)));
    if (stats) {
      box.append(span('konum', `${stats.years} yılın ortancası ${formatPanelValue(stats.median, panel)}`));
      if (stats.lower !== null) box.append(span('konum', `daha düşük olduğu günler: ${withPercent(String(stats.lower))}`));
    }
    if (clipped !== null) box.append(span('konum', `en yüksek ${formatNumber(clipped)} (grafikte kesildi)`));
    return box;
  }
  panel.series.forEach(([, name, color], s) => {
    const key = span('anahtar', '');
    const swatch = document.createElement('i');
    swatch.style.background = `var(--ozet-${color})`;
    const value = document.createElement('b');
    value.textContent = formatPanelValue(data[s].at(-1), panel, divisor);
    key.append(swatch, span('', name), value);
    box.append(key);
  });
  return box;
}

/** Grafiğin altındaki açıklama (G-1195): tahmini kısım, hesaplanamayan FAVÖK ya da PEG'deki boşluk. */
function panelReason(panel, data, estimated, missing) {
  const uses = panel.series.map(([key]) => key).filter((key) => ESTIMATED_SERIES.has(key));
  if (uses.length) {
    const guessed = uses.some((key) => estimated[key]?.some((flag, i) => flag && data[panel.series.findIndex(([k]) => k === key)][i] !== null));
    if (guessed) {
      return 'Noktalı çizgi tahminidir: şirket amortismanı yalnız yıllık raporda veriyor; arada FAVÖK, son 12 ayın faaliyet kârına son yıllık amortisman eklenerek hesaplanır. Dolu nokta yıllık rapordaki kesin değerdir.';
    }
    const empty = uses.every((key) => data[panel.series.findIndex(([k]) => k === key)].every((value) => value === null));
    if (empty && missing?.length && missing.every(Boolean)) return 'FAVÖK hesaplanamıyor: şirket amortismanı kaynağa standart kalemle vermiyor (sigorta ve finans şirketlerinde olağan).';
  }
  if (panel.key === 'peg' && data[0].some((value) => value === null) && data[0].some((value) => value !== null)) {
    return 'Boşluklar kârın bir yıl öncesine göre artmadığı dönemlerdir: büyüme eksiyken PEG hesaplanmaz. Büyüme sıfıra yaklaşınca PEG sıçrar.';
  }
  return null;
}

function panelCard(panel, unit) {
  const { dates, series } = view.history;
  const [from, to] = visibleRange(dates, view.range, view.zoom, panel);
  const data = panel.series.map(([key]) => series[key].slice(from, to + 1));
  const stats = panel.single ? longTermStats(dates, series[panel.key], data[0].at(-1)) : null;
  const flags = view.history.estimated?.favok?.slice(from, to + 1);
  const estimated = Object.fromEntries(panel.series.filter(([key]) => ESTIMATED_SERIES.has(key)).map(([key]) => [key, flags]));
  const drawn = panelSvg(panel, dates.slice(from, to + 1), data, stats, unit.divisor, estimated);
  const card = document.createElement('figure');
  card.className = 'grafik-karti';
  card.dataset.panel = panel.key;
  const caption = document.createElement('figcaption');
  const title = document.createElement('strong');
  title.textContent = panel.title;
  const note = span('birim', '');
  if (panel.amount) note.append(span('', 'son 12 ay toplamı'), ' · ', span('', unit.label));
  else note.textContent = panel.note ?? '';
  caption.append(title, note);
  card.append(caption, summary(panel, data, stats, unit.divisor, drawn?.clipped ?? null));
  const plot = document.createElement('div');
  plot.className = 'cubuk-grafik egilim-grafik';
  if (drawn) {
    plot.innerHTML = drawn.svg;
    attachPointer(plot.firstElementChild, panel, from, to - from + 1, unit.divisor);
  } else {
    plot.append(span('soluk-not', 'Bu aralıkta değer yok.'));
  }
  card.append(plot);
  const reason = panelReason(panel, data, estimated, view.history.missing?.favok?.slice(from, to + 1));
  if (reason) card.append(span('soluk-not egilim-neden', reason));
  return card;
}

function showTip(event, panel, index, divisor) {
  const tip = $('egilim-ipucu');
  tip.replaceChildren(span('', formatDay(view.history.dates[index])), ...panel.series.map(([key, name]) => {
    const item = span('deger', '');
    item.append(span('', name), ` ${formatPanelValue(view.history.series[key][index], panel, divisor)}`);
    return item;
  }));
  tip.hidden = false;
  tip.style.left = `${Math.max(4, Math.min(event.clientX + 14, window.innerWidth - tip.offsetWidth - 8))}px`;
  tip.style.top = `${Math.min(event.clientY + 14, window.innerHeight - tip.offsetHeight - 8)}px`;
}

/** Fare: üstünde gezince değer, sürükleyince aralık seçimi, Ctrl + tekerlekle yakınlaştırma, çift tıkla geri alma. */
function attachPointer(svg, panel, from, count, divisor) {
  const { dates } = view.history;
  const selection = svg.querySelector('.secim');
  const cursor = svg.querySelector('.imlec');
  let start = null;
  const at = (event) => {
    const box = svg.getBoundingClientRect();
    return indexAt(((event.clientX - box.left) / box.width) * WIDTH, count);
  };
  const zoomTo = (a, b) => {
    if (b - a + 1 >= MIN_POINTS) setZoom([dates[a], dates[b]]);
  };
  const leave = () => {
    $('egilim-ipucu').hidden = true;
    cursor.setAttribute('visibility', 'hidden');
  };
  svg.addEventListener('pointerdown', (event) => {
    if (event.button !== 0) return;
    start = at(event);
    svg.setPointerCapture(event.pointerId);
  });
  svg.addEventListener('pointermove', (event) => {
    const index = at(event);
    const x = xAt(index, count);
    cursor.setAttribute('x1', x);
    cursor.setAttribute('x2', x);
    cursor.setAttribute('visibility', 'visible');
    if (start !== null) {
      selection.setAttribute('x', Math.min(x, xAt(start, count)));
      selection.setAttribute('width', Math.abs(x - xAt(start, count)));
    }
    showTip(event, panel, from + index, divisor);
  });
  svg.addEventListener('pointerup', (event) => {
    if (start === null) return;
    const [a, b] = [start, at(event)].sort((p, q) => p - q);
    start = null;
    selection.setAttribute('width', 0);
    if (b - a + 1 >= MIN_POINTS) leave();
    zoomTo(from + a, from + b);
  });
  svg.addEventListener('pointercancel', () => {
    start = null;
    selection.setAttribute('width', 0);
    leave();
  });
  svg.addEventListener('pointerleave', leave);
  svg.addEventListener('dblclick', () => setZoom(null));
  svg.addEventListener('wheel', (event) => {
    if (!event.ctrlKey) return; // düz tekerlek sayfayı kaydırır
    event.preventDefault();
    const index = from + at(event);
    const shared = visibleRange(dates, view.range, view.zoom, PANELS.find((item) => item.single));
    leave();
    zoomTo(...wheelRange(...shared, index, event.deltaY < 0 ? 0.7 : 1 / 0.7, dates.length));
  }, { passive: false });
}

function render() {
  renderRangeButtons();
  const { series, currency } = view.history;
  const amounts = PANELS.find((panel) => panel.amount).series.map(([key]) => ({ key, values: series[key] }));
  const unit = tableUnit(amounts, currency, 1e9); // trilyonda net kâr "0,1" görünüyordu (G-1244)
  $('egilim-grafikler').replaceChildren(...PANELS.map((panel) => panelCard(panel, unit)));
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
  if (view.symbol === symbol && (view.loading || (view.history && view.day === day))) return;
  Object.assign(view, { symbol, day, loading: true });
  view.history = null;
  view.zoom = null;
  showMessage('Oran geçmişi yükleniyor… (ilk açılışta uzun sürebilir)');
  try {
    const history = await fetchFinancialHistory(symbol);
    if (view.symbol !== symbol) return;
    if (!history.available) {
      showMessage(history.message);
      return;
    }
    view.history = history;
    showMessage('');
    $('egilim-uyari').textContent = history.note ?? '';
    render();
  } catch (error) {
    if (view.symbol !== symbol) return;
    showMessage('Oran geçmişi alınamadı: ' + error.message); // geçmiş boş kaldığı için sonraki açılışta yeniden denenir
  } finally {
    if (view.symbol === symbol) view.loading = false;
  }
}

export function setupTrends() {
  try {
    const saved = localStorage.getItem(RANGE_KEY);
    if (RANGES.some(([key]) => key === saved)) view.range = saved;
  } catch { /* saklama kapalı: varsayılan süre */ }
  $('egilim-sifirla').addEventListener('click', () => setZoom(null));
}
