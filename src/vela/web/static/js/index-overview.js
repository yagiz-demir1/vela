// Endeks sayfasının genel görünümü (G-1725…G-1728): oynaklık ve zirveden uzaklık grafikleri (`/api/index/stats`),
// 1/5 yıl seçimi ve "Son gün" satırı (yükselen, düşen, endeksi en çok oynatan hisseler).

import { $, element, span, svgNode, tipMark } from './dom.js';
import { monthsBefore } from './financial-trends.js';
import { formatPrice, isMissing, isoDay, percent, withPercent } from './format.js';
import { locale } from './i18n.js';

const RANGE_KEY = 'vela.endeks_aralik';
const HEIGHT = 132;
const RIGHT = 44; // eksen yazıları
const TOP = 8;
const BOTTOM = 20; // tarih yazıları
const STEPS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10];
const LEADERS = 3;
let years = 1;
let shown = null; // { stats } ya da { error }

/** Eksen çizgileri: veriyi kapsayan en ince adım, en çok 6 çizgi. */
export function axisTicks(low, high) {
  const count = (step) => [Math.floor(low / step + 1e-9), Math.max(Math.ceil(high / step - 1e-9), Math.floor(low / step + 1e-9) + 1)];
  const step = STEPS.find((size) => { const [from, to] = count(size); return to - from <= 5; }) ?? high - low;
  const [from, to] = count(step);
  return Array.from({ length: to - from + 1 }, (_, i) => (from + i) * step + 0); // + 0: "-0" yazılmasın
}

/** Son günden `count` yıl geriye giden aralığın ilk sırası. */
export function lastYears(days, count) {
  const start = monthsBefore(days.at(-1), 12 * count);
  return Math.max(days.findIndex((day) => day >= start), 0);
}

/** Tarih yazıları: 1 yılda çeyrek başları (ocakta yıl da yazılır), daha uzunda yıllar. */
export function timeTicks(days, count) {
  const month = new Intl.DateTimeFormat(locale(), { month: 'short', timeZone: 'UTC' });
  const part = (day) => (count === 1 ? day.slice(0, 7) : day.slice(0, 4));
  return days.flatMap((day, index) => {
    if (!index || part(day) === part(days[index - 1])) return [];
    if (count > 1) return [{ index, label: day.slice(0, 4) }];
    if (Number(day.slice(5, 7)) % 3 !== 1) return [];
    const name = month.format(new Date(`${day}T00:00:00Z`));
    return [{ index, label: day.slice(5, 7) === '01' ? `${name} ${day.slice(0, 4)}` : name }];
  });
}

export function averageText(now, average) {
  if (Math.abs(now / average - 1) <= 0.1) return `ortalamaya yakın (${percent(average)})`;
  return now > average ? `ortalamanın üstünde (${percent(average)})` : `ortalamanın altında (${percent(average)})`;
}

/**
 * Hisselerin çoğunun son günü: yükselen, düşen ve endeksi kendi yönünde en çok oynatan hisseler.
 * Son günü farklı olan hisse (işlemi durmuş, verisi geride) sayılmaz. Puan = endeksin önceki kapanışı × ağırlık × günlük
 * değişim; endeksin kendi son günü başkaysa ya da ağırlık yoksa hesaplanmaz.
 */
export function lastDay(members, rows, weights, own) {
  const moved = members.map((member) => ({ name: member.name, weight: weights[member.symbol], ...rows.get(member.symbol) }))
    .filter((row) => !isMissing(row['1g']));
  if (!moved.length) return null;
  const counts = new Map();
  for (const { last_date: day } of moved) counts.set(day, (counts.get(day) ?? 0) + 1);
  const [day] = [...counts].sort((a, b) => b[1] - a[1] || b[0].localeCompare(a[0]))[0];
  const today = moved.filter((row) => row.last_date === day);
  const change = own?.last_date === day ? own['1g'] : null;
  const direction = Math.sign(change ?? 0);
  const leaders = today.filter((row) => row.weight && row['1g'] * direction > 0)
    .map((row) => ({ name: row.name, points: (own.last / (1 + change)) * row.weight * row['1g'] }))
    .sort((a, b) => direction * (b.points - a.points)).slice(0, LEADERS);
  return { day, direction, leaders, up: today.filter((row) => row['1g'] > 0).length,
    down: today.filter((row) => row['1g'] < 0).length, flat: today.filter((row) => row['1g'] === 0).length };
}

