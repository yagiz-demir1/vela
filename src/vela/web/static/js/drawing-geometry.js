// Çizimlerin geometrisi (G-096): zaman ↔ grafik sıra numarası (logical) dönüşümü ve isabet denetimi.
// Saf fonksiyonlar; grafik kütüphanesine bağlı değil, Node ile test edilir (tests/js/drawings.test.mjs).
//
// Çizim noktaları mumun zamanına (UNIX saniyesi) bağlıdır. Ekranda konum, mumların sıra numarası (logical)
// üzerinden bulunur: mumun zamanı tam sayı, mumlar arası zaman orantılı, verinin dışı tipik adımla uzatılır.
// Böylece günlük grafikte çizilen çizgi haftalık grafikte de aynı tarihlerde durur.

const DEFAULT_STEP = 86400;
const STEP_SAMPLE = 20;

/** Tipik mum aralığı: son aralıkların ortancası (hafta sonu boşlukları adımı bozmaz). */
export function barStep(times) {
  const count = times.length;
  if (count < 2) return DEFAULT_STEP;
  const gaps = [];
  for (let i = Math.max(1, count - STEP_SAMPLE); i < count; i += 1) gaps.push(times[i] - times[i - 1]);
  gaps.sort((a, b) => a - b);
  return gaps[Math.floor((gaps.length - 1) / 2)] || DEFAULT_STEP;
}

/** Son indeks: times[index] ≤ time olan en büyük indeks (times artan sıralı). */
function floorIndex(times, time) {
  let low = 0;
  let high = times.length - 1;
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if (times[middle] <= time) low = middle;
    else high = middle - 1;
  }
  return low;
}

/** Zamanın grafikteki sıra numarası; veri yoksa null. */
export function timeToLogical(times, time) {
  const count = times.length;
  if (count === 0) return null;
  const step = barStep(times);
  if (time <= times[0]) return (time - times[0]) / step;
  if (time >= times[count - 1]) return count - 1 + (time - times[count - 1]) / step;
  const index = floorIndex(times, time);
  return index + (time - times[index]) / (times[index + 1] - times[index]);
}

/** Sıra numarasının zamanı (timeToLogical'ın tersi); veri yoksa null. */
export function logicalToTime(times, logical) {
  const count = times.length;
  if (count === 0) return null;
  const step = barStep(times);
  if (logical <= 0) return Math.round(times[0] + logical * step);
  if (logical >= count - 1) return Math.round(times[count - 1] + (logical - (count - 1)) * step);
  const index = Math.floor(logical);
  return Math.round(times[index] + (logical - index) * (times[index + 1] - times[index]));
}

/**
 * Sıra numarasının ekrandaki yatay yeri. Kütüphane yalnız tam sayıyı çevirir, kesirli sayıda 0 (sol kenar) döndürür:
 * iki komşu mumun arası orantılı alınır (G-1491). `scale`: grafiğin zaman ölçeği.
 */
export function logicalToX(scale, logical) {
  const index = Math.floor(logical);
  const left = scale.logicalToCoordinate(index);
  if (left === null || index === logical) return left;
  const right = scale.logicalToCoordinate(index + 1);
  return right === null ? null : left + (logical - index) * (right - left);
}

/** (px, py) noktasının [a, b] doğru parçasına uzaklığı. */
export function distanceToSegment(px, py, ax, ay, bx, by) {
  const dx = bx - ax;
  const dy = by - ay;
  const lengthSquared = dx * dx + dy * dy;
  const t = lengthSquared === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / lengthSquared));
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
}

/**
 * Ekrandaki şekillerde (x, y) noktasına isabet eden çizim: { id, part } ya da null.
 * part: uç noktası için sıra numarası (0, 1, 2), gövde için 'body'. Listede sonraki çizim üstte çizildiği için önce
 * o denetlenir; bir çizimde önce uçlar, sonra gövde. Yatay çizgi bütün genişlikte uzanır; Fibonacci'de seviye
 * çizgileri, dikdörtgen ve ölçümde içi, metinde yazı kutusu (shape.box), kanalda iki çizgi (shape.lines) gövdedir.
 */
export function hitTest(shapes, x, y, tolerance) {
  for (let i = shapes.length - 1; i >= 0; i -= 1) {
    const hit = hitShape(shapes[i], x, y, tolerance);
    if (hit !== null) return { id: shapes[i].id, part: hit };
  }
  return null;
}

