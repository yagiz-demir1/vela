// G-2343: grafikte karşılaştırmanın hesapları.
import test from 'node:test';
import assert from 'node:assert';
import { changeSince, lineRatio, closesAt, roundTicks, startIndex } from '../../src/vela/web/static/js/chart-compare.js';

const DAY = 86400;

test('her mumda öteki sembolün o ana kadarki son kapanışı kullanılır, sonraki gün değil', () => {
  const candles = [{ time: 2 * DAY, close: 10 }, { time: 4 * DAY, close: 20 }];
  assert.deepEqual(closesAt([DAY, 2 * DAY, 3 * DAY, 4 * DAY], candles), [null, 10, 10, 20]);
});

test('çok eski kapanış taşınmaz', () => {
  assert.deepEqual(closesAt([10 * DAY, 11 * DAY], [{ time: 0, close: 5 }]), [5, null]);
  assert.deepEqual(closesAt([30 * DAY], [{ time: 0, close: 5 }], 40 * DAY), [5]);
});

test('başlangıç, iki fiyatın da bulunduğu ilk mumdur', () => {
  assert.equal(startIndex([1, 2, 3, 4], [null, null, 7, 8], 0), 2);
  assert.equal(startIndex([1, 2, 3, 4], [5, 6, 7, 8], 3), 3);
  assert.equal(startIndex([1, 2], [null, null], 0), -1);
});

test('değişim başlangıçtan hesaplanır; öncesinde ve veri yokken boş', () => {
  assert.equal(changeSince([10, 20, 25], 1, 2), 0.25);
  assert.equal(changeSince([10, 20, 25], 1, 0), null);
  assert.equal(changeSince([10, null], 0, 1), null);
  assert.equal(changeSince([10], -1, 0), null);
});

test('fiyat ölçeğinde yuvarlak değerler yazar', () => {
  assert.deepEqual(roundTicks(103, 148, 5), [110, 120, 130, 140]);
  assert.deepEqual(roundTicks(0.11, 0.32, 5), [0.15, 0.2, 0.25, 0.3]);
  assert.deepEqual(roundTicks(5, 5, 4), []);
});

test('geç başlayan sembolün çizgisi ana sembolün sıfırından ölçeklenir', () => {
  const ratio = lineRatio([100, 110, 120], [null, 10, 11], 0, 1);
  assert.ok(Math.abs(11 * ratio / 100 - 1.1) < 1e-12); // eksende +%10
});
