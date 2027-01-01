import assert from 'node:assert/strict';
import test from 'node:test';

import {
  addList, dropRecord, listError, nextSort, originOf, originRow, placeRecord, readLists, recordKey, removeList, renameList, sortHistory,
} from '../../src/vela/web/static/js/history-lists.js';

const row = (id, created, total, extra = {}) => ({
  id, created_at: created, kind: 'tek', strategy: `S${id}`, target: 'X', period: 'gelistirme',
  metrics: { total_return: total, sharpe: 0.5, trades: 10 }, benchmark: { total_return: 1, sharpe: 0.4 }, ...extra,
});
const rows = [row(1, '2026-12-23T08:41:00Z', 84.668), row(2, '2026-12-22T09:00:00Z', 106.483),
  row(3, '2026-01-30T09:00:00Z', null), row(4, '2025-12-31T09:00:00Z', -0.2)];
const ids = (list) => list.map((item) => item.id);

test('sortHistory: getiri sayı olarak sıralanır, boş değer iki yönde de sonda (G-1260)', () => {
  assert.deepEqual(ids(sortHistory(rows, { key: 'getiri', descending: true })), [2, 1, 4, 3]);
  assert.deepEqual(ids(sortHistory(rows, { key: 'getiri', descending: false })), [4, 1, 2, 3]);
});

test('sortHistory: tarih yazıya değil güne göre; sıralama yoksa geliş sırası', () => {
  assert.deepEqual(ids(sortHistory(rows, { key: 'tarih', descending: false })), [4, 3, 2, 1]);
  assert.deepEqual(ids(sortHistory(rows, null)), [1, 2, 3, 4]);
});

test('nextSort: sayı önce azalan, yazı önce A→Z, üçüncü basış özgün sıra', () => {
  const first = nextSort(null, 'sharpe');
  assert.deepEqual(first, { key: 'sharpe', descending: true });
  const second = nextSort(first, 'sharpe');
  assert.deepEqual(second, { key: 'sharpe', descending: false });
  assert.equal(nextSort(second, 'sharpe'), null);
  assert.deepEqual(nextSort(first, 'strateji'), { key: 'strateji', descending: false });
});

test('recordKey: parametre araması oturumuyla tanınır (en iyi ayar değişse de)', () => {
  assert.equal(recordKey(rows[0]), '1');
  assert.equal(recordKey({ id: 'atolye-7', kind: 'atolye', session_id: 3 }), 'atolye-7');
  assert.equal(recordKey({ id: 'atolye-7', kind: 'parametre', session_id: 3 }), 'arama-3');
});

test('listeler: kur, ekle, çıkar, adlandır, sil; "Favoriler" hep vardır', () => {
  let lists = readLists(null);
  assert.deepEqual(lists, [{ name: '', items: [] }]);
  assert.deepEqual(readLists('{bozuk'), lists);
  assert.deepEqual(readLists('[{"name":"A","items":["1","1",5]},{"x":1}]'), [{ name: '', items: [] }, { name: 'A', items: ['1'] }]);
  lists = addList(lists, 'DAX adayları');
  lists = placeRecord(placeRecord(lists, 'DAX adayları', '1', true), '', '1', true);
  assert.deepEqual(lists, [{ name: '', items: ['1'] }, { name: 'DAX adayları', items: ['1'] }]);
  assert.deepEqual(placeRecord(lists, '', '1', true), lists); // zaten içindeyse çıkmaz (G-1554)
  assert.deepEqual(addList(lists, 'DAX adayları'), lists);
  assert.deepEqual(placeRecord(lists, '', '1', false)[0].items, []);
  assert.deepEqual(dropRecord(lists, '1').map((list) => list.items), [[], []]);
  assert.deepEqual(renameList(lists, 'DAX adayları', 'DAX')[1], { name: 'DAX', items: ['1'] });
  assert.deepEqual(removeList(lists, 'DAX adayları'), [{ name: '', items: ['1'] }]);
  assert.deepEqual(removeList(lists, ''), lists);
});

test('listError: boş ve aynı ad kabul edilmez', () => {
  const lists = addList(readLists(null), 'DAX');
  assert.ok(listError(' ', lists) && listError('DAX', lists) && listError('Favoriler', lists));
  assert.equal(listError('NASDAQ', lists), null);
});

test('originOf: aramadan gönderilen testin kaynağında ayar da durur, satırı aynı kalır (G-1264)', () => {
  const search = { kind: 'parametre', id: 'atolye-45', session_id: 3, candidate_id: 45 };
  assert.equal(originOf(search), 'arama-3.45');
  assert.equal(originRow(originOf(search)), recordKey(search));
  assert.equal(originRow(originOf({ kind: 'tek', id: 12 })), '12');
  assert.equal(originRow(null), null);
});

test('sortHistory: işlemi olmayan kaydın Sharpe oranı iki yönde de sonda (G-1498)', () => {
  const list = [row(5, '2026-12-01T09:00:00Z', 0.02, { metrics: { total_return: 0.02, sharpe: 8.28, trades: 0 } }),
    row(6, '2026-12-01T09:00:00Z', 0.1), row(7, '2026-12-01T09:00:00Z', 0.2, { metrics: { total_return: 0.2, sharpe: 1.1, trades: 4 } })];
  assert.deepEqual(ids(sortHistory(list, { key: 'sharpe', descending: true })), [7, 6, 5]);
  assert.deepEqual(ids(sortHistory(list, { key: 'sharpe', descending: false })), [6, 7, 5]);
});
