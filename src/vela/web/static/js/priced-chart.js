// Nedensellik → Ne kadarı fiyatlandı (G-1619): beklenen ve gerçekleşen hareketin süreye göre 6 ay, 1 ya da 2 yılı; seçili süre arkada gölgelidir.

import { svgNode } from './dom.js';
import { rangeText, whole } from './causality-parts.js';

const HEIGHT = 210;
const [TOP, BOTTOM] = [12, HEIGHT - 26];
const STEPS = [1, 2, 5, 10, 20, 25, 50, 100, 200, 500];
const LABEL = 76; // px: iki ay adı arasında en az bu kadar

/** `paths`: [[sınıf, değerler]], yüzde; `marked`: sondan kaç hafta gölgeli; `onPoint(i | null)`: farenin üstündeki hafta. */
export function drawPriced(svg, { weeks, paths, marked }, onPoint) {
  const width = svg.clientWidth;
  if (!width) return;
  svg.setAttribute('viewBox', `0 0 ${width} ${HEIGHT}`);
  const values = [0, ...paths.flatMap(([, path]) => path)];
  const [low, high] = [Math.min(...values), Math.max(...values)];
  const y = (value) => TOP + ((high - value) / (high - low || 1)) * (BOTTOM - TOP);
  const step = STEPS.find((size) => size >= (high - low) / 4) ?? STEPS.at(-1);
  const text = (words, x, at, className) => {
    const node = svgNode('text', { x, y: at, class: className, translate: 'no' });
    node.textContent = words;
    return node;
  };
  const levels = [];
  for (let level = Math.ceil(low / step) * step; level <= high; level += step) levels.push(level);
  const axis = levels.map((level) => text(whole(level / 100, true), 0, y(level) + 4, 'nedensel-eksen'));
  svg.replaceChildren(...axis); // yazıların eni yazı tipine göre değişir: önce ölçülür
  const left = Math.max(...axis.map((node) => node.getComputedTextLength())) + 10;
  const x = (i) => left + (i / (weeks.length - 1 || 1)) * (width - left - 6);
  const start = x(weeks.length - 1 - Math.min(marked, weeks.length - 1));
  svg.prepend(svgNode('rect', { x: start, y: 2, width: x(weeks.length - 1) - start, height: BOTTOM + 4, rx: 4, class: 'nedensel-sure' }),
    ...levels.map((level) => svgNode('line', { x1: left, x2: width - 6, y1: y(level), y2: y(level), class: 'nedensel-izgara' })));
  let free = left;
  weeks.forEach((week, i) => {
    if (!i || week.slice(0, 7) === weeks[i - 1].slice(0, 7) || x(i) < free || x(i) + LABEL * 0.8 > width) return;
    svg.append(text(rangeText('month', week, week), x(i), HEIGHT - 4, 'nedensel-eksen'));
    free = x(i) + LABEL;
  });
  svg.append(...paths.map(([className, path]) => svgNode('path', { class: `nedensel-yol ${className}`,
    d: `M${path.map((value, i) => `${x(i).toFixed(1)} ${y(value).toFixed(1)}`).join('L')}` })));
  const cursor = svgNode('line', { y1: 2, y2: BOTTOM + 6, class: 'nedensel-imlec', visibility: 'hidden' });
  svg.append(cursor);
  svg.onpointermove = (event) => {
    const share = (event.clientX - svg.getBoundingClientRect().left - left) / (width - left - 6);
    const i = Math.max(0, Math.min(weeks.length - 1, Math.round(share * (weeks.length - 1))));
    ['x1', 'x2'].forEach((side) => cursor.setAttribute(side, x(i)));
    cursor.setAttribute('visibility', 'visible');
    onPoint(i);
  };
  svg.onpointerleave = () => {
    cursor.setAttribute('visibility', 'hidden');
    onPoint(null);
  };
}
