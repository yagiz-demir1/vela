// 07.12: ekonomik takvim sayfasının yardımcıları (calendar.js). Python'daki tests/test_web_frontend.py çalıştırır.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  eventMoment, splitEvents, filterRows, periodText, valueText, direction,
} from '../../src/vela/web/static/js/calendar.js';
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

test('filterRows: ülke ve tür', () => {
  assert.deepEqual(filterRows(rows, 'US').map((row) => row.id), ['a', 'd']);
  assert.deepEqual(filterRows(rows, 'US', 'enflasyon').map((row) => row.id), ['d']);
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
});

test('direction: açıklanan önceki değere göre', () => {
  assert.equal(direction('36', '37'), 'asagi');
  assert.equal(direction('4', '3.75'), 'yukari');
  assert.equal(direction('2.5', '2.5'), '');
  assert.equal(direction('', '2.5'), '');
});
