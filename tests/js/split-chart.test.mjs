// G-2352: ikiye bölünmüş ekranın saf hesapları.
import test from 'node:test';
import assert from 'node:assert';
import { barAtTime, pastOnly } from '../../src/vela/web/static/js/split-times.js';

const DAY = 86400;
const MON = 1704067200; // 2024-01-01 pazartesi
const daily = [0, 1, 2, 3, 4, 7, 8, 9, 10, 11].map((d) => ({ time: MON + d * DAY }));
const weekly = [0, 7].map((d) => ({ time: MON + d * DAY }));

test('barAtTime: o anı içeren mum; ilk mumdan önce null', () => {
  assert.strictEqual(barAtTime(weekly, MON + 3 * DAY), weekly[0]);
  assert.strictEqual(barAtTime(weekly, MON + 9 * DAY), weekly[1]);
  assert.strictEqual(barAtTime(daily, weekly[1].time), daily[5]);
  assert.strictEqual(barAtTime(daily, MON - DAY), null);
  assert.strictEqual(barAtTime([], MON), null);
});

test('pastOnly: tekrar oynatırken bitmemiş hafta gizlenir', () => {
  assert.strictEqual(pastOnly(weekly, null), weekly); // tekrar yok
  assert.deepStrictEqual(pastOnly(weekly, MON + 3 * DAY), []); // hafta ortası: haftalık mum perşembeyi de içerir
  assert.deepStrictEqual(pastOnly(weekly, MON + 7 * DAY), [weekly[0]]); // sıradaki gizli mum pazartesi: hafta bitti
  assert.strictEqual(pastOnly(daily, MON + 3 * DAY).length, 3);
});
