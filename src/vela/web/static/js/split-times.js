// İkiye bölünmüş ekranda iki grafiğin zamanını eşler (G-2352); ekran kısmı split-chart.js'te.
// Mumun zamanı: saatlikte mumun başı, günlükte o gün, haftalık ve aylıkta dönemin son işlem günü (data/store.py).

import { isIntraday, periodKey, SPAN } from './timeframes.js';

const DAY = 86400;
const dayOf = (time) => Math.floor(time / DAY) * DAY;

/** `bars`ta `test`i sağlayan ilk mumun sırası (zamana göre sıralı; yoksa uzunluk). */
function firstIndex(bars, test) {
  let [low, high] = [0, bars.length];
  while (low < high) {
    const middle = (low + high) >> 1;
    if (test(bars[middle])) high = middle;
    else low = middle + 1;
  }
  return low;
}

/** `from` dilimindeki `time` anını gösteren mum (`timeframe`: `bars`ın dilimi); o an mum yoksa null. */
export function barAtTime(bars, timeframe, time, from) {
  const calendar = timeframe === '1w' || timeframe === '1mo';
  if (calendar || (isIntraday(timeframe) && !isIntraday(from))) { // aynı haftanın ya da ayın mumu; o günün ilk saati
    const key = periodKey(time, timeframe);
    const bar = bars[firstIndex(bars, (item) => periodKey(item.time, timeframe) >= key)];
    return bar && periodKey(bar.time, timeframe) === key ? bar : null;
  }
  return bars[firstIndex(bars, (item) => item.time > time) - 1] ?? null;
}

/** Tekrar oynatırken görünecek mumlar. `cut`: {last, next, timeframe}, ana grafiğin son görünen ve ilk gizli mumu; null: hepsi. */
export function pastOnly(bars, timeframe, cut) {
  if (!cut) return bars;
  if (!isIntraday(cut.timeframe)) return bars.filter((bar) => dayOf(bar.time) <= cut.last);
  // Ana mumun bittiği an: sonraki mum günler sonra olabilir (hafta sonu), o aradaki fiyatlar da gelecektir.
  const now = Math.min(cut.next, cut.last + SPAN[cut.timeframe]);
  if (!isIntraday(timeframe)) return bars.filter((bar) => bar.time < dayOf(now)); // gün bitmeden günlük mum görünmez
  return bars.filter((bar, i) => Math.min(bars[i + 1]?.time ?? Infinity, bar.time + SPAN[timeframe]) <= now);
}
