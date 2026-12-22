// Finansallar sekmesinin çubuk grafikleri (G-102): saf SVG üretimi (kütüphane yok), Node ile test edilir.
// Değerler tablonun birimine bölünür (ör. milyar ₺); eksik değerde çubuk çizilmez, "–" yazılır.

import { t, locale } from './i18n.js';

const WIDTH = 360;
const HEIGHT = 190;
const MARGIN = { top: 22, bottom: 26, left: 12, right: 44 }; // sağda ölçek sayıları
const NICE_STEPS = [1, 2, 2.5, 5, 10];

const escapeText = (text) => String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;');
const missing = (value) => value === null || value === undefined || Number.isNaN(value);
const round = (value) => Math.round(value * 100) / 100;

function formatValue(value, divisor, decimals = 1) {
  return (value / divisor).toLocaleString(locale(), { minimumFractionDigits: 0, maximumFractionDigits: decimals });
}

/**
 * Ölçek sayıları: sıfırı içeren, yuvarlak adımlı (1, 2, 2,5, 5 × 10ⁿ) ve [low, high] aralığını kapsayan dizi.
 * Veri yoksa (ikisi de 0) sadece [0]. `withZero` false ise ölçek sıfıra inmez (oran çizgileri, G-923).
 */
export function axisTicks(low, high, target = 4, withZero = true) {
  let bottom = withZero ? Math.min(0, low) : low;
  let top = withZero ? Math.max(0, high) : high;
  if (top === bottom) {
    if (withZero) return [0];
    bottom -= Math.abs(bottom) * 0.05 || 1; // düz çizgi (G-923): ortada dursun
    top += Math.abs(top) * 0.05 || 1;
  }
  const rough = (top - bottom) / target;
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const step = magnitude * NICE_STEPS.find((nice) => nice * magnitude >= rough * (1 - 1e-9));
  const ticks = [];
  for (let i = Math.floor(bottom / step + 1e-9); i <= Math.ceil(top / step - 1e-9); i += 1) {
    ticks.push(Number((i * step).toPrecision(12)));
  }
  return ticks;
}

const LABEL_CHAR = 6.5; // 11 px yazıda bir harfin yaklaşık genişliği

/**
 * Dönem yazıları (G-923): hepsi sığıyorsa olduğu gibi; sığmıyorsa her yılın ilk dönemine yalnız yıl, o da sığmazsa
 * yıllar atlanarak (son yıl hep görünür). Boş metin: yazılmaz.
 */
export function categoryLabels(categories, groupWidth) {
  if (Math.max(0, ...categories.map((text) => text.length)) * LABEL_CHAR + 6 <= groupWidth) return categories;
  const years = categories.map((text) => text.slice(0, 4));
  const starts = years.map((year, i) => i).filter((i) => i === 0 || years[i] !== years[i - 1]);
  // İlk yıl ortasından başlıyorsa (ör. 2011 Ç2) yazısı bir sonraki yıla yapışır: atlanır.
  if (starts.length > 2 && starts[1] - starts[0] < starts[2] - starts[1]) starts.shift();
  const spacing = groupWidth * (starts.length > 1 ? starts[1] - starts[0] : 1);
  const step = Math.ceil((4 * LABEL_CHAR + 10) / spacing);
  const shown = new Set(starts.filter((_, i) => (starts.length - 1 - i) % step === 0));
  return categories.map((_, i) => (shown.has(i) ? years[i] : ''));
}

const formatTick = (value) => value.toLocaleString(locale(), { maximumFractionDigits: 2 });

/**
 * Gruplu çubuk grafik (SVG metni). Sağda 0'dan tepeye ölçek; eksi değer varsa ölçek eksiye iner ve sıfır çizgisi
 * kesikli çizilir (06.12).
 * categories: x ekseni (yıl ya da çeyrek). series: [{ name, color, values }]. divisor: birim böleni.
 * valueLabels: çubuğun üstüne (eksi çubukta altına) değer yazılır. signColors: { positive, negative } verilirse renk
 * değerin işaretine göre seçilir. decimals: yazılan değerlerin en çok ondalığı (hisse başı kârda 2).
 */
