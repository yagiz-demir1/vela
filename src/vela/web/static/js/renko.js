// Renko (G-2354): mum yerine, fiyat bir tuğla boyu ilerleyince çizilen eşit boylu tuğlalar. Saf fonksiyonlar.
// Tuğlalar yalnız kapanmış mumların kapanışından oluşur: çizilen tuğla sonradan silinmez ya da yer değiştirmez.
// Bir mum birden çok tuğla çıkarabilir (zamanları birer saniye arayla) ya da hiç çıkarmaz.
// Göstergeler gerçek mumlardan hesaplanır; tuğla, kendisini oluşturan mumun değerini gösterir (`source`).

import { mayBeOpen } from './indicator-signals.js';

export const BRICK_SIZES = [['kucuk', 'Küçük tuğla', 0.5], ['orta', 'Orta tuğla', 1], ['buyuk', 'Büyük tuğla', 2]];
const STEPS = [1, 1.5, 2, 3, 5, 7, 10]; // yuvarlak boy: her gün değişip bütün tuğlaları kaydırmasın
const ATR_BARS = 14;

/** Tuğla boyu: son 14 mumun ortalama gerçek aralığı (ATR) × kat, yuvarlak sayıya çekilmiş. Hesaplanamazsa 0. */
export function brickSize(candles, factor = 1) {
  const start = Math.max(0, candles.length - ATR_BARS);
  const ranges = candles.slice(start).map((bar, i) => {
    const before = candles[start + i - 1]?.close ?? bar.close;
    return Math.max(bar.high, before) - Math.min(bar.low, before);
  });
  const raw = (ranges.reduce((sum, range) => sum + range, 0) / ranges.length) * factor;
  if (!(raw > 0)) return 0;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = STEPS.reduce((best, next) => (Math.abs(Math.log(next * power / raw)) < Math.abs(Math.log(best * power / raw)) ? next : best));
  return Number((step * power).toPrecision(6));
}

/** Tuğlalar. Yön dönünce ilk tuğla, son tuğlanın öteki ucundan başlar (dönüş için iki tuğla boyu gerekir). */
export function renkoBars(candles, size) {
  if (!(size > 0) || !candles.length) return [];
  const level = (n) => Number((n * size).toPrecision(12));
  const out = [];
  let low = Math.floor(candles[0].close / size + 1e-9); // son tuğlanın alt ve üst ucu (tuğla sayısı olarak)
  let high = low;
  let volume = 0;
  for (const bar of candles) {
    volume += Number.isFinite(bar.volume) ? bar.volume : 0;
    const first = out.length;
    const add = (open, close) => out.push({ time: bar.time + out.length - first, open: level(open), close: level(close),
      high: level(Math.max(open, close)), low: level(Math.min(open, close)), source: bar.time, realClose: bar.close });
    const at = bar.close / size;
    while (at >= high + 1 - 1e-9) { add(high, high + 1); low = high; high += 1; }
    while (at <= low - 1 + 1e-9) { add(low, low - 1); high = low; low -= 1; }
    const count = out.length - first;
    if (!count) continue;
    for (const brick of out.slice(first)) brick.volume = volume / count; // önceki tuğladan beri dönen hacim
    volume = 0;
  }
  return out;
}

/** Grafikte duracak mumlar ve tuğla boyu (Renko değilse mumların kendisi, boy 0). */
export function chartBars(candles, settings, timeframe) {
  if (settings.type !== 'renko') return { bars: candles, brick: 0 };
  const closed = candles.length && mayBeOpen(candles.at(-1).time, timeframe) ? candles.slice(0, -1) : candles;
  const brick = brickSize(closed, BRICK_SIZES.find(([code]) => code === settings.brick)?.[2]);
  return { bars: renkoBars(closed, brick), brick };
}

/** Gerçek mumlar; tekrar oynatırken son görünen tuğlaya kadar. */
export function candlesSoFar({ bars, allBars, candles, brick }) {
  if (!brick) return bars;
  return allBars ? candles.filter((bar) => bar.time <= (bars.at(-1)?.source ?? 0)) : candles;
}

/** Mum sırasındaki gösterge satırlarını tuğlalara dağıtır. `once`: olay işareti, mumun yalnız ilk tuğlasında durur. */
export function onBricks(rows, bricks, once = false) {
  const byTime = new Map(rows.map((row) => [row.time, row]));
  return bricks.map((brick, i) => (once && bricks[i - 1]?.source === brick.source ? { time: brick.time }
    : { ...byTime.get(brick.source), time: brick.time }));
}
