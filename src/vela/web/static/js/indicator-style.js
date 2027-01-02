// Göstergenin görünümü (G-1435…G-1438): yöne göre renk, histogram renkleri, bant dolgusu, çizgi türü, seviyeler ve
// "varsayılanım" kaydı. Buradaki hesaplar sayfaya dokunmaz; grafiğe `indicator-panel.js` uygular.

import { HISTOGRAM_COLOR, isHistogram, outputStyle } from './indicators.js';
import { periodKey } from './timeframes.js';

export const UP_COLOR = '#1fae63';
export const DOWN_COLOR = '#f23645';
export const MAX_PANELS = 6; // alt panel sınırı (eskiden 3)
const HEX = /^#[0-9a-f]{6}$/i;

/** Çizgi türü kodu → adı. Kodlar kütüphanenin LineStyle değerleri; `daire` mum başına nokta çizer. */
export const LINE_STYLES = [['0', 'Düz'], ['1', 'Noktalı'], ['2', 'Kesikli'], ['daire', 'Daireler']];

/** Fiyat kaynağı (G-1437): kapanışa bakan göstergeler bu fiyatlardan biriyle hesaplanabilir. */
export const PRICE_SOURCES = [
  ['', 'Kapanış'], ['open', 'Açılış'], ['high', 'En yüksek'], ['low', 'En düşük'],
  ['hl2', '(Y + D) / 2'], ['hlc3', '(Y + D + K) / 3'], ['ohlc4', '(A + Y + D + K) / 4'],
];

// Renk kuralı: '' tek renk; 'yon' çizgi yükselirken/düşerken; 'fiyat' fiyat çizginin üstünde/altında;
// 'isaret' histogram (artı/eksi, zayıflarken soluk); 'seviye' alt seviyenin altı / üst seviyenin üstü;
// 'cikti:<ad>' göstergenin öteki çizgisi bu çizginin üstünde/altında.
const slope = (output) => ({ [output]: { mode: 'yon', lineWidth: 2 } });
const zones = (output) => ({ [output]: { mode: 'seviye' } });
const pair = (rising, falling) => ({ [rising]: { color: UP_COLOR }, [falling]: { color: DOWN_COLOR } });
const zoneEdges = { ...pair('boga_ust', 'ayi_ust'), ...pair('boga_alt', 'ayi_alt') }; // arası boyanır (zoneFill, G-2346)
const aboveZero = { mode: 'seviye', color: DOWN_COLOR }; // tek seviye (0): üstünde yeşil, altında kırmızı
const valueArea = { color: '#2962ff', lineStyle: '2' };
const divergence = { ...pair('boga', 'ayi'), gizli_boga: { color: UP_COLOR, lineStyle: '1' }, gizli_ayi: { color: DOWN_COLOR, lineStyle: '1' } };
const signed = { hist: { mode: 'isaret' } };

const onlyTotal = (...parts) => Object.fromEntries(parts.map((part) => [part, { hidden: true }])); // G-2344: parçalar ayardan açılır

