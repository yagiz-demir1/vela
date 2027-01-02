// Göstergenin AL / SAT işaretleri ve fiyatla arasının boyanması (G-2341, G-2342). Buradaki hesaplar sayfaya dokunmaz;
// grafiğe `indicator-panel.js` uygular. İşaret mumun kapanışında oluşur ve sadece o mum ile öncesine bakar: sonradan
// kaymaz. Kapanmamış son mumun işareti soluktur ve "?" taşır, çünkü kapanışa kadar kaybolabilir.

import { DOWN_COLOR, UP_COLOR, withAlpha } from './indicator-style.js';

// Yön kuralı:
// yon    çizgi yükseliyor / düşüyor            fiyat  kapanış çizginin üstünde / altında
// kesis  a çizgisi b'nin üstünde / altında     kanal  kapanış üst çizginin üstüne / alt çizginin altına çıktı
// bolge  alt seviyenin üstüne döndü / üst seviyenin altına döndü
// guc    `a` ya da `b` çubuğu iki eşik çizgisini birden aştı (Waddah Attar)
// sifir  değer 0'ın (ya da verilen sayının) üstünde / altında
const slope = (line) => ({ rule: 'yon', line });
const price = (line) => ({ rule: 'fiyat', line });
const cross = (a, b, line = null) => ({ rule: 'kesis', a, b, line });
const zone = (line) => ({ rule: 'bolge', line });
const zero = (line, at = 0) => ({ rule: 'sifir', line, at });
const named = (names, make) => Object.fromEntries(names.map((name) => [name, make(name)]));

const SIGNALS = {
  ...named(['t3', 'mavilim', 'hma', 'kama', 'dema', 'tema', 'zlema', 'alma', 'mcginley', 'super_smoother', 'halftrend', 'vidya'], slope),
  ...named(['sma', 'ema', 'wma', 'vwma', 'smma', 'supertrend', 'atr_stop', 'psar', 'hott', 'lott'], price),
  most: cross('exmov', 'most', 'most'),
  ott: cross('mavg', 'ott', 'ott'),
  mama: cross('mama', 'fama', 'fama'),
  ema_serit: cross('e1', 'e5'),
  alligator: cross('dudak', 'dis'),
  ichimoku: cross('tenkan', 'kijun'),
  heikin_ashi: cross('kapanis', 'acilis'),
  chandelier: { rule: 'kanal', upper: 'short', lower: 'long' },
  chande_kroll: { rule: 'kanal', upper: 'short', lower: 'long' },
  // G-2349
  alphatrend: cross('alphatrend', 'onceki'),
  pmax: cross('ortalama', 'pmax', 'pmax'),
  tott: { rule: 'kanal', upper: 'ust', lower: 'alt', value: 'ortalama' },
  trend_magic: price('trend_magic'),
  ssl: cross('yukari', 'asagi'),
  range_filter: slope('filtre'),
  gauss_kanali: slope('orta'),
  coral: slope('coral'),
  sott: cross('k', 'ott'),
  ters_fisher_rsi: zone('ters_fisher_rsi'),
  rmi: zone('rmi'),
  waddah: { rule: 'guc', a: 'hist_yukari', b: 'hist_asagi', upper: 'patlama', lower: 'olu_bolge' },
  macd_dema: cross('macd', 'signal'),
  ...named(['macd', 'ppo', 'pvo', 'trix', 'tsi', 'kst', 'klinger', 'rvi'], (name) => cross(name, 'signal')),
  ...named(['stochastic', 'stoch_rsi', 'stoch_yavas', 'kdj'], () => cross('k', 'd')),
  fisher: cross('fisher', 'trigger'),
  pmo: cross('pmo', 'sinyal'),
  wavetrend: cross('wt1', 'wt2'),
  qqe: cross('qqe', 'stop'),
  adx: cross('plus_di', 'minus_di'),
  aroon: cross('aroon_up', 'aroon_down'),
  vortex: cross('vi_plus', 'vi_minus'),
  ...named(['rsi', 'mfi', 'cci', 'williams_r', 'crsi', 'ultimate', 'laguerre_rsi', 'cmo', 'stc'], zone),
  ...named(['awesome', 'squeeze'], () => zero('hist')),
  ...named(['cmf', 'chaikin_osc', 'coppock', 'elder_impulse', 'smi'], (name) => zero(name)),
};

/** Göstergenin yön kuralı; AL / SAT üretmeyen göstergede null. */
export const signalRule = (name) => SIGNALS[name] ?? null;

/** Fiyatla arası boyanabilen çizgi: fiyat grafiğindeki tek yön çizgisi. Yoksa null. */
export function shadeLine(def) {
  if (def?.display === 'panel') return null;
  return SIGNALS[def?.name]?.line ?? null;
}

/**
 * Her mumda göstergenin yönü: 1 yukarı, -1 aşağı, 0 henüz bilinmiyor. Eşitlikte önceki yön sürer.
 * Değeri olmayan mumda yön 0'dır ama unutulmaz (aradaki boşluk yeni işaret doğurmaz).
 */
