// G-1608: olay türü tablosunun cümleleri (event-types.js). Python'daki tests/test_web_frontend.py çalıştırır.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chanceText, exampleNotes, verdict } from '../../src/vela/web/static/js/event-types.js';

const LUCK = { tests: 48, limit: 0.05, expected: 2.4, found: 2 };
const summary = (...spans) => Object.fromEntries(['d1', 'd5', 'd20'].map((key, i) => [key, { n: spans[i][0], chance: spans[i][1] }]));

test('şans olasılığı küçükse ondalıklı yazılır, hiç sıfır yazılmaz', () => {
  assert.deepEqual([0.7008, 0.0954, 0.0752, 0.0002, 1].map(chanceText), ['%70', '%9,5', '%7,5', '<%0,1', '%100']);
});

test('sonuç cümlesi örnek sayısına ve olasılığa göre', () => {
  assert.deepEqual(verdict(summary([0, null], [0, null], [0, null]), LUCK), ['Bu piyasada sayılabilen örnek yok.']);
  assert.deepEqual(verdict(summary([3, null], [3, null], [2, null]), LUCK), ['3 örnek var: genel bir sonuç için az.']);
  assert.deepEqual(verdict(summary([8, 0.05], [8, 0.4], [7, 0.9]), LUCK),
    ['8 örnek: sonrasındaki hareket şanstan ayırt edilmiyor.']);
  const [low, luck] = verdict(summary([7, 0.049], [7, 0.0454], [6, 0.7]), LUCK);
  assert.equal(low, '7 örnek: şans olasılığı şu sürede düşük: 1 gün, 1 hafta.');
  assert.equal(luck, "Bütün türlerde 48 hesap var; %5'in altında 2 tane, yalnız şansla beklenen 2,4.");
});

test('örneğin yanında ölçülen piyasa ve sayılmayan süre yazar', () => {
  const row = { symbol: 'GC=F', d1: 0.01, d5: 0.02, d20: 0.03, counted: ['d1', 'd5', 'd20'] };
  assert.deepEqual(exampleNotes(row, 'GC=F'), []);
  assert.deepEqual(exampleNotes({ ...row, symbol: 'CL=F' }, 'BZ=F'), ['WTI petrol']);
  assert.deepEqual(exampleNotes({ ...row, symbol: '^FTSE', counted: ['d1'] }, 'own'), ['FTSE 100', '1 hafta ve 1 ay hesaba katılmadı']);
  assert.deepEqual(exampleNotes({ ...row, counted: [] }, 'GC=F'), ['hesaba katılmadı']);
  assert.deepEqual(exampleNotes({ ...row, d5: null, d20: null, counted: [] }, 'GC=F'), ['hesaba katılmadı']);
  assert.deepEqual(exampleNotes({ ...row, d1: null, d5: null, d20: null, counted: [], symbol: null }, 'GC=F'), ['fiyat yok']);
});