/** Bir şekle isabet: uç noktası sıra numarası, 'body' ya da null. */
function hitShape(shape, x, y, tolerance) {
  const points = shape.points;
  if (shape.type === 'yatay') return Math.abs(y - points[0].y) <= tolerance ? 'body' : null;
  if (shape.type === 'dikey') return Math.abs(x - points[0].x) <= tolerance ? 'body' : null;
  if (shape.type === 'metin') {
    const box = shape.box;
    const inside = box && x >= box.x - tolerance && x <= box.x + box.width + tolerance
      && y >= box.y - tolerance && y <= box.y + box.height + tolerance;
    return inside ? 'body' : null;
  }
  const onSegment = () => shape.segments.some(([c, d]) => distanceToSegment(x, y, c.x, c.y, d.x, d.y) <= tolerance);
  if (shape.type === 'kalem') return onSegment() ? 'body' : null; // tek tek noktaları tutulmaz
  for (let p = 0; p < points.length; p += 1) {
    if (Math.hypot(x - points[p].x, y - points[p].y) <= tolerance + 2) return p;
  }
  // 07.12: çok çizgili Fibonacci türleri (shape.segments), zaman bölgeleri (shape.verticals), hacim profili (shape.area).
  if (shape.type === 'fib-zaman') {
    return (shape.verticals ?? []).some((lineX) => Math.abs(x - lineX) <= tolerance) ? 'body' : null;
  }
  if (shape.segments) return onSegment() ? 'body' : null;
  if (shape.area || shape.type === 'hacim-aralik' || shape.type === 'hacim-capa') {
    const area = shape.area;
    const inside = area && x >= area.left - tolerance && x <= area.right + tolerance
      && y >= area.top - tolerance && y <= area.bottom + tolerance;
    return inside ? 'body' : null;
  }
  const [a, b] = points;
  if (shape.type === 'trend' || shape.type === 'ok') return distanceToSegment(x, y, a.x, a.y, b.x, b.y) <= tolerance ? 'body' : null;
  if (shape.type === 'yatay-isin') return Math.abs(y - a.y) <= tolerance && x >= a.x - tolerance ? 'body' : null;
  if (shape.type === 'isin' || shape.type === 'uzatilmis') {
    const [c, d] = shape.segment;
    return distanceToSegment(x, y, c.x, c.y, d.x, d.y) <= tolerance ? 'body' : null;
  }
  if (shape.type === 'kanal') {
    const lines = shape.lines;
    const onLine = [lines.base, lines.parallel].some(([c, d]) => distanceToSegment(x, y, c.x, c.y, d.x, d.y) <= tolerance);
    return onLine ? 'body' : null;
  }
  const left = Math.min(a.x, b.x);
  const right = Math.max(a.x, b.x);
  if (shape.type === 'fib') {
    const onLevel = shape.levels.some((level) => distanceToSegment(x, y, left, level.y, right, level.y) <= tolerance);
    return onLevel ? 'body' : null;
  }
  // dikdortgen, olcum: içi de gövde sayılır
  const top = Math.min(a.y, b.y);
  const bottom = Math.max(a.y, b.y);
  const inside = x >= left - tolerance && x <= right + tolerance && y >= top - tolerance && y <= bottom + tolerance;
  return inside ? 'body' : null;
}

// --- G-100: Fibonacci, ölçüm, kanal, mıknatıs --------------------------------------------------

export const FIB_RATIOS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];

/** Fibonacci düzeltme seviyeleri: oran 0 ikinci noktanın, 1 ilk noktanın fiyatı. */
export function fibLevels(price0, price1) {
  return FIB_RATIOS.map((ratio) => ({ ratio, price: ratio === 0 ? price1 : ratio === 1 ? price0 : price1 + (price0 - price1) * ratio }));
}

/**
 * Giriş / hedef / stop (G-2350): hedefe ve stopa uzaklık (girişe göre oran) ile kazanç / risk. Stop hedefle aynı
 * taraftaysa, girişin üstündeyse ya da henüz konmadıysa oran null'dır.
 */