/** Bilinen göstergelerin fabrika görünümü; burada olmayan çizgi eskisi gibi tek renktir. */
const LOOKS = {
  ...Object.fromEntries(['t3', 'mavilim', 'hma', 'kama', 'dema', 'tema', 'zlema', 'alma', 'mcginley', 'stc', 'super_smoother',
    'halftrend', 'vidya']
    .map((name) => [name, slope(name)])),
  ...Object.fromEntries(['rsi', 'mfi', 'cci', 'williams_r', 'crsi', 'ultimate', 'cmo', 'ibs', 'laguerre_rsi',
    'oynaklik_yuzdelik', 'hacim_orani'].map((name) => [name, zones(name)])),
  supertrend: { supertrend: { mode: 'fiyat', lineWidth: 2 } },
  atr_stop: { atr_stop: { mode: 'fiyat', lineWidth: 2 } },
  psar: { psar: { mode: 'fiyat', lineStyle: 'daire' } },
  ott: { ott: { mode: 'cikti:mavg', lineWidth: 2 } },
  most: { most: { mode: 'cikti:exmov', lineWidth: 2 } },
  macd: signed, ppo: signed, awesome: signed, squeeze: signed, pvo: signed,
  adx: pair('plus_di', 'minus_di'),
  aroon: pair('aroon_up', 'aroon_down'),
  vortex: pair('vi_plus', 'vi_minus'),
  elder: pair('bull', 'bear'),
  chandelier: pair('long', 'short'),
  ichimoku: pair('senkou_a', 'senkou_b'),
  fraktal: { ust: { color: DOWN_COLOR, lineStyle: '1' }, alt: { color: UP_COLOR, lineStyle: '1' } },
  alligator: { cene: { color: '#2962ff' }, dis: { color: DOWN_COLOR }, dudak: { color: UP_COLOR } },
  goreli_hacim: { goreli_hacim: { mode: 'seviye' } },
  // G-2349
  alphatrend: { alphatrend: { color: '#2962ff', lineWidth: 2 }, onceki: { color: '#f5a623', lineWidth: 2 } },
  pmax: { pmax: { mode: 'cikti:ortalama', lineWidth: 2 }, ortalama: { color: HISTOGRAM_COLOR } },
  tott: { ust: { color: UP_COLOR }, alt: { color: DOWN_COLOR }, ortalama: { color: '#2962ff', lineWidth: 2 } },
  trend_magic: { trend_magic: { mode: 'fiyat', lineWidth: 3 } },
  ssl: { yukari: { color: UP_COLOR, lineWidth: 2 }, asagi: { color: DOWN_COLOR, lineWidth: 2 } },
  range_filter: { ...slope('filtre'), ust: { color: HISTOGRAM_COLOR }, alt: { color: HISTOGRAM_COLOR } },
  gauss_kanali: { ...slope('orta'), ust: { color: HISTOGRAM_COLOR }, alt: { color: HISTOGRAM_COLOR } },
  coral: { coral: { mode: 'yon', lineWidth: 3 } },
  sott: { k: { color: '#2962ff', lineWidth: 2 }, ott: { color: '#f5a623', lineWidth: 2 } },
  ters_fisher_rsi: zones('ters_fisher_rsi'),
  rmi: zones('rmi'),
  waddah: { ...pair('hist_yukari', 'hist_asagi'), patlama: { color: '#f5a623', lineWidth: 2 }, olu_bolge: { color: HISTOGRAM_COLOR } },
  // G-1580…1582
  chande_kroll: pair('long', 'short'),
  td_sayim: pair('yukselis', 'dusus'),
  qqe: { stop: { mode: 'cikti:qqe' } },
  heikin_ashi: { acilis: { mode: 'cikti:kapanis', lineWidth: 2 } },
  onceki_donem: { yuksek: { color: DOWN_COLOR }, dusuk: { color: UP_COLOR }, kapanis: { color: HISTOGRAM_COLOR, lineStyle: '1' } },
  deger_boslugu: zoneEdges,
  piyasa_yapisi: { yapi: aboveZero, kirilim: { color: HISTOGRAM_COLOR } },
  mevsimsellik: { mevsimsellik: aboveZero },
  // G-1690…1692
  ...Object.fromEntries(['ortalama_uzaklik', 'elder_impulse', 'seri', 'kredi_istahi', 'bakir_altin']
    .map((name) => [name, { [name]: aboveZero }])),
  vix_vade: { vix_vade: { mode: 'seviye', up: DOWN_COLOR } }, // 1'in üstü panik: kırmızı
  rsi_uyumsuzluk: divergence,
  macd_uyumsuzluk: divergence,
  likidite_avi: pair('boga', 'ayi'),
  emir_blogu: zoneEdges,
  mama: { fama: { mode: 'cikti:mama', lineWidth: 2 } }, // MAMA üstteyse yeşil
  hacim_seviyeleri: { poc: { color: DOWN_COLOR, lineWidth: 2 }, ust: valueArea, alt: valueArea },
  camarilla: { r4: { color: DOWN_COLOR }, r3: { color: DOWN_COLOR, lineStyle: '2' }, s3: { color: UP_COLOR, lineStyle: '2' },
    s4: { color: UP_COLOR } },
  cpr: { pivot: { color: HISTOGRAM_COLOR, lineStyle: '1' } },
  ekosistem: onlyTotal('ortalama', 'hacim', 'macd_mom', 'rsi', 'bollinger'),
  puan_sistemi: onlyTotal('osilator', 'ortalama', 'ichimoku', 'hacim', 'mum'),
};

