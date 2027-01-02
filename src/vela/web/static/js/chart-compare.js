// Grafikte karşılaştırma (G-2343): başka sembollerin kapanışı, ana grafiğin üstünde çizgi olarak.
// Çizgiler ekrandaki ilk mumda ana fiyatla aynı noktadan başlar; kaydırınca başlangıç da kayar. Fiyat ekseni fiyat olarak
// kalır: göstergeler, çizimler ve mumlar yerinden oynamaz; yüzdeler satırlarda ve çizginin eksen etiketinde yazar.

import { LineSeries } from '../vendor/lightweight-charts.standalone.production.mjs';
import { fetchCandles } from './api.js';
import { requestCurrency } from './chart-settings.js';
import { $, element, setStatus, span } from './dom.js';
import { percent, tone } from './format.js';
import { locale } from './i18n.js';
import { displayCode } from './lists.js';
import { state } from './state.js';
import { setupSymbolWindow } from './symbol-window.js';

const KEY = 'vela.karsilastir';
export const MAX_COMPARED = 4;
const COLORS = ['#f5a623', '#b388ff', '#29b6f6', '#ec407a'];
const DAY = 86400;
const LONGEST_GAP = { '1w': 40 * DAY, '1mo': 70 * DAY }; // bundan eski kapanış taşınmaz (ör. borsadan çıkan hisse)

/** Her ana mum için öteki sembolün o ana kadarki son kapanışı; yoksa ya da çok eskiyse null. */
export function closesAt(times, candles, longestGap = 10 * DAY) {
  let next = 0;
  return times.map((time) => {
    while (next < candles.length && candles[next].time <= time) next += 1;
    const last = candles[next - 1];
    return last && time - last.time <= longestGap ? last.close : null;
  });
}

/** Karşılaştırmanın başladığı mum: `from`dan başlayarak iki fiyatın da bulunduğu ilk mum; yoksa -1. */
export function startIndex(main, other, from) {
  for (let i = Math.max(0, from); i < main.length; i += 1) if (main[i] > 0 && other[i] > 0) return i;
  return -1;
}

/** Başlangıçtan bu muma yüzde değişim (kesir); hesaplanamıyorsa null. */
export function changeSince(closes, start, index) {
  return start >= 0 && index >= start && closes[index] > 0 ? closes[index] / closes[start] - 1 : null;
}

function readList() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? '[]');
    return Array.isArray(saved) ? [...new Set(saved.filter((code) => typeof code === 'string'))].slice(0, MAX_COMPARED) : [];
  } catch { return []; }
}

