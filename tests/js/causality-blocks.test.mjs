// G-1791: Nedensellik bloklarının başlığı, türü ve kaynak satırı (causality-blocks.js). Python'daki tests/test_web_frontend.py çalıştırır.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chartLabel, counts, groupOf, matches, partName, sourceLine, titleOf, typeName, typeOf } from '../../src/vela/web/static/js/causality-blocks.js';

const US = { country: 'us', sector: { name: 'Gayrimenkul' } };
const SHARES = { market: 0, rate: 0, oil: 0, gold: 0, currency: 0, rest: 0, own: 0 };
const block = (fields) => ({ start: '2024-04-17', end: '2024-04-17', peak: '2024-04-17', move: -7, kind: 'company', cause: null, cause_move: null,
  sources: [], ...fields, shares: { ...SHARES, own: -6, ...fields.shares } });
const REPORT = { kind: 'earnings', date: '2024-04-17', url: '', eps_estimate: 1.2, eps_actual: 1.1 };
const filing = (code, title = '') => ({ kind: 'filing', date: '2024-04-17', code, title, url: 'https://www.sec.gov/x' });
const WORLD = { kind: 'world', id: 'us-election-2024', date: '2024-11-05' };
const RECORDS = new Map([['us-election-2024', { title: { tr: 'ABD seçimi: Trump yeniden' }, kind: 'election', country: 'US' }],
  ['iran-war-2026', { title: { tr: 'İran savaşı' }, kind: 'event' }]]);

test('şirkete özel bloğun başlığı şirketin kendi haberidir, yoksa yönü yazılır', () => {
  assert.equal(titleOf(block({ sources: [REPORT, filing('5.02')] }), US), 'Bilanço');
  assert.equal(titleOf(block({ sources: [filing('2.02')] }), US), 'Bilanço');
  assert.equal(titleOf(block({ sources: [filing('5.02')] }), US), 'Yönetici değişikliği');
  assert.equal(titleOf(block({ sources: [filing(null, 'Finansal Rapor')] }), US), 'Şirket duyurusu');
  assert.equal(titleOf(block({ sources: [WORLD] }), US), 'Şirkete özel düşüş');
  assert.equal(titleOf(block({ shares: { own: 6 } }), US), 'Şirkete özel yükseliş');
});

test('dışarıdan gelen bloğun başlığı nedeni, yoksa sektörü söyler; şirketin haberi başlığa geçmez', () => {
  const outside = (fields) => block({ kind: 'sector', sources: [REPORT], ...fields });
  assert.equal(titleOf(outside({ cause: 'rate', cause_move: 12 }), US), 'ABD faizi yükseldi');
  assert.equal(titleOf(outside({ cause: 'oil', cause_move: -5 }), US), 'Petrol düştü');
  assert.equal(titleOf(outside({ cause: 'currency', cause_move: 2 }), { ...US, country: 'tr' }), 'Dolar/TL yükseldi');
  assert.equal(titleOf(outside({ cause: 'currency', cause_move: 2 }), { ...US, country: 'jp' }), 'Yen zayıfladı');
  assert.equal(titleOf(outside({ shares: { market: 1, rest: -4 } }), US), 'Gayrimenkul sektörü düştü');
  assert.equal(titleOf(outside({ shares: { market: 3 } }), { country: 'us', sector: null }), 'Borsa yükseldi');
});

test('sektörün tersine giden hisse', () => {
  assert.equal(titleOf(block({ kind: 'against', shares: { market: 5, own: -3 } }), US), 'Sektörün gerisinde kaldı');
  assert.equal(titleOf(block({ kind: 'against', shares: { market: -5, own: 3 } }), US), 'Sektörden güçlü kaldı');
  assert.equal(titleOf(block({ kind: 'against', shares: { market: 5, own: -3 } }), { country: 'us', sector: null }), 'Borsanın gerisinde kaldı');
});