// G-2345: arada bir 1 olan göstergeler alt panelde çizgi değil, fiyat mumunda nokta olur. [çıktı, yön: 1 altta yeşil,
// -1 üstte kırmızı, 0 üstte gri]. Listede olmayan çıktı (toplam) çizilmez.
const both = [['boga', 1], ['ayi', -1]];
const EVENTS = {
  boga_mum: ['sabah_yildizi', 'cekic', 'harami', 'harami_doji', 'beyaz_asker', 'yutan_boga'].map((name) => [name, 1]),
  ayi_mum: ['yutan_ayi', 'kayan_yildiz', 'aksam_yildizi', 'harami_ayi', 'uc_karga'].map((name) => [name, -1]),
  pozitif_uyumsuzluk: ['rsi', 'cci', 'mfi', 'macd', 'di', 'karma', 'obv', 'ult', 'mo'].map((name) => [name, 1]),
  trend_kirilimi: [['dusen_kirdi', 1], ['yukselen_kirdi', -1]],
  oto_trend_kirilimi: [['yukari_kirdi', 1], ['asagi_kirdi', -1]],
  rsi_uyumsuzluk: [...both, ['gizli_boga', 1], ['gizli_ayi', -1]],
  macd_uyumsuzluk: [...both, ['gizli_boga', 1], ['gizli_ayi', -1]],
  likidite_avi: both,
  dar_mum: [['nr7', 0], ['ic_mum', 0], ['dis_mum', 0]],
};

/** Mum üstünde nokta olarak gösterilen çıktılar; olmayan göstergede null. */
export const eventOutputs = (name) => EVENTS[name] ?? null;

/** Sunucudan gelen tanımın grafikteki yeri: olay göstergesi alt panel açmaz. */
export const chartDef = (def) => (EVENTS[def.name] && !def.custom ? { ...def, display: 'isaret' } : def);

/** G-2345: olayların işaretleri; aynı mumdakiler tek noktada toplanır. `labelOf(çıktı)`: görünen adı. */
export function eventMarkers(rows, name, hidden, labelOf, withText = true) {
  const colors = { 1: UP_COLOR, '-1': DOWN_COLOR, 0: HISTOGRAM_COLOR };
  return rows.flatMap((row) => [1, -1, 0].flatMap((side) => {
    const found = EVENTS[name].filter(([output, way]) => way === side && row[output] === 1 && !hidden(output));
    if (!found.length) return [];
    return [{ time: row.time, position: side > 0 ? 'belowBar' : 'aboveBar', shape: 'circle', size: 0.7, color: colors[side],
      ...(withText ? { text: found.map(([output]) => labelOf(output)).join(' + ') } : {}) }];
  }));
}

/** Üst zaman diliminden gelen olay satırları: değer yalnız dönemin ilk mumunda kalır. */
export const oncePerPeriod = (rows, source) => rows.map((row, i) => (
  i && periodKey(rows[i - 1].time, source) === periodKey(row.time, source) ? { time: row.time } : row));

// G-2346: fiyat bölgeleri; sınır çizgileri yerine arası boyanır. [üst, alt, renk]
const sides = [['boga_ust', 'boga_alt', UP_COLOR], ['ayi_ust', 'ayi_alt', DOWN_COLOR]];
const ZONES = { deger_boslugu: sides, emir_blogu: sides };
export const zonePairs = (name) => ZONES[name] ?? null;

