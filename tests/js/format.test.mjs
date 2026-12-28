// G-075: format.js (node --test). Python'daki tests/test_web_frontend.py bu dosyaları çalıştırır.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  formatPrice, formatChange, formatVolume, legendParts, priceDecimals, isMissing, percent, decimal, tone, isoDay, withPercent,
} from '../../src/vela/web/static/js/format.js';

test('formatPrice: Türkçe ondalık ve binlik ayırıcı', () => {
  assert.equal(formatPrice(1234.5), '1.234,50');
  assert.equal(formatPrice(293), '293,00');
  assert.equal(formatPrice(1.16, 4), '1,1600');
  assert.equal(formatPrice(null), '–');
  assert.equal(formatPrice(Number.NaN), '–');
});

test('formatChange: işaret, fark ve yüzde', () => {
  assert.equal(formatChange(292.0, 293.2), '+1,20 (+%0,41)');
  assert.equal(formatChange(100, 95), '-5,00 (-%5,00)');
  assert.equal(formatChange(100, 100), '+0,00 (+%0,00)');
  assert.equal(formatChange(undefined, 100), '');
  assert.equal(formatChange(0, 100), '');
});

test('formatVolume: kısa Türkçe birimler', () => {
  assert.equal(formatVolume(950), '950');
  assert.equal(formatVolume(12_400), '12,4 B');
  assert.equal(formatVolume(12_400_000), '12,4 Mn');
  assert.equal(formatVolume(3_200_000_000), '3,2 Mr');
  assert.equal(formatVolume(undefined), '–');
});

test('legendParts: önceki kapanışa göre değişim ve yön', () => {
  const bar = { open: 291, high: 294, low: 290.1, close: 293.2, volume: 12_400_000 };
  assert.deepEqual(legendParts(bar, 292.0), {
    open: '291,00', high: '294,00', low: '290,10', close: '293,20',
    change: '+1,20 (+%0,41)', up: true, volume: '12,4 Mn',
  });
  // Önceki kapanış yoksa (ilk mum) açılışa göre.
  const first = legendParts({ open: 10, high: 11, low: 9, close: 9.5, volume: 0 });
  assert.equal(first.change, '-0,50 (-%5,00)');
  assert.equal(first.up, false);
});

test('priceDecimals: dövizde 4, diğerlerinde 2 hane', () => {
  assert.equal(priceDecimals('doviz'), 4);
  assert.equal(priceDecimals('hisse'), 2);
  assert.equal(priceDecimals(undefined), 2);
});

// --- G-110: sayfa modüllerinin ortak biçim fonksiyonları ------------------------------------------

test('isMissing: null, undefined ve NaN eksiktir; 0 değildir', () => {
  for (const value of [null, undefined, Number.NaN]) assert.equal(isMissing(value), true);
  for (const value of [0, -1, 2.5]) assert.equal(isMissing(value), false);
});

test('percent: Türkçe yüzde, isteğe bağlı artı işareti, eksik değer çizgi', () => {
  assert.equal(percent(0.123), '%12,3');
  assert.equal(percent(0.123, true), '+%12,3');
  assert.equal(percent(-0.05, true), '-%5,0');
  assert.equal(percent(0, true), '%0,0');
  assert.equal(percent(null), '–');
});

test('decimal: iki ondalık, isteğe bağlı artı işareti', () => {
  assert.equal(decimal(1.234), '1,23');
  assert.equal(decimal(0.5, true), '+0,50');
  assert.equal(decimal(-0.5, true), '-0,50');
  assert.equal(decimal(undefined), '–');
});

test('tone: artı yukarı, eksi aşağı, sıfır ve eksik boş', () => {
  assert.equal(tone(0.1), 'yukari');
  assert.equal(tone(-1), 'asagi');
  assert.equal(tone(0), '');
  assert.equal(tone(null), '');
});

test('isoDay: YYYY-AA-GG → GG.AA.YYYY; boş metin boş', () => {
  assert.equal(isoDay('2024-11-29'), '29.11.2024');
  assert.equal(isoDay(''), '');
  assert.equal(isoDay(undefined), '');
});


// 07.12: tahvil getirilerinde değişim puan olarak yazılır.
import { changeText } from '../../src/vela/web/static/js/format.js';

test('changeText: oran yüzde olarak, puan ondalık olarak; eksik değer –', () => {
  assert.strictEqual(changeText(0.012), '+%1,2');
  assert.strictEqual(changeText(0.012, 'oran'), '+%1,2');
  assert.strictEqual(changeText(0.12, 'puan'), '+0,12');
  assert.strictEqual(changeText(-0.4, 'puan'), '-0,40');
  assert.strictEqual(changeText(null, 'puan'), '–');
});

import { quoteChangeText } from '../../src/vela/web/static/js/format.js';

test('quoteChangeText: listedeki günlük değişim; tahvil getirisinde puan farkı', () => {
  assert.strictEqual(quoteChangeText(110, 0.1, 'hisse'), '+%10,0');
  // Getiri 4,00 → 4,40: oran +%10, fark +0,40 puan.
  assert.strictEqual(quoteChangeText(4.4, 0.1, 'tahvil'), '+0,40');
  assert.strictEqual(quoteChangeText(3.6, -0.1, 'tahvil'), '-0,40');
  assert.strictEqual(quoteChangeText(4.4, null, 'tahvil'), '');
});

test('G-1196: politika faizi sekizlik adımı yuvarlamaz', async () => {
  const { fedRange, rateText } = await import('../../src/vela/web/static/js/format.js');
  assert.strictEqual(rateText(4.125), '4,125');
  assert.strictEqual(rateText(3.875), '3,875');
  assert.strictEqual(rateText(36), '36,00');
  assert.strictEqual(fedRange(4.125), '%4–4,25'); // G-2107: Piyasa bakışı da takvim gibi aralığı yazar
});

test('G-1472: isoDay saatli tarihte saati korur', async () => {
  const { isoDay } = await import('../../src/vela/web/static/js/format.js');
  assert.strictEqual(isoDay('2024-11-29 14:00'), '29.11.2024 14:00');
  assert.strictEqual(isoDay('2024-11-29'), '29.11.2024');
  assert.strictEqual(isoDay(''), '');
});

test('eksi yüzde tek biçimde, yuvarlanınca sıfır olan değer işaretsiz (G-1499)', () => {
  assert.equal(withPercent(formatPrice(-11.8, 1)), '-%11,8');
  assert.equal(withPercent(42), '%42');
  assert.equal(withPercent(-6), '-%6');
  assert.equal(percent(-0.0001), '%0,0');
  assert.equal(decimal(-0.001), '0,00');
  assert.equal(formatPrice(-0.2, 0), '0');
  assert.equal(formatVolume(1155693598.82, 2), '1,16 Mr');
});