export function positionPlan(entry, target, stop) {
  const share = (price) => (entry === 0 ? null : Math.abs(price - entry) / Math.abs(entry)); // fiyat eksi olabilir (faiz, vadeli)
  const gain = share(target);
  if (stop === undefined) return { gain, loss: null, ratio: null };
  const opposite = (target - entry) * (stop - entry) < 0;
  return {
    gain,
    loss: entry === 0 ? null : -share(stop),
    ratio: opposite ? Math.abs(target - entry) / Math.abs(entry - stop) : null,
  };
}

/** Ölçüm: fiyat farkı, ilk fiyata göre yüzde, mum sayısı (pozitif). */
export function measure(point0, point1, bars) {
  const diff = point1.price - point0.price;
  return { diff, percent: point0.price !== 0 ? diff / point0.price : 0, bars: Math.abs(Math.round(bars)) };
}

/** Kanal: taban [a, b] ve c'den geçen paralel çizgi (ekran koordinatları). */
export function channelLines(a, b, c) {
  const baseY = a.x === b.x ? a.y : a.y + ((c.x - a.x) * (b.y - a.y)) / (b.x - a.x);
  const offset = c.y - baseY;
  return { base: [a, b], parallel: [{ x: a.x, y: a.y + offset }, { x: b.x, y: b.y + offset }] };
}

/** Mıknatıs: fiyat, mumun açılış, yüksek, düşük ve kapanışından en yakınına oturur (mum yoksa aynen). */
export function snapToBar(price, bar) {
  if (!bar) return price;
  return [bar.open, bar.high, bar.low, bar.close].reduce((best, value) =>
    (Math.abs(value - price) < Math.abs(best - price) ? value : best));
}

// --- 06.12: ışın ve uzatılmış çizgi ---------------------------------------------------------------

/**
 * a → b doğrusunu uzatır: forward b'nin ötesine, back a'nın gerisine. Dönen [başlangıç, bitiş] ekran dışına taşar;
 * tuval fazlasını kırpar. a ile b aynı noktaysa uzatılmaz.
 */
export function extendSegment(a, b, { back = false, forward = true, length = 100000 } = {}) {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const size = Math.hypot(dx, dy);
  if (size === 0) return [{ ...a }, { ...b }];
  const k = length / size;
  const start = back ? { x: a.x - dx * k, y: a.y - dy * k } : { x: a.x, y: a.y };
  const end = forward ? { x: b.x + dx * k, y: b.y + dy * k } : { x: b.x, y: b.y };
  return [start, end];
}

// --- G-2355: Andrews çatalı, ok, serbest kalem ------------------------------------------------------

/** Andrews çatalı (ekran): orta çizgi a'dan b–c'nin ortasına gider ve uzar; b ile c'den ona paralel iki çizgi; b–c tabanı. */
export function pitchfork(a, b, c) {
  const middle = { x: (b.x + c.x) / 2, y: (b.y + c.y) / 2 };
  const along = (from) => extendSegment(from, { x: from.x + middle.x - a.x, y: from.y + middle.y - a.y });
  return [along(a), along(b), along(c), [b, c]];
}

/** Ok ucunun iki kanadı (ekran); uç b'dedir. */
export function arrowHead(a, b, size) {
  const angle = Math.atan2(b.y - a.y, b.x - a.x);
  return [angle - 0.45, angle + 0.45].map((side) => ({ x: b.x - size * Math.cos(side), y: b.y - size * Math.sin(side) }));
}

/** Kalem izini sadeleştirir: kalan çizgi hiçbir noktadan `tolerance` pikselden uzak olmaz; en çok `most` nokta kalır. */
export function simplifyPath(points, tolerance = 1, most = 400) {
  const keep = new Set([0, points.length - 1]);
  const open = [[0, points.length - 1]];
  while (open.length) {
    const [from, to] = open.pop();
    const [a, b] = [points[from], points[to]];
    let [far, index] = [tolerance, -1];
    for (let i = from + 1; i < to; i += 1) {
      const distance = distanceToSegment(points[i].x, points[i].y, a.x, a.y, b.x, b.y);
      if (distance > far) [far, index] = [distance, i];
    }
    if (index < 0) continue;
    keep.add(index);
    open.push([from, index], [index, to]);
  }
  return keep.size > most ? simplifyPath(points, tolerance * 2, most) : points.filter((_, i) => keep.has(i));
}

// --- 07.12: Fibonacci uzatma, kanal, zaman bölgeleri, yelpaze -----------------------------------------

