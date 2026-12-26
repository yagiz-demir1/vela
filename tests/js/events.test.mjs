// 07.12: grafikteki temettü, bölünme ve bilanço işaretleri (events.js, node --test).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { eventTime, placeEvents, badgeOf, detailLines } from '../../src/vela/web/static/js/events.js';

const day = (text) => Date.UTC(...text.split('-').map((v, i) => (i === 1 ? Number(v) - 1 : Number(v)))) / 1000;
const bars = ['2024-05-08', '2024-05-09', '2024-05-10', '2024-05-13'].map((d) => ({ time: day(d) }));

test('eventTime: gün → UTC gece yarısı (mumlarla aynı çeviri)', () => {
  assert.equal(eventTime('2024-05-10'), day('2024-05-10'));
});

test('placeEvents: olay kendi gününün mumuna, tatildeyse sonraki mumun üstüne düşer', () => {
  const events = [
    { date: '2024-05-09', type: 'temettu' },
    { date: '2024-05-11', type: 'bilanco' }, // cumartesi → pazartesi
  ];
  const groups = placeEvents(events, bars);
  assert.deepEqual(groups.map((g) => [g.time, g.events.map((e) => e.type)]), [
    [day('2024-05-09'), ['temettu']],
    [day('2024-05-13'), ['bilanco']],
  ]);
});

test('placeEvents: aynı mumdaki olaylar tek grupta; aralık dışındakiler atlanır', () => {
  const events = [
    { date: '2020-01-01', type: 'temettu' },
    { date: '2024-05-10', type: 'bilanco' },
    { date: '2024-05-10', type: 'temettu' },
    { date: '2030-01-01', type: 'bolunme' },
  ];
  const groups = placeEvents(events, bars);
  assert.equal(groups.length, 1);
  assert.deepEqual(groups[0].events.map((e) => e.type), ['bilanco', 'temettu']);
});

test('placeEvents: haftalık mumun tarihi haftanın son günü; hafta içindeki olay o muma düşer', () => {
  const weekly = [{ time: day('2024-05-03') }, { time: day('2024-05-10') }];
  const groups = placeEvents([{ date: '2024-05-07', type: 'temettu' }], weekly);
  assert.equal(groups[0].time, day('2024-05-10'));
});

test('placeEvents: saatlik mumlarda günün ilk mumu', () => {
  const hourly = [day('2024-05-09') + 7 * 3600, day('2024-05-10') + 7 * 3600, day('2024-05-10') + 8 * 3600]
    .map((time) => ({ time }));
  const groups = placeEvents([{ date: '2024-05-10', type: 'temettu' }], hourly);
  assert.equal(groups[0].time, day('2024-05-10') + 7 * 3600);
});

test('placeEvents: boş veri', () => {
  assert.deepEqual(placeEvents([], bars), []);
  assert.deepEqual(placeEvents([{ date: '2024-05-10', type: 'temettu' }], []), []);
});

test('badgeOf: harf ve renk; bilançoda beklentiyi aşan yeşil, altında kalan kırmızı', () => {
  assert.equal(badgeOf({ type: 'temettu' }).letter, 'T');
  assert.equal(badgeOf({ type: 'bolunme' }).letter, '÷');
  assert.equal(badgeOf({ type: 'bilanco' }).letter, 'B');
  assert.equal(badgeOf({ type: 'bilanco', eps_actual: 1.3, eps_estimate: 1.2 }).tone, 'yukari');
  assert.equal(badgeOf({ type: 'bilanco', eps_actual: 1.0, eps_estimate: 1.2 }).tone, 'asagi');
  assert.equal(badgeOf({ type: 'bilanco', eps_actual: 1.0, eps_estimate: null }).tone, '');
});

test('detailLines: temettü tutarı, para birimi ve verim', () => {
  const lines = detailLines({ date: '2024-05-10', type: 'temettu', amount: 0.5, yield_pct: 0.5 }, 'USD');
  assert.equal(lines.title, 'Temettü · 10.05.2024');
  assert.deepEqual(lines.rows, [['Hisse başı', '0,50 USD'], ['Verim', '%0,5']]);
  const small = detailLines({ date: '2024-05-10', type: 'temettu', amount: 0.0123, yield_pct: null }, 'USD');
  assert.deepEqual(small.rows, [['Hisse başı', '0,0123 USD'], ['Verim', '–']]);
  const suspect = detailLines({ date: '2003-04-11', type: 'temettu', amount: 8555.4, yield_pct: null, suspect: true }, 'TRY');
  assert.deepEqual(suspect.rows.at(-1), ['Not', 'Kaynak verisi şüpheli']);
});

test('detailLines: bölünme oranı ve anlamı', () => {
  const lines = detailLines({ date: '2024-06-10', type: 'bolunme', ratio: 2, text: '2:1' }, 'USD');
  assert.equal(lines.title, 'Bölünme · 10.06.2024');
  assert.deepEqual(lines.rows, [['Oran', '2:1'], ['Anlamı', '1 hisse → 2 hisse']]);
  const reverse = detailLines({ date: '2024-06-10', type: 'bolunme', ratio: 0.1, text: '1:10' }, 'USD');
  assert.deepEqual(reverse.rows[1], ['Anlamı', '10 hisse → 1 hisse']);
  const bonus = detailLines({ date: '2024-06-10', type: 'bolunme', ratio: 1.5, text: '3:2' }, 'TRY');
  assert.deepEqual(bonus.rows[1], ['Anlamı', '2 hisse → 3 hisse']);
});

test('detailLines: bilanço; eksik değer "–"', () => {
  const lines = detailLines({
    date: '2024-05-02', type: 'bilanco', eps_actual: 1.3, eps_estimate: 1.2, surprise_pct: 8.33,
  }, 'USD');
  assert.equal(lines.title, 'Bilanço · 02.05.2024');
  assert.deepEqual(lines.rows, [['Hisse başı kâr', '1,30'], ['Beklenti', '1,20'], ['Sürpriz', '+%8,3']]);
  const empty = detailLines({ date: '2024-05-02', type: 'bilanco', eps_actual: null, eps_estimate: null, surprise_pct: null }, 'USD');
  assert.deepEqual(empty.rows, [['Hisse başı kâr', '–'], ['Beklenti', '–'], ['Sürpriz', '–']]);
});

const world = { type: 'dunya', id: 'x', kind: 'event', date: '2008-09-15', title: { tr: 'Finans krizi', en: 'Financial crisis' },
  text: { tr: 'Banka battı.', en: 'A bank failed.' } };

test('badgeOf: dünya olayı "!"; seçim ayrı renkte', () => {
  assert.deepEqual(badgeOf(world), { letter: '!', tone: '' });
  assert.deepEqual(badgeOf({ ...world, kind: 'election' }), { letter: '!', tone: 'secim' });
});

test('detailLines: dünya olayının adı, tarihi ve kısa açıklaması seçili dilde', () => {
  assert.deepEqual(detailLines(world, null, 'tr'), { title: 'Finans krizi · 15.09.2008', text: 'Banka battı.', rows: [] });
  assert.deepEqual(detailLines(world, null, 'en'), { title: 'Financial crisis · 15.09.2008', text: 'A bank failed.', rows: [] });
});
