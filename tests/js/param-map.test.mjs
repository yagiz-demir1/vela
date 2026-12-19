// G-844: param-map.js (node --test): Parametre aramanın sağlamlık haritası (eski Tarama sekmesinden taşındı).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { heatLevel, paramsText } from '../../src/vela/web/static/js/param-map.js';

test('heatLevel: hücrenin rengi en iyinin Sharpe\'ını koruma oranına göre (skorla aynı eşikler)', () => {
  assert.equal(heatLevel(null, 1), 'bos');
  assert.equal(heatLevel(-0.2, 1), 'h0');
  assert.equal(heatLevel(0, 1), 'h0');
  assert.equal(heatLevel(0.3, 1), 'h1');
  assert.equal(heatLevel(0.4, 1), 'h2');
  assert.equal(heatLevel(0.7, 1), 'h3');
  assert.equal(heatLevel(1, 1), 'h3');
  assert.equal(heatLevel(-0.1, -0.1), 'h0'); // en iyi bile kaybettiriyor
});

test('paramsText: adlar alfabetik, sıra fark etmez', () => {
  assert.equal(paramsText({ yavas: 50, hizli: 10 }), 'hizli=10, yavas=50');
  assert.equal(paramsText({ hizli: 10, yavas: 50 }), paramsText({ yavas: 50, hizli: 10 }));
});
