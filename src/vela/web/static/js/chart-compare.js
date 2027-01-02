// Grafikte karşılaştırma (G-2343): başka sembollerin kapanışı, ana grafiğin üstünde çizgi olarak.
// "Aynı yüzde ölçeği": çizgiler ekrandaki ilk mumda ana fiyatla aynı noktadan başlar; kaydırınca başlangıç da kayar. Eksende yüzde
// yazar ama çizim fiyatla yapılır: göstergeler, çizimler ve mumlar yerinden oynamaz.
// "Yeni fiyat ölçeği": her sembol kendi fiyatıyla ve kendi ölçeğinde çizilir; ölçeği solda kendi renginde yazar.

import { LineSeries } from '../vendor/lightweight-charts.standalone.production.mjs';
import { fetchCandles } from './api.js';
import { requestCurrency } from './chart-settings.js';
import { $, element, setStatus, span } from './dom.js';
import { formatPrice, percent, priceDecimals, tone } from './format.js';
import { locale } from './i18n.js';
import { displayCode } from './lists.js';
import { scaleMode } from './log-scale.js';
import { state } from './state.js';
import { setupSymbolWindow } from './symbol-window.js';

const KEY = 'vela.karsilastir';
const SCALE_KEY = 'vela.karsilastirOlcek';
const MARGINS = { top: 0.12, bottom: 0.22 }; // ana fiyat ölçeğiyle aynı
const COLUMN = 62; // bir fiyat ölçeğinin genişliği
export const MAX_COMPARED = 4;
const COLORS = ['#f5a623', '#b388ff', '#29b6f6', '#ec407a'];
const DAY = 86400;
const REFILL = -2; // `start`: mumlar değişti, çizgi yeniden dolsun (G-2351)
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

/** Çizginin çarpanı: eksen %0'ı ana sembolün `from` mumundan alır, çizgi kendi başlangıcında o %0'dan geçer. */
export const lineRatio = (main, other, from, start) => main[startIndex(main, main, from)] / other[start];

/** Başlangıçtan bu muma yüzde değişim (kesir); hesaplanamıyorsa null. */
export function changeSince(closes, start, index) {
  return start >= 0 && index >= start && closes[index] > 0 ? closes[index] / closes[start] - 1 : null;
}

/** Ölçekte yazılacak yuvarlak değerler: 1, 2 ya da 5'in katları, en çok `count` aralık. */
export function roundTicks(low, high, count) {
  if (!(high > low) || !(count >= 1)) return [];
  const raw = (high - low) / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= raw * 0.999999);
  const ticks = [];
  for (let i = Math.ceil(low / step); i * step <= high; i += 1) ticks.push(Number((i * step).toPrecision(12)));
  return ticks;
}

function readList() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? '[]');
    return Array.isArray(saved) ? [...new Set(saved.filter((code) => typeof code === 'string'))].slice(0, MAX_COMPARED) : [];
  } catch { return []; }
}

