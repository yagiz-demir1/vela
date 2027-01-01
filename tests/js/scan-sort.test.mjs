import assert from 'node:assert/strict';
import test from 'node:test';

import { sortScanResults } from '../../src/vela/web/static/js/scan-sort.js';

const rows = [
  { symbol: 'B', rsi14: 55.2, puan: 40 }, { symbol: 'A', rsi14: null, puan: 61 }, { symbol: 'C', rsi14: 31.0, puan: 40 },
];

test('sortScanResults: sayı sütunu iki yönde, boş değer hep sonda (G-1173)', () => {
  assert.deepEqual(sortScanResults(rows, 'rsi14').map((r) => r.symbol), ['C', 'B', 'A']);
  assert.deepEqual(sortScanResults(rows, 'rsi14', true).map((r) => r.symbol), ['B', 'C', 'A']);
});

test('sortScanResults: metin sütunu ve eşitlerde geliş sırası', () => {
  assert.deepEqual(sortScanResults(rows, 'symbol').map((r) => r.symbol), ['A', 'B', 'C']);
  assert.deepEqual(sortScanResults(rows, 'puan', true).map((r) => r.symbol), ['A', 'B', 'C']);
  assert.equal(rows[0].symbol, 'B'); // girdi değişmez
  assert.deepEqual(sortScanResults(rows, (row) => row.puan).map((r) => r.symbol), ['B', 'C', 'A']); // değeri okuyan işlev
});
