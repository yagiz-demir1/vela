// G-2347: son mumdan sonraki tarihler.
import test from 'node:test';
import assert from 'node:assert';
import { futureTimes } from '../../src/vela/web/static/js/future-times.js';

const at = (text) => Date.parse(`${text}Z`) / 1000;
const text = (times) => times.map((time) => new Date(time * 1000).toISOString().slice(0, 16));

test('günlük mumda hafta sonu atlanır, kriptoda atlanmaz', () => {
  const stock = [at('2026-12-30T00:00'), at('2026-12-31T00:00'), at('2027-01-01T00:00')]; // cuma
  assert.deepEqual(text(futureTimes(stock, '1d', 2)), ['2027-01-04T00:00', '2027-01-05T00:00']);
  const coin = [at('2026-12-26T00:00'), at('2026-12-27T00:00'), at('2027-01-01T00:00')];
  assert.deepEqual(text(futureTimes(coin, '1d', 2)), ['2027-01-02T00:00', '2027-01-03T00:00']);
});

test('haftalık ve aylık mum kendi adımıyla ilerler', () => {
  assert.deepEqual(text(futureTimes([at('2026-12-28T00:00')], '1w', 2)), ['2027-01-04T00:00', '2027-01-11T00:00']);
  assert.deepEqual(text(futureTimes([at('2026-11-30T00:00')], '1mo', 2)), ['2026-12-31T00:00', '2027-01-31T00:00']);
});

test('saatlik mumda son bitmiş günün saatleri kullanılır, yarım gün tamamlanır', () => {
  const bars = ['2026-12-30T07:00', '2026-12-30T08:00', '2026-12-30T09:00', '2026-12-31T07:00'].map(at);
  assert.deepEqual(text(futureTimes(bars, '1h', 4)),
    ['2026-12-31T08:00', '2026-12-31T09:00', '2027-01-01T07:00', '2027-01-01T08:00']);
});

test('mum yoksa boş', () => assert.deepEqual(futureTimes([], '1d'), []));

test('yarım gün örnek alınmaz; yaz / kış saati değişince saatler kayar', () => {
  const day = (date, hours) => hours.map((hour) => at(`${date}T${String(hour).padStart(2, '0')}:30`));
  const short = [...day('2026-12-23', [14, 15, 16, 17]), ...day('2026-12-24', [14, 15]), ...day('2026-12-28', [14])];
  assert.deepEqual(text(futureTimes(short, '1h', 4)),
    ['2026-12-28T15:30', '2026-12-28T16:30', '2026-12-28T17:30', '2026-12-29T14:30']);
  const winter = [...day('2026-10-29', [13, 14, 15]), ...day('2026-10-30', [13, 14, 15]), ...day('2026-11-02', [14])];
  assert.deepEqual(text(futureTimes(winter, '1h', 3)), ['2026-11-02T15:30', '2026-11-02T16:30', '2026-11-03T14:30']);
});
