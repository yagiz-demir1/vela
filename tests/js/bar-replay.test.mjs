// G-2351: mum mum tekrar oynatma (saf hesap).
import test from 'node:test';
import assert from 'node:assert';
import { clampCount, nextSpeed, keepInView, SPEEDS } from '../../src/vela/web/static/js/replay-steps.js';

test('clampCount: en az iki mum görünür, son mumu geçmez', () => {
  assert.strictEqual(clampCount(0, 100), 2);
  assert.strictEqual(clampCount(50, 100), 50);
  assert.strictEqual(clampCount(140, 100), 100);
  assert.strictEqual(clampCount(5, 1), 1); // tek mumlu sembol
});

test('nextSpeed: hızlar sırayla döner', () => {
  assert.strictEqual(nextSpeed(SPEEDS[0]), SPEEDS[1]);
  assert.strictEqual(nextSpeed(SPEEDS.at(-1)), SPEEDS[0]);
});

test('keepInView: son görünen mum sağ kenara yaklaşınca aralık aynı genişlikte kayar', () => {
  assert.strictEqual(keepInView({ from: 0, to: 100 }, 60), null); // ekranda: dokunulmaz
  assert.deepStrictEqual(keepInView({ from: 0, to: 100 }, 99), { from: 4, to: 104 });
  assert.deepStrictEqual(keepInView({ from: 50, to: 150 }, 20), { from: 15, to: 115 }); // solda kaldı
});

test('keepInView: çok yakınlaşınca son mum ekranda kalır', () => {
  const range = keepInView({ from: 0, to: 4 }, 4);
  assert.ok(range.from < 4 && range.to > 4 && range.to - range.from === 4);
  assert.strictEqual(keepInView({ from: 0, to: 4 }, 3), null);
});

test('keepInView: son mumun sağındaki hacim profiline yer kalır, aralığın genişliği değişmez', () => {
  assert.deepStrictEqual(keepInView({ from: 0, to: 100 }, 90, 20), { from: 10, to: 110 });
  assert.strictEqual(keepInView({ from: 0, to: 100 }, 60, 20), null);
});