export function barChartSvg({ categories, series, divisor = 1, valueLabels = false, signColors = null, decimals = 1,
  width = WIDTH, height = HEIGHT }) {
  const scaled = series.map((item) => item.values.map((value) => (missing(value) ? null : value / divisor)));
  const present = scaled.flat().filter((value) => value !== null);
  const ticks = axisTicks(Math.min(0, ...present), Math.max(0, ...present));
  const high = ticks.at(-1);
  const low = ticks[0];
  const span = high - low || 1;
  const plotTop = MARGIN.top;
  // Eksi çubuğun altına yazılan değer, dönem yazısına binmesin.
  const plotHeight = height - MARGIN.top - MARGIN.bottom - (valueLabels && low < 0 ? 12 : 0);
  const y = (value) => plotTop + ((high - value) / span) * plotHeight;
  const zero = round(y(0));
  const groupWidth = (width - MARGIN.left - MARGIN.right) / Math.max(1, categories.length);
  // G-923: çok dönemde (ör. 62 çeyrek) çubuk incelir ama kaybolmaz; eskiden genişlik eksiye düşüyordu.
  const barWidth = Math.min(36, (groupWidth * (groupWidth < 24 ? 0.8 : 0.62)) / Math.max(1, series.length));
  const gap = Math.min(2, barWidth * 0.25);
  const showValues = valueLabels && scaled.flat().every((value) => value === null
    || formatValue(value * divisor, divisor, decimals).length * LABEL_CHAR + 2 <= groupWidth);
  const labels = categoryLabels(categories, groupWidth);

  const parts = [`<svg viewBox="0 0 ${width} ${height}" width="100%" role="img" xmlns="http://www.w3.org/2000/svg">`];
  const plotRight = width - MARGIN.right;
  for (const tick of ticks) {
    const tickY = round(y(tick));
    if (tick !== 0) parts.push(`<line class="izgara" x1="${MARGIN.left}" y1="${tickY}" x2="${plotRight}" y2="${tickY}" stroke="#1f1f1f" stroke-width="1"/>`);
    parts.push(`<text class="olcek" x="${plotRight + 6}" y="${round(tickY + 4)}" text-anchor="start" fill="#8f8f8f" font-size="10">${formatTick(tick)}</text>`);
  }
  // Eksi değer varsa sıfırın yeri kesikli ve belirgin bir çizgiyle gösterilir.
  const zeroStyle = low < 0 ? 'stroke="#8f8f8f" stroke-width="1" stroke-dasharray="4 3"' : 'stroke="#2e2e2e" stroke-width="1"';
  parts.push(`<line class="sifir" x1="${MARGIN.left}" y1="${zero}" x2="${plotRight}" y2="${zero}" ${zeroStyle}/>`);
  categories.forEach((category, index) => {
    const center = MARGIN.left + groupWidth * (index + 0.5);
    const start = center - (barWidth * series.length) / 2;
    series.forEach((item, s) => {
      const value = scaled[s][index];
      const x = round(start + barWidth * s + 1);
      const labelX = round(x + (barWidth - gap) / 2);
      if (value === null) {
        if (showValues) parts.push(`<text class="eksik" x="${labelX}" y="${zero - 5}" text-anchor="middle" fill="#8f8f8f" font-size="11">–</text>`);
        return;
      }
      const top = round(Math.min(y(value), zero));
      const barHeight = round(Math.max(1, Math.abs(y(value) - zero)));
      const color = signColors ? (value < 0 ? signColors.negative : signColors.positive) : item.color;
      parts.push(`<rect class="cubuk" data-seri="${escapeText(item.name)}" data-kategori="${escapeText(category)}" `
        + `x="${x}" y="${top}" width="${round(barWidth - gap)}" height="${barHeight}" fill="${color}" rx="1">`
        + `<title>${escapeText(item.name)} ${escapeText(category)}: ${formatValue(value * divisor, divisor, decimals)}</title></rect>`);
      if (showValues) {
        const labelY = value < 0 ? round(top + barHeight + 12) : round(top - 5);
        parts.push(`<text class="deger" x="${labelX}" y="${labelY}" text-anchor="middle" fill="#d6d6d6" font-size="11">${formatValue(value * divisor, divisor, decimals)}</text>`);
      }
    });
    if (labels[index]) parts.push(`<text class="kategori" x="${round(center)}" y="${height - 8}" text-anchor="middle" fill="#8f8f8f" font-size="11">${escapeText(labels[index])}</text>`);
  });
  parts.push('</svg>');
  return parts.join('');
}

/** Eksik dönemlerin notu (yoksa boş metin). */
export function missingNote(categories, values) {
  const gaps = categories.filter((_, index) => missing(values[index]));
  if (gaps.length === 0) return '';
  // Dönemler tek tek çevrilir ("2025 Ç2" → "2025 Q2"): virgüllü liste bir kalıba bütün olarak uymaz.
  return `${gaps.map((gap) => t(gap)).join(', ')} ${gaps.length === 1 ? 'verisi' : 'verileri'} bulunamadı: çubuk yok, değer –`;
}
