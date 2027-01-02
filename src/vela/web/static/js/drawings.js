// Çizim araçları (G-096, G-100): trend çizgisi, yatay çizgi, paralel kanal, Fibonacci, ölçüm, dikdörtgen, metin;
// seçme, taşıma, silme; kilitle, gizle; mıknatıs.
// 06.12: çizgi türleri soldaki tek "Çizgiler" düğmesinin küçük menüsünde (trend, ışın, uzatılmış, yatay,
// yatay ışın, dikey, kanal); seçili çizimin rengi ve kalınlığı grafiğin üstündeki küçük çubuktan değişir.
//
// 07.12: "Fibonacci" menüsü (düzeltme, uzatma, kanal, zaman bölgeleri, yelpaze) ve "Hacim" menüsü (sabit
// aralık ve çapalı hacim profili: hangi fiyatta ne kadar hacim döndüğü, mumlardan tarayıcıda hesaplanır).
//
// Çizimler mum serisine bağlı bir "series primitive" ile çizilir (Lightweight Charts v5). Fare etkileşimini bu
// modül yönetir: çizim aracı seçiliyken ya da imleç bir çizimin üstündeyken basış grafiğe iletilmez (grafik
// kaymaz); boş yerde grafik eskisi gibi kayar. Noktalar mumun zamanına ve serbest fiyata bağlıdır
// (drawing-geometry.js). Çizimler sembol başına sunucuya kaydedilir (/api/drawings).
//
// 08.12: çizgi türü (düz, kesik, noktalı) ve saydamlık da üstteki küçük çubuktan değişir; dikdörtgen
// varsayılan olarak kesik çizgiyle çizilir.
//
// Testler için #grafik üzerinde: data-cizim-sayisi, data-secili-cizim, data-cizim-araci, data-cizimler-gizli,
// data-hacim-profilleri ({çizim kimliği: {mum, toplam}}).

import {
  timeToLogical, logicalToTime, logicalToX, hitTest, fibLevels, measure, channelLines, snapToBar, extendSegment,
  fibExtensionLevels, fibChannelLines, fibTimeZones, fibFanPrices, volumeProfile, positionPlan,
  pitchfork, arrowHead, simplifyPath,
} from './drawing-geometry.js';
import { fetchDrawings, saveDrawings } from './api.js';
import { t, locale } from './i18n.js';

const TOLERANCE = 6;
const DRAG_THRESHOLD = 3;
const MAGNET_REACH = 40; // px
const SETTINGS_KEY = 'vela.cizim.ayarlar';
const FONT = '13px Inter, system-ui, sans-serif';
const LABEL_FONT = '11px Inter, system-ui, sans-serif';

// Araç → nokta sayısı ve renk. Yeni araç buraya ve drawShape'e eklenir (sunucuda: vela/ui/drawings.py).
const TOOLS = {
  trend: { points: 2, color: '#2962ff' },
  yatay: { points: 1, color: '#f5d27a' },
  kanal: { points: 3, color: '#2962ff' },
  fib: { points: 2, color: '#b3b3b3' },
  olcum: { points: 2, color: '#26a69a' },
  dikdortgen: { points: 2, color: '#9c27b0' },
  pozisyon: { points: 3, color: '#d6d6d6' }, // giriş, hedef, stop
  metin: { points: 1, color: '#d6d6d6' },
  catal: { points: 3, color: '#2962ff' },
  ok: { points: 2, color: '#f5d27a' },
  kalem: { points: Infinity, color: '#f5d27a' }, // basılı tutarak çizilir
  isin: { points: 2, color: '#2962ff' },
  uzatilmis: { points: 2, color: '#2962ff' },
  'yatay-isin': { points: 1, color: '#f5d27a' },
  dikey: { points: 1, color: '#b3b3b3' },
  'fib-uzatma': { points: 3, color: '#b3b3b3' },
  'fib-kanal': { points: 3, color: '#b3b3b3' },
  'fib-zaman': { points: 2, color: '#b3b3b3' },
  'fib-yelpaze': { points: 2, color: '#b3b3b3' },
  'hacim-aralik': { points: 2, color: '#f5d27a' },
  'hacim-capa': { points: 1, color: '#f5d27a' },
};
// Soldaki "Çizgiler" menüsündeki araçlar (menü düğmesi seçili olanın simgesini gösterir).
const LINE_TOOLS = new Set(['trend', 'isin', 'uzatilmis', 'yatay', 'yatay-isin', 'dikey', 'kanal', 'catal', 'ok', 'kalem']);
const FIB_TOOLS = new Set(['fib', 'fib-uzatma', 'fib-kanal', 'fib-zaman', 'fib-yelpaze']);
const VOLUME_TOOLS = new Set(['hacim-aralik', 'hacim-capa']);
// Profilin yeri: aralığın solu, sağı; yalnız çapalı profilde son mumun sağı (G-2340).
const PROFILE_SIDES = { 'hacim-aralik': ['sol', 'sag'], 'hacim-capa': ['sol', 'sag', 'son'] };
// Soldaki açılır menüler: düğme, menü ve içindeki araçlar.
const MENUS = [
  { button: 'cizgi-menusu-dugmesi', menu: 'cizgi-menusu', tools: LINE_TOOLS },
  { button: 'fib-menusu-dugmesi', menu: 'fib-menusu', tools: FIB_TOOLS },
  { button: 'hacim-menusu-dugmesi', menu: 'hacim-menusu', tools: VOLUME_TOOLS },
];
const defaultWidth = (type) => (FIB_TOOLS.has(type) || VOLUME_TOOLS.has(type) ? 1 : 2); // çok çizgili araçlar ince
const UP_COLOR = '#26a69a';
const DOWN_COLOR = '#ef5350';
const HORIZONTAL = new Set(['yatay', 'yatay-isin']);
const NO_HANDLES = new Set(['yatay', 'dikey', 'kalem']); // uç noktası gösterilmez
export const PALETTE = ['#2962ff', '#26a69a', '#ef5350', '#f5d27a', '#ff9800', '#9c27b0', '#d6d6d6', '#ffffff'];
const defaultStyle = (type) => (type === 'dikdortgen' ? 'kesik' : 'duz');
// 12.12: hacim profilinin satır (çubuk) sayısı ayarlanır; sunucu da 10–200 tam sayı ister.
export const PROFILE_ROWS = { min: 10, max: 200, default: 24 };
export function clampRows(value) {
  const number = Math.round(Number(value));
  if (!Number.isFinite(number)) return PROFILE_ROWS.default;
  return Math.min(PROFILE_ROWS.max, Math.max(PROFILE_ROWS.min, number));
}

/** Çizgi türünün kesik deseni (kalınlıkla büyür); düz çizgide boş. */
export function dashPattern(style, width) {
  if (style === 'kesik') return [4 + 2 * width, 3 + width];
  if (style === 'noktali') return [width, 2 + width];
  return [];
}