/** `settings()`: güncel Grafik ayarları (para birimi). */
export function setupChartCompare({ chart, settings }) {
  let items = readList().map((symbol) => ({ symbol })); // { symbol, color, closes, start, series, error }
  let request = 0;
  let pointed = -1; // imlecin mumu; -1: son mum
  const list = $('karsilastirma-listesi');
  const mainCloses = () => state.bars.map((bar) => bar.close);
  const shown = () => items.filter((item) => item.symbol !== state.symbol);
  const firstVisible = () => Math.max(0, Math.ceil(chart.timeScale().getVisibleLogicalRange()?.from ?? 0));

  function paint() {
    for (const item of items) item.color ??= COLORS.find((color) => items.every((other) => other.color !== color));
  }

  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(items.map((item) => item.symbol))); } catch { /* bu oturumda geçerli */ }
  }

  function removeLine(item) {
    if (item.series) chart.removeSeries(item.series);
    item.series = null;
  }

  function drawLines() {
    const main = mainCloses();
    const from = firstVisible();
    for (const item of shown()) {
      if (!item.closes) continue;
      const start = startIndex(main, item.closes, from);
      if (item.series && item.start === start) continue;
      item.start = start;
      if (!item.series) {
        item.series = chart.addSeries(LineSeries,
          { color: item.color, lineWidth: 2, priceLineVisible: false, lastValueVisible: false }, 0);
        item.series.attachPrimitive({ priceAxisViews: () => axisLabel(item) });
      }
      const ratio = main[start] / item.closes[start];
      item.series.setData(start < 0 ? [] : state.bars.map((bar, i) => (
        item.closes[i] > 0 ? { time: bar.time, value: item.closes[i] * ratio } : { time: bar.time })));
    }
    drawRows();
  }

  /** Eksen etiketi: çizginin taşındığı fiyat değil, başlangıçtan değişimi. */
  function axisLabel(item) {
    const last = item.closes?.findLastIndex((close) => close > 0) ?? -1;
    const change = last < 0 ? null : changeSince(item.closes, item.start, last);
    if (change === null) return [];
    const price = mainCloses()[item.start] * (1 + change);
    return [{ coordinate: () => item.series?.priceToCoordinate(price) ?? -100, text: () => percent(change, true),
      textColor: () => '#0b0b0b', backColor: () => item.color, visible: () => true, tickVisible: () => true }];
  }

  function row(item, closes, start, color) {
    const info = state.bySymbol.get(item.symbol);
    const box = element('div', 'gosterge-satiri karsilastirma-satiri');
    box.dataset.sembol = item.symbol;
    const dot = span('karsilastirma-rengi', '');
    dot.style.background = color;
    const name = span('etiket', displayCode(item.symbol));
    name.title = info?.name ?? item.symbol;
    const last = pointed >= 0 ? pointed : state.bars.length - 1;
    const change = closes ? changeSince(closes, start, last) : null;
    const text = item.error ? 'veri yok' : change === null ? '–' : percent(change, true);
    box.append(dot, name, span(`degerler ${change === null ? '' : tone(change)}`.trim(), text));
    if (start >= 0) box.title = `Başlangıç: ${new Date(state.bars[start].time * 1000).toLocaleDateString(locale(), { timeZone: 'UTC' })}`;
    return box;
  }

  function drawRows() {
    const others = state.bars.length ? shown() : [];
    const main = mainCloses();
    const nodes = others.map((item) => {
      const box = row(item, item.closes, item.start ?? -1, item.color);
      const remove = element('button', 'gosterge-kaldir', '×');
      remove.type = 'button';
      remove.title = 'Kaldır';
      remove.addEventListener('click', () => drop(item));
      box.append(remove);
      return box;
    });
    if (nodes.length) nodes.unshift(row({ symbol: state.symbol }, main, startIndex(main, main, firstVisible()), 'var(--yazi)'));
    list.replaceChildren(...nodes);
    $('karsilastir-dugmesi').setAttribute('aria-pressed', String(others.length > 0));
  }

  function drop(item) {
    removeLine(item);
    items = items.filter((other) => other !== item);
    save();
    drawRows();
  }

  /** Karşılaştırılanların mumlarını ana grafiğin mumlarına göre yeniden alır. */
  async function load(only = null) {
    const run = only ? request : ++request;
    paint();
    await Promise.all(shown().filter((item) => !only || item === only).map(async (item) => {
      try {
        const currency = requestCurrency(settings(), state.bySymbol.get(item.symbol));
        const { candles } = await fetchCandles(item.symbol, state.timeframe, currency);
        if (run !== request) return;
        item.closes = closesAt(state.bars.map((bar) => bar.time), candles ?? [], LONGEST_GAP[state.timeframe]);
        item.error = !item.closes.some((close) => close > 0);
      } catch (error) {
        if (run !== request) return;
        item.error = true;
        setStatus(`${displayCode(item.symbol)}: ${error.message}`, true);
      }
    }));
    if (run === request) drawLines();
  }

  /** Ana sembol, zaman dilimi ya da para birimi değişiyor: eski çizgiler yeni mumlardan önce kalkar. */
  function clear() {
    request += 1;
    pointed = -1;
    for (const item of items) {
      removeLine(item);
      Object.assign(item, { closes: null, start: -1, error: false });
    }
    drawRows();
  }

  function add(symbol) {
    if (symbol === state.symbol || items.some((item) => item.symbol === symbol)) return;
    if (items.length >= MAX_COMPARED) {
      setStatus(`En fazla ${MAX_COMPARED} sembol karşılaştırılır.`, true);
      return;
    }
    const item = { symbol, start: -1 };
    items.push(item);
    save();
    if (state.bars.length) load(item);
  }

  const openWindow = setupSymbolWindow(() => state.symbols, (symbol) => {
    $('grafik-karsilastir-ara').value = '';
    add(symbol);
  }, { name: 'grafik-karsilastir', top: () => 50 });
  $('karsilastir-dugmesi').addEventListener('click', () => {
    openWindow?.();
    $('grafik-karsilastir-ara').focus();
  });

  let waiting = false;
  chart.timeScale().subscribeVisibleLogicalRangeChange(() => {
    if (waiting || !shown().length) return;
    waiting = true;
    requestAnimationFrame(() => { waiting = false; drawLines(); });
  });

  return {
    clear,
    load: () => load(),
    /** İmlecin mumundaki değerler; `index` -1 ise son mum. */
    point(index) {
      if (pointed === index || !shown().length) return;
      pointed = index;
      drawRows();
    },
  };
}
