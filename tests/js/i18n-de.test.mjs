// G-450: Almanca (Deutsch) arayüz dili: sayı biçimleri de-DE (node --test). Dil seçimi modül yüklenirken okunur,
// bu yüzden localStorage önce kurulur, modüller sonra yüklenir.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

globalThis.localStorage = { getItem: (key) => (key === 'vela.dil' ? 'de' : null), setItem() {} };
const { languageChoice, locale, LANGUAGES, localNumbers, loadDictionary, t } = await import('../../src/vela/web/static/js/i18n.js');
const { formatPrice, formatChange, formatVolume } = await import('../../src/vela/web/static/js/format.js');

test('Deutsch dil listesinde ve seçili', () => {
  assert.deepEqual(LANGUAGES.map(([code]) => code), ['tr', 'en', 'de']);
  assert.deepEqual(LANGUAGES.find(([code]) => code === 'de'), ['de', 'Deutsch']);
  assert.equal(languageChoice(), 'de');
  assert.equal(locale(), 'de-DE');
});

test('Almanca sayılar: ondalık virgül, binlik nokta, yüzde işareti sonda', () => {
  assert.equal(formatPrice(1234.5), '1.234,50');
  assert.equal(formatChange(292.0, 293.2), '+1,20 (+0,41 %)');
  assert.equal(formatVolume(12_400), '12,4 Tsd.');
  assert.equal(formatVolume(12_400_000), '12,4 Mio.');
  assert.equal(formatVolume(3_200_000_000), '3,2 Mrd.');
});

test('sözlükten geçen Türkçe sayılar Almanca yazılır', () => {
  assert.equal(localNumbers('%44,8', 'de'), '44,8 %');
  assert.equal(localNumbers('−%4,6', 'de'), '−4,6 %');
  assert.equal(localNumbers('1.234,5', 'de'), '1.234,5');
  assert.equal(localNumbers('%44,8', 'en'), '44.8%');
  assert.equal(localNumbers('1.234,5', 'en'), '1,234.5');
});

test('kalıplar Almanca sözlükle çevrilir', () => {
  loadDictionary({ exact: { Açık: 'Offen' }, patterns: { 'Getiri: {}': 'Rendite: {1}', 'Durum: {}': 'Status: {1}' } });
  assert.equal(t('Getiri: %12,5'), 'Rendite: 12,5 %');
  assert.equal(t('Durum: Açık'), 'Status: Offen');
});

test('tek sebep tekil yazılır', () => {
  loadDictionary(JSON.parse(readFileSync(new URL('../../src/vela/web/static/i18n/de.json', import.meta.url), 'utf8')));
  assert.equal(t('1 sebep oynamanın %12 kadarını açıklıyor'), '1 Ursache erklärt 12 % der Bewegungen');
  assert.equal(t('3 sebep oynamanın %12 kadarını açıklıyor'), '3 Ursachen erklären 12 % der Bewegungen');
  assert.equal(t('1 sebep'), '1 Ursache');
});
