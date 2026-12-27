// Ekonomik takvimde açılan satırın geçmişi (G-1833): faizde basamak, istihdamda çubuk, ötekilerde çizgi. Üstünde
// gezinirken en yakın açıklama `onPick` ile bildirilir. Renk satırın türünden gelir (app.css, `--renk`).

import { svgNode } from './dom.js';

const HEIGHT = 170;
const BOTTOM = 24; // tarih yazılarının yeri
const LEFT = 10;
const RIGHT = 70;

/** Noktaların çizim yerleri: `x(at)` ve `y(value)`; çubukta sıfır çizgisi her zaman içeridedir. */
export function chartScale(points, width, withZero = false) {
  const values = points.map((point) => point.value).concat(withZero ? [0] : []);
  const pad = (Math.max(...values) - Math.min(...values) || 1) * 0.12;
  const low = Math.min(...values) - pad;
  const high = Math.max(...values) + pad;
  const start = points[0].at;
  const span = points.at(-1).at - start || 1;
  return {
    x: (at) => LEFT + ((at - start) / span) * (width - LEFT - RIGHT),
    y: (value) => 10 + ((high - value) / (high - low)) * (HEIGHT - BOTTOM - 14),
  };
}

export function linePath(points, scale, stepped) {
  return points.map((point, i) => {
    const x = scale.x(point.at).toFixed(1);
    const y = scale.y(point.value).toFixed(1);
    if (i === 0) return `M${x} ${y}`;
    return stepped ? `H${x}V${y}` : `L${x} ${y}`;
  }).join('');
}

function text(content, attributes) {
  const node = svgNode('text', { y: HEIGHT - 6, ...attributes });
  node.textContent = content;
  return node;
}

/** Çizimi kurar ve genişliği değiştikçe yeniler. `points`: eskiden yeniye { at, value }. */
export function drawHistory(points, { kind, label, axis, onPick }) {
  const svg = svgNode('svg', { class: 'takvim-cizim', role: 'img', 'aria-label': label });
  const cursor = svgNode('line', { class: 'takvim-imlec', y1: 6, y2: HEIGHT - BOTTOM, visibility: 'hidden' });
  let scale = null;
  const draw = () => {
    const width = svg.clientWidth;
    if (!width) return;
    scale = chartScale(points, width, kind === 'cubuk');
    const nodes = [svgNode('line', { class: 'takvim-taban', x1: 0, x2: width, y1: HEIGHT - BOTTOM, y2: HEIGHT - BOTTOM })];
    const last = points.at(-1);
    if (kind === 'cubuk') {
      const bar = Math.max(4, ((width - LEFT - RIGHT) / points.length) * 0.55);
      for (const point of points) {
        const [top, zero] = [scale.y(point.value), scale.y(0)];
        nodes.push(svgNode('rect', { x: scale.x(point.at) - bar / 2, width: bar, y: Math.min(top, zero), height: Math.max(1.5, Math.abs(top - zero)), rx: 1.5 }));
      }
    } else {
      nodes.push(svgNode('path', { d: linePath(points, scale, kind === 'basamak') }));
      nodes.push(svgNode('circle', { cx: scale.x(last.at), cy: scale.y(last.value), r: 4 }));
    }
    if (points.length > 1) nodes.push(text(axis(points[0]), { x: 4 }));
    nodes.push(text(axis(last), { x: scale.x(last.at), 'text-anchor': points.length > 1 ? 'end' : 'start' }), cursor);
    svg.replaceChildren(...nodes);
  };
  svg.addEventListener('pointermove', (event) => {
    if (!scale) return;
    const x = event.clientX - svg.getBoundingClientRect().left;
    const near = points.reduce((best, point) => (Math.abs(scale.x(point.at) - x) < Math.abs(scale.x(best.at) - x) ? point : best));
    for (const side of ['x1', 'x2']) cursor.setAttribute(side, scale.x(near.at));
    cursor.setAttribute('visibility', 'visible');
    onPick(near);
  });
  svg.addEventListener('pointerleave', () => { cursor.setAttribute('visibility', 'hidden'); onPick(null); });
  new ResizeObserver(draw).observe(svg);
  return svg;
}
