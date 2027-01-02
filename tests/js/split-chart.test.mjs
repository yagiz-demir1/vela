// G-2352: ikiye bölünmüş ekranın saf hesapları.
import test from 'node:test';
import assert from 'node:assert';
import { barAtTime, pastOnly } from '../../src/vela/web/static/js/split-times.js';

const DAY = 86400;
const HOUR = 3600;
const MON = 1704067200; // 2024-01-01 pazartesi
const daily = [0, 1, 2, 3, 4, 7, 8, 9, 10, 11].map((d) => ({ time: MON + d * DAY }));
const weekly = [4, 11].map((d) => ({ time: MON + d * DAY })); // haftanın son işlem günü (cuma)
const hourly = [0, 1].flatMap((d) => [7, 8, 9].map((h) => ({ time: MON + d * DAY + h * HOUR })));

test('barAtTime: günlükten haftalığa aynı haftanın mumu', () => {
  assert.strictEqual(barAtTime(weekly, '1w', MON + 2 * DAY, '1d'), weekly[0]);
  assert.strictEqual(barAtTime(weekly, '1w', MON + 4 * DAY, '1d'), weekly[0]);
  assert.strictEqual(barAtTime(weekly, '1w', MON + 7 * DAY, '1d'), weekly[1]);
  assert.strictEqual(barAtTime(weekly, '1w', MON + 14 * DAY, '1d'), null); // son mumun haftasından sonra
  assert.strictEqual(barAtTime(weekly, '1w', MON - 9 * DAY, '1d'), null); // çok önce
});

test('barAtTime: haftalıktan günlüğe cuma; günlükten saatliğe o günün ilk saati; saatlikten günlüğe o gün', () => {
  assert.strictEqual(barAtTime(daily, '1d', weekly[0].time, '1w'), daily[4]);
  assert.strictEqual(barAtTime(hourly, '1h', MON + DAY, '1d'), hourly[3]);
  assert.strictEqual(barAtTime(daily, '1d', MON + DAY + 8 * HOUR, '1h'), daily[1]);
  assert.strictEqual(barAtTime(hourly, '1h', MON + 8 * HOUR + 60, '2h'), hourly[1]);
  assert.strictEqual(barAtTime(daily, '1d', MON - DAY, '1d'), null);
  assert.strictEqual(barAtTime([], '1d', MON, '1d'), null);
});

test('pastOnly: tekrar oynatırken bitmemiş dönem gizlenir', () => {
  const cut = (last, next, timeframe) => ({ last, next, timeframe });
  assert.strictEqual(pastOnly(weekly, '1w', null), weekly);
  assert.deepStrictEqual(pastOnly(weekly, '1w', cut(MON + 3 * DAY, MON + 4 * DAY, '1d')), []); // perşembe: hafta bitmedi
  assert.deepStrictEqual(pastOnly(weekly, '1w', cut(MON + 4 * DAY, MON + 7 * DAY, '1d')), [weekly[0]]); // cuma
  assert.strictEqual(pastOnly(daily, '1d', cut(weekly[0].time, weekly[1].time, '1w')).length, 5); // sonraki hafta görünmez
  assert.strictEqual(pastOnly(hourly, '1h', cut(MON, MON + DAY, '1d')).length, 3); // o günün bütün saatleri
  assert.deepStrictEqual(pastOnly(daily, '1d', cut(hourly[3].time, hourly[4].time, '1h')), [daily[0]]); // gün sürüyor
  assert.strictEqual(pastOnly(hourly, '1h', cut(hourly[1].time, hourly[2].time, '1h')).length, 2);
});

test('barAtTime: dönem takvimden bulunur, mumun tarihi sorulan günden önce de olabilir', () => {
  assert.strictEqual(barAtTime(weekly, '1w', MON + 5 * DAY, '1d'), weekly[0]); // cumartesi işlem gören kripto
  const utc = (month, day) => Date.UTC(2024, month - 1, day) / 1000;
  const monthly = [{ time: utc(1, 30) }, { time: utc(2, 29) }];
  assert.strictEqual(barAtTime(monthly, '1mo', utc(1, 31), '1d'), monthly[0]);
});

test('pastOnly: ana mum bittikten sonraki fiyatlar, sonraki mum günler sonra olsa da görünmez', () => {
  const friday = MON + 4 * DAY;
  const cut = { last: friday + 15 * HOUR, next: MON + 7 * DAY + 7 * HOUR, timeframe: '1h' };
  const other = [14, 15, 16, 17].map((h) => ({ time: friday + h * HOUR }));
  assert.deepStrictEqual(pastOnly(other, '1h', cut), other.slice(0, 2));
  assert.strictEqual(pastOnly(daily, '1d', cut).length, 4); // cuma günü öteki borsada sürüyor olabilir
});