/** Arası boyanan çizgi çiftleri: [üst, alt]. Bantlar orta çizginin, Ichimoku bulutu üstteki çizginin rengini alır. */
const FILLS = {
  bollinger: ['upper', 'lower'], keltner: ['upper', 'lower'], donchian: ['upper', 'lower'],
  linreg: ['upper', 'lower'], zarf: ['upper', 'lower'], oto_trend: ['ust', 'alt'], ichimoku: ['senkou_a', 'senkou_b'],
  vwap_bant: ['upper', 'lower'], cpr: ['ust', 'alt'],
  range_filter: ['ust', 'alt'], gauss_kanali: ['ust', 'alt'], // G-2349
};

/** Göstergenin boyanabilen çizgi çifti; yoksa null. */
export const fillPair = (name) => FILLS[name] ?? null;

/** Bu çizgide seçilebilen renk kuralları: [[kod, ad]]. */
export function colorModes(def, output, labelOf = (name) => name) {
  if (isHistogram(output)) return [['', 'Tek renk'], ['isaret', 'Artı / eksi']];
  const modes = [['', 'Tek renk'], ['yon', 'Yükseliş / düşüş']];
  if (def.display === 'panel') modes.push(['seviye', 'Seviyelere göre']);
  else modes.push(['fiyat', 'Fiyata göre']);
  for (const other of def.outputs || []) {
    if (other !== output && !isHistogram(other)) modes.push([`cikti:${other}`, `${labelOf(other)} çizgisine göre`]);
  }
  return modes;
}

/** Çıktının tam görünümü: kullanıcının seçtiği, yoksa fabrika görünümü. */
export function lineLook(def, style, output, index) {
  const own = style?.[output] && typeof style[output] === 'object' ? style[output] : {};
  const base = LOOKS[def.name]?.[output] ?? {};
  const plain = outputStyle(def, { [output]: { color: base.color, lineWidth: base.lineWidth, ...own } }, output, index);
  const hex = (value, fallback) => (HEX.test(value ?? '') ? value.toLowerCase() : fallback);
  const pick = (value, codes, fallback) => (codes.some(([code]) => code === value) ? value : fallback);
  return {
    ...plain,
    lineStyle: pick(own.lineStyle, LINE_STYLES, base.lineStyle ?? '0'),
    mode: pick(own.mode, colorModes(def, output), base.mode ?? ''),
    up: hex(own.up, base.up ?? UP_COLOR),
    down: hex(own.down, DOWN_COLOR),
    hidden: typeof own.hidden === 'boolean' ? own.hidden : base.hidden === true,
  };
}

/** Kaydedilecek görünüm: renk ve kalınlık her zaman, ötekiler sadece fabrika görünümünden farklıysa. */
export function compactLook(def, look, output, index) {
  const factory = lineLook(def, null, output, index);
  const saved = { color: look.color };
  if (!isHistogram(output)) saved.lineWidth = look.lineWidth;
  for (const key of ['lineStyle', 'mode', 'up', 'down', 'hidden']) {
    if (look[key] !== undefined && look[key] !== factory[key]) saved[key] = look[key];
  }
  return saved;
}

/** Rengin saydam hali: `#rrggbb` → `rgba(...)`. */
export function withAlpha(hex, alpha) {
  const part = (i) => parseInt(hex.slice(i, i + 2), 16);
  return `rgba(${part(1)}, ${part(3)}, ${part(5)}, ${alpha})`;
}

/**
 * Her satır (mum) için çizgi rengi; değeri olmayan satırda undefined.
 * Yön değişmeyen mumda (eşit değer, haftalık basamak) önceki renk sürer. Sadece o mum ve öncesi kullanılır.
 */
