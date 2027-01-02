// G-2341, G-2342: göstergenin AL / SAT işaretleri ve boyanan alan.
import test from 'node:test';
import assert from 'node:assert';
import {
  directions, mayBeOpen, shadeLine, shadePoints, signalRule, toMarkers, turns,
} from '../../src/vela/web/static/js/indicator-signals.js';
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

test('işaret görünümü: kapanmamış son mum soluk ve soru işaretli, uzakta yazı yok', () => {
  const found = [{ index: 0, side: 1 }, { index: 1, side: -1 }];
  const [buy, sell] = toMarkers(found, [100, 200], { lastOpen: true });
  assert.deepEqual([buy.text, buy.position, buy.time, sell.text, sell.position], ['AL', 'belowBar', 100, 'SAT?', 'aboveBar']);
  assert.match(sell.color, /^rgba/);
  assert.equal(toMarkers(found, [100, 200], { withText: false })[0].text, undefined);
  assert.equal(toMarkers(found, [100, 200], { name: 'MOST' })[1].text, 'MOST SAT');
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
