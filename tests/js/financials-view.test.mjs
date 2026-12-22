// G-203: Finansallar özet oranlarının dayanak notu.
import test from 'node:test';
import assert from 'node:assert';
import { basisNote, moneyNote } from '../../src/vela/web/static/js/financials-view.js';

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
