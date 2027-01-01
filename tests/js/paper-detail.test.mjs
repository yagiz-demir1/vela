// G-1150: takip ayrıntısındaki sayıların basamak sayısı.
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { positionDecimals, tradePriceDecimals } from '../../src/vela/web/static/js/paper-detail.js';

test('small prices keep enough decimals', () => {
  assert.equal(tradePriceDecimals(314.25), 2);
  assert.equal(tradePriceDecimals(1.0853), 4);
  assert.equal(tradePriceDecimals(0.00001234), 8);
});

test('mismatched positions are never written the same', () => {
  assert.equal(positionDecimals(1, 0), 2);
  assert.equal(positionDecimals(0.3333, 0.3341), 3);
  assert.equal(positionDecimals(0.33333, 0.33334), 5);
});