const axisText = (value, step) => withPercent(formatPrice(value * 100, step < 0.0099 ? 1 : 0));

/** Çizgi grafiği; `average`: kesik çizgi, `filled`: çizgi ile sıfır arası dolu. */
function drawChart(svg, { days, values, average = null, filled }) {
  const width = Math.max(svg.clientWidth, 160);
  const known = values.filter((value) => value !== null);
  const ticks = axisTicks(Math.min(0, ...known), Math.max(0, ...known, average ?? 0));
  const x = (index) => ((width - RIGHT) * index) / Math.max(days.length - 1, 1);
  const y = (value) => TOP + ((HEIGHT - TOP - BOTTOM) * (ticks.at(-1) - value)) / (ticks.at(-1) - ticks[0]);
  const level = (className, value) => svgNode('line', { class: className, x1: 0, x2: width - RIGHT, y1: y(value), y2: y(value) });
  const text = (content, attributes) => {
    const node = svgNode('text', attributes);
    node.textContent = content;
    return node;
  };
  const path = values.map((value, i) => (value === null ? '' : `${i && values[i - 1] !== null ? 'L' : 'M'}${x(i).toFixed(1)} ${y(value).toFixed(1)}`)).join('');
  const cursor = svgNode('line', { class: 'imlec', y1: TOP, y2: HEIGHT - BOTTOM, visibility: 'hidden' });
  svg.setAttribute('viewBox', `0 0 ${width} ${HEIGHT}`);
  svg.replaceChildren(
    ...ticks.flatMap((value) => [level('izgara', value), text(axisText(value, ticks[1] - ticks[0]), { x: width - RIGHT + 6, y: y(value) + 4 })]),
    ...timeTicks(days, years).filter(({ index }) => x(index) < width - RIGHT - 12)
      .map(({ index, label }) => text(label, { x: x(index), y: HEIGHT - 4, 'text-anchor': x(index) < 28 ? 'start' : 'middle' })),
    ...(filled ? [svgNode('path', { class: 'dolgu', d: `${path}L${x(days.length - 1)} ${y(0)}L0 ${y(0)}Z` })] : []),
    ...(average === null ? [] : [level('ortalama', average)]),
    svgNode('path', { class: 'cizgi', d: path }), cursor,
  );
  const tip = $('endeks-ipucu');
  svg.onpointermove = (event) => {
    const box = svg.getBoundingClientRect();
    const index = Math.min(Math.max(Math.round(((event.clientX - box.left) / (width - RIGHT)) * (days.length - 1)), 0), days.length - 1);
    for (const name of ['x1', 'x2']) cursor.setAttribute(name, x(index));
    cursor.setAttribute('visibility', 'visible');
    tip.replaceChildren(span('', isoDay(days[index])), element('b', '', percent(values[index])));
    tip.hidden = false;
    tip.style.left = `${Math.max(4, Math.min(event.clientX + 14, window.innerWidth - tip.offsetWidth - 8))}px`;
    tip.style.top = `${Math.min(event.clientY + 14, window.innerHeight - tip.offsetHeight - 8)}px`;
  };
  svg.onpointerleave = () => {
    tip.hidden = true;
    cursor.setAttribute('visibility', 'hidden');
  };
}

function chartCard(title, tip, value, note, className) {
  const node = element('div', `endeks-grafik ${className}`);
  const head = element('div', 'endeks-grafik-ust');
  const name = span('', title);
  name.append(tipMark(tip));
  head.append(name, element('b', '', percent(value)), span('', note));
  const svg = svgNode('svg', { 'aria-hidden': 'true' });
  node.append(head, svg);
  return [node, svg];
}

