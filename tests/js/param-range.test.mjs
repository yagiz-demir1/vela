// Parametre aramanın önerdiği aralık (param-range.js). Python'daki tests/test_web_frontend.py çalıştırır.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { defaultRange, valueCount } from '../../src/vela/web/static/js/param-range.js';

test('defaultRange: koddaki değer önerilen değerlerden biridir (G-1498)', () => {
  for (const value of [1, 2, 3, 5, 7, 14, 20, 50, 200, 0.02, 0.5, 1.5, 2.5, -30, -0.4]) {
    const { start, stop, step } = defaultRange(value);
    const values = Array.from({ length: valueCount(start, stop, step) }, (_, i) => start + i * step);
    assert.ok(values.some((item) => Math.abs(item - value) < 1e-9), `${value}: ${values}`);
    assert.ok(values.length >= 3 && values.length <= 5, `${value}: ${values}`);
    if (value > 0) assert.ok(start > 0, `${value}: ${start}`);
  }
  assert.deepEqual(defaultRange(50), { start: 24, stop: 76, step: 13 });
  assert.equal(valueCount(defaultRange(0).start, defaultRange(0).stop, defaultRange(0).step), 1);
});
