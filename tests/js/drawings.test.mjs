// G-096: çizimlerin zaman ↔ grafik konumu dönüşümü ve isabet denetimi (saf fonksiyonlar).
import test from 'node:test';
import assert from 'node:assert';
import {
  barStep, timeToLogical, logicalToTime, distanceToSegment, hitTest, extendSegment,
  positionPlan, pitchfork, arrowHead, simplifyPath,
} from '../../src/vela/web/static/js/drawing-geometry.js';

const DAY = 86400;
// Pazartesi–cuma, iki hafta: hafta sonu boşluğu var.
const MON = 1704067200; // 2024-01-01 (pazartesi) UTC
const TIMES = [0, 1, 2, 3, 4, 7, 8, 9, 10, 11].map((d) => MON + d * DAY);

test('barStep: son aralıkların ortancası (hafta sonu boşluğu adımı bozmaz)', () => {
  assert.strictEqual(barStep(TIMES), DAY);
  assert.strictEqual(barStep([MON]), DAY); // tek mum: varsayılan bir gün
  assert.strictEqual(barStep([]), DAY);
});

test('timeToLogical: mumun zamanı tam sıra numarası verir', () => {
  assert.strictEqual(timeToLogical(TIMES, TIMES[0]), 0);
  assert.strictEqual(timeToLogical(TIMES, TIMES[5]), 5);
  assert.strictEqual(timeToLogical(TIMES, TIMES[9]), 9);
});

test('timeToLogical: mumlar arasındaki zaman orantılı, verinin dışı adımla uzatılır', () => {
  // Cuma (4) ile pazartesi (5) arası 3 gün: cumartesi 4 + 1/3.
  assert.ok(Math.abs(timeToLogical(TIMES, TIMES[4] + DAY) - (4 + 1 / 3)) < 1e-12);
  assert.strictEqual(timeToLogical(TIMES, TIMES[9] + 3 * DAY), 12); // gelecekte 3 adım
  assert.strictEqual(timeToLogical(TIMES, TIMES[0] - 2 * DAY), -2); // geçmişte 2 adım
  assert.strictEqual(timeToLogical([], MON), null);
});

test('logicalToTime: timeToLogical\'ın tersi; tam sayıda mumun zamanı', () => {
  for (let i = 0; i < TIMES.length; i += 1) assert.strictEqual(logicalToTime(TIMES, i), TIMES[i]);
  assert.strictEqual(logicalToTime(TIMES, 12), TIMES[9] + 3 * DAY);
  assert.strictEqual(logicalToTime(TIMES, -1), TIMES[0] - DAY);
  assert.strictEqual(logicalToTime(TIMES, 4 + 1 / 3), TIMES[4] + DAY);
  assert.strictEqual(logicalToTime([], 3), null);
});

test('başka zaman diliminde (haftalık) günlük çizim noktası iki haftanın arasına düşer', () => {
  const weekly = [0, 7, 14].map((d) => MON + d * DAY);
  const wednesday = MON + 2 * DAY;
  assert.ok(Math.abs(timeToLogical(weekly, wednesday) - 2 / 7) < 1e-12);
});

test('distanceToSegment', () => {
  assert.strictEqual(distanceToSegment(5, 3, 0, 0, 10, 0), 3); // dik uzaklık
  assert.strictEqual(distanceToSegment(-4, 3, 0, 0, 10, 0), 5); // uçtan uzaklık
  assert.strictEqual(distanceToSegment(1, 1, 2, 2, 2, 2), Math.SQRT2); // nokta segment
});