const ratioFormat = new Intl.NumberFormat(locale(), { maximumFractionDigits: 3 });
const percentFormat = new Intl.NumberFormat(locale(), { style: 'percent', minimumFractionDigits: 2, maximumFractionDigits: 2 });
const oneDecimal = new Intl.NumberFormat(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const volumeFormat = new Intl.NumberFormat(locale(), { notation: 'compact', maximumFractionDigits: 1 });
const measureContext = document.createElement('canvas').getContext('2d');

function readSettings() {
  try {
    const saved = JSON.parse(localStorage.getItem(SETTINGS_KEY) ?? '{}');
    const rows = saved.rows === undefined ? PROFILE_ROWS.default : clampRows(saved.rows);
    return { locked: saved.locked === true, hidden: saved.hidden === true, magnet: saved.magnet === true, rows, right: saved.right === true, atEnd: saved.atEnd === true };
  } catch {
    return { locked: false, hidden: false, magnet: false, rows: PROFILE_ROWS.default, right: false, atEnd: false };
  }
}

function writeSettings(settings) {
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch {
    // Saklanamazsa ayar sadece bu oturumda geçerli.
  }
}

function newId() {
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
}

function isTyping(target) {
  return Boolean(target?.closest?.('input, textarea, select, [contenteditable="true"]'));
}

function withAlpha(hex, alpha) {
  const value = Number.parseInt(hex.slice(1), 16);
  return `rgba(${(value >> 16) & 255}, ${(value >> 8) & 255}, ${value & 255}, ${alpha})`;
}

export function setupDrawings({ chart, series, container, formatPrice }) {
  const settings = readSettings();
  const state = {
    symbol: null,
    times: [],
    bars: [],
    candles: [], // gerçek mumlar; Renko'da `bars` tuğlalardır
    drawings: [],
    tool: 'imlec',
    selected: null,
    pending: null, // çizilirken: { type, points: [...], preview }
    drag: null,
    locked: settings.locked,
    hidden: settings.hidden,
    magnet: settings.magnet,
    rows: settings.rows, // yeni hacim profilinin satır sayısı (son seçilen)
    right: settings.right, // G-2181: yeni hacim profili sağa yaslı mı (son seçilen)
    atEnd: settings.atEnd, // G-2340: yeni çapalı profil son mumun sağında mı (son seçilen)
    loadToken: 0,
  };
  let shapes = []; // ekran koordinatlarında çizimler (her çizimde yeniden hesaplanır)
  let requestUpdate = () => {};
  let ownsGesture = false;
  let saving = Promise.resolve();
  let textEditor = null;

  const timeScale = () => chart.timeScale();
  const menus = MENUS
    .map(({ button, menu, tools }) => ({ button: document.getElementById(button), menu: document.getElementById(menu), tools }))
    .filter(({ button, menu }) => button && menu);
  const styleBar = document.getElementById('cizim-stili');
  const rowGroup = document.getElementById('cizim-satir-grubu');
  const rowInput = document.getElementById('cizim-satir');
  const sideButtons = [...document.querySelectorAll('#cizim-satir-grubu [data-profil-yonu]')];
  const find = (id) => state.drawings.find((drawing) => drawing.id === id);

  // --- Koordinat dönüşümü ------------------------------------------------------

  function toScreen(point) {
    const logical = timeToLogical(state.times, point.time);
    if (logical === null) return null;
    const x = logicalToX(timeScale(), logical);
    const y = series.priceToCoordinate(point.price);
    return x === null || y === null ? null : { x, y };
  }

  function fromScreen(x, y, snap = true) {
    const logical = timeScale().coordinateToLogical(x);
    let price = series.coordinateToPrice(y);
    if (logical === null || price === null || state.times.length === 0) return null;
    const index = Math.round(logical);
    if (snap && state.magnet) { // sadece muma yakın basış çekilir (G-1494)
      const snapped = snapToBar(price, state.bars[index]);
      const snappedY = series.priceToCoordinate(snapped);
      if (snappedY !== null && Math.abs(snappedY - y) <= MAGNET_REACH) price = snapped;
    }
    return { time: logicalToTime(state.times, index), price }; // zaman mumun zamanına oturur
  }

  /** Kalemin noktası: mumun zamanına oturmaz, iki mumun arasında kalabilir. */
  function penPoint({ x, y }) {
    const index = timeScale().coordinateToLogical(x);
    const price = series.coordinateToPrice(y);
    if (index === null || price === null || state.times.length === 0) return null;
    const [at, next] = [index, index + 1].map((i) => timeScale().logicalToCoordinate(i));
    return { time: logicalToTime(state.times, index + (x - at) / (next - at)), price };
  }

  function barsBetween(point0, point1) {
    return timeToLogical(state.times, point1.time) - timeToLogical(state.times, point0.time);
  }

  function textBox(text, at) {
    measureContext.font = FONT;
    const width = measureContext.measureText(text).width;
    return { x: at.x, y: at.y - 14, width, height: 18 };
  }

  function computeShape(drawing) {
    const points = drawing.points.map(toScreen);
    if (points.some((point) => point === null)) return null;
    let type = drawing.type;
    const shape = { id: drawing.id, color: drawing.color, points, source: drawing };
    if (type === 'kanal' && points.length === 3) shape.lines = channelLines(points[0], points[1], points[2]);
    else if (type === 'kanal') type = 'trend'; // çizilirken ilk iki nokta: taban çizgisi
    if (type === 'fib') {
      shape.levels = fibLevels(drawing.points[0].price, drawing.points[1].price)
        .map((level) => ({ ...level, y: series.priceToCoordinate(level.price) }))
        .filter((level) => level.y !== null);
    }
    if ((type === 'fib-uzatma' || type === 'fib-kanal' || type === 'catal') && points.length < 3) type = 'trend'; // çizilirken ilk iki nokta
    if (type === 'fib-uzatma') {
      const [pa, pb, pc] = drawing.points;
      const xs = points.map((point) => point.x);
      shape.left = Math.min(...xs);
      shape.right = Math.max(Math.max(...xs), shape.left + 120);
      shape.levels = fibExtensionLevels(pa.price, pb.price, pc.price)
        .map((level) => ({ ...level, y: series.priceToCoordinate(level.price) }))
        .filter((level) => level.y !== null);
      shape.segments = shape.levels.map((level) => [{ x: shape.left, y: level.y }, { x: shape.right, y: level.y }]);
    }
    if (type === 'fib-kanal') {
      shape.channel = fibChannelLines(points[0], points[1], points[2]);
      shape.segments = shape.channel.map((item) => item.line);
    }
    if (type === 'catal') shape.segments = pitchfork(points[0], points[1], points[2]);
    if (type === 'kalem') shape.segments = points.slice(1).map((point, i) => [points[i], point]);
    if (type === 'fib-zaman') {
      const start = timeToLogical(state.times, drawing.points[0].time);
      const unit = timeToLogical(state.times, drawing.points[1].time);
      shape.zones = fibTimeZones(start, unit)
        .map((zone) => ({ number: zone.number, x: logicalToX(timeScale(), zone.logical) }))
        .filter((zone) => zone.x !== null);
      shape.verticals = shape.zones.map((zone) => zone.x);
    }
    if (type === 'fib-yelpaze') {
      shape.fan = fibFanPrices(drawing.points[0].price, drawing.points[1].price)
        .map(({ ratio, price }) => ({ ratio, y: series.priceToCoordinate(price) }))
        .filter((ray) => ray.y !== null)
        .map((ray) => {
          const target = { x: points[1].x, y: ray.y };
          return { ratio: ray.ratio, target, segment: extendSegment(points[0], target, { forward: true }) };
        });
      shape.segments = shape.fan.map((ray) => ray.segment);
    }
    if (VOLUME_TOOLS.has(type)) computeProfile(shape, drawing, points, type === 'hacim-capa');
    if ((type === 'isin' || type === 'uzatilmis') && points.length === 2) {
      shape.segment = extendSegment(points[0], points[1], { back: type === 'uzatilmis', forward: true });
    }
    if (type === 'olcum') shape.info = measure(drawing.points[0], drawing.points[1], barsBetween(drawing.points[0], drawing.points[1]));
    if (type === 'pozisyon') {
      const [entry, target, stop] = drawing.points;
      const xs = points.map((point) => point.x);
      const ys = points.map((point) => point.y);
      const left = Math.min(...xs);
      shape.area = { left, right: Math.max(...xs, left + 60), top: Math.min(...ys), bottom: Math.max(...ys) };
      shape.plan = positionPlan(entry.price, target.price, stop?.price);
    }
    if (type === 'metin') shape.box = textBox(drawing.text ?? '', points[0]);
    shape.type = type;
    return shape;
  }

  // Hacim profili: aralıktaki (çapalıda: çapadan son muma kadar) mumların hacmi fiyat satırlarına dağıtılır.
  // Çubuklar sol kenardan sağa ya da (G-2181, `side: 'sag'`) sağ kenardan sola uzar; en yoğun satır en uzun çubuktur.
  function computeProfile(shape, drawing, points, anchored) {
    const from = drawing.points[0].time;
    const rows = clampRows(drawing.rows ?? (drawing.id === '__onizleme' ? state.rows : PROFILE_ROWS.default));
    const candleOf = (time) => state.bars.find((bar) => bar.time === time)?.source ?? time; // tuğlanın mumu
    const profile = volumeProfile(state.candles, candleOf(from), anchored ? Infinity : candleOf(drawing.points[1].time), rows);
    const lastX = timeScale().logicalToCoordinate(state.bars.length - 1);
    const left = anchored ? points[0].x : Math.min(points[0].x, points[1].x);
    const right = anchored ? Math.max(lastX ?? left, left) : Math.max(points[0].x, points[1].x);
    const side = (drawing.id === '__onizleme' ? newSide(drawing.type) : drawing.side) ?? 'sol';
    const outside = anchored && side === 'son';
    const toLeft = side === 'sag' || outside; // çubuklar sağdan mumlara doğru uzar
    Object.assign(shape, { profile, left, right, toLeft, outside, area: null, rows: [] });
    if (!profile) return;
    const top = series.priceToCoordinate(profile.high);
    const bottom = series.priceToCoordinate(profile.low);
    if (top === null || bottom === null) return;
    const place = outside ? roomAfterLastBar(drawing, lastX ?? right) : null;
    const maxWidth = place?.width ?? Math.max(30, (right - left) * (anchored ? 0.35 : 0.6));
    const peak = Math.max(...profile.rows.map((row) => row.up + row.down));
    shape.rows = profile.rows.map((row) => {
      const y0 = series.priceToCoordinate(row.high);
      const y1 = series.priceToCoordinate(row.low);
      return {
        y: y0, height: Math.max(1, y1 - y0 - 1), price: (row.low + row.high) / 2,
        up: peak > 0 ? (row.up / peak) * maxWidth : 0, down: peak > 0 ? (row.down / peak) * maxWidth : 0,
      };
    });
    const base = place ? place.left + place.width : right; // sola uzayan çubukların dayandığı kenar
    const [barsLeft, barsRight] = toLeft ? [base - maxWidth, base] : [left, left + maxWidth];
    shape.area = { left: anchored ? barsLeft : Math.min(left, barsLeft), right: anchored ? barsRight : Math.max(right, barsRight), top, bottom };
    // Tutamaçlar profilin orta yüksekliğinde (tıklanan fiyat önemsiz: aralığı zaman belirler).
    const middle = (top + bottom) / 2;
    shape.points = points.map((point) => ({ x: point.x, y: middle }));
  }

  // --- Son mumun sağındaki profil (G-2340) ----------------------------------------------------------
  // Çapalı profilde `side: 'son'`: çubuklar son mumun hemen sağındaki boşlukta durur, sağdan mumlara doğru uzar;
  // mumlarla birlikte kayar, üstlerine gelmez. Genişlik boşluğa uyar. Birden çok profil boşluğu paylaşır.

  const ROOM = { gap: 10, least: 24, most: 220 };
  const wantedRoom = (width) => Math.min(ROOM.most, width * 0.18) + ROOM.gap;
  const newSide = (type) => (type === 'hacim-capa' && state.atEnd ? 'son' : state.right ? 'sag' : 'sol');
  const atTheEnd = () => state.drawings.filter((drawing) => drawing.side === 'son');

  function roomAfterLastBar(drawing, lastX) {
    const list = atTheEnd();
    const order = list.findIndex((item) => item.id === drawing.id);
    const count = order < 0 ? list.length + 1 : list.length; // önizleme en sağa gelir
    const before = timeScale().logicalToCoordinate(state.bars.length - 2); // yakınlaştırınca mumun yarım genişliği değişir
    const start = lastX + (before === null ? 0 : (lastX - before) / 2) + ROOM.gap;
    const width = Math.min(ROOM.most, Math.max(ROOM.least, timeScale().width() - start - 4)) / count;
    return { left: start + (order < 0 ? count - 1 : order) * width, width: width - Math.min(6, width / 4) };
  }

  /** Son mum ekrandaysa sağında profile yer açar. Çizim sırasında değil; profil taşınınca ve mumlar yüklenince. */
  function makeRoom() {
    const range = timeScale().getVisibleLogicalRange();
    const last = state.bars.length - 1;
    if (state.hidden || !atTheEnd().length || !range || last < 1 || range.to < last || range.from >= last - 1) return;
    const width = timeScale().width();
    if (!(width > 0)) return; // grafik gizli
    const wanted = wantedRoom(width);
    const spacing = width / (range.to - range.from);
    if ((range.to - last - 0.5) * spacing >= wanted - 1) return;
    const narrower = (width - wanted) / (last + 0.5 - range.from);
    timeScale().setVisibleLogicalRange({ from: range.from, to: range.from + width / narrower });
  }

  /** Son mumun sağındaki profilin kapladığı mum sayısı; profil yoksa 0. */
  function roomBars() {
    const range = timeScale().getVisibleLogicalRange();
    const width = timeScale().width();
    if (state.hidden || !atTheEnd().length || !range || !(width > 0)) return 0;
    return (wantedRoom(width) * (range.to - range.from)) / width + 0.5;
  }

  function publishProfiles() {
    const summary = {};
    for (const shape of shapes) {
      if (shape.profile && shape.id !== '__onizleme') {
        summary[shape.id] = { mum: shape.profile.bars, toplam: Math.round(shape.profile.total), satir: shape.profile.rows.length,
          yon: shape.outside ? 'son' : shape.toLeft ? 'sag' : 'sol' };
      }
    }
    const text = JSON.stringify(summary);
    if (container.dataset.hacimProfilleri !== text) container.dataset.hacimProfilleri = text;
  }

  function computeShapes() {
    const list = state.hidden ? [] : [...state.drawings];
    if (state.pending) {
      const { type, points, preview } = state.pending;
      list.push({ id: '__onizleme', type, color: TOOLS[type].color, points: [...points, preview] });
    }
    shapes = list.map(computeShape).filter((shape) => shape !== null);
    publishProfiles();
  }

  // --- Çizim (series primitive) ------------------------------------------------

  function line(context, a, b) {
    context.beginPath();
    context.moveTo(a.x, a.y);
    context.lineTo(b.x, b.y);
    context.stroke();
  }

  /** Sağa yaslı etiket sol kenarda kesilmez; profil tümüyle solda kaldıysa onunla birlikte görünümden çıkar. */
  function labelX(x0, width, endsAtX) {
    if (!endsAtX) return x0;
    return x0 > 0 ? Math.max(0, x0 - width) : x0 - width;
  }

  function label(context, rawText, x0, y, color, background, endsAtX = false) {
    const text = t(rawText); // G-160: tuvale yazılan etiket sayfa çevirisinin dışında kalır
    context.font = LABEL_FONT;
    const width = context.measureText(text).width + 10;
    const x = labelX(x0, width, endsAtX);
    if (background) {
      context.fillStyle = background;
      context.fillRect(x, y - 15, width, 18);
    }
    context.fillStyle = color;
    context.fillText(text, x + 5, y - 2);
  }

  /** G-2186: etiket mum bilgisinin ya da gösterge satırının üstüne gelecekse profilin altına, orası dışarıdaysa satırın altına. */
  function profileLabelY(context, text, x0, endsAtX, area, height) {
    context.font = LABEL_FONT;
    const width = context.measureText(t(text)).width + 10;
    const left = labelX(x0, width, endsAtX);
    const host = container.getBoundingClientRect();
    const rows = [...container.parentElement.querySelectorAll('.mum-bilgisi > div > span, .gosterge-satiri')]
      .map((row) => row.getBoundingClientRect())
      .map((box) => ({ left: box.left - host.left, right: box.right - host.left, top: box.top - host.top, bottom: box.bottom - host.top }));
    const blocked = (y) => rows.filter((row) => left < row.right && left + width > row.left && y - 15 < row.bottom && y + 3 > row.top);
    const above = area.top - 4;
    if (!blocked(above).length) return above;
    const below = area.bottom + 18;
    if (below + 3 <= height && !blocked(below).length) return below;
    let y = above;
    for (let hit = blocked(y); hit.length; hit = blocked(y)) y = Math.max(...hit.map((row) => row.bottom)) + 17;
    return y;
  }

  /** Giriş / hedef / stop kutusu: kazanç alanı yeşil, risk alanı kırmızı; yazılar kutunun solunda. */
  function drawPosition(context, shape) {
    const [entry, target, stop] = shape.points;
    const [entryPoint, targetPoint, stopPoint] = shape.source.points;
    const { left, right } = shape.area;
    const { gain, loss, ratio } = shape.plan;
    const band = (point, color, text) => {
      context.fillStyle = withAlpha(color, 0.18);
      context.fillRect(left, Math.min(entry.y, point.y), right - left, Math.abs(point.y - entry.y));
      context.strokeStyle = color;
      line(context, { x: left, y: point.y }, { x: right, y: point.y });
      label(context, text, left - 4, point.y + 5, '#ffffff', withAlpha(color, 0.85), true);
    };
    const away = (value, sign = '') => (value === null ? '' : ` · ${sign}${percentFormat.format(value)}`); // giriş 0 ise yüzde yok
    band(target, UP_COLOR, `Hedef ${formatPrice(targetPoint.price)}${away(gain, '+')}`);
    if (stop) band(stop, DOWN_COLOR, `Stop ${formatPrice(stopPoint.price)}${away(loss)}`);
    context.strokeStyle = shape.color;
    line(context, { x: left, y: entry.y }, { x: right, y: entry.y });
    const price = formatPrice(entryPoint.price);
    const text = ratio === null ? `Giriş ${price}` : `Giriş ${price} · kazanç / risk ${oneDecimal.format(ratio)}`;
    label(context, text, left - 4, entry.y + 5, '#ffffff', 'rgba(60, 60, 60, 0.9)', true);
  }

  function drawShape(context, shape, width, height) {
    const [a, b] = shape.points;
    context.strokeStyle = shape.color;
    switch (shape.type) {
      case 'yatay':
        line(context, { x: 0, y: a.y }, { x: width, y: a.y });
        break;
      case 'yatay-isin':
        line(context, a, { x: width, y: a.y });
        break;
      case 'dikey':
        line(context, { x: a.x, y: 0 }, { x: a.x, y: height });
        break;
      case 'isin':
      case 'uzatilmis':
        if (shape.segment) line(context, shape.segment[0], shape.segment[1]);
        else if (b) line(context, a, b);
        break;
      case 'catal': {
        const [, upper, lower] = shape.segments;
        context.fillStyle = withAlpha(shape.color, 0.06);
        context.beginPath();
        for (const point of [upper[0], upper[1], lower[1], lower[0]]) context.lineTo(point.x, point.y);
        context.fill();
        for (const [from, to] of shape.segments) line(context, from, to);
        break;
      }
      case 'ok': {
        line(context, a, b);
        const wings = arrowHead(a, b, 9 + 3 * context.lineWidth);
        context.fillStyle = shape.color;
        context.beginPath();
        for (const point of [b, ...wings]) context.lineTo(point.x, point.y);
        context.fill();
        break;
      }
      case 'kalem':
        context.lineJoin = 'round';
        context.lineCap = 'round';
        context.beginPath();
        for (const point of shape.points) context.lineTo(point.x, point.y);
        context.stroke();
        break;
      case 'trend':
        line(context, a, b);
        break;
      case 'kanal': {
        const { base, parallel } = shape.lines;
        context.fillStyle = withAlpha(shape.color, 0.08);
        context.beginPath();
        context.moveTo(base[0].x, base[0].y);
        context.lineTo(base[1].x, base[1].y);
        context.lineTo(parallel[1].x, parallel[1].y);
        context.lineTo(parallel[0].x, parallel[0].y);
        context.closePath();
        context.fill();
        line(context, base[0], base[1]);
        line(context, parallel[0], parallel[1]);
        break;
      }
      case 'fib': {
        const left = Math.min(a.x, b.x);
        const right = Math.max(a.x, b.x);
        context.save();
        context.setLineDash([4, 3]);
        line(context, a, b);
        context.restore();
        for (const level of shape.levels) {
          line(context, { x: left, y: level.y }, { x: right, y: level.y });
          label(context, `${ratioFormat.format(level.ratio)} (${formatPrice(level.price)})`, left, level.y, shape.color);
        }
        break;
      }
      case 'fib-uzatma': {
        context.save();
        context.setLineDash([4, 3]);
        line(context, a, b);
        line(context, b, shape.points[2]);
        context.restore();
        for (const level of shape.levels) {
          line(context, { x: shape.left, y: level.y }, { x: shape.right, y: level.y });
          label(context, `${ratioFormat.format(level.ratio)} (${formatPrice(level.price)})`, shape.left, level.y, shape.color);
        }
        break;
      }
      case 'fib-kanal': {
        const first = shape.channel[0].line;
        const full = shape.channel.find((item) => item.ratio === 1).line;
        context.fillStyle = withAlpha(shape.color, 0.06);
        context.beginPath();
        context.moveTo(first[0].x, first[0].y);
        context.lineTo(first[1].x, first[1].y);
        context.lineTo(full[1].x, full[1].y);
        context.lineTo(full[0].x, full[0].y);
        context.closePath();
        context.fill();
        let lastLabelY = null; // dar kanalda üst üste binen oran yazıları atlanır
        for (const item of shape.channel) {
          const [start, end] = item.line;
          line(context, start, end);
          const tip = end.x >= start.x ? end : start;
          if (lastLabelY !== null && Math.abs(tip.y - lastLabelY) < 12) continue;
          label(context, ratioFormat.format(item.ratio), tip.x, tip.y + 6, shape.color);
          lastLabelY = tip.y;
        }
        break;
      }
      case 'fib-zaman':
        for (const zone of shape.zones) {
          if (zone.x < -10 || zone.x > width + 10) continue;
          line(context, { x: zone.x, y: 0 }, { x: zone.x, y: height });
          label(context, String(zone.number), zone.x + 2, height - 4, shape.color, 'rgba(11, 11, 11, 0.85)');
        }
        break;
      case 'fib-yelpaze':
        for (const ray of shape.fan) {
          line(context, ray.segment[0], ray.segment[1]);
          label(context, ratioFormat.format(ray.ratio), ray.target.x, ray.target.y, shape.color);
        }
        break;
      case 'hacim-aralik':
      case 'hacim-capa': {
        const { left, right, area, profile, toLeft } = shape;
        const base = shape.outside && area ? area.right : right;
        const edges = shape.type === 'hacim-aralik' ? [left, right] : [left];
        context.save();
        context.setLineDash([4, 3]);
        context.globalAlpha = 0.7;
        for (const x of edges) line(context, { x, y: area ? area.top : 0 }, { x, y: area ? area.bottom : height });
        context.restore();
        if (!area) {
          label(context, profile ? 'Profil görünen alanın dışında' : 'Bu aralıkta mum yok', left, 24, shape.color);
          break;
        }
        if (profile.total <= 0) {
          label(context, 'Bu sembolde hacim verisi yok', left, area.top - 4, shape.color);
          break;
        }
        shape.rows.forEach((row, index) => {
          const alpha = index === profile.poc ? 0.75 : 0.4;
          context.fillStyle = withAlpha(UP_COLOR, alpha);
          context.fillRect(toLeft ? base - row.up : left, row.y, row.up, row.height);
          context.fillStyle = withAlpha(DOWN_COLOR, alpha);
          context.fillRect(toLeft ? base - row.up - row.down : left + row.up, row.y, row.down, row.height);
        });
        const busiest = shape.rows[profile.poc];
        const middle = busiest.y + busiest.height / 2;
        line(context, { x: shape.outside ? area.left : Math.min(left, area.left), y: middle }, { x: Math.max(right, area.right), y: middle });
        const text = `En yoğun fiyat ${formatPrice(busiest.price)} · Hacim ${volumeFormat.format(profile.total)}`;
        const edge = toLeft ? base : left;
        shape.labelY = profileLabelY(context, text, edge, toLeft, area, height);
        label(context, text, edge, shape.labelY, '#0b0b0b', withAlpha(shape.color, 0.9), toLeft);
        break;
      }
      case 'dikdortgen':
      case 'olcum': {
        const up = shape.type === 'olcum' ? shape.info.diff >= 0 : true;
        const color = shape.type === 'olcum' ? (up ? '#26a69a' : '#ef5350') : shape.color;
        context.strokeStyle = color;
        context.fillStyle = withAlpha(color, 0.15);
        context.fillRect(Math.min(a.x, b.x), Math.min(a.y, b.y), Math.abs(b.x - a.x), Math.abs(b.y - a.y));
        context.strokeRect(Math.min(a.x, b.x), Math.min(a.y, b.y), Math.abs(b.x - a.x), Math.abs(b.y - a.y));
        if (shape.type === 'olcum') {
          const { diff, percent, bars } = shape.info;
          const sign = diff > 0 ? '+' : '';
          const text = `${sign}${formatPrice(diff)} (${sign}${percentFormat.format(percent)}) · ${bars} mum`;
          label(context, text, Math.min(a.x, b.x), Math.min(a.y, b.y) - 4, '#ffffff', withAlpha(color, 0.85));
        }
        break;
      }
      case 'pozisyon':
        drawPosition(context, shape);
        break;
      case 'metin':
        context.font = FONT;
        context.fillStyle = shape.color;
        context.fillText(shape.source.text ?? '', a.x, a.y);
        break;
      default:
        break;
    }
  }

  function drawAll(context, width, height) {
    for (const shape of shapes) {
      const selected = shape.id === state.selected || shape.id === '__onizleme';
      context.save();
      const type = shape.source?.type ?? shape.type;
      const base = shape.source?.width ?? defaultWidth(type);
      context.lineWidth = selected ? base + 0.5 : base;
      const style = shape.source?.style ?? defaultStyle(type);
      context.setLineDash(dashPattern(style, base));
      if (style === 'noktali') context.lineCap = 'round';
      context.globalAlpha = shape.source?.opacity ?? 1;
      drawShape(context, shape, width, height);
      context.setLineDash([]);
      context.globalAlpha = 1; // seçim tutamaçları her zaman tam görünür
      if (selected && shape.type === 'metin') {
        const box = shape.box;
        context.strokeStyle = '#8f8f8f';
        context.lineWidth = 1;
        context.strokeRect(box.x - 3, box.y - 2, box.width + 6, box.height + 4);
      } else if (selected && !NO_HANDLES.has(shape.type)) {
        context.strokeStyle = shape.color;
        context.lineWidth = 2;
        for (const point of shape.points) {
          context.beginPath();
          context.arc(point.x, point.y, 4.5, 0, 2 * Math.PI);
          context.fillStyle = '#0b0b0b';
          context.fill();
          context.stroke();
        }
      }
      context.restore();
    }
  }

  const paneView = {
    zOrder: () => 'top',
    renderer: () => ({
      draw: (target) => target.useMediaCoordinateSpace(({ context, mediaSize }) => drawAll(context, mediaSize.width, mediaSize.height)),
    }),
  };

  function axisViews() {
    return shapes.filter((shape) => HORIZONTAL.has(shape.type)).map((shape) => ({
      coordinate: () => shape.points[0].y,
      text: () => formatPrice(shape.source.points[0].price),
      textColor: () => '#0b0b0b',
      backColor: () => shape.color,
      visible: () => true,
      tickVisible: () => true,
    }));
  }

  const savedShapes = () => shapes.filter((shape) => shape.id !== '__onizleme');

  // G-340: grafik türü değişince ana seri yeniden kurulur; çizimler yeni seriye taşınır (`attachTo`).
  const primitive = {
    attached: (param) => {
      requestUpdate = param.requestUpdate;
      requestUpdate();
    },
    detached: () => {
      requestUpdate = () => {};
    },
    updateAllViews: computeShapes,
    paneViews: () => [paneView],
    priceAxisViews: axisViews,
    hitTest: (x, y) => {
      if (state.hidden || state.tool !== 'imlec') return null;
      const hit = hitTest(savedShapes(), x, y, TOLERANCE);
      if (!hit) return null;
      const cursorStyle = state.locked ? 'default' : (hit.part === 'body' ? 'move' : 'pointer');
      return { cursorStyle, externalId: hit.id, zOrder: 'top' };
    },
  };
  series.attachPrimitive(primitive);

  // --- Durum ve kayıt ----------------------------------------------------------

  function updateDataset() {
    renderStyleBar();
    container.dataset.cizimSayisi = String(state.drawings.length);
    container.dataset.seciliCizim = state.selected ?? '';
    container.dataset.cizimAraci = state.tool;
    container.dataset.cizimlerGizli = String(state.hidden);
  }

  function refresh() {
    updateDataset();
    requestUpdate();
  }

  function payload() {
    return state.drawings.map(({ id, type, color, points, text, width, style, opacity, rows, side }) => {
      const item = type === 'metin' ? { id, type, color, points, text } : { id, type, color, points };
      if (width !== undefined && type !== 'metin') item.width = width;
      if (style !== undefined && type !== 'metin') item.style = style;
      if (opacity !== undefined) item.opacity = opacity;
      if (rows !== undefined && VOLUME_TOOLS.has(type)) item.rows = rows;
      if (side && side !== 'sol' && VOLUME_TOOLS.has(type)) item.side = side; // sol varsayılandır, yazılmaz
      return item;
    });
  }

  // G-980: bu yüklemede sunucunun bildiği hâl (kimlik → JSON). Kaydederken sadece farkı gider: sayfa açıkken başka
  // bilgisayardan gelen çizim, sayfa onu bilmediği için silinmez. Her yükleme kendi kaydıyla ve boş başlar.
  let stored = { byId: new Map() };
  const byId = (drawings) => new Map(drawings.map((drawing) => [drawing.id, JSON.stringify(drawing)]));

  function save() {
    const symbol = state.symbol;
    const drawings = payload();
    const base = stored;
    refresh();
    saving = saving
      .then(async () => {
        const known = base.byId;
        const now = byId(drawings);
        await saveDrawings(symbol, {
          degisen: drawings.filter(({ id }) => known.get(id) !== now.get(id)),
          silinen: [...known.keys()].filter((id) => !now.has(id)),
        });
        base.byId = now;
      })
      .then(() => { delete container.dataset.cizimHatasi; })
      .catch((error) => { container.dataset.cizimHatasi = error.message; });
  }

  async function load(symbol) {
    const token = ++state.loadToken;
    stored = { byId: new Map() };
    state.drawings = [];
    state.selected = null;
    state.pending = null;
    closeTextEditor(false);
    refresh();
    try {
      let saved, data;
      do { // yazılmamış değişiklik varken okunan liste onu geri alırdı; okurken çizilirse yeniden okunur
        saved = saving;
        await saved;
        if (token !== state.loadToken) return;
        data = await fetchDrawings(symbol);
        if (token !== state.loadToken) return;
      } while (saved !== saving);
      const drawn = state.drawings; // yüklenirken çizilen ama kaydedilemeyen kaybolmasın
      state.drawings = data.drawings ?? [];
      stored.byId = byId(payload());
      const ids = new Set(state.drawings.map(({ id }) => id));
      state.drawings.push(...drawn.filter(({ id }) => !ids.has(id)));
    } catch (error) {
      if (token !== state.loadToken) return;
      container.dataset.cizimHatasi = error.message;
    }
    refresh();
    makeRoom();
  }

  /** Ekrandaki sembolün çizimlerini yerinde tazeler; henüz kaydedilememiş değişiklik ve seçim korunur. */
  async function reload(symbol) {
    if (symbol !== state.symbol) return;
    const token = state.loadToken;
    const base = stored;
    const again = () => setTimeout(reload, 1000, symbol);
    const waiting = saving;
    await waiting;
    const data = await fetchDrawings(symbol).catch(() => null);
    if (!data || token !== state.loadToken) return; // okunamadı ya da sembol değişti (o zaman yeniden yüklendi)
    if (waiting !== saving || state.pending || state.drag || textEditor) { again(); return; }
    const here = byId(payload());
    const unsaved = new Map(state.drawings.filter(({ id }) => here.get(id) !== base.byId.get(id)).map((drawing) => [drawing.id, drawing]));
    const known = base.byId;
    const removed = (id) => known.has(id) && !here.has(id); // burada silindi ama silme kaydedilemedi
    state.drawings = data.drawings ?? [];
    base.byId = byId(payload());
    state.drawings = state.drawings.filter(({ id }) => !removed(id)).map((drawing) => unsaved.get(drawing.id) ?? drawing);
    const ids = new Set(state.drawings.map(({ id }) => id));
    state.drawings.push(...[...unsaved.values()].filter(({ id }) => !ids.has(id)));
    if (!ids.has(state.selected) && !unsaved.has(state.selected)) state.selected = null;
    refresh();
    makeRoom();
  }

  function select(id) {
    state.selected = id;
    refresh();
  }

  function add(drawing) {
    state.drawings.push(drawing);
    state.selected = drawing.id;
    save();
    if (drawing.side === 'son') makeRoom();
  }

  function remove(id) {
    state.drawings = state.drawings.filter((drawing) => drawing.id !== id);
    if (state.selected === id) state.selected = null;
    save();
  }

  // --- Metin girişi ----------------------------------------------------------------

  function closeTextEditor(commit) {
    if (!textEditor) return;
    const { input, onCommit } = textEditor;
    textEditor = null;
    const text = input.value.trim();
    input.remove();
    if (commit && text) onCommit(text.slice(0, 200));
    refresh();
  }

  function openTextEditor(x, y, value, onCommit) {
    closeTextEditor(false);
    const input = document.createElement('input');
    input.id = 'cizim-metin-girisi';
    input.className = 'cizim-metin-girisi';
    input.maxLength = 200;
    input.value = value;
    input.placeholder = 'Metin yaz, Enter';
    input.style.left = `${x}px`;
    input.style.top = `${y - 16}px`;
    container.parentElement.append(input);
    textEditor = { input, onCommit };
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        closeTextEditor(true);
      } else if (event.key === 'Escape') {
        closeTextEditor(false);
        if (state.tool === 'metin') setTool('imlec'); // yeni metin iptal: imlece dön
      }
      event.stopPropagation();
    });
    input.addEventListener('blur', () => closeTextEditor(true));
    input.focus(); // hemen: hızlı yazılan ilk harfler kaybolmasın (basışın varsayılanı engellendiği için odak kalır)
  }

  // --- Araçlar -----------------------------------------------------------------

  const toolButtons = [...document.querySelectorAll('#cizim-araclari [data-arac]')];
  const lockButton = document.getElementById('cizim-kilit');
  const hideButton = document.getElementById('cizim-gizle');
  const magnetButton = document.getElementById('cizim-miknatis');

  function setTool(tool) {
    state.tool = tool;
    state.pending = null;
    for (const button of toolButtons) {
      const active = button.dataset.arac === tool;
      button.classList.toggle('secili', active);
      button.setAttribute('aria-pressed', String(active));
    }
    for (const { button, menu, tools } of menus) {
      const member = tools.has(tool);
      button.classList.toggle('secili', member);
      button.setAttribute('aria-pressed', String(member));
      if (member) { // menü düğmesi seçili aracın simgesini gösterir
        const item = menu.querySelector(`[data-arac="${tool}"] svg`);
        const icon = button.querySelector('svg');
        if (item && icon) icon.replaceWith(item.cloneNode(true));
        button.dataset.secim = tool;
      }
    }
    closeMenus();
    refresh();
  }

  /** Açık menüleri kapatır; kapanan olduysa true. */
  function closeMenus() {
    let closed = false;
    for (const { button, menu } of menus) {
      if (menu.hidden) continue;
      menu.hidden = true;
      button.setAttribute('aria-expanded', 'false');
      closed = true;
    }
    return closed;
  }

  function openMenu({ button, menu }) {
    closeMenus(); // aynı anda tek menü açık
    menu.hidden = false;
    button.setAttribute('aria-expanded', 'true');
  }

  // --- Seçili çizimin rengi ve kalınlığı (06.12) -----------------------------------

  function selectedDrawing() {
    return state.selected ? find(state.selected) : null;
  }

  function renderStyleBar() {
    if (!styleBar) return;
    const drawing = selectedDrawing();
    const visible = Boolean(drawing) && !state.locked && !state.hidden;
    styleBar.hidden = !visible;
    if (!visible) return;
    styleBar.dataset.tur = drawing.type;
    for (const swatch of styleBar.querySelectorAll('[data-renk]')) {
      swatch.setAttribute('aria-pressed', String(swatch.dataset.renk.toLowerCase() === drawing.color.toLowerCase()));
    }
    const width = drawing.width ?? defaultWidth(drawing.type);
    for (const button of styleBar.querySelectorAll('[data-kalinlik]')) {
      button.setAttribute('aria-pressed', String(Number(button.dataset.kalinlik) === width));
      button.disabled = drawing.type === 'metin';
    }
    const style = drawing.style ?? defaultStyle(drawing.type);
    for (const button of styleBar.querySelectorAll('[data-cizgi-turu]')) {
      button.setAttribute('aria-pressed', String(button.dataset.cizgiTuru === style));
      button.disabled = drawing.type === 'metin';
    }
    const opacity = drawing.opacity ?? 1;
    for (const button of styleBar.querySelectorAll('[data-saydamlik]')) {
      button.setAttribute('aria-pressed', String(Number(button.dataset.saydamlik) === opacity));
    }
    if (rowGroup) {
      rowGroup.hidden = !VOLUME_TOOLS.has(drawing.type);
      const rows = String(clampRows(drawing.rows ?? PROFILE_ROWS.default));
      if (document.activeElement !== rowInput || rowInput.value === '') rowInput.value = rows;
      for (const button of sideButtons) {
        button.hidden = !PROFILE_SIDES[drawing.type]?.includes(button.dataset.profilYonu);
        button.setAttribute('aria-pressed', String(button.dataset.profilYonu === (drawing.side ?? 'sol')));
      }
    }
  }

  function restyle(change) {
    const drawing = selectedDrawing();
    if (!drawing || state.locked) return;
    Object.assign(drawing, change);
    save();
  }

  function storeSettings() {
    writeSettings({ locked: state.locked, hidden: state.hidden, magnet: state.magnet, rows: state.rows, right: state.right, atEnd: state.atEnd });
  }

  // G-2181: profilin yaslandığı kenar; yeni profiller de bunu kullanır.
  function applySide(side) {
    const drawing = selectedDrawing();
    if (!drawing || !VOLUME_TOOLS.has(drawing.type) || state.locked) return;
    if (side !== 'son') state.right = side === 'sag';
    if (drawing.type === 'hacim-capa') state.atEnd = side === 'son';
    storeSettings();
    if ((drawing.side ?? 'sol') !== side) restyle({ side });
    makeRoom();
  }

  // Satır sayısı: Enter'a basınca ya da alandan çıkınca uygulanır; 10–200'e çekilir, yeni profiller de bunu kullanır.
  function applyRows() {
    const drawing = selectedDrawing();
    if (!drawing || !VOLUME_TOOLS.has(drawing.type) || state.locked) return;
    const rows = clampRows(rowInput.value);
    rowInput.value = String(rows);
    state.rows = rows;
    storeSettings();
    if (drawing.rows !== rows) restyle({ rows });
  }

  function renderToggles() {
    lockButton.setAttribute('aria-pressed', String(state.locked));
    lockButton.title = state.locked ? 'Çizimlerin kilidini aç' : 'Çizimleri kilitle';
    hideButton.setAttribute('aria-pressed', String(state.hidden));
    hideButton.title = state.hidden ? 'Çizimleri göster' : 'Çizimleri gizle';
    magnetButton.setAttribute('aria-pressed', String(state.magnet));
    magnetButton.title = state.magnet ? 'Mıknatısı kapat' : 'Mıknatıs: noktalar mumun açılış, yüksek, düşük ya da kapanışına oturur';
  }

  for (const button of toolButtons) button.addEventListener('click', () => setTool(button.dataset.arac));
  for (const entry of menus) {
    entry.button.addEventListener('click', (event) => {
      event.stopPropagation();
      if (entry.menu.hidden) openMenu(entry);
      else closeMenus();
    });
  }
  document.addEventListener('click', (event) => {
    if (!menus.some(({ menu }) => !menu.hidden && menu.contains(event.target))) closeMenus();
  });
  for (const button of sideButtons) button.addEventListener('click', () => applySide(button.dataset.profilYonu));
  if (styleBar) {
    for (const swatch of styleBar.querySelectorAll('[data-renk]')) {
      swatch.style.background = swatch.dataset.renk;
      swatch.addEventListener('click', () => restyle({ color: swatch.dataset.renk }));
    }
    for (const button of styleBar.querySelectorAll('[data-kalinlik]')) {
      button.addEventListener('click', () => restyle({ width: Number(button.dataset.kalinlik) }));
    }
    for (const button of styleBar.querySelectorAll('[data-cizgi-turu]')) {
      button.addEventListener('click', () => restyle({ style: button.dataset.cizgiTuru }));
    }
    for (const button of styleBar.querySelectorAll('[data-saydamlik]')) {
      button.addEventListener('click', () => restyle({ opacity: Number(button.dataset.saydamlik) }));
    }
    rowInput?.addEventListener('change', applyRows);
    rowInput?.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') applyRows();
    });
    styleBar.querySelector('#cizim-stili-sil')?.addEventListener('click', () => {
      if (state.selected && !state.locked) remove(state.selected);
    });
  }
  lockButton.addEventListener('click', () => {
    state.locked = !state.locked;
    storeSettings();
    renderToggles();
    refresh();
  });
  hideButton.addEventListener('click', () => {
    state.hidden = !state.hidden;
    if (state.hidden) state.selected = null;
    storeSettings();
    renderToggles();
    refresh();
    makeRoom();
  });
  magnetButton.addEventListener('click', () => {
    state.magnet = !state.magnet;
    storeSettings();
    renderToggles();
  });

  // --- Fare ve klavye ----------------------------------------------------------

  function local(event) {
    const rect = container.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  }

  function inMainPane({ x, y }) {
    const pane = chart.panes()[0];
    const height = pane ? pane.getHeight() : container.clientHeight;
    return x >= 0 && x <= timeScale().width() && y >= 0 && y <= height;
  }

  function claim(event) {
    // Basış grafiğe iletilmez: grafik kaymaz. Kod alanı odaktaysa bırakılır (Delete çizimi silsin).
    ownsGesture = true;
    event.stopPropagation();
    event.preventDefault();
    if (isTyping(document.activeElement) && document.activeElement.id !== 'cizim-metin-girisi') {
      document.activeElement.blur();
    }
  }

  function samePoint(a, b) {
    return a.time === b.time && Math.abs(a.price - b.price) < 1e-12;
  }

  function finish(type, points, extra = {}) {
    state.pending = null;
    const side = newSide(type);
    const rows = VOLUME_TOOLS.has(type) ? { rows: state.rows, ...(side !== 'sol' ? { side } : {}) } : {};
    add({ id: newId(), type, color: TOOLS[type].color, points, ...rows, ...extra });
    if (type !== 'kalem') setTool('imlec'); // kalemle art arda çizilir; Esc ya da imleç bırakır
  }

  /** Serbest kalem: basılı tutulduğu sürece iz toplanır, bırakınca sadeleşip kaydedilir. */
  function startPen(start, pointerId) {
    const path = [start];
    const first = penPoint(start);
    if (!first) return;
    const stroke = { type: 'kalem', points: [first], preview: first };
    state.pending = stroke;
    const move = (event) => {
      if (event.pointerId !== pointerId || state.pending !== stroke) return;
      const position = local(event);
      const last = path.at(-1);
      if (Math.hypot(position.x - last.x, position.y - last.y) < 2) return;
      const point = penPoint(position);
      if (!point) return;
      path.push(position);
      stroke.points.push(point);
      stroke.preview = point;
      requestUpdate();
    };
    const end = (event) => {
      if (event.pointerId !== pointerId) return;
      for (const [name, handler] of [['pointermove', move], ['pointerup', end], ['pointercancel', end]]) {
        window.removeEventListener(name, handler);
      }
      if (state.pending !== stroke) return; // Esc ile vazgeçildi
      const points = simplifyPath(path).map((at) => stroke.points[path.indexOf(at)]);
      if (points.length > 1) finish('kalem', points);
      state.pending = null;
      requestUpdate();
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', end);
    window.addEventListener('pointercancel', end);
  }

  function toolClick(position) {
    const tool = state.tool;
    const point = fromScreen(position.x, position.y, tool !== 'metin'); // mıknatıs yazıyı çekmez
    if (!point) return;
    if (tool === 'metin') {
      openTextEditor(position.x, position.y, '', (text) => finish('metin', [point], { text }));
      return;
    }
    const pending = state.pending ?? { type: tool, points: [], preview: point };
    const last = pending.points.at(-1);
    if (last && samePoint(last, point)) return; // aynı yere ikinci tıklama
    pending.points.push(point);
    pending.preview = point;
    if (pending.points.length === TOOLS[tool].points) {
      finish(tool, pending.points);
      return;
    }
    state.pending = pending;
    requestUpdate();
  }

  function onDragMove(event) {
    const drag = state.drag;
    const drawing = drag && find(drag.id);
    if (!drawing) return;
    const position = local(event);
    const dx = position.x - drag.start.x;
    const dy = position.y - drag.start.y;
    if (!drag.moved && Math.hypot(dx, dy) < DRAG_THRESHOLD) return;
    drag.moved = true;
    if (drag.part === 'body') {
      const startLogical = timeScale().coordinateToLogical(drag.start.x);
      const nowLogical = timeScale().coordinateToLogical(position.x);
      const bars = startLogical === null || nowLogical === null ? 0 : Math.round(nowLogical - startLogical);
      drawing.points = drag.original.map((point) => {
        const y = series.priceToCoordinate(point.price);
        const price = y === null ? null : series.coordinateToPrice(y + dy);
        const time = drawing.type === 'yatay' || bars === 0
          ? point.time
          : logicalToTime(state.times, timeToLogical(state.times, point.time) + bars);
        return { time, price: price ?? point.price };
      });
    } else {
      const point = fromScreen(position.x, position.y);
      if (point) drawing.points[drag.part] = point;
    }
    requestUpdate();
  }

  function onDragEnd() {
    window.removeEventListener('pointermove', onDragMove);
    if (state.drag?.moved) save();
    state.drag = null;
  }

  container.addEventListener('pointerdown', (event) => {
    ownsGesture = false;
    if (event.button !== 0 || container.dataset.tekrar === 'sec') return; // G-2351: tekrar için gün seçiliyor
    const position = local(event);
    if (!inMainPane(position)) return;
    if (state.tool !== 'imlec') {
      claim(event);
      if (state.tool === 'kalem') startPen(position, event.pointerId);
      else toolClick(position);
      return;
    }
    const hit = state.hidden ? null : hitTest(savedShapes(), position.x, position.y, TOLERANCE);
    if (!hit) {
      if (state.selected) select(null);
      return; // boş yer: grafik kayar
    }
    claim(event);
    select(hit.id);
    if (state.locked) return;
    const drawing = find(hit.id);
    state.drag = { id: hit.id, part: hit.part, start: position, original: drawing.points.map((p) => ({ ...p })), moved: false };
    window.addEventListener('pointermove', onDragMove);
    window.addEventListener('pointerup', onDragEnd, { once: true });
  }, true);

  // Bazı tarayıcılar basışı ayrıca "mousedown" olarak da gönderir; o da grafiğe iletilmez.
  container.addEventListener('mousedown', (event) => {
    if (!ownsGesture) return;
    event.stopPropagation();
    event.preventDefault();
  }, true);

  // Metne çift tıklayınca yazı düzenlenir (kilitli değilse); grafiğin çift tıklaması çalışmaz.
  container.addEventListener('dblclick', (event) => {
    if (state.tool !== 'imlec' || state.hidden || state.locked) return;
    const position = local(event);
    const hit = hitTest(savedShapes(), position.x, position.y, TOLERANCE);
    const drawing = hit && find(hit.id);
    if (!drawing || drawing.type !== 'metin') return;
    event.stopPropagation();
    event.preventDefault();
    const shape = savedShapes().find((item) => item.id === drawing.id);
    openTextEditor(shape.points[0].x, shape.points[0].y, drawing.text ?? '', (text) => {
      drawing.text = text;
      save();
    });
  }, true);

  container.addEventListener('pointermove', (event) => {
    if (!state.pending || state.pending.type === 'kalem') return;
    const position = local(event);
    const point = fromScreen(position.x, position.y);
    if (!point) return;
    state.pending.preview = point;
    requestUpdate();
  });

  document.addEventListener('keydown', (event) => {
    if (isTyping(event.target)) return;
    if (event.key === 'Escape') {
      if (closeMenus()) return;
      if (state.tool !== 'imlec' || state.pending) setTool('imlec');
      else if (state.selected) select(null);
      return;
    }
    if ((event.key === 'Delete' || event.key === 'Backspace') && state.selected && !state.locked && !state.hidden) {
      event.preventDefault();
      remove(state.selected);
    }
  });

  renderToggles();
  updateDataset();

  return {
    /** G-340: ana seri değişti (grafik türü): çizimler yeni seride çizilir. Eski seri kaldırılmadan önce çağrılır. */
    attachTo(newSeries) {
      if (newSeries === series) return;
      try { series.detachPrimitive(primitive); } catch { /* eski seri kaldırılmış */ }
      series = newSeries;
      series.attachPrimitive(primitive);
    },
    /** G-981: bu sembolün çizimleri başka bilgisayardan geldi. Kullanıcı o an çiziyorsa ya da taşıyorsa beklenir. */
    reload,
    /** Grafiğe yeni mumlar yüklenince çağrılır; sembol değiştiyse o sembolün çizimleri yüklenir. */
    roomBars,
    makeRoom, // mumların görünen aralığı ayarlandıktan sonra
    /** `times`: zaman ekseni; tekrar oynatırken `bars`tan uzundur (G-2351), sonunda gelecek mumların tarihleri vardır (G-2347). */
    setBars(symbol, bars, times, candles) {
      state.times = times;
      state.bars = bars;
      state.candles = candles;
      if (symbol !== state.symbol) {
        state.symbol = symbol;
        load(symbol);
      }
      refresh();
    },
  };
}
