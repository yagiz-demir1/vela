// G-2313, G-2318: iki kelimeli ad kalıpta bölünmez. Piyasa adı ("Avro borsa fonu", "ABD hissesi") maliyet notunda bütün olarak çevrilir.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

globalThis.localStorage = { getItem: () => 'en', setItem() {} };
const { loadDictionary, t } = await import('../../src/vela/web/static/js/i18n.js');
loadDictionary(JSON.parse(readFileSync(new URL('../../src/vela/web/static/i18n/en.json', import.meta.url))));

test('market label is translated as a whole in the cost note', () => {
  assert.equal(t('Avro borsa fonu 10 bps (komisyon 5 + kayma 5)'), 'Euro exchange-traded fund 10 bps (commission 5 + slippage 5)');
  assert.equal(t('ABD hissesi 5 bps (komisyon 1 + kayma 4)'), 'US stock 5 bps (commission 1 + slippage 4)');
});

test('fund name with spaces stays in one piece in the late start warning', () => {
  assert.equal(t('iShares Core MSCI World (Acc): verisi 04.07.2013 gününde başlıyor, karşılaştırma için ilk günü ondan sonraya al'),
    'iShares Core MSCI World (Acc): its data starts on 04.07.2013, for a comparison move the first day after it');
});
