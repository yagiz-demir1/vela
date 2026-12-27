// Nedensellik (G-1791): hissenin son beş yılı ve üstünde bloklar. Nokta bloğun en sert günündedir; yer varsa yanında olayın adı yazar.

import { svgNode } from './dom.js';
import { isoDay, percent } from './format.js';
import { translateIn } from './i18n.js';

const NARROW = 500;
const LOG_FROM = 4; // en yüksek fiyat en düşüğün bu katını aşarsa ölçek logaritmiktir
const OFFSETS = [-20, 24, -36, 40, -52, 56, -70, 74, -90, 94]; // yazının noktaya göre denenen yerleri (px)
const LONGEST = 30; // harf
const MOST = { narrow: 5, wide: 16 };
const TWICE = 2; // aynı ad (ör. "Bilanço") en çok bu kadar

const overlaps = (a, b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;

/** Yazı için boş yer: ne çizginin, ne başka yazının, ne de onların bağlantı çizgisinin üstünde. */
function freePlace(point, width, area, taken, line) {
  for (const dy of OFFSETS) {
    for (const shift of [-width / 2, -8, 8 - width]) {
      const x = Math.max(area.left, Math.min(area.right - width, point.x + shift));
      const y = point.y + dy;
      const box = { left: x - 4, right: x + width + 4, top: y - 12, bottom: y + 4 };
      if (box.top < 0 || box.bottom > area.bottom) continue;
      const from = Math.max(x + 4, Math.min(x + width - 4, point.x));
      const link = { left: Math.min(from, point.x) - 2, right: Math.max(from, point.x) + 2,
        top: dy < 0 ? y + 5 : point.y + 7, bottom: dy < 0 ? point.y - 7 : y - 13 };
      if (taken.some((other) => overlaps(box, other) || overlaps(link, other))) continue;
      if (line.some((p) => p.x > box.left && p.x < box.right && p.y > box.top - 1 && p.y < box.bottom + 1)) continue;
      return { x, y, box, link, from, to: dy < 0 ? y + 4 : y - 11 };
    }
  }
  return null;
}

/**
 * `marks`: {day, title, move, group, shown, label}; `label`: {text, own, rank} ya da null.
 * Ölçek logaritmikse true döner.
 */
export function drawCausalityChart(svg, { days, change }, marks) {
  const width = svg.clientWidth;
  if (!width) return false;
  const narrow = width < NARROW;
  const height = narrow ? 250 : 330;
  const [top, bottom] = [narrow ? 34 : 44, height - (narrow ? 48 : 58)];
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  svg.style.height = `${height}px`;
  const values = change.map((value) => 100 + value);
  const [low, high] = [Math.min(100, ...values), Math.max(100, ...values)];
  const log = high / low > LOG_FROM;
  const scale = log ? Math.log : (value) => value;
  const y = (value) => top + ((scale(high) - scale(value)) / (scale(high) - scale(low) || 1)) * (bottom - top);

  const text = (words, x, at, className) => {
    const node = svgNode('text', { x, y: at, class: className });
    node.textContent = words;
    return node;
  };
  const levels = [100, high, low].filter((value, i) => !i || Math.abs(y(value) - y(100)) > 18);
  const axis = levels.map((value) => {
    const node = text(percent(value / 100 - 1, true), 0, y(value) + 4, 'nedensel-eksen');
    node.setAttribute('translate', 'no');
    return node;
  });
  svg.replaceChildren(...axis); // yazıların eni yazı tipine göre değişir: önce ölçülür
  const area = { left: Math.max(46, ...axis.map((node) => node.getComputedTextLength() + 8)), right: width - 8, bottom: height - 20 };
  const x = (i) => area.left + (i / (days.length - 1 || 1)) * (area.right - area.left);
  const line = values.map((value, i) => ({ x: x(i), y: y(value) }));

  const nodes = levels.map((value) => svgNode('line', { x1: area.left, x2: area.right, y1: y(value), y2: y(value), class: 'nedensel-izgara' }));
  days.forEach((day, i) => {
    if (i && day.slice(0, 4) === days[i - 1].slice(0, 4)) return;
    const year = text(day.slice(0, 4), x(i), height - 4, 'nedensel-eksen nedensel-yil-adi');
    if (x(i) + 32 < width) nodes.push(year);
  });
  nodes.push(svgNode('path', { d: `M${line.map((p) => `${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join('L')}`, class: 'nedensel-cizgi' }));
  const placed = marks.map((mark) => ({ ...mark, point: line[Math.max(0, days.indexOf(mark.day))] }));
  const touches = []; // parmakla da tutulsun; noktaların altındadır ki yakındaki öbür noktanın üstünü örtmesin
  const dots = [];
  for (const mark of placed) {
    const dot = svgNode('circle', { cx: mark.point.x, cy: mark.point.y, r: 4.5, class: `nedensel-nokta ${mark.group}${mark.shown ? '' : ' sonuk'}`,
      'data-gun': mark.day });
    const tip = svgNode('title');
    tip.textContent = `${isoDay(mark.day)} · ${translateIn(svg, mark.title)} · ${percent(mark.move / 100, true)}`;
    dots.push(dot);
    if (!mark.shown) continue;
    const touch = svgNode('circle', { cx: mark.point.x, cy: mark.point.y, r: 11, class: 'nedensel-dokun', 'data-gun': mark.day });
    touch.append(tip.cloneNode(true));
    dot.append(tip);
    touches.push(touch);
  }
  svg.append(...nodes, ...touches, ...dots);

  const taken = [];
  const written = new Map();
  const named = placed.filter((mark) => mark.shown && mark.label)
    .sort((a, b) => b.label.rank * 3 + Math.abs(b.move) / 3 - a.label.rank * 3 - Math.abs(a.move) / 3);
  let left = narrow ? MOST.narrow : MOST.wide;
  for (const { point, label, day } of named) {
    if (!left) break;
    const full = label.own ? label.text : translateIn(svg, label.text);
    const short = full.length > LONGEST ? `${full.slice(0, LONGEST - 2).trimEnd()}…` : full;
    if ((written.get(short) ?? 0) >= TWICE) continue;
    const node = text(short, 0, 0, 'nedensel-ad');
    node.setAttribute('translate', 'no');
    svg.append(node);
    const place = freePlace(point, node.getComputedTextLength(), area, taken, line);
    if (!place) { node.remove(); continue; }
    node.dataset.gun = day;
    node.setAttribute('x', place.x);
    node.setAttribute('y', place.y);
    svg.append(svgNode('line', { x1: place.from, y1: place.to, x2: point.x, y2: point.y + (place.y < point.y ? -5 : 5), class: 'nedensel-bag' }));
    taken.push(place.box, place.link);
    written.set(short, (written.get(short) ?? 0) + 1);
    left -= 1;
  }
  return log;
}