test('hitTest: önce uçlar, sonra gövde; yatay çizgi bütün genişlikte; en üstteki çizim önce', () => {
  const shapes = [
    { id: 'y', type: 'yatay', points: [{ x: 50, y: 100 }] },
    { id: 't', type: 'trend', points: [{ x: 100, y: 100 }, { x: 300, y: 200 }] },
  ];
  assert.deepStrictEqual(hitTest(shapes, 102, 99, 6), { id: 't', part: 0 }); // trendin ilk ucu (üstte)
  assert.deepStrictEqual(hitTest(shapes, 300, 203, 6), { id: 't', part: 1 });
  assert.deepStrictEqual(hitTest(shapes, 200, 151, 6), { id: 't', part: 'body' });
  assert.deepStrictEqual(hitTest(shapes, 600, 104, 6), { id: 'y', part: 'body' }); // yatay: her x
  assert.strictEqual(hitTest(shapes, 600, 140, 6), null);
  assert.strictEqual(hitTest([], 1, 1, 6), null);
});

// --- G-100 ---------------------------------------------------------------------------------------
import { fibLevels, measure, channelLines, snapToBar } from '../../src/vela/web/static/js/drawing-geometry.js';

test('fibLevels: 0 ikinci noktanın, 1 ilk noktanın fiyatı', () => {
  const levels = fibLevels(279.07, 301.44); // dipten tepeye çizilmiş
  assert.deepStrictEqual(levels.map((l) => l.ratio), [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1]);
  assert.strictEqual(levels[0].price, 301.44);
  assert.strictEqual(levels[6].price, 279.07);
  assert.ok(Math.abs(levels[4].price - (301.44 - 0.618 * (301.44 - 279.07))) < 1e-9); // 287,62
});

test('measure: fiyat farkı, yüzde, mum sayısı', () => {
  const result = measure({ price: 100 }, { price: 103.87 }, 14);
  assert.ok(Math.abs(result.diff - 3.87) < 1e-12);
  assert.ok(Math.abs(result.percent - 0.0387) < 1e-12);
  assert.strictEqual(result.bars, 14);
  assert.strictEqual(measure({ price: 50 }, { price: 45 }, -3).bars, 3); // sola çizilse de mum sayısı pozitif
});

test('channelLines: üçüncü noktadan geçen paralel çizgi', () => {
  const lines = channelLines({ x: 0, y: 100 }, { x: 100, y: 50 }, { x: 50, y: 95 });
  // Taban çizgisi x=50'de y=75; üçüncü nokta 20 piksel aşağıda.
  assert.deepStrictEqual(lines.parallel, [{ x: 0, y: 120 }, { x: 100, y: 70 }]);
  assert.deepStrictEqual(lines.base, [{ x: 0, y: 100 }, { x: 100, y: 50 }]);
});

test('snapToBar: en yakın açılış, yüksek, düşük ya da kapanış', () => {
  const bar = { open: 10, high: 12, low: 9, close: 11 };
  assert.strictEqual(snapToBar(11.9, bar), 12);
  assert.strictEqual(snapToBar(9.2, bar), 9);
  assert.strictEqual(snapToBar(10.4, bar), 10);
  assert.strictEqual(snapToBar(10.4, undefined), 10.4); // mum yoksa (gelecek) fiyat aynen
});

test('hitTest: yeni türler', () => {
  const shapes = [
    { id: 'f', type: 'fib', points: [{ x: 100, y: 300 }, { x: 300, y: 100 }], levels: [{ y: 100 }, { y: 200 }, { y: 300 }] },
    { id: 'd', type: 'dikdortgen', points: [{ x: 400, y: 100 }, { x: 500, y: 200 }] },
    { id: 'm', type: 'metin', points: [{ x: 600, y: 100 }], box: { x: 600, y: 86, width: 80, height: 18 } },
    { id: 'k', type: 'kanal', points: [{ x: 700, y: 300 }, { x: 900, y: 200 }, { x: 800, y: 290 }],
      lines: channelLines({ x: 700, y: 300 }, { x: 900, y: 200 }, { x: 800, y: 290 }) },
  ];
  assert.deepStrictEqual(hitTest(shapes, 200, 201, 6), { id: 'f', part: 'body' }); // fib seviyesi
  assert.strictEqual(hitTest(shapes, 200, 150, 6), null); // seviyeler arası boş
  assert.deepStrictEqual(hitTest(shapes, 300, 101, 6), { id: 'f', part: 1 }); // fib ucu
  assert.deepStrictEqual(hitTest(shapes, 450, 150, 6), { id: 'd', part: 'body' }); // dikdörtgenin içi
  assert.deepStrictEqual(hitTest(shapes, 500, 200, 6), { id: 'd', part: 1 }); // köşe
  assert.deepStrictEqual(hitTest(shapes, 640, 95, 6), { id: 'm', part: 'body' }); // metin kutusu
  assert.deepStrictEqual(hitTest(shapes, 800, 290, 6), { id: 'k', part: 2 }); // kanalın üçüncü noktası
  assert.deepStrictEqual(hitTest(shapes, 750, 315, 6), { id: 'k', part: 'body' }); // paralel çizgi (y=315)
  assert.strictEqual(hitTest(shapes, 750, 300, 6), null); // iki çizginin arası
});

