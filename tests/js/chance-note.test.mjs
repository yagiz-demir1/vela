// G-960: test ekranlarının ortak şans satırı.
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { chanceNote } from '../../src/vela/web/static/js/chance-note.js';

test('probability, number of trials and the limit are in one line', () => {
  assert.equal(chanceNote({ p: 0.123, edge: 0.02, trials: 45 }, []).text,
    'Şansla çıkma olasılığı %12,3 (45 deneme hesaba katıldı; en çok %5,0 olmalı)');
});

test('above the limit is a warning, at the limit is not', () => {
  assert.equal(chanceNote({ p: 0.051, trials: 2 }).warning, true);
  assert.equal(chanceNote({ p: 0.05, trials: 2 }).warning, false);
});

test('unmeasured test says why', () => {
  assert.match(chanceNote({ p: null, edge: null, trials: 3 }).text, /^Şans testi yapılamadı/);
});

test('no line for final and hourly tests or for code that looks ahead', () => {
  assert.equal(chanceNote(null), null);
  assert.equal(chanceNote(undefined), null);
  assert.equal(chanceNote({ p: 0.01, trials: 2 }, ['2020-01-01']), null);
  assert.equal(chanceNote({ p: 0.01, trials: 2 }, true), null);
});
