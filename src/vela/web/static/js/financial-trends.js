// Finansallar: oranların zaman içindeki değişimi (G-923). Aralık, ortanca ve SVG hesabı; sayfa kısmı
// financial-trends-view.js'de. Bütün diziler aynı tarih listesine göredir (/api/financials/history).

import { axisTicks } from './financial-charts.js';
import { withPercent } from './format.js';
import { locale } from './i18n.js';

// Anahtar, düğme yazısı, ay sayısı (0: hepsi).
export const RANGES = [
  ['1a', '1 ay', 1], ['3a', '3 ay', 3], ['6a', '6 ay', 6], ['1y', '1 yıl', 12], ['2y', '2 yıl', 24],
  ['5y', '5 yıl', 60], ['10y', '10 yıl', 120], ['tum', 'Tümü', 0],
];
export const DEFAULT_RANGE = '5y';
// Seri: API alanı, ad, renk değişkeni. `single`: tek oran; ortanca ve bant çizilir.
export const PANELS = [
  { key: 'fk', title: 'F/K', single: true, series: [['fk', 'F/K', 1]] },
  { key: 'peg', title: 'PEG (F/K ÷ kâr büyümesi)', single: true, digits: 2, series: [['peg', 'PEG', 1]] },
  { key: 'pddd', title: 'PD/DD', single: true, series: [['pddd', 'PD/DD', 1]] },
  { key: 'fd_favok', title: 'FD/FAVÖK', single: true, series: [['fd_favok', 'FD/FAVÖK', 1]] },
  { key: 'tutar', title: 'Hasılat, net kâr, serbest nakit', amount: true,
    series: [['revenue', 'Hasılat', 1], ['net_income', 'Net kâr', 3], ['free_cash_flow', 'Serbest nakit', 2]] },
  { key: 'marj', title: 'Marjlar', note: 'son 12 ay, hasılatın yüzdesi', percent: true,
    series: [['brut_marj', 'Brüt', 1], ['favok_marj', 'FAVÖK', 2], ['net_marj', 'Net', 3]] },
];
const QUARTERLY_MIN_MONTHS = 24; // üç ayda bir değişen veri: daha kısa aralıkta çizgi düz kalır
const MEDIAN_MONTHS = 120; // ortanca seçilen süreye göre değişmez: hep son 10 yıl
export const MIN_POINTS = 6; // bundan kısa aralığa yakınlaştırılmaz

export const WIDTH = 480;
const HEIGHT = 190;
const MARGIN = { top: 12, right: 46, bottom: 22, left: 6 };
const PLOT = WIDTH - MARGIN.left - MARGIN.right;

const round = (value) => Math.round(value * 10) / 10;
const quantile = (sorted, p) => sorted[Math.min(sorted.length - 1, Math.floor(p * sorted.length))];
const sortedValues = (values) => values.filter((value) => value !== null).sort((a, b) => a - b);

/** `day` gününden `months` ay öncesi (YYYY-AA-GG). Ayın günü yoksa o ayın son günü. */
export function monthsBefore(day, months) {
  const date = new Date(`${day}T00:00:00Z`);
  const wanted = date.getUTCDate();
  date.setUTCMonth(date.getUTCMonth() - months, 1);
  const last = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 1, 0)).getUTCDate();
  date.setUTCDate(Math.min(wanted, last));
  return date.toISOString().slice(0, 10);
}

/** Gösterilecek dizin aralığı [ilk, son]. `zoom`: [ilk gün, son gün] ya da null; oransız panel en az 2 yıl gösterir. */
export function visibleRange(dates, rangeKey, zoom, panel) {
  const months = RANGES.find(([key]) => key === rangeKey)?.[2] ?? 60;
  const last = dates.at(-1);
  let [from, to] = zoom ?? [months ? monthsBefore(last, months) : dates[0], last];
  if (!panel.single && from > monthsBefore(to, QUARTERLY_MIN_MONTHS)) from = monthsBefore(to, QUARTERLY_MIN_MONTHS);
  const start = dates.findIndex((day) => day >= from);
  const end = dates.findLastIndex((day) => day <= to);
  return [Math.max(0, start), end < 0 ? dates.length - 1 : end];
}

/**
 * Tekerlekle yakınlaştırma: ortak aralık (`from`–`to` dizinleri) imlecin gününe göre `factor` katına iner ya da çıkar.
 * Panelin kendi aralığı kullanılmaz: çeyreklik paneller hep en az 2 yıl gösterdiği için aralık geçmişe kayardı.
 */