test('extendSegment: ışın ileri, uzatılmış çizgi iki yöne uzar; aynı nokta uzamaz (06.12)', () => {
  const a = { x: 0, y: 0 };
  const b = { x: 10, y: 5 };
  const [s0, s1] = extendSegment(a, b, { length: 100 });
  assert.deepStrictEqual(s0, a);
  assert.ok(s1.x > 10 && Math.abs(s1.y - s1.x / 2) < 1e-9); // aynı doğru üzerinde, b'nin ötesinde
  const [t0, t1] = extendSegment(a, b, { back: true, length: 100 });
  assert.ok(t0.x < 0 && Math.abs(t0.y - t0.x / 2) < 1e-9 && t1.x > 10);
  assert.deepStrictEqual(extendSegment(a, { ...a }), [a, a]);
});

test('hitTest: ışın devamından, yatay ışın sağından, dikey çizgi her yükseklikten tutulur (06.12)', () => {
  const a = { x: 100, y: 100 };
  const b = { x: 200, y: 50 };
  const ray = { id: 'r', type: 'isin', points: [a, b], segment: extendSegment(a, b) };
  assert.deepStrictEqual(hitTest([ray], 300, 0, 6), { id: 'r', part: 'body' });
  assert.strictEqual(hitTest([ray], 0, 150, 6), null); // ışın geriye uzanmaz
  const hray = { id: 'h', type: 'yatay-isin', points: [a] };
  assert.deepStrictEqual(hitTest([hray], 400, 102, 6), { id: 'h', part: 'body' });
  assert.strictEqual(hitTest([hray], 50, 100, 6), null);
  const vline = { id: 'v', type: 'dikey', points: [a] };
  assert.deepStrictEqual(hitTest([vline], 103, 500, 6), { id: 'v', part: 'body' });
  assert.strictEqual(hitTest([vline], 120, 100, 6), null);
});

// --- 07.12: Fibonacci türleri (uzatma, kanal, zaman bölgeleri, yelpaze) ve hacim profili ---------------
import {
  fibExtensionLevels, fibChannelLines, fibTimeZones, fibFanPrices, volumeProfile, FIB_TIME_NUMBERS,
} from '../../src/vela/web/static/js/drawing-geometry.js';

