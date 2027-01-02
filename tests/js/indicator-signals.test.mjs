// G-2341, G-2342: göstergenin AL / SAT işaretleri ve boyanan alan.
import test from 'node:test';
import assert from 'node:assert';
import {
  directions, mayBeOpen, occupied, shadeLine, shadePoints, signalRule, toMarks, turns,
} from '../../src/vela/web/static/js/indicator-signals.js';
import { placeMarks } from '../../src/vela/web/static/js/signal-layer.js';
import { bandFill, cleanExtras } from '../../src/vela/web/static/js/indicator-style.js';

const rows = (key, values) => values.map((value, i) => (value === null ? { time: i } : { time: i, [key]: value }));
const signals = (data, rule, closes, levels) => turns(directions(data, rule, closes, levels), rule);

test('Tillson T3: yükselişe dönünce AL, düşüşe dönünce SAT; eşit değer işaret vermez', () => {
  assert.deepEqual(signals(rows('t3', [null, 3, 2, 2, 4, 5, 5, 4]), signalRule('t3')), [{ index: 4, side: 1 }, { index: 7, side: -1 }]);
});

test('MOST: ortalama MOST çizgisini kesince', () => {
  const data = [[10, 9], [11, 9], [8, 9], [7, 9], [12, 9]].map(([exmov, most], time) => ({ time, exmov, most }));
  assert.deepEqual(signals(data, signalRule('most')), [{ index: 2, side: -1 }, { index: 4, side: 1 }]);
});

test('Supertrend: kapanış çizginin öteki yanına geçince', () => {
  assert.deepEqual(signals(rows('supertrend', [9, 9, 12, 12, 9]), signalRule('supertrend'), [10, 11, 10, 12, 10]),
    [{ index: 2, side: -1 }, { index: 4, side: 1 }]);
});

test('RSI: aşırı bölgeden her çıkışta; art arda iki AL olabilir', () => {
  assert.deepEqual(signals(rows('rsi', [50, 25, 31, 28, 35, 75, 69, 50]), signalRule('rsi'), [], [30, 70]),
    [{ index: 2, side: 1 }, { index: 4, side: 1 }, { index: 6, side: -1 }]);
  assert.deepEqual(signals(rows('rsi', [25, 35]), signalRule('rsi'), [], []), []); // seviyeler silindiyse
});

test('Chandelier: üst stopun üstüne ve alt stopun altına kapanış', () => {
  const data = [0, 1, 2, 3].map((time) => ({ time, short: 20, long: 10 }));
  assert.deepEqual(signals(data, signalRule('chandelier'), [21, 15, 9, 22]), [{ index: 2, side: -1 }, { index: 3, side: 1 }]);
});

test('geçmiş işaretler yeni mum gelince değişmez', () => {
  const values = Array.from({ length: 120 }, (_, i) => 100 + 10 * Math.sin(i / 7) + ((i * 37) % 11) / 5);
  for (const name of ['t3', 'supertrend', 'awesome', 'rsi']) {
    const rule = signalRule(name);
    const key = rule.line;
    const closes = values.map((value, i) => value + (i % 3) - 1);
    const all = signals(rows(key, values), rule, closes, [95, 105]);
    for (const cut of [40, 77, 119]) {
      assert.deepEqual(signals(rows(key, values.slice(0, cut)), rule, closes.slice(0, cut), [95, 105]), all.filter((s) => s.index < cut));
    }
  }
});

test('boşluk yeni işaret doğurmaz; kuralı olmayan göstergede işaret yok', () => {
  assert.deepEqual(signals(rows('supertrend', [9, null, 9]), signalRule('supertrend'), [10, 10, 10]), []);
  assert.equal(signalRule('atr'), null);
  assert.equal(signalRule('ozel:x'), null);
});

test('etiket yazısı: kapanmamış son mum soluk ve soru işaretli; birden çok göstergede adı da yazar', () => {
  const found = [{ index: 0, side: 1 }, { index: 1, side: -1 }];
  assert.deepEqual(toMarks(found, 2, { lastOpen: true }),
    [{ index: 0, side: 1, unsure: false, text: 'AL' }, { index: 1, side: -1, unsure: true, text: 'SAT?' }]);
  assert.equal(toMarks(found, 2, { name: 'MOST' })[1].text, 'MOST SAT');
});