export function rowColors(rows, output, look, closes = [], levels = []) {
  const { mode, color, up, down } = look;
  const low = levels.length ? Math.min(...levels) : -Infinity;
  const high = levels.length ? Math.max(...levels) : Infinity;
  let previous;
  let current = color;
  return rows.map((row, i) => {
    const value = row[output];
    if (!Number.isFinite(value)) return undefined;
    const compare = (above, below) => {
      if (above > below) current = up;
      else if (above < below) current = down;
    };
    if (mode === 'yon') {
      if (previous !== undefined) compare(value, previous);
    } else if (mode === 'fiyat') {
      compare(closes[i], value);
    } else if (mode.startsWith('cikti:')) {
      compare(row[mode.slice(6)], value);
    } else if (mode === 'isaret') {
      const weaker = previous !== undefined && Math.abs(value) < Math.abs(previous) && value * previous > 0;
      const side = value >= 0 ? up : down;
      current = weaker ? withAlpha(side, 0.45) : side;
    } else if (mode === 'seviye') {
      if (levels.length > 1) current = value > high ? down : value < low ? up : color;
      else current = value > high ? up : color;
    }
    previous = value;
    return current;
  });
}

/**
 * Grafiğe verilecek noktalar. Kütüphane iki nokta arasını soldaki noktanın rengiyle çizer; yükselen parça yükseliş
 * renginde görünsün diye düz çizgide her noktaya sonraki mumun rengi yazılır (`perPoint`: daire, histogram ve basamaklı
 * çizgide kendi rengi). Stop çizgilerinde (`fiyat`) yön değişince iki seviyeyi bağlayan çizgi saydamdır.
 */
export function coloredPoints(rows, output, look, closes = [], levels = [], perPoint = false) {
  const points = rows.filter((row) => Number.isFinite(row[output])).map((row) => ({ time: row.time, value: row[output] }));
  if (!look.mode) return points;
  const colors = rowColors(rows, output, look, closes, levels).filter(Boolean);
  return points.map((point, i) => {
    const next = colors[i + 1];
    if (perPoint || next === undefined) return { ...point, color: colors[i] };
    return { ...point, color: look.mode === 'fiyat' && next !== colors[i] ? withAlpha(next, 0) : next };
  });
}

/** Seviye kutusu: "30; 70" → [30, 70]. Boş kutu seviye yok demektir; sayı olmayan yazı ya da 8'den çok seviye null. */
export function parseLevels(text) {
  const parts = String(text ?? '').split(/[;\s]+/).filter(Boolean).map((part) => Number(part.replace(',', '.')));
  if (parts.length > 8 || parts.some((value) => !Number.isFinite(value))) return null;
  return [...new Set(parts)].sort((a, b) => a - b);
}

/** Bu renk kuralında çizginin kendi rengi kullanılıyor mu? */
export const usesOwnColor = (mode) => mode === '' || mode === 'seviye';

export const levelsText = (levels) => (levels || []).join('; ');

/** Göstergenin çizilen seviyeleri: kullanıcınınki, yoksa tanımdaki. */
export const levelsOf = (ind) => (Array.isArray(ind.levels) ? ind.levels : ind.def?.levels || []);

/** Kayıttan okunan ek ayarların geçerli olanları (eski sürüm, bozuk kayıt). */
export function cleanExtras(def, item) {
  const extras = {};
  if (item?.style && typeof item.style === 'object') extras.style = item.style;
  if (Array.isArray(item?.levels) && item.levels.length <= 8 && item.levels.every(Number.isFinite)) extras.levels = item.levels;
  if (def.price_source && item?.priceSource && PRICE_SOURCES.some(([code]) => code === item.priceSource)) {
    extras.priceSource = item.priceSource;
  }
  if (item?.fill === false) extras.fill = false;
  if (item?.signals === true) extras.signals = true; // G-2341: AL / SAT işaretleri
  if (item?.strip === true) extras.strip = true; // G-2348: AL / SAT şeridi
  if (item?.shade === true) extras.shade = true; // G-2342: fiyatla arası boyalı
  if (['1w', '1mo'].includes(item?.source) && !def.custom) extras.source = item.source;
  return extras;
}

// --- "Varsayılanım": bir göstergeyi yeni eklerken kullanılacak kendi ayarları -----------------------------------