export function wheelRange(from, to, index, factor, count) {
  const anchor = Math.max(from, Math.min(to, index));
  return [Math.max(0, Math.round(anchor - (anchor - from) * factor)), Math.min(count - 1, Math.round(anchor + (to - anchor) * factor))];
}

/** Son 10 yılın ortancası, orta yarısı ve bugünkü değerden düşük günlerin yüzdesi; değer yoksa null. */
export function longTermStats(dates, values, now) {
  const start = Math.max(0, dates.findIndex((day) => day >= monthsBefore(dates.at(-1), MEDIAN_MONTHS)));
  const sorted = sortedValues(values.slice(start));
  if (!sorted.length) return null;
  const firstDay = dates[values.findIndex((value, i) => i >= start && value !== null)];
  const years = Math.round((new Date(dates.at(-1)) - new Date(firstDay)) / (365.25 * 864e5));
  return {
    years: Math.max(1, years), median: quantile(sorted, 0.5), low: quantile(sorted, 0.25), high: quantile(sorted, 0.75),
    lower: now === null ? null : Math.round((sorted.filter((value) => value < now).length / sorted.length) * 100),
  };
}

export const formatNumber = (value, digits = 1) => value.toLocaleString(locale(), { maximumFractionDigits: digits });

/** Panelin birimindeki değer; yoksa "–". */
export function formatPanelValue(value, panel, divisor = 1) {
  if (value === null || value === undefined) return '–';
  if (panel.percent) return withPercent(formatNumber(value));
  return formatNumber(panel.amount ? value / divisor : value, panel.digits ?? 1);
}

const formatDate = (day, options) => new Date(`${day}T00:00:00Z`).toLocaleDateString(locale(), { timeZone: 'UTC', ...options });
export const formatDay = (day) => formatDate(day, { day: 'numeric', month: 'short', year: 'numeric' });

/** Zaman ekseni yazıları: uzun aralıkta yıl, ortada ay, kısada gün; birbirine değmeyecek kadar seyrek. */
export function timeLabels(dates) {
  const days = (new Date(dates.at(-1)) - new Date(dates[0])) / 864e5;
  const [unit, options] = days > 1000 ? [4, { year: 'numeric' }]
    : days > 100 ? [7, { month: 'short', year: '2-digit' }] : [10, { day: 'numeric', month: 'short' }];
  const labels = [];
  let last = -Infinity;
  dates.forEach((day, i) => {
    const x = xAt(i, dates.length);
    if (i === 0 || day.slice(0, unit) === dates[i - 1].slice(0, unit)) return;
    if (x - last < 62 || x < 20 || x > WIDTH - MARGIN.right - 16) return;
    last = x;
    labels.push({ x: round(x), text: formatDate(day, options) });
  });
  return labels;
}

const xAt = (index, count) => MARGIN.left + (index / Math.max(1, count - 1)) * PLOT;
export { xAt };

/** SVG'deki x (0–WIDTH) → en yakın gün dizini. */
export const indexAt = (x, count) => Math.max(0, Math.min(count - 1, Math.round(((x - MARGIN.left) / PLOT) * (count - 1))));

/** Çizgi yolu; eksik günde çizgi kopar. */
export function linePath(values, y) {
  let path = '';
  let drawing = false;
  values.forEach((value, i) => {
    if (value === null) { drawing = false; return; }
    path += `${drawing ? 'L' : 'M'}${round(xAt(i, values.length))},${round(y(value))}`;
    drawing = true;
  });
  return path;
}

/** FAVÖK'e dayanan seriler: bazı günlerde tahmini olabilir (G-1195). */
export const ESTIMATED_SERIES = new Set(['fd_favok', 'favok_marj']);

/**
 * Seriyi kesin ve tahmini kısımlara ayırır (G-1195). `exact`: kesin günler; `guess`: tahmini günler ve çizgi kopmasın
 * diye iki yanlarındaki kesin günler; `dots`: tahminden (ya da boşluktan) sonra gelen ilk kesin günün dizini
 * (yıllık raporun değeri: dolu nokta). Hiç tahmini gün yoksa `guess` boş, `dots` yok.
 */