export function directions(rows, rule, closes = [], levels = []) {
  const low = Math.min(...levels);
  const high = Math.max(...levels);
  let current = 0;
  let previous;
  return rows.map((row, i) => {
    const close = closes[i];
    const sign = (a, b) => (a > b ? 1 : a < b ? -1 : 0);
    let now = 0;
    let known = true;
    if (rule.rule === 'kesis') {
      known = Number.isFinite(row[rule.a]) && Number.isFinite(row[rule.b]);
      now = known ? sign(row[rule.a], row[rule.b]) : 0;
    } else if (rule.rule === 'kanal') {
      known = Number.isFinite(row[rule.upper]) && Number.isFinite(row[rule.lower]);
      // İki stop çaprazlaşınca kapanış ikisini birden geçebilir: o mum yön vermez.
      const value = rule.value ? row[rule.value] : close;
      if (known) now = (value > row[rule.upper] ? 1 : 0) - (value < row[rule.lower] ? 1 : 0);
    } else if (rule.rule === 'guc') {
      const limit = Math.max(row[rule.upper] ?? NaN, row[rule.lower] ?? NaN);
      known = Number.isFinite(limit);
      if (known) now = (row[rule.a] > limit ? 1 : 0) - (row[rule.b] > limit ? 1 : 0);
    } else {
      const value = row[rule.line];
      known = Number.isFinite(value);
      if (known) {
        if (rule.rule === 'yon') now = previous === undefined ? 0 : sign(value, previous);
        else if (rule.rule === 'fiyat') now = sign(close, value);
        else if (rule.rule === 'sifir') now = sign(value, rule.at);
        else if (rule.rule === 'bolge' && previous !== undefined && levels.length > 1) {
          now = previous <= low && value > low ? 1 : previous >= high && value < high ? -1 : 0;
        }
        if (rule.rule === 'bolge') current = 0; // her dönüş ayrı olaydır; arada yön sürmez
        previous = value;
      }
    }
    if (now) current = now;
    return known ? current : 0;
  });
}

/** Yönün döndüğü mumlar: [{index, side: 1 | -1}]. İlk bilinen yön işaret değildir; bölge kuralında her dönüş işarettir. */
export function turns(sides, rule) {
  const out = [];
  let last = 0;
  sides.forEach((side, index) => {
    if (rule.rule === 'bolge' && side) out.push({ index, side });
    if (!side || side === last || rule.rule === 'bolge') return;
    if (last) out.push({ index, side });
    last = side;
  });
  return out;
}

const DAY = 86400;
const SPAN = { '1h': 3600, '2h': 7200, '4h': 14400 };

/** Mumun bittiği an. Haftalık ve aylık mumun tarihi dönemin son işlem günüdür: bitiş takvimden bulunur. */
function periodEnd(time, timeframe) {
  const day = new Date(time * 1000);
  const [year, month, date] = [day.getUTCFullYear(), day.getUTCMonth(), day.getUTCDate()];
  if (timeframe === '1mo') return Date.UTC(year, month + 1, 1) / 1000;
  if (timeframe === '1w') return Date.UTC(year, month, date + 7 - (day.getUTCDay() + 6) % 7) / 1000; // sonraki pazartesi
  return time + (SPAN[timeframe] ?? DAY);
}

/** Son mum kapanmamış olabilir mi? Mumun süresi dolana kadar evet sayılır (`now` ve `time` saniye). */
export const mayBeOpen = (time, timeframe, now = Date.now() / 1000) => now < periodEnd(time, timeframe);

/** İşaretin yanında göstergenin kısa adı; grafikte tek gösterge işaret veriyorsa yazılmaz. */
export const shortName = (def) => def.name.toUpperCase().replaceAll('_', ' ');

/** Etiketler: mumun sırası, yönü ve yazısı. `lastOpen`: son mum kapanmadı, işareti soluk ve soru işaretli. */
export function toMarks(found, count, { name = '', lastOpen = false, words = ['AL', 'SAT'] } = {}) {
  return found.map(({ index, side }) => {
    const unsure = lastOpen && index === count - 1;
    return { index, side, unsure, text: `${name ? `${name} ` : ''}${side > 0 ? words[0] : words[1]}${unsure ? '?' : ''}` };
  });
}

/**
 * Her mumda grafiğin dolu olan fiyat aralığı: mum ve üstündeki gösterge çizgileri (`lines`: [satırlar, sütunlar]).
 * Mumdan, mumun boyunun iki katı ve fiyatın %3'ünden uzak çizgi sayılmaz: etiketi gereksiz uzağa iter.
 */
export function occupied(bars, lines) {
  return bars.map((bar, i) => {
    let { low, high } = bar;
    const far = Math.max(2 * (bar.high - bar.low), Math.abs(bar.close) * 0.03);
    for (const [rows, columns] of lines) {
      for (const column of columns ?? []) {
        const value = rows[i]?.[column];
        if (!Number.isFinite(value) || value < bar.low - far || value > bar.high + far) continue;
        low = Math.min(low, value);
        high = Math.max(high, value);
      }
    }
    return { low, high };
  });
}

/** Fiyat ile çizgi arasındaki boyanın noktaları (`bandFill`): renk yönden gelir, hangisinin üstte olduğundan değil. */
export function shadePoints(rows, line, closes, sides) {
  return rows.map((row, i) => ({ time: row.time, top: closes[i], bottom: row[line], rising: sides[i] > 0, side: sides[i] }))
    .filter((point) => Number.isFinite(point.top) && Number.isFinite(point.bottom) && point.side !== 0)
    .map(({ side, ...point }) => point);
}
