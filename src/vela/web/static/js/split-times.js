// İkiye bölünmüş ekranda iki grafiğin zamanını eşler (G-2352); ekran kısmı split-chart.js'te.
// Mumun zamanı: saatlikte mumun başı, günlükte o gün, haftalık ve aylıkta dönemin son işlem günü (data/store.py).

import { isIntraday } from './timeframes.js';

const DAY = 86400;
const PERIOD = { '1w': 7 * DAY, '1mo': 31 * DAY };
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
  const longest = PERIOD[timeframe];
  if (longest || (isIntraday(timeframe) && !isIntraday(from))) { // dönemin son günü ya da o günün ilk saati
    const day = dayOf(time);
    const bar = bars[firstIndex(bars, (item) => item.time >= day)];
    return bar && bar.time - day < (longest ?? DAY) ? bar : null;
  }
  return bars[firstIndex(bars, (item) => item.time > time) - 1] ?? null;
}

/** Tekrar oynatırken görünecek mumlar. `cut`: {last, next, timeframe}, ana grafiğin son görünen ve ilk gizli mumu; null: hepsi. */
export function pastOnly(bars, timeframe, cut) {
  if (!cut) return bars;
  if (!isIntraday(cut.timeframe)) return bars.filter((bar) => dayOf(bar.time) <= cut.last);
  if (!isIntraday(timeframe)) return bars.filter((bar) => bar.time < dayOf(cut.next)); // gün bitmeden günlük mum görünmez
  return bars.filter((bar, i) => (bars[i + 1]?.time ?? Infinity) <= cut.next);
}