/** `settings()`: güncel Grafik ayarları (para birimi); `onAxis()`: ana serinin eksen yazısı değişti (bkz. `axisFormat`). */
export function setupChartCompare({ chart, settings, onAxis }) {
  let scale = 'yuzde';
  try { if (localStorage.getItem(SCALE_KEY) === 'fiyat') scale = 'fiyat'; } catch { /* saklama kapalı */ }
  let axisInPercent = false;
  let base = 0; // yüzde ekseninin sıfırı: ekrandaki ilk mumun kapanışı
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
      const same = item.series && item.start !== REFILL
        && (scale === 'fiyat' || (item.start === start && item.from === from)); // kendi fiyatı kaydırınca değişmez
      Object.assign(item, { start, from });
      if (same) continue;
      item.series ??= addLine(item);
      const ratio = scale === 'fiyat' ? 1 : lineRatio(main, item.closes, from, start);
      item.series.setData(start < 0 && scale !== 'fiyat' ? [] : state.bars.map((bar, i) => (
        item.closes[i] > 0 ? { time: bar.time, value: item.closes[i] * ratio } : { time: bar.time })));
    }
    updateAxis(main[startIndex(main, main, from)]);
    drawRows();
  }

  function addLine(item) {
    const own = scale === 'fiyat';
    const id = `karsilastirma-${item.symbol}`;
    const series = chart.addSeries(LineSeries, {
      color: item.color, lineWidth: 2, priceLineVisible: false, lastValueVisible: own,
      ...(own ? { priceScaleId: id, priceFormat: { type: 'custom', minMove: 0.0001, formatter: (price) => priceText(item, price) } } : {}),
    }, 0);
    if (own) {
      chart.priceScale(id).applyOptions({ scaleMargins: MARGINS, mode: scaleMode() });
      series.attachPrimitive({ paneViews: () => [{ zOrder: () => 'top', renderer: () => ({ draw: (target) => drawScale(item, target) }) }] });
    } else series.attachPrimitive({ priceAxisViews: () => axisLabel(item) });
    return series;
  }

  function priceText(item, price) {
    const usual = priceDecimals(state.bySymbol.get(item.symbol)?.asset_class);
    return formatPrice(price, Math.abs(price) >= 1 ? usual : 4);
  }

  /** Sembolün kendi fiyat ölçeği: solda, kendi renginde; grafiğin sol üstündeki satırların altında başlar. */
  function drawScale(item, target) {
    target.useMediaCoordinateSpace(({ context, mediaSize }) => {
      const top = list.parentElement.offsetHeight + 22;
      const bottom = mediaSize.height * (1 - MARGINS.bottom) + 8;
      const [low, high] = [item.series?.coordinateToPrice(bottom), item.series?.coordinateToPrice(top)];
      const x = 14 + COLUMN * shown().filter((other) => other.series).indexOf(item);
      context.save();
      context.font = "11px 'Inter', 'Segoe UI', sans-serif";
      context.textBaseline = 'middle';
      for (const price of roundTicks(low, high, Math.max(1, Math.floor((bottom - top) / 55)))) {
        const y = item.series.priceToCoordinate(price);
        const text = priceText(item, price);
        context.globalAlpha = 0.75;
        context.fillStyle = chart.options().layout.background.color;
        context.fillRect(x - 4, y - 8, context.measureText(text).width + 8, 16);
        context.globalAlpha = 1;
        context.fillStyle = item.color;
        context.fillText(text, x, y);
      }
      context.restore();
    });
  }

  function updateAxis(first) {
    const on = scale === 'yuzde' && first > 0 && shown().some((item) => item.series);
    if (on) base = first;
    if (on === axisInPercent) return;
    axisInPercent = on;
    onAxis();
  }

  function setScale(next) {
    if (next === scale) return;
    scale = next;
    try { localStorage.setItem(SCALE_KEY, scale); } catch { /* bu oturumda geçerli */ }
    items.forEach(removeLine);
    drawLines();
  }

  function scaleButtons() {
    const box = element('div', 'karsilastirma-olcegi');
    for (const [id, text, hint] of [
      ['yuzde', 'Aynı yüzde ölçeği', 'Hepsi ekrandaki ilk mumda %0’dan başlar'],
      ['fiyat', 'Yeni fiyat ölçeği', 'Her sembol kendi fiyatıyla, kendi ölçeğinde çizilir'],
    ]) {
      const button = element('button', '', text);
      button.type = 'button';
      button.title = hint;
      button.dataset.olcek = id;
      button.setAttribute('aria-pressed', String(scale === id));
      button.addEventListener('click', () => {
        setScale(id);
        list.querySelector(`[data-olcek="${id}"]`)?.focus(); // düğmeler yeniden kuruldu
      });
      box.append(button);
    }
    return box;
  }

  /** Eksen etiketi: çizginin taşındığı fiyat değil, başlangıçtan değişimi. */
  function axisLabel(item) {
    const last = item.closes?.slice(0, state.bars.length).findLastIndex((close) => close > 0) ?? -1;
    const change = last < 0 ? null : changeSince(item.closes, item.start, last);
    if (change === null) return [];
    const price = item.closes[last] * lineRatio(mainCloses(), item.closes, item.from, item.start);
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
    box.append(dot, name);
    if (scale === 'fiyat' && item.closes?.[last] > 0) box.append(span('karsilastirma-fiyati', priceText(item, item.closes[last])));
    box.append(span(`degerler ${change === null ? '' : tone(change)}`.trim(), text));
    const first = state.bars[start]; // tekrar oynatırken başlangıç henüz gizli olabilir
    if (first) box.title = `Başlangıç: ${new Date(first.time * 1000).toLocaleDateString(locale(), { timeZone: 'UTC' })}`;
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
    if (nodes.length) nodes.push(scaleButtons());
    list.replaceChildren(...nodes);
    $('karsilastir-dugmesi').setAttribute('aria-pressed', String(others.length > 0));
  }

  function drop(item) {
    removeLine(item);
    items = items.filter((other) => other !== item);
    save();
    drawLines();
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
        item.closes = closesAt((state.allBars ?? state.bars).map((bar) => bar.time), candles ?? [], LONGEST_GAP[state.timeframe]);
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
    updateAxis(0);
    drawRows();
  }

  function add(symbol) {
    if (symbol === state.symbol || items.some((item) => item.symbol === symbol)) return;
    if (shown().length >= MAX_COMPARED) {
      setStatus(`En fazla ${MAX_COMPARED} sembol karşılaştırılır.`, true);
      return;
    }
    if (items.length >= MAX_COMPARED) items = items.filter((other) => other.symbol !== state.symbol); // ekranda görünmüyordu
    const item = { symbol, start: -1 };
    items.push(item);
    save();
    if (state.bars.length) load(item);
  }

  let picked = null; // pencere başka bir iş için açıldı (G-2352: ikinci grafiğin sembolü)
  const openWindow = setupSymbolWindow(() => state.symbols, (symbol) => {
    $('grafik-karsilastir-ara').value = '';
    const take = picked ?? add;
    picked = null;
    take(symbol);
  }, { name: 'grafik-karsilastir', top: () => 50, onClose: () => { picked = null; } });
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
    /** Aynı sembol penceresini başka bir seçim için açar. */
    pickSymbol(use) {
      openWindow?.();
      picked = use;
      $('grafik-karsilastir-ara').focus();
    },
    /** Tekrar oynatma (G-2351): mumlar kısaldı ya da uzadı, çizgiler yeniden dolsun. */
    barsChanged() {
      pointed = -1;
      for (const item of items) item.start = REFILL;
      if (shown().length) drawLines();
    },
    load: () => load(),
    /** Ana serinin eksen yazısı: yüzde ölçeğinde değişim, değilse null (fiyat yazılır). */
    axisFormat: () => (axisInPercent ? (price) => percent(price / base - 1, true) : null),
    /** Logaritmik ölçek açılıp kapandı: kendi fiyat ölçekleri de uyar. */
    scaleChanged() {
      if (scale !== 'fiyat') return;
      for (const item of shown()) if (item.series) item.series.priceScale().applyOptions({ mode: scaleMode() });
    },
    /** İmlecin mumundaki değerler; `index` -1 ise son mum. */
    point(index) {
      if (pointed === index || !shown().length) return;
      pointed = index;
      drawRows();
    },
  };
}
