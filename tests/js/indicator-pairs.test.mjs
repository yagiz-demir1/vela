// G-2356: hazır ikililer.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { INDICATOR_PAIRS, pairParts } from '../../src/vela/web/static/js/indicator-pairs.js';

test('her ikili iki göstergedir ve adı bir kez geçer', () => {
  assert.ok(INDICATOR_PAIRS.length >= 15);
  assert.equal(new Set(INDICATOR_PAIRS.map(([title]) => title)).size, INDICATOR_PAIRS.length);
  for (const [title, purpose, items] of INDICATOR_PAIRS) {
    assert.ok(purpose, title);
    assert.equal(items.length, 2, title);
  }
});

test('grafikteki gösterge başka ayarla da olsa ikinci kez eklenmez', () => {
  const own = { name: 'rsi', params: { window: 21 } };
  assert.deepEqual(pairParts([['rsi'], ['macd']], [own]), { missing: [['macd']], hidden: [] });
});

test('sabit ayarlı parça başka ayarla karşılanmaz; gizli olan ayrıca döner', () => {
  const items = [['sma', { window: 50 }], ['sma', { window: 200 }]];
  const hidden = { name: 'sma', params: { window: 200 }, hidden: true };
  assert.deepEqual(pairParts(items, [{ name: 'sma', params: { window: 20 } }, hidden]),
    { missing: [items[0]], hidden: [hidden] });
});