const PRESET_KEY = 'vela.gostergeVarsayilan';

function readPresets(storage) {
  try {
    const saved = JSON.parse(storage.getItem(PRESET_KEY) || '{}');
    return saved && typeof saved === 'object' && !Array.isArray(saved) ? saved : {};
  } catch { return {}; }
}

/** Göstergenin kayıtlı varsayılanı ya da null. */
export const readPreset = (name, storage = globalThis.localStorage) => readPresets(storage)[name] ?? null;

/** Varsayılanı kaydeder; `preset` null ise siler. */
export function writePreset(name, preset, storage = globalThis.localStorage) {
  const presets = readPresets(storage);
  if (preset) presets[name] = preset;
  else delete presets[name];
  storage.setItem(PRESET_KEY, JSON.stringify(presets));
}

// --- Bant dolgusu -------------------------------------------------------------------------------------------

/**
 * İki çizginin arasını boyayan katman (Lightweight Charts "series primitive"). `points`: [{time, top, bottom}].
 * Üst çizgi alttakinin altına inerse (Ichimoku) `down` rengiyle boyanır; noktada `rising` varsa renk ondan gelir.
 */
export function bandFill(chart, series, points, up, down) {
  const draw = (target) => target.useMediaCoordinateSpace(({ context, mediaSize }) => {
    const scale = chart.timeScale();
    let before = null;
    for (const point of points) {
      const x = scale.timeToCoordinate(point.time);
      const top = x === null ? null : series.priceToCoordinate(point.top);
      const bottom = x === null ? null : series.priceToCoordinate(point.bottom);
      const now = top === null || bottom === null ? null : { x, top, bottom, rising: point.rising ?? point.top >= point.bottom };
      if (now && before && now.x >= 0 && before.x <= mediaSize.width) {
        context.fillStyle = now.rising ? up : down;
        context.beginPath();
        context.moveTo(before.x, before.top);
        context.lineTo(now.x, now.top);
        context.lineTo(now.x, now.bottom);
        context.lineTo(before.x, before.bottom);
        context.closePath();
        context.fill();
      }
      before = now;
    }
  });
  const view = { zOrder: () => 'bottom', renderer: () => ({ draw }) };
  return { paneViews: () => [view] };
}

/** Bölge katmanının kutuları: sınırları aynı kalan art arda mumlar tek kutudur. [{from, to, top, bottom}], mum sırasıyla. */
export function zoneBoxes(rows, top, bottom) {
  const boxes = [];
  rows.forEach((row, i) => {
    if (!Number.isFinite(row[top]) || !Number.isFinite(row[bottom])) return;
    const last = boxes.at(-1);
    if (last && last.to === i - 1 && last.top === row[top] && last.bottom === row[bottom]) last.to = i;
    else boxes.push({ from: i, to: i, top: row[top], bottom: row[bottom] });
  });
  return boxes;
}

/** Fiyat bölgelerini boyayan katman. */
export function zoneFill(chart, series, boxes, color) {
  const draw = (target) => target.useMediaCoordinateSpace(({ context, mediaSize }) => {
    const scale = chart.timeScale();
    const half = scale.options().barSpacing / 2;
    for (const box of boxes) {
      const left = scale.logicalToCoordinate(box.from);
      const right = scale.logicalToCoordinate(box.to);
      const top = series.priceToCoordinate(box.top);
      const bottom = series.priceToCoordinate(box.bottom);
      if ([left, right, top, bottom].includes(null) || right + half < 0 || left - half > mediaSize.width) continue;
      const area = [left - half, top, right - left + 2 * half, Math.max(1, bottom - top)];
      context.fillStyle = withAlpha(color, 0.16);
      context.fillRect(...area);
      context.fillStyle = withAlpha(color, 0.6);
      context.fillRect(area[0], top, area[2], 1);
      context.fillRect(area[0], top + area[3], area[2], 1);
    }
  });
  const view = { zOrder: () => 'bottom', renderer: () => ({ draw }) };
  return { paneViews: () => [view] };
}
