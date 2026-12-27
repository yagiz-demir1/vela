// Nedensellik → Etkiler (G-1940): oynanabilen fiyat grafiği ve üstünde haber olayları. Şekil ve renk katmanı söyler:
// daire şirket, kare sektör, baklava borsa. Yer varsa olayın başlığı da yazılır.

import { createChart, LineSeries, PriceScaleMode } from '../vendor/lightweight-charts.standalone.production.mjs';
import { svgNode } from './dom.js';
import { decimal } from './format.js';
import { languageChoice, locale } from './i18n.js';
import { chartTheme, cssVar, themedChart } from './theme.js';

const NEAR = 14; // px: imleç bu kadar yakındaki noktayı tutar
const LETTER = 6.4; // px, 12 punto yazıda ortalama
const ROWS = [-26, 36, -48, 58, -70, 80]; // yazının noktaya göre denenen yerleri
const NARROW = 600;

/** Basının başlığı tek dildedir; elle yazılan olayın adı ve sebebi sayfanın dilinde seçilir (`piyasa-sebepleri.json`). */
export const inLanguage = (text) => (typeof text === 'object' ? text[languageChoice()] : text);

/** Katmanın işareti; listede, kutuda ve grafikte aynıdır. */
export function shape(layer, x, y, size, className = '') {
  const attributes = { class: `nedensel-isaret ${layer} ${className}`.trim() };
  if (layer === 'company') return svgNode('circle', { ...attributes, cx: x, cy: y, r: size });
  if (layer === 'sector') return svgNode('rect', { ...attributes, x: x - size * 0.9, y: y - size * 0.9, width: size * 1.8, height: size * 1.8, rx: 1.5 });
  const wide = size * 1.25;
  return svgNode('path', { ...attributes, d: `M${x} ${y - wide}L${x + wide} ${y}L${x} ${y + wide}L${x - wide} ${y}Z` });
}

export function sign(layer) {
  const svg = svgNode('svg', { viewBox: '0 0 12 12', width: 12, height: 12, 'aria-hidden': 'true' });
  svg.append(shape(layer, 6, 6, 4.6));
  return svg;
}

