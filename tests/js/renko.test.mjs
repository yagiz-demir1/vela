// G-2354: Renko tuğlaları (renko.js, node --test).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { oncePerPeriod } from '../../src/vela/web/static/js/indicator-style.js';
import { brickSize, candlesSoFar, chartBars, onBricks, renkoBars } from '../../src/vela/web/static/js/renko.js';

const DAY = 86400;
const candles = (...closes) => closes.map((close, i) => ({ time: (i + 1) * DAY, open: close, high: close + 1, low: close - 1, close, volume: 100 }));
const steps = (bricks) => bricks.map((brick) => `${brick.open}>${brick.close}`);

test('tuğla yalnız fiyat tam bir boy ilerleyince çizilir; bir mum birden çok tuğla çıkarabilir', () => {
  const bricks = renkoBars(candles(10, 11, 11.9, 12, 16.5), 2);
  assert.deepEqual(steps(bricks), ['10>12', '12>14', '14>16']);
  assert.deepEqual(bricks.map((brick) => brick.time), [4 * DAY, 5 * DAY, 5 * DAY + 1]);
  assert.deepEqual(bricks.map((brick) => brick.volume), [400, 50, 50]);
});

test('dönüş için iki tuğla boyu gerekir ve tuğla son tuğlanın öteki ucundan başlar', () => {
  assert.deepEqual(steps(renkoBars(candles(10, 14, 12, 10.1), 2)), ['10>12', '12>14']);
  assert.deepEqual(steps(renkoBars(candles(10, 14, 10), 2)), ['10>12', '12>14', '12>10']);
});

test('geleceğe bakmaz: yeni mum gelince önceki tuğlalar aynı kalır', () => {
  const list = candles(...Array.from({ length: 200 }, (_, i) => 50 + 12 * Math.sin(i / 9) + (i % 5)));
  const all = renkoBars(list, 1.5);
  for (const count of [20, 77, 150]) {
    const before = renkoBars(list.slice(0, count), 1.5);
    assert.deepEqual(all.slice(0, before.length), before);
  }
  assert.ok(all.every((brick, i) => i === 0 || brick.time > all[i - 1].time));
});

test('tuğla boyu ATR kadardır ve yuvarlaktır; küçük fiyatta da çalışır', () => {
  assert.equal(brickSize(candles(...Array(20).fill(100))), 2);
  assert.ok([3, 5].includes(brickSize(candles(...Array(20).fill(100)), 2)));
  assert.equal(brickSize(candles(...Array(20).fill(100)), 0.5), 1);
  const small = Array(20).fill({ high: 0.00212, low: 0.00201, close: 0.0021 });
  assert.equal(brickSize(small), 0.0001);
  assert.equal(brickSize([]), 0);
  assert.equal(brickSize(candles(100, ...Array(14).fill(200))), 10); // 14 mumluk pencerenin ilk mumundaki boşluk da sayılır
});

test('kapanmamış son mum tuğla çıkarmaz; öteki türlerde mumlar aynen durur', () => {
  const now = Math.floor(Date.now() / 1000 / DAY) * DAY;
  const list = candles(10, 20, 30, 90);
  list.forEach((bar, i) => { bar.time = now - (3 - i) * DAY; });
  const { bars, brick } = chartBars(list, { type: 'renko', brick: 'orta' }, '1d');
  assert.ok(brick > 0 && Math.max(...bars.map((bar) => bar.close)) <= 30);
  assert.equal(chartBars(list, { type: 'mum' }, '1d').bars, list);
});

test('gösterge değeri tuğlayı oluşturan mumundur; olay yalnız ilk tuğlada, profil mumları son tuğlaya kadar', () => {
  const list = candles(10, 14, 14.5, 18);
  const bricks = renkoBars(list, 2);
  const rows = list.map((bar, i) => ({ time: bar.time, x: i }));
  assert.deepEqual(onBricks(rows, bricks).map((row) => row.x), [1, 1, 3, 3]);
  assert.deepEqual(onBricks(rows, bricks, true).map((row) => row.x), [1, undefined, 3, undefined]);
  const replay = { bars: bricks.slice(0, 2), allBars: bricks, candles: list, brick: 2 };
  assert.equal(candlesSoFar(replay).length, 2);
  assert.equal(candlesSoFar({ ...replay, allBars: null }).length, 4);
});

test('üst dilimin olayı, dönemin ilk mumu tuğla çıkarmasa da bir kez görünür', () => {
  const list = candles(10, 10, 10, 10.5, 14, 18);
  const rows = list.map((bar) => ({ time: bar.time, nr7: 1 }));
  const shown = oncePerPeriod(onBricks(rows, renkoBars(list, 2)), '1mo').filter((row) => row.nr7);
  assert.equal(shown.length, 1);
});