function drawCharts() {
  const box = $('endeks-cizimler');
  $('endeks-ipucu').hidden = true;
  for (const button of $('endeks-aralik').children) button.setAttribute('aria-pressed', String(Number(button.dataset.yil) === years));
  if (!shown?.stats) {
    box.replaceChildren(element('p', 'soluk-not', shown?.error ? `Grafikler alınamadı: ${shown.error}` : 'Grafikler yükleniyor…'));
    return;
  }
  const { stats } = shown;
  const from = lastYears(stats.days, years);
  const days = stats.days.slice(from);
  const [first, firstSvg] = chartCard('Oynaklık', stats.complete
    ? 'Son 30 işlem gününün hareketi, yıllığa çevrilmiş. Kesik çizgi: 5 yılın ortalaması.'
    : 'Son 30 işlem gününün hareketi, yıllığa çevrilmiş. Kesik çizgi: eldeki bütün günlerin ortalaması.',
  stats.volatility.at(-1), averageText(stats.volatility.at(-1), stats.volatility_average), 'oynaklik');
  const [second, secondSvg] = chartCard('Zirveden uzaklık', 'Kapanışın, son 5 yılın en yüksek kapanışından ne kadar aşağıda olduğu.',
    stats.drawdown.at(-1), `${stats.complete ? '5 yılın en kötüsü' : 'en kötüsü'} ${percent(stats.worst)}`, 'dusus');
  box.replaceChildren(first, second);
  drawChart(firstSvg, { days, values: stats.volatility.slice(from), average: stats.volatility_average });
  drawChart(secondSvg, { days, values: stats.drawdown.slice(from), filled: true });
}

/** `state`: null (yükleniyor), { stats } ya da { error }. */
export function showCharts(state) {
  shown = state;
  $('endeks-grafikler').hidden = false;
  $('endeks-aralik').hidden = !state?.stats;
  drawCharts();
}

export function hideCharts() {
  shown = null;
  $('endeks-grafikler').hidden = true;
  $('endeks-aralik').hidden = true;
  $('endeks-gun').hidden = true;
}

const points = (value, decimals) => `${value < 0 ? '-' : '+'}${formatPrice(Math.abs(value), decimals)}`;

/** "Son gün" satırı; `day`: `lastDay` cevabı ya da null (satır gizlenir). */
export function renderLastDay(day) {
  const box = $('endeks-gun');
  box.hidden = !day;
  if (!day) return;
  const bar = span('endeks-serit');
  for (const [name, count] of [['yukselen', day.up], ['ayni', day.flat], ['dusen', day.down]]) {
    const piece = element('i', name);
    piece.style.flexGrow = count;
    piece.hidden = !count;
    bar.append(piece);
  }
  const title = span('soluk', 'Son gün');
  title.title = isoDay(day.day);
  box.replaceChildren(title, span('yukari', `${day.up} yükselen`), bar, span('asagi', `${day.down} düşen`),
    ...(day.flat ? [span('soluk', `${day.flat} değişmeyen`)] : []));
  if (!day.leaders.length) return;
  const label = span('soluk', day.direction > 0 ? 'En çok katkı' : 'En çok düşüren');
  label.append(tipMark('Endeksi kaç puan oynattığı: önceki kapanış × ağırlık × günlük değişim.'));
  const decimals = Math.abs(day.leaders[0].points) < 10 ? 1 : 0;
  const leaders = span('endeks-katki');
  leaders.append(label, ...day.leaders.map(({ name, points: value }) => {
    const item = element('span');
    const company = span('', name);
    company.translate = false;
    item.append(company, ' ', span(value > 0 ? 'yukari' : 'asagi', `${points(value, decimals)} puan`));
    return item;
  }));
  box.append(leaders);
}

export function setupIndexOverview() {
  try { if (localStorage.getItem(RANGE_KEY) === '5') years = 5; } catch { /* saklama kapalı */ }
  for (const button of $('endeks-aralik').children) {
    button.addEventListener('click', () => {
      years = Number(button.dataset.yil);
      try { localStorage.setItem(RANGE_KEY, String(years)); } catch { /* saklama kapalı: seçim bu açılışta geçerli */ }
      drawCharts();
    });
  }
  let width = 0;
  new ResizeObserver(([{ contentRect }]) => { // pencere daralınca yazılar küçülmesin: genişliğe göre yeniden çizilir
    if (shown?.stats && contentRect.width && contentRect.width !== width) drawCharts();
    width = contentRect.width;
  }).observe($('endeks-cizimler'));
}