test('etiket mumlardan ve yakın çizgilerden uzak durur; uzaktaki bant etiketi itmez', () => {
  const bars = [{ low: 99, high: 101, close: 100 }, { low: 98, high: 102, close: 100 }];
  assert.deepEqual(occupied(bars, [[[{ t3: 97 }, { t3: 103 }], ['t3']], [[{ b: 50 }, {}], ['b']]]),
    [{ low: 97, high: 101 }, { low: 98, high: 103 }]);
  const obstacles = [0, 10, 20, 30, 300].map((x, i) => ({ x, top: 100, bottom: 200 + i * 10 }));
  const limits = { height: 1000, gap: 26, size: 17 };
  const [buy, sell] = placeMarks([{ x: 10, side: 1, width: 30 }, { x: 10, side: -1, width: 30 }], obstacles, limits);
  assert.equal(buy.y, 246); // yazının altında kalan en alçak mum: x = 20, sonuncusu çok uzakta
  assert.equal(sell.y, 74);
  const [first, second] = placeMarks([{ x: 10, side: 1, width: 30 }, { x: 12, side: 1, width: 30 }], obstacles, limits);
  assert.ok(second.y - first.y >= 17); // iki göstergenin etiketi üst üste binmez
  assert.equal(placeMarks([{ x: 10, side: 1, width: 30 }], obstacles, { ...limits, height: 240 })[0].y, 223); // ekranda kalır
});

test('mumun süresi dolmadan kapanmış sayılmaz', () => {
  assert.equal(mayBeOpen(0, '1d', 80000), true);
  assert.equal(mayBeOpen(0, '1d', 86400), false);
  assert.equal(mayBeOpen(0, '1h', 3600), false);
  // Haftalık ve aylık mumun tarihi dönemin son işlem günüdür: cuma 27.11 ve pazartesi 30.11.2026.
  const at = (text) => Date.parse(text) / 1000;
  assert.equal(mayBeOpen(at('2026-11-27'), '1w', at('2026-11-29T20:00Z')), true);
  assert.equal(mayBeOpen(at('2026-11-27'), '1w', at('2026-11-30T00:00Z')), false);
  assert.equal(mayBeOpen(at('2026-11-30'), '1mo', at('2026-11-30T20:00Z')), true);
  assert.equal(mayBeOpen(at('2026-11-30'), '1mo', at('2026-12-01T00:00Z')), false);
});

test('boyanan alan yalnız fiyat grafiğindeki yön çizgisinde; rengi yönden gelir', () => {
  assert.equal(shadeLine({ name: 't3', display: 'fiyat' }), 't3');
  assert.equal(shadeLine({ name: 'most', display: 'fiyat' }), 'most');
  assert.equal(shadeLine({ name: 'rsi', display: 'panel' }), null);
  assert.equal(shadeLine({ name: 'chandelier', display: 'fiyat' }), null);
  assert.deepEqual(shadePoints(rows('t3', [5, null, 7]), 't3', [6, 6, 6], [1, 0, -1]),
    [{ time: 0, top: 6, bottom: 5, rising: true }, { time: 2, top: 6, bottom: 7, rising: false }]);
  const used = [];
  const context = { beginPath() {}, moveTo() {}, lineTo() {}, closePath() {}, fill() { used.push(this.fillStyle); } };
  const layer = bandFill({ timeScale: () => ({ timeToCoordinate: (x) => x }) }, { priceToCoordinate: (y) => y },
    [{ time: 1, top: 9, bottom: 1, rising: false }, { time: 2, top: 9, bottom: 1, rising: false }], 'up', 'down');
  layer.paneViews()[0].renderer().draw({ useMediaCoordinateSpace: (run) => run({ context, mediaSize: { width: 10 } }) });
  assert.deepEqual(used, ['down']);
});

test('seçim kayıttan okunur, varsayılan kapalı', () => {
  const def = { name: 't3' };
  assert.deepEqual(cleanExtras(def, {}), {});
  assert.deepEqual(cleanExtras(def, { signals: true, shade: true }), { signals: true, shade: true });
  assert.deepEqual(cleanExtras(def, { signals: 'evet' }), {});
});

test('G-2349: ikiz çizgide arada kalınca yön değişmez; güç çubuğu iki eşiği de aşmalı', () => {
  const tott = [[5, 3, 4], [5, 3, 6], [5, 3, 4], [5, 3, 2]].map(([ust, alt, ortalama]) => ({ ust, alt, ortalama }));
  assert.deepEqual(directions(tott, signalRule('tott'), [9, 9, 9, 9]), [0, 1, 1, -1]);
  const waddah = [[3, 0], [6, 0], [0, 3], [0, 9]].map(([hist_yukari, hist_asagi]) => ({ hist_yukari, hist_asagi, patlama: 5, olu_bolge: 2 }));
  assert.deepEqual(directions(waddah, signalRule('waddah')), [0, 1, 1, -1]);
});

test('üç etiket sırayla kayınca da, ekranın kenarında da üst üste gelmez', () => {
  const marks = [10, 12, 14].map((x) => ({ x, side: 1, width: 30 }));
  const rows = [{ x: 10, top: 50, bottom: 100 }, { x: 12, top: 50, bottom: 80 }, { x: 14, top: 50, bottom: 90 }];
  for (const height of [400, 150]) {
    const ys = placeMarks(marks, rows, { height }).map((mark) => mark.y).sort((a, b) => a - b);
    assert.ok(ys[1] - ys[0] >= 17 && ys[2] - ys[1] >= 17, String(ys));
    assert.ok(ys[2] <= height - 17);
  }
});
