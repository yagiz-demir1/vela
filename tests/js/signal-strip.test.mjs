// G-2348: AL / SAT şeridinin aralıkları.
import test from 'node:test';
import assert from 'node:assert';
import { signalRuns, stripMargin } from '../../src/vela/web/static/js/signal-strip.js';

test('aynı yön tek aralıktır, değeri olmayan mum aralığı keser', () => {
  assert.deepEqual(signalRuns([0, 1, 1, -1, 0, -1], { rule: 'yon' }),
    [{ from: 1, to: 2, side: 1 }, { from: 3, to: 3, side: -1 }, { from: 5, to: 5, side: -1 }]);
});

test('bölge kuralında yön sonraki dönüşe kadar sürer', () => {
  assert.deepEqual(signalRuns([0, 1, 0, 0, -1, 0], { rule: 'bolge' }), [{ from: 1, to: 3, side: 1 }, { from: 4, to: 5, side: -1 }]);
});

test('şerit yokken boşluk aynı kalır', () => {
  assert.equal(stripMargin(0, 600), 0.22);
  assert.ok(stripMargin(2, 600) > 0.28 && stripMargin(40, 600) === 0.7);
  const top = 0.815 * 200 - 4 * 18; // alçak bölmede 4 satırın üstü: mumlar oraya inmez
  assert.ok(200 * (1 - stripMargin(4, 200)) <= top);
});