const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} ≠ ${expected}`);

test('fibExtensionLevels: C noktasından A→B hareketinin oranları kadar öteye', () => {
  const levels = fibExtensionLevels(100, 150, 130); // 50 liralık yükseliş, 130'a düzeltme
  const price = (ratio) => levels.find((level) => level.ratio === ratio).price;
  near(price(0), 130);
  near(price(1), 180); // hareketin tamamı
  near(price(1.618), 130 + 50 * 1.618);
  // Düşüş hareketinde seviyeler aşağı doğru.
  near(fibExtensionLevels(150, 100, 120).find((level) => level.ratio === 1).price, 70);
});

test('fibChannelLines: taban çizgisine paralel, genişliğin oranları kadar uzakta çizgiler', () => {
  const lines = fibChannelLines({ x: 0, y: 100 }, { x: 100, y: 50 }, { x: 0, y: 140 }); // genişlik 40 piksel
  const line = (ratio) => lines.find((item) => item.ratio === ratio).line;
  assert.deepStrictEqual(line(0), [{ x: 0, y: 100 }, { x: 100, y: 50 }]);
  assert.deepStrictEqual(line(1), [{ x: 0, y: 140 }, { x: 100, y: 90 }]);
  near(line(0.5)[0].y, 120);
  near(line(1.618)[1].y, 50 + 40 * 1.618);
});

test('fibTimeZones: birim aralığın Fibonacci sayıları kadar ötesinde dikey çizgiler', () => {
  assert.deepStrictEqual(FIB_TIME_NUMBERS.slice(0, 8), [0, 1, 2, 3, 5, 8, 13, 21]);
  const zones = fibTimeZones(10, 14); // birim 4 mum
  assert.deepStrictEqual(zones.slice(0, 5), [
    { number: 0, logical: 10 }, { number: 1, logical: 14 }, { number: 2, logical: 18 },
    { number: 3, logical: 22 }, { number: 5, logical: 30 }]);
  assert.strictEqual(fibTimeZones(10, 6)[2].logical, 2); // geriye doğru da çizilir
  assert.deepStrictEqual(fibTimeZones(10, 10), [{ number: 0, logical: 10 }]); // birim sıfır: sadece başlangıç
});

test('fibFanPrices: ikinci noktanın zamanında, fiyat farkının oranlarındaki fiyatlar', () => {
  const fan = fibFanPrices(100, 200);
  const price = (ratio) => fan.find((item) => item.ratio === ratio).price;
  near(price(1), 200); // ana çizgi ikinci noktadan geçer
  near(price(0.5), 150);
  near(price(0.382), 138.2);
});

const BAR = (time, open, high, low, close, volume) => ({ time, open, high, low, close, volume });

test('volumeProfile: hacim, mumun düşük–yüksek aralığına eşit dağıtılır; en yoğun satır bulunur', () => {
  const bars = [
    BAR(1, 10, 20, 10, 20, 100), // yükselen: 10–20 arasına 100
    BAR(2, 20, 20, 15, 15, 50), // düşen: 15–20 arasına 50
    BAR(3, 12, 14, 12, 13, 999), // aralık dışında (zamanı 3)
  ];
  const profile = volumeProfile(bars, 1, 2, 2); // iki satır: 10–15 ve 15–20
  assert.strictEqual(profile.rows.length, 2);
  near(profile.low, 10);
  near(profile.high, 20);
  near(profile.rows[0].up, 50); // ilk mumun yarısı
  near(profile.rows[0].down, 0);
  near(profile.rows[1].up, 50);
  near(profile.rows[1].down, 50);
  near(profile.total, 150);
  assert.strictEqual(profile.poc, 1); // en yoğun: 15–20
  assert.strictEqual(profile.bars, 2);
  // Uçlar ters verilse de aynı sonuç.
  near(volumeProfile(bars, 2, 1, 2).total, 150);
});

test('volumeProfile: bitiş verilmezse son muma kadar; mum yoksa null; hacimsiz veride toplam 0', () => {
  const bars = [BAR(1, 10, 12, 9, 11, 10), BAR(2, 11, 13, 10, 12, 20), BAR(3, 12, 14, 11, 13, 30)];
  near(volumeProfile(bars, 2, Infinity, 4).total, 50); // 2. mumdan sona
  assert.strictEqual(volumeProfile(bars, 2, Infinity, 4).bars, 2);
  assert.strictEqual(volumeProfile(bars, 10, 20, 4), null);
  assert.strictEqual(volumeProfile([], 1, 2), null);
  const noVolume = volumeProfile([BAR(1, 10, 12, 9, 11, 0), BAR(2, 11, 13, 10, 12, undefined)], 1, 2, 4);
  assert.strictEqual(noVolume.total, 0);
  // Tek fiyatlı (düşük = yüksek) mumlar: tek satırda toplanır, bölme hatası yok.
  const flat = volumeProfile([BAR(1, 5, 5, 5, 5, 7)], 1, 1, 4);
  near(flat.total, 7);
  near(flat.rows.reduce((sum, row) => sum + row.up + row.down, 0), 7);
});

test('volumeProfile: satır toplamları hacmin tamamını verir', () => {
  const bars = Array.from({ length: 40 }, (_, i) => BAR(i, 100 + i, 104 + i * 1.1, 97 + i * 0.9, 101 + i, 1000 + 37 * i));
  const profile = volumeProfile(bars, 0, 39, 24);
  const sum = profile.rows.reduce((total, row) => total + row.up + row.down, 0);
  assert.ok(Math.abs(sum - bars.reduce((total, bar) => total + bar.volume, 0)) < 1e-6);
  assert.strictEqual(profile.rows.length, 24);
});

test('hitTest: Fibonacci türleri çizgilerinden, hacim profili alanından tutulur (07.12)', () => {
  const shapes = [
    { id: 'u', type: 'fib-uzatma', points: [{ x: 100, y: 300 }, { x: 200, y: 200 }, { x: 250, y: 250 }],
      segments: [[{ x: 100, y: 150 }, { x: 250, y: 150 }]] },
    { id: 'z', type: 'fib-zaman', points: [{ x: 400, y: 300 }, { x: 420, y: 300 }], verticals: [400, 420, 440, 460, 500] },
    { id: 'h', type: 'hacim-aralik', points: [{ x: 600, y: 200 }, { x: 700, y: 200 }],
      area: { left: 600, right: 700, top: 100, bottom: 300 } },
  ];
  assert.deepStrictEqual(hitTest(shapes, 180, 152, 6), { id: 'u', part: 'body' }); // seviye çizgisi
  assert.deepStrictEqual(hitTest(shapes, 251, 251, 6), { id: 'u', part: 2 }); // üçüncü uç
  assert.strictEqual(hitTest(shapes, 180, 120, 6), null);
  assert.deepStrictEqual(hitTest(shapes, 501, 50, 6), { id: 'z', part: 'body' }); // dikey çizgi, her yükseklikte
  assert.strictEqual(hitTest(shapes, 480, 50, 6), null);
  assert.deepStrictEqual(hitTest(shapes, 650, 120, 6), { id: 'h', part: 'body' }); // profilin içi
  assert.deepStrictEqual(hitTest(shapes, 700, 200, 6), { id: 'h', part: 1 }); // uç
  assert.strictEqual(hitTest(shapes, 650, 320, 6), null);
  // Aralıkta mum yoksa alan yoktur: sadece uçlardan tutulur.
  const empty = [{ id: 'e', type: 'hacim-capa', points: [{ x: 50, y: 50 }], area: null }];
  assert.deepStrictEqual(hitTest(empty, 51, 51, 6), { id: 'e', part: 0 });
  assert.strictEqual(hitTest(empty, 150, 150, 6), null);
});

// --- G-1491 --------------------------------------------------------------------------------------
import { logicalToX } from '../../src/vela/web/static/js/drawing-geometry.js';

test('logicalToX: kesirli sıra iki mumun arasına düşer (kütüphane kesirli sayıda 0 döndürür)', () => {
  const scale = { logicalToCoordinate: (index) => (Number.isInteger(index) ? 100 + index * 8 : 0) };
  assert.strictEqual(logicalToX(scale, 5), 140);
  assert.strictEqual(logicalToX(scale, 5.25), 142);
  assert.strictEqual(logicalToX(scale, -1.5), 88);
  assert.strictEqual(logicalToX({ logicalToCoordinate: () => null }, 5.5), null);
});

test('positionPlan: kazanç, risk ve oran; hedef ve stop aynı taraftaysa oran yok (G-2350)', () => {
  const long = positionPlan(100, 118, 94);
  assert.ok(Math.abs(long.gain - 0.18) < 1e-12 && Math.abs(long.loss + 0.06) < 1e-12 && Math.abs(long.ratio - 3) < 1e-12);
  const short = positionPlan(100, 90, 105); // düşüşe işlem: hedefe giden yol yine kazançtır
  assert.ok(Math.abs(short.gain - 0.1) < 1e-12 && Math.abs(short.loss + 0.05) < 1e-12 && Math.abs(short.ratio - 2) < 1e-12);
  assert.strictEqual(positionPlan(100, 118, 105).ratio, null);
  assert.strictEqual(positionPlan(100, 118, 100).ratio, null); // stop girişte: sıfıra bölme yok
  const negative = positionPlan(-100, -82, -106); // eksi fiyat: kazanç artı, kayıp eksi kalır
  assert.ok(Math.abs(negative.gain - 0.18) < 1e-12 && Math.abs(negative.loss + 0.06) < 1e-12);
  assert.deepStrictEqual(positionPlan(0, 18, -6), { gain: null, loss: null, ratio: 3 });
  assert.strictEqual(positionPlan(100, 118).ratio, null); // üçüncü nokta henüz yok
});

test('hitTest: giriş / hedef / stop kutusunun içi gövdedir (G-2350)', () => {
  const shapes = [{ id: 'p', type: 'pozisyon', area: { left: 100, right: 260, top: 100, bottom: 240 },
    points: [{ x: 100, y: 200 }, { x: 260, y: 100 }, { x: 250, y: 240 }] }];
  assert.deepStrictEqual(hitTest(shapes, 150, 150, 6), { id: 'p', part: 'body' });
  assert.deepStrictEqual(hitTest(shapes, 250, 240, 6), { id: 'p', part: 2 });
  assert.strictEqual(hitTest(shapes, 150, 300, 6), null);
});

test('G-2355 Andrews çatalı: orta çizgi iki ucun ortasından geçer, kenarlar ona paraleldir', () => {
  const [middle, upper, lower, base] = pitchfork({ x: 0, y: 100 }, { x: 40, y: 40 }, { x: 60, y: 120 });
  const slope = ([a, b]) => (b.y - a.y) / (b.x - a.x);
  assert.ok(distanceToSegment(50, 80, middle[0].x, middle[0].y, middle[1].x, middle[1].y) < 1e-6);
  for (const line of [upper, lower]) assert.ok(Math.abs(slope(line) - slope(middle)) < 1e-9 && line[1].x > 1000);
  assert.deepEqual([upper[0], lower[0]], base);
});

test('G-2355 ok ucu: kanatlar uçtan geride ve çizginin iki yanında', () => {
  const [left, right] = arrowHead({ x: 0, y: 0 }, { x: 100, y: 0 }, 10);
  assert.ok(left.x < 100 && Math.abs(left.x - right.x) < 1e-9 && Math.abs(left.y + right.y) < 1e-9 && left.y !== 0);
});

test('G-2355 kalem izi: düz kısım iki noktaya iner, köşe kalır, nokta sayısı sınırlıdır', () => {
  const corner = [...Array(50)].map((_, i) => ({ x: i, y: i < 25 ? 0 : (i - 25) * 2 }));
  assert.deepEqual(simplifyPath(corner), [corner[0], corner[25], corner[49]]);
  const noisy = [...Array(3000)].map((_, i) => ({ x: i, y: (i % 2) * 20 }));
  assert.ok(simplifyPath(noisy).length <= 400);
});

test('G-2355 kalem, çatal ve ok çizgisinden tutulur', () => {
  const pen = { id: 'k', type: 'kalem', points: [{ x: 0, y: 0 }, { x: 50, y: 0 }], segments: [[{ x: 0, y: 0 }, { x: 50, y: 0 }]] };
  assert.deepEqual(hitTest([pen], 0, 1, 6), { id: 'k', part: 'body' });
  assert.equal(hitTest([pen], 25, 30, 6), null);
  assert.deepEqual(hitTest([{ id: 'o', type: 'ok', points: pen.points }], 25, 2, 6), { id: 'o', part: 'body' });
});