export const FIB_EXTENSION_RATIOS = [0, 0.618, 1, 1.272, 1.618, 2, 2.618];
export const FIB_CHANNEL_RATIOS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1, 1.618];
export const FIB_FAN_RATIOS = [0.236, 0.382, 0.5, 0.618, 0.786, 1];
export const FIB_TIME_NUMBERS = [0, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144];

/** Fibonacci uzatma: A→B hareketi, C'den başlayarak oranlar kadar sürdürülür (oran 0 = C, 1 = C + (B − A)). */
export function fibExtensionLevels(priceA, priceB, priceC) {
  return FIB_EXTENSION_RATIOS.map((ratio) => ({ ratio, price: priceC + (priceB - priceA) * ratio }));
}

/** Fibonacci kanalı: taban [a, b]; c kanalın genişliğini verir. Çizgiler genişliğin oranları kadar uzakta (ekran). */
export function fibChannelLines(a, b, c) {
  const { parallel } = channelLines(a, b, c);
  const offset = parallel[0].y - a.y;
  return FIB_CHANNEL_RATIOS.map((ratio) => ({
    ratio, line: [{ x: a.x, y: a.y + offset * ratio }, { x: b.x, y: b.y + offset * ratio }],
  }));
}

/** Fibonacci zaman bölgeleri: başlangıç ve birim (iki noktanın sıra numarası farkı); çizgiler başlangıç + birim × n. */
export function fibTimeZones(logicalStart, logicalUnit) {
  const unit = logicalUnit - logicalStart;
  if (unit === 0) return [{ number: 0, logical: logicalStart }];
  return FIB_TIME_NUMBERS.map((number) => ({ number, logical: logicalStart + unit * number }));
}

/** Fibonacci yelpazesi: ışınlar ilk noktadan, ikinci noktanın zamanındaki bu fiyatlardan geçer (oran 1 = ikinci nokta). */
export function fibFanPrices(price0, price1) {
  return FIB_FAN_RATIOS.map((ratio) => ({ ratio, price: price0 + (price1 - price0) * ratio }));
}

// --- 07.12: hacim profili --------------------------------------------------------------------------

/**
 * Hacim profili: [fromTime, toTime] aralığındaki mumların hacmi fiyat satırlarına dağıtılır (hangi fiyatta ne kadar
 * hacim döndü). Her mumun hacmi düşük–yüksek aralığına eşit yayılır; kapanış ≥ açılış ise "up", değilse "down".
 * Dönen: { low, high, step, rows: [{ low, high, up, down }], poc (en yoğun satırın sırası), total, bars } ya da
 * aralıkta mum yoksa null. toTime = Infinity: son muma kadar (çapalı profil).
 */
export function volumeProfile(bars, fromTime, toTime, rowCount = 24) {
  const start = Math.min(fromTime, toTime);
  const end = Math.max(fromTime, toTime);
  const inside = bars.filter((bar) => bar.time >= start && bar.time <= end);
  if (inside.length === 0) return null;
  const low = Math.min(...inside.map((bar) => bar.low));
  const high = Math.max(...inside.map((bar) => bar.high));
  const count = high > low ? rowCount : 1;
  const step = high > low ? (high - low) / count : 0;
  const rows = Array.from({ length: count }, (_, i) => ({
    low: low + i * step, high: i === count - 1 ? high : low + (i + 1) * step, up: 0, down: 0,
  }));
  const rowOf = (price) => (step === 0 ? 0 : Math.min(count - 1, Math.max(0, Math.floor((price - low) / step))));
  for (const bar of inside) {
    const volume = Number.isFinite(bar.volume) ? bar.volume : 0;
    if (volume <= 0) continue;
    const side = bar.close >= bar.open ? 'up' : 'down';
    const span = bar.high - bar.low;
    const first = rowOf(bar.low);
    const last = rowOf(bar.high);
    if (span <= 0 || first === last) {
      rows[first][side] += volume;
      continue;
    }
    for (let i = first; i <= last; i += 1) {
      const overlap = Math.min(bar.high, rows[i].high) - Math.max(bar.low, rows[i].low);
      if (overlap > 0) rows[i][side] += (volume * overlap) / span;
    }
  }
  let poc = 0;
  let total = 0;
  rows.forEach((row, i) => {
    total += row.up + row.down;
    if (row.up + row.down > rows[poc].up + rows[poc].down) poc = i;
  });
  return { low, high, step, rows, poc, total, bars: inside.length };
}
