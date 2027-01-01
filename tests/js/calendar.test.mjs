// 07.12: ekonomik takvim sayfasının yardımcıları (calendar.js). Python'daki tests/test_web_frontend.py çalıştırır.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  eventMoment, splitEvents, filterRows, periodText, valueText, direction, dayKey, monthShape, nextOccurrences, shiftMonth,
} from '../../src/vela/web/static/js/calendar.js';
import { chartScale, linePath } from '../../src/vela/web/static/js/calendar-chart.js';
import { setClockSettings } from '../../src/vela/web/static/js/clock.js';

const rows = [
  { id: 'a', event: 'fed_faiz', country: 'US', category: 'faiz', date: '2026-12-09', time_utc: '19:00' },
  { id: 'b', event: 'tcmb_faiz', country: 'TR', category: 'faiz', date: '2026-10-22', time_utc: '11:00' },
  { id: 'c', event: 'boj_faiz', country: 'JP', category: 'faiz', date: '2026-12-07', time_utc: '' },
  { id: 'd', event: 'us_tufe', country: 'US', category: 'enflasyon', date: '2026-12-10', time_utc: '13:30' },
];

test('eventMoment: saat yoksa günün sonu', () => {
  assert.equal(eventMoment(rows[0]).toISOString(), '2026-12-09T19:00:00.000Z');
  assert.equal(eventMoment(rows[2]).toISOString(), '2026-12-07T23:59:59.000Z');
});

test('splitEvents: saatsiz olay görünen gününün sonunda, ertesi günün saatli olayından önce (G-1499)', () => {
  setClockSettings({ zone: 'Europe/Berlin' });
  const { upcoming } = splitEvents([
    { id: 'tufe', date: '2027-03-18', time_utc: '23:30' }, // Frankfurt'ta 19.03 00:30
    { id: 'boj', date: '2027-03-18', time_utc: '' },
  ], new Date('2026-12-24T12:00:00Z'));
  setClockSettings({ zone: '' });
  assert.deepEqual(upcoming.map((row) => row.id), ['boj', 'tufe']);
});

test('splitEvents: yaklaşan eskiden yeniye, geçmiş yeniden eskiye', () => {
  const { upcoming, past } = splitEvents(rows, new Date('2026-12-07T12:00:00Z'));
  assert.deepEqual(upcoming.map((row) => row.id), ['c', 'a', 'd']); // saati olmayan bugünkü olay henüz geçmedi
  assert.deepEqual(past.map((row) => row.id), ['b']);
});

test('filterRows: tür (ülke süzgeci G-1833 ile kalktı)', () => {
  assert.deepEqual(filterRows(rows, 'faiz').map((row) => row.id), ['a', 'b', 'c']);
  assert.deepEqual(filterRows(rows, 'enflasyon').map((row) => row.id), ['d']);
  assert.equal(filterRows(rows).length, 4);
});

test('periodText ve valueText', () => {
  assert.deepEqual(Array.from({ length: 12 }, (_, i) => periodText(`2026-${String(i + 1).padStart(2, '0')}`).split(' ')[0]),
    ['Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', 'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara']);
  assert.equal(periodText('2026-11'), 'Kas 2026');
  assert.equal(periodText(''), '');
  assert.equal(valueText('3.875', '%'), '%3,875');
  assert.equal(valueText('-6', 'bin kişi'), '-6 bin');
  assert.equal(valueText('144', 'bin kişi'), '+144 bin');
  assert.equal(valueText('', '%'), '');
  assert.equal(valueText('4.125', '%', 'fed_faiz'), '%4–4,25'); // dosyada aralığın ortası durur
});

test('direction: açıklanan önceki değere göre', () => {
  assert.equal(direction('36', '37'), 'asagi');
  assert.equal(direction('4', '3.75'), 'yukari');
  assert.equal(direction('2.5', '2.5'), '');
  assert.equal(direction('', '2.5'), '');
});

test('dayKey: gün Ayarlar → Saat diliminde', () => {
  setClockSettings({ zone: 'Asia/Tokyo' });
  const day = dayKey(new Date('2026-12-17T23:30:00Z'));
  setClockSettings({ zone: '' });
  assert.equal(day, '2026-12-18');
});

test('nextOccurrences: "önceki" yalnız her olayın ilk yaklaşan satırında', () => {
  const ids = nextOccurrences([{ id: '1', event: 'fed_faiz' }, { id: '2', event: 'us_tufe' }, { id: '3', event: 'fed_faiz' }]);
  assert.deepEqual([...ids], ['1', '2']);
});

test('ay görünümü pazartesi başlar, yıl sınırını geçer', () => {
  assert.deepEqual(monthShape('2026-12'), { blanks: 1, days: 31 }); // 01.12.2026 salı
  assert.deepEqual(monthShape('2027-02'), { blanks: 0, days: 28 }); // 01.02.2027 pazartesi
  assert.equal(shiftMonth('2026-12', 1), '2027-01');
  assert.equal(shiftMonth('2027-01', -1), '2026-12');
});

test('geçmiş çizimi: faizde basamak, tek noktada bölme hatası yok, çubukta sıfır içeride', () => {
  const points = [{ at: 0, value: 1 }, { at: 100, value: 2 }];
  const scale = chartScale(points, 180);
  assert.equal(scale.x(0), 10);
  assert.equal(scale.x(100), 110);
  assert.ok(scale.y(2) < scale.y(1));
  assert.match(linePath(points, scale, true), /^M10\.0 [\d.]+H110\.0V[\d.]+$/);
  assert.match(linePath(points, scale, false), /^M10\.0 [\d.]+L110\.0 [\d.]+$/);
  assert.ok(Number.isFinite(chartScale([{ at: 5, value: 3 }], 180).y(3)));
  assert.ok(chartScale([{ at: 0, value: 50 }, { at: 1, value: 60 }], 180, true).y(0) < 170);
});
