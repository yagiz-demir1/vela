import assert from 'node:assert/strict';
import test from 'node:test';

import { candidateLabel } from '../../src/vela/web/static/js/cross-test.js';

test('candidateLabel: parametre aramasının adayları ayarlarıyla ayırt edilir (G-1171)', () => {
  assert.equal(candidateLabel({ id: 3, name: 'Ortalama kesişimi', result: { params: { hizli: 20, yavas: 100 } } }),
    'Ortalama kesişimi (hizli = 20, yavas = 100)');
  assert.equal(candidateLabel({ id: 3, name: 'Ortalama kesişimi', result: { params: {} } }), 'Ortalama kesişimi');
  assert.equal(candidateLabel({ id: 7 }), 'Aday 7');
});