test('her blok tek türdedir; olay ve seçim ayrıca sayılır', () => {
  const list = [
    block({ move: -8, sources: [REPORT] }), block({ move: 4, sources: [filing('8.01')] }), block({ move: -6 }),
    block({ move: 2, sources: [{ kind: 'news', title: 'x', url: '' }] }), block({ move: 3, kind: 'sector', cause: 'rate', sources: [WORLD] }),
    block({ move: -5, kind: 'sector', sources: [] }), block({ move: 1, kind: 'against', sources: [] }),
  ];
  assert.deepEqual(list.map((one) => typeOf(one, US)), ['earnings', 'filing', 'unknown', 'news', 'rate', 'sector', 'against']);
  assert.deepEqual(['earnings', 'unknown', 'rate', 'against'].map(groupOf), ['company', 'company', 'outside', 'outside']);
  const found = counts(list, US);
  assert.deepEqual(found.get('sector'), { count: 1, median: 5 });
  assert.deepEqual(found.get('world'), { count: 1, median: 3 });
  assert.equal(found.has('gold'), false);
  assert.deepEqual(list.filter((one) => matches(one, 'world', US)), [list[4]]);
  assert.equal(list.filter((one) => matches(one, null, US)).length, 7);
  assert.equal(typeOf(block({ kind: 'sector' }), { country: 'us', sector: null }), 'market'); // sektörü yoksa dışarısı borsadır
  assert.deepEqual([US, { sector: null }].map((answer) => typeName('against', answer)), ['Sektörden ayrıştı', 'Borsadan ayrıştı']);
});

test('kaynak satırı başlığı tekrar etmez, kaynağın adını yazar', () => {
  assert.deepEqual(sourceLine(block({ sources: [REPORT, filing('5.02')] }), US, RECORDS), { text: 'Hisse başı kâr 1,10, beklenti 1,20', own: false, by: '', more: 1 });
  assert.deepEqual(sourceLine(block({ sources: [filing('5.02')] }), US, RECORDS), { text: 'Resmî bildirim', own: false, by: 'SEC', more: 0 });
  assert.deepEqual(sourceLine(block({ kind: 'sector', sources: [filing('5.02')] }), US, RECORDS), { text: 'Yönetici değişikliği', own: false, by: 'SEC', more: 0 });
  assert.deepEqual(sourceLine(block({ sources: [{ ...filing(null, 'Finansal Rapor'), url: 'https://www.kap.org.tr/1' }] }), { country: 'tr' }, RECORDS),
    { text: 'Finansal Rapor', own: true, by: 'KAP', more: 0 });
  assert.deepEqual(sourceLine(block({ sources: [WORLD] }), US, RECORDS), { text: 'ABD seçimi: Trump yeniden', own: true, by: '', more: 0 });
  assert.deepEqual(sourceLine(block({ sources: [{ kind: 'rate', bank: 'fed_faiz', points: -50, date: '2024-09-18' }] }), US, RECORDS),
    { text: 'Fed faizi -50 baz puan', own: false, by: '', more: 0 });
  assert.deepEqual(sourceLine(block({ sources: [{ kind: 'news', title: 'Chip deal', url: 'https://www.reuters.com/a' }] }), US, RECORDS),
    { text: 'Chip deal', own: true, by: 'reuters.com', more: 0 });
  assert.equal(sourceLine(block({}), US, RECORDS), null);
});

test('grafikteki ad: şirketin olayı, seçim, dünya olayı, faiz, bilanço sırasıyla; adı olmayan blok yalnız nokta', () => {
  const label = (...sources) => chartLabel(block({ sources }), RECORDS);
  assert.equal(label(filing('5.02'), WORLD).text, 'Yönetici değişikliği');
  assert.equal(label(REPORT, WORLD).text, 'ABD seçimi: Trump yeniden');
  assert.equal(label(REPORT).text, 'Bilanço');
  const ranks = [label(filing('5.02')), label(WORLD), label({ ...WORLD, id: 'iran-war-2026' }), label({ kind: 'rate', bank: 'fed_faiz', points: 25 }), label(REPORT)];
  assert.deepEqual(ranks.map((one) => one.rank), [...ranks.map((one) => one.rank)].sort((a, b) => b - a));
  assert.equal(new Set(ranks.map((one) => one.rank)).size, 5);
  assert.equal(label(filing('8.01')), null);
  assert.equal(label(), null);
});

test('payların adı', () => {
  assert.equal(partName('currency', 'tr'), 'Dolar/TL’den');
  assert.equal(partName('currency', 'jp'), 'Yenden');
  assert.deepEqual(['market', 'other', 'rest', 'own'].map((name) => partName(name, 'us')), ['Borsadan', 'Diğer nedenler', 'Sektörün kendisi', 'Şirkete özel']);
});