export function splitEstimated(values, flags) {
  const flagged = (i) => Boolean(flags?.[i]) && values[i] !== null;
  if (!values.some((_, i) => flagged(i))) return { exact: values, guess: null, dots: [] };
  const exact = values.map((value, i) => (flagged(i) ? null : value));
  const guess = values.map((value, i) => (flagged(i) || flagged(i - 1) || flagged(i + 1) ? value : null));
  const dots = [];
  exact.forEach((value, i) => { if (value !== null && (i === 0 || exact[i - 1] === null)) dots.push(i); });
  return { exact, guess, dots };
}

/**
 * Panelin SVG'si ve kesilen tepe değeri. `estimated`: seri anahtarı → gün gün tahmini mi (yoksa hepsi kesin). `data`: gösterilen aralıktaki diziler; `stats`: longTermStats (oranlarda).
 * PEG ve F/K kâr sıfıra yaklaşınca binlere çıkar: tepe %90'lık değerin 1,5 katında kesilir, `clipped` gerçek tepeyi verir.
 */
export function panelSvg(panel, dates, data, stats, divisor = 1, estimated = {}) {
  const scaled = panel.amount ? data.map((values) => values.map((v) => (v === null ? null : v / divisor))) : data;
  const all = sortedValues(scaled.flat());
  if (!all.length) return null;
  const peak = all.at(-1);
  const usual = quantile(all, 0.9);
  const clip = panel.single && usual > 0 && peak > 2.2 * usual;
  const top = Math.max(clip ? usual * 1.5 : peak, panel.single && stats ? stats.median : -Infinity);
  const bottom = panel.single ? Math.min(all[0], stats ? stats.median : Infinity) : Math.min(0, all[0]);
  const ticks = axisTicks(bottom, top, 4, !panel.single);
  const low = ticks[0];
  const high = ticks.at(-1);
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const y = (value) => MARGIN.top + ((high - Math.min(high, Math.max(low, value))) / (high - low || 1)) * plotHeight;
  const right = WIDTH - MARGIN.right;
  const parts = [`<svg viewBox="0 0 ${WIDTH} ${HEIGHT}" width="100%" role="img" xmlns="http://www.w3.org/2000/svg">`];
  for (const tick of ticks) {
    const text = panel.percent ? withPercent(formatNumber(tick, 2)) : formatNumber(tick, 2);
    parts.push(`<line class="izgara" x1="${MARGIN.left}" x2="${right}" y1="${round(y(tick))}" y2="${round(y(tick))}"/>`
      + `<text class="olcek" x="${right + 6}" y="${round(y(tick) + 4)}" font-size="11">${text}</text>`);
  }
  for (const { x, text } of timeLabels(dates)) {
    parts.push(`<text class="kategori" x="${x}" y="${HEIGHT - 5}" text-anchor="middle" font-size="11">${text}</text>`);
  }
  if (panel.single && stats) {
    parts.push(`<rect class="bant" x="${MARGIN.left}" width="${PLOT}" y="${round(y(stats.high))}" height="${round(y(stats.low) - y(stats.high))}"/>`
      + `<line class="ortanca" x1="${MARGIN.left}" x2="${right}" y1="${round(y(stats.median))}" y2="${round(y(stats.median))}"/>`);
  }
  scaled.forEach((values, s) => {
    const color = `var(--ozet-${panel.series[s][2]})`;
    const { exact, guess, dots } = splitEstimated(values, estimated[panel.series[s][0]]);
    parts.push(`<path class="egilim" data-seri="${panel.series[s][0]}" d="${linePath(exact, y)}" style="stroke:${color}"/>`);
    if (guess) {
      parts.push(`<path class="egilim tahmini" data-seri="${panel.series[s][0]}" d="${linePath(guess, y)}" style="stroke:${color}"/>`);
      for (const i of dots) parts.push(`<circle class="kesin" cx="${round(xAt(i, values.length))}" cy="${round(y(values[i]))}" r="3" style="fill:${color}"/>`);
    }
    const end = values.at(-1);
    if (end !== null) parts.push(`<circle class="son" cx="${round(xAt(values.length - 1, values.length))}" cy="${round(y(end))}" r="4" style="fill:${color}"/>`);
  });
  parts.push(`<rect class="secim" y="${MARGIN.top}" height="${plotHeight}" width="0"/>`
    + `<line class="imlec" y1="${MARGIN.top}" y2="${HEIGHT - MARGIN.bottom}" visibility="hidden"/></svg>`);
  return { svg: parts.join(''), clipped: high < peak ? peak : null };
}
