// İkiye bölünmüş ekranda iki grafiğin zamanını eşler (G-2352); ekran kısmı split-chart.js'te.

/** `time` anını içeren mum (o ana kadar başlayan son mum); yoksa null. */
export function barAtTime(bars, time) {
  let [low, high] = [0, bars.length];
  while (low < high) {
    const middle = (low + high) >> 1;
    if (bars[middle].time <= time) low = middle + 1;
    else high = middle;
  }
  return bars[low - 1] ?? null;
}

/** Tekrar oynatırken görünecek mumlar: `horizon` (ilk gizli mumun başı) gelmeden bitenler. null: hepsi. */
export function pastOnly(bars, horizon) {
  if (horizon === null) return bars;
  return bars.filter((bar, i) => (bars[i + 1]?.time ?? Infinity) <= horizon);
}