const overlaps = (a, b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;

/**
 * `events()`: çizilecek olaylar, önemli olan önce; `onRange(ilk, son)`: görünen günlerin sırası; `onHover(olay | null)`; `onPick(olay)`.
 */
export function newsChart(box, { days, close }, { events, onRange, onHover, onPick }) {
  const place = new Map(days.map((day, i) => [day, i]));
  const svg = svgNode('svg', { class: 'nedensel-ust-cizim', 'aria-hidden': 'true' });
  let series;
  const theme = () => {
    const base = chartTheme();
    series?.applyOptions({ color: cssVar('--ikincil') });
    return { layout: { ...base.layout, textColor: cssVar('--soluk'), attributionLogo: false }, grid: { vertLines: { visible: false }, horzLines: base.grid.horzLines } };
  };
  const chart = themedChart(createChart(box, {
    ...theme(), autoSize: true,
    rightPriceScale: { borderVisible: false, mode: PriceScaleMode.Logarithmic, scaleMargins: { top: 0.16, bottom: 0.16 } },
    timeScale: { borderVisible: false, rightOffset: 2, minBarSpacing: 0.2 },
    handleScale: { axisPressedMouseMove: { time: true, price: false } }, // fiyat ekseni kayarsa olaylar çizginin dışında kalır
    localization: { locale: locale(), priceFormatter: (value) => decimal(value) },
  }), theme);
  series = chart.addSeries(LineSeries, { color: cssVar('--ikincil'), lineWidth: 2, priceLineVisible: false, lastValueVisible: false });
  series.setData(days.map((time, i) => ({ time, value: close[i] })));
  box.append(svg);

  let marks = []; // ekrandaki noktalar: { event, x, y }
  let names = []; // yazılar: { event, box }
  let lit = null;

  function draw() {
    const [width, height] = [svg.clientWidth, svg.clientHeight];
    svg.replaceChildren();
    const right = width - chart.priceScale('right').width();
    const stacked = new Map();
    marks = events().flatMap((event) => {
      const x = chart.timeScale().timeToCoordinate(event.day);
      if (x === null || x < 4 || x > right - 4) return [];
      const level = stacked.get(event.day) ?? 0; // aynı günün olayları üst üste
      stacked.set(event.day, level + 1);
      return [{ event, x, y: series.priceToCoordinate(close[place.get(event.day)]) - level * 15 }];
    });
    names = [];
    const widest = Math.max(110, Math.min(240, width / 4));
    let left = width < NARROW ? 3 : 10;
    for (const mark of [...marks].sort((a, b) => (b.event === lit) - (a.event === lit))) {
      if (!left) break;
      const most = Math.floor(widest / LETTER);
      const title = inLanguage(mark.event.title);
      const text = title.length > most ? `${title.slice(0, most - 1).trimEnd()}…` : title;
      const half = (text.length * LETTER) / 2 + 4;
      for (const row of ROWS) {
        const [x, y] = [Math.max(half + 2, Math.min(right - half - 2, mark.x)), mark.y + row];
        const room = { left: x - half, right: x + half, top: y - 13, bottom: y + 5 };
        const free = y > 14 && y < height - 34 && !names.some((other) => overlaps(room, other.box))
          && !marks.some((other) => overlaps(room, { left: other.x - 8, right: other.x + 8, top: other.y - 8, bottom: other.y + 8 }));
        if (!free) continue;
        const name = svgNode('text', { x, y, 'text-anchor': 'middle' });
        name.textContent = text;
        const inside = Math.max(room.left + 6, Math.min(room.right - 6, mark.x));
        svg.append(svgNode('line', { x1: inside, x2: mark.x, y1: row < 0 ? y + 5 : y - 13, y2: mark.y }), name);
        names.push({ event: mark.event, box: room });
        left -= 1;
        break;
      }
    }
    marks.forEach(({ event, x, y }) => { if (event !== lit) svg.append(shape(event.layer, x, y, 6.5)); });
    marks.filter(({ event }) => event === lit).forEach(({ event, x, y }) => svg.append(shape(event.layer, x, y, 9, 'secili')));
  }

  function at({ x, y }) {
    let [best, far] = [null, NEAR];
    for (const mark of marks) {
      const away = Math.hypot(mark.x - x, mark.y - y);
      if (away < far) [best, far] = [mark.event, away];
    }
    return best ?? names.find(({ box: room }) => x > room.left && x < room.right && y > room.top && y < room.bottom)?.event ?? null;
  }

  function light(event) {
    if (event === lit) return;
    lit = event;
    draw();
  }

  let frame = 0;
  /** Hemen, bir de kütüphane fiyat eksenini yeni döneme uydurunca (sonraki kare) çizer. */
  function redraw() {
    draw();
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => { frame = requestAnimationFrame(draw); });
  }

  chart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
    if (range) onRange(Math.max(0, Math.ceil(range.from)), Math.min(days.length - 1, Math.floor(range.to)));
    redraw();
  });
  chart.subscribeCrosshairMove(({ point }) => {
    const event = point ? at(point) : null;
    box.classList.toggle('tutulur', Boolean(event));
    if (event === lit) return;
    light(event);
    onHover(event);
  });
  chart.subscribeClick(({ point }) => { const event = point && at(point); if (event) onPick(event); });
  let waiting = 0; // gizli bölümde (genişlik 0) istenen dönem, grafik görününce uygulanır
  /** Son `count` günü gösterir; verilmezse hepsini. */
  function show(count = days.length) {
    waiting = box.clientWidth ? 0 : count;
    if (!waiting) chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, days.length - count), to: days.length + 1 });
  }
  const observer = new ResizeObserver(() => {
    if (waiting) show(waiting);
    redraw();
  });
  observer.observe(box);

  return {
    draw,
    light,
    show,
    remove() { cancelAnimationFrame(frame); observer.disconnect(); chart.remove(); },
  };
}
