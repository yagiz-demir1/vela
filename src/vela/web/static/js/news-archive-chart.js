// Haber arşivinin çizimi (18.12; seçim G-1902): dönem başına başlık sayısı, olay türüne göre yığılmış çubuk. Üstüne gelince
// o dönem bildirilir, basınca o dönem, sürükleyince aralık seçilir. Kaydın eksik olduğu günler taralıdır.

import { $, svgNode } from './dom.js';

const HEIGHT = 158;
const TOP = 10;
const BOTTOM = 22;
const LEFT = 46;
const PLOT = HEIGHT - TOP - BOTTOM;
const BASE = TOP + PLOT;
const view = { periods: [], slot: 1 };

/** Seçili dönemler: `[ilk, son]` sırası, sürükleme yönünden bağımsız. */
export const spanOf = (a, b) => [Math.min(a, b), Math.max(a, b)];

/** Eksik kayıt dönemlerinin (gün adlarıyla `[ilk, son]`) çizimdeki sıra aralıkları; çizimde günü olmayan atlanır. */
export function gapSpans(periods, gaps) {
  return gaps.map(([start, end]) => [periods.findIndex((day) => day >= start), periods.findLastIndex((day) => day <= end)])
    .filter(([first, last]) => first >= 0 && last >= first);
}

function hatch() {
  const defs = svgNode('defs');
  const pattern = svgNode('pattern', { id: 'arsiv-tarama', width: 6, height: 6, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' });
  pattern.append(svgNode('path', { d: 'M0 0V6', class: 'arsiv-bosluk' }));
  defs.append(pattern);
  return defs;
}

function label(x, y, anchor, text) {
  const node = svgNode('text', { x, y, 'text-anchor': anchor });
  node.textContent = text;
  return node;
}

/**
 * `series`: [{ color, counts }], alttan üste. `gaps`: [[ilk gün, son gün]]. `inRange(i)`: dönem seçili tarih aralığında mı.
 * `dayText(gün)` ve `numberText(sayı)` seçili dilin yazımıdır.
 */
export function drawArchiveChart({ periods, series, gaps, inRange, dayText, numberText }) {
  const svg = $('haber-arsivi-grafik');
  const width = Math.max(300, svg.clientWidth || 800);
  const slot = (width - LEFT) / Math.max(1, periods.length);
  const bar = Math.max(1, Math.min(46, slot * 0.62));
  const totals = periods.map((_, i) => series.reduce((sum, item) => sum + item.counts[i], 0));
  const max = Math.max(1, ...totals);
  Object.assign(view, { periods, slot });
  const nodes = [hatch()];
  for (const [first, last] of gapSpans(periods, gaps)) {
    const box = svgNode('rect', { x: LEFT + first * slot, y: TOP, width: (last - first + 1) * slot, height: PLOT, fill: 'url(#arsiv-tarama)' });
    box.dataset.bosluk = periods[first];
    nodes.push(box);
  }
  for (const value of new Set([max, Math.round(max / 2)])) {
    const y = BASE - (value / max) * PLOT;
    nodes.push(svgNode('line', { class: 'arsiv-izgara', x1: LEFT, x2: width, y1: y, y2: y }), label(LEFT - 8, y + 4, 'end', numberText(value)));
  }
  const every = Math.ceil(periods.length / Math.max(1, Math.floor((width - LEFT) / 62)));
  periods.forEach((period, i) => {
    const x = LEFT + i * slot;
    const hit = svgNode('rect', { class: 'arsiv-gun', x, y: TOP, width: slot, height: PLOT });
    hit.dataset.donem = period;
    const stack = svgNode('g', { opacity: inRange(i) ? 1 : 0.25, 'pointer-events': 'none' });
    let y = BASE;
    for (const { color, counts } of series) {
      if (!counts[i]) continue;
      const height = (counts[i] / max) * PLOT;
      y -= height;
      stack.append(svgNode('rect', { x: x + (slot - bar) / 2, y, width: bar, height: Math.max(1, height - 1), rx: 1.5, fill: color }));
    }
    nodes.push(hit, stack);
    if (i % every === 0) nodes.push(label(Math.min(x + slot / 2, width - 22), HEIGHT - 5, 'middle', dayText(period)));
  });
  svg.replaceChildren(...nodes);
  svg.dataset.donemSayisi = String(periods.length);
}

/** `onHover(ilk, son)` (çıkınca null, null) ve `onPick(ilk, son)`: dönemlerin sırası. */
export function bindArchiveChart({ onHover, onPick }) {
  const svg = $('haber-arsivi-grafik');
  let start = null;
  const inPlot = (event) => event.clientX - svg.getBoundingClientRect().left >= LEFT; // soldaki sayılar gün değildir
  const at = (event) => Math.max(0, Math.min(view.periods.length - 1,
    Math.floor((event.clientX - svg.getBoundingClientRect().left - LEFT) / view.slot)));
  const mark = (first, last) => svg.querySelectorAll('.arsiv-gun').forEach((node, i) => node.classList.toggle('secili', i >= first && i <= last));
  const leave = () => { start = null; mark(-1, -1); onHover(null, null); };
  svg.addEventListener('pointerdown', (event) => {
    if (event.button !== 0 || !view.periods.length || !inPlot(event)) return;
    start = at(event);
    if (event.pointerType === 'mouse') svg.setPointerCapture(event.pointerId);
  });
  svg.addEventListener('pointermove', (event) => {
    if (!view.periods.length) return;
    if (start === null && !inPlot(event)) { leave(); return; }
    const [first, last] = spanOf(start ?? at(event), at(event));
    mark(first, last);
    onHover(first, last);
  });
  svg.addEventListener('pointerup', (event) => {
    if (start === null) return;
    const [first, last] = spanOf(start, at(event));
    leave();
    onPick(first, last);
  });
  svg.addEventListener('pointercancel', leave);
  svg.addEventListener('pointerleave', leave);
}
