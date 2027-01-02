// G-2324: Uzun Vade → Şirketler.
import test from 'node:test';
import assert from 'node:assert';
import { readable } from '../../src/vela/web/static/js/companies.js';

test('özkaynak eksiyse ona bölünen oranlar yazılmaz', () => {
  const shown = readable({ debt_to_equity: -3, roe: 0.4, pb: -12, pe: 9 }); // zarar ÷ eksi özkaynak artı çıkar
  assert.deepStrictEqual([shown.debt_to_equity, shown.roe, shown.pb, shown.pe, shown.eksi], [null, null, null, 9, true]);
});

test('özkaynak artıysa ya da borç bilinmiyorsa oranlar olduğu gibi kalır', () => {
  for (const found of [{ debt_to_equity: 0.5, roe: -0.1, pb: 2 }, { debt_to_equity: null, roe: 0.1, pb: 2 }]) assert.strictEqual(readable(found), found);
});
