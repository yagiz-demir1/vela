// G-203: Finansallar özet oranlarının dayanak notu.
import test from 'node:test';
import assert from 'node:assert';
import { median, sortPeers } from '../../src/vela/web/static/js/financial-peers.js';
import { basisNote, changePercent, inView, moneyNote } from '../../src/vela/web/static/js/financials-view.js';
import { state } from '../../src/vela/web/static/js/state.js';

test('yıllık: oranlar son yıldan, büyüme önceki yıla göre', () => {
  const note = basisNote({ kind: 'annual', from: '2024', to: '2024' }, 'annual');
  assert.ok(note.startsWith('Oranlar 2024 yılı verisinden; büyüme bir önceki yıla göre.'));
});

test('çeyreklik: son 4 çeyrek aralığı yazılır', () => {
  const note = basisNote({ kind: 'ttm', from: '2024 Ç4', to: '2025 Ç3' }, 'quarterly');
  assert.ok(note.startsWith('Oranlar son 4 çeyreğin toplamından (2024 Ç4 – 2025 Ç3)'));
  assert.ok(note.includes('geçen yılın aynı çeyreğine'));
});

test('dayanak yoksa neden yazılır', () => {
  assert.strictEqual(basisNote(null, 'quarterly'), 'Tablodan hesaplanan oranlar için art arda 4 çeyrek gerekir; bu kaynakta yok.');
  assert.strictEqual(basisNote(undefined, 'annual'), 'Tablodan hesaplanan oranlar için veri yok.');
});

test('para ayı notu sadece çevrilmiş tabloda yazılır', () => {
  assert.strictEqual(moneyNote(null), '');
  assert.ok(moneyNote('2026-09').startsWith('Bütün dönemler 09.2026 parasıyla'));
});

test('rakamı nominal, büyümesi arındırılmış tabloda ayrı not yazılır', () => {
  assert.ok(moneyNote(null, true).startsWith('Rakamlar açıklandığı gibi'));
});

test('G-1886: dolar seçiliyse dolar karşılığı, yoksa kendi parası gösterilir', () => {
  const data = { currency: 'TRY', income: [1], usd: { currency: 'USD', income: [2] } };
  assert.strictEqual(state.financialUsd, true); // varsayılan
  assert.strictEqual(inView(data).currency, 'USD');
  assert.strictEqual(inView({ ...data, usd: null }).currency, 'TRY');
  state.financialUsd = false;
  assert.strictEqual(inView(data), data);
  state.financialUsd = true;
});

test('değişim işaretiyle yazılır', () => {
  assert.deepStrictEqual([0.456, -0.042, null].map(changePercent), ['+%45,6', '-%4,2', '–']);
});

test('benzerler: boş değer iki yönde de sonda; piyasa değeri dolar karşılığıyla sıralanır', () => {
  const row = (symbol, pe, cap, usd) => ({ symbol, usd_stats: { market_cap: usd }, stats: { pe, market_cap: cap } });
  const rows = [row('A', null, 100, 9), row('B', 3, 5000, 1), row('C', 8, 7, 7)];
  const order = (...args) => sortPeers(rows, ...args).map((item) => item.symbol).join('');
  assert.strictEqual(order('pe', true), 'CBA');
  assert.strictEqual(order('pe', false), 'BCA');
  assert.strictEqual(order('market_cap', true), 'ACB');
  assert.strictEqual(median([4, null, 1, 2, 3]), 2.5);
  assert.strictEqual(median([null]), null);
});
