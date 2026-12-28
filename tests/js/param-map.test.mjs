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

test('G-2113: hiçbir ayar al-tut\'u geçmediyse skor "sağlam" diye övülmez', async () => {
  const { scoreText } = await import('../../src/vela/web/static/js/param-map.js');
  assert.equal(scoreText('sağlam', { beat: 0 }), "ayarlar benziyor ama hiçbiri al-tut'u geçmedi");
  assert.equal(scoreText('sağlam', { beat: 3 }), 'sağlam, 100 üzerinden');
  assert.equal(scoreText('kırılgan', null), 'kırılgan, 100 üzerinden');
});
