// Zaman dilimleri (G-075, G-082). `code` sunucunun (`/api/candles`) kullandığı kod, `label` düğmedeki yazı.

export const TIMEFRAMES = [
  { code: '1h', label: '1s', title: '1 saat', ready: true },
  { code: '2h', label: '2s', title: '2 saat', ready: true },
  { code: '4h', label: '4s', title: '4 saat', ready: true },
  { code: '1d', label: '1G', title: 'Günlük', ready: true },
  { code: '1w', label: '1H', title: 'Haftalık', ready: true },
  { code: '1mo', label: '1A', title: 'Aylık', ready: true },
];

export const DEFAULT_TIMEFRAME = '1d';

export function timeframeByCode(code) {
  return TIMEFRAMES.find((t) => t.code === code);
}

// 08.12 çoklu zaman dilimi: göstergenin ve kuralın hesaplanabileceği üst zaman dilimleri.
export const SOURCE_TIMEFRAMES = [
  { code: '', label: 'Grafikle aynı' },
  { code: '1w', label: 'Haftalık' },
  { code: '1mo', label: 'Aylık' },
];

/** `source` grafiğin zaman diliminden büyük mü? Değilse gösterge grafiğin kendi mumlarıyla hesaplanır. */
export function isHigherTimeframe(source, chart) {
  const order = TIMEFRAMES.map((t) => t.code);
  return Boolean(source) && order.includes(source) && order.indexOf(source) > order.indexOf(chart);
}

const DAY = 86400;
/** Gün içi mumun süresi (saniye). */
export const SPAN = { '1h': 3600, '2h': 7200, '4h': 14400 };

/** Zamanın takvim dönemi (gün, pazartesi başlayan hafta, ay); aynı dönemde aynı sayı. */
export function periodKey(time, timeframe) {
  const day = Math.floor(time / DAY);
  if (timeframe === '1w') return Math.floor((day + 3) / 7); // 1970-01-01 perşembedir
  if (timeframe === '1mo') return new Date(time * 1000).getUTCFullYear() * 12 + new Date(time * 1000).getUTCMonth();
  return day;
}

export function isIntraday(code) {
  return ['1h', '2h', '4h'].includes(code);
}
