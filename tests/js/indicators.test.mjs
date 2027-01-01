import test from 'node:test';
import assert from 'node:assert';
import {
  alignToBars, indicatorLabel, paneLayout, defaultParams, validateParams, outputStyle, paramLabel, LINE_WIDTHS,
  outputLabel, dateInputValue, startParams,
} from '../../src/vela/web/static/js/indicators.js';

test('indicatorLabel formatting', () => {
  const def = { title: 'RSI', params: { window: { default: 14 } } };
  assert.strictEqual(indicatorLabel(def, { window: 14 }), 'RSI (14)');
  assert.strictEqual(indicatorLabel({ title: 'SMA' }, {}), 'SMA');
});

test('paneLayout calculation', () => {
  const indicators = [
    { id: '1', def: { display: 'fiyat' } },
    { id: '2', def: { display: 'panel' } },
    { id: '3', def: { display: 'fiyat' } },
    { id: '4', def: { display: 'panel' } },
  ];
  const { layout, totalPanes } = paneLayout(indicators);
  assert.strictEqual(layout.get('1'), 0);
  assert.strictEqual(layout.get('2'), 1);
  assert.strictEqual(layout.get('3'), 0);
  assert.strictEqual(layout.get('4'), 2);
  assert.strictEqual(totalPanes, 3);
});

test('alignToBars: API çıktısı mumlarla hizalanır, eksik değer satırda yok', () => {
  const series = [
    { output: 'macd', points: [{ time: 2, value: 0.5 }, { time: 3, value: 0.7 }] },
    { output: 'signal', points: [{ time: 3, value: 0.6 }, { time: 99, value: 1 }] },
  ];
  assert.deepEqual(alignToBars(series, [1, 2, 3]), [
    { time: 1 }, { time: 2, macd: 0.5 }, { time: 3, macd: 0.7, signal: 0.6 },
  ]);
  assert.deepEqual(alignToBars(undefined, [1]), [{ time: 1 }]);
});

// --- G-104: gösterge ayarları penceresi ---------------------------------------------------------

const SMA = { name: 'sma', title: 'Basit Hareketli Ortalama', outputs: ['sma'],
  params: { window: { type: 'int', min: 1, max: 500, step: 1, default: 20 } } };
const BOLL = { name: 'bollinger', outputs: ['middle', 'upper', 'lower'], params: {
  window: { type: 'int', min: 2, max: 500, step: 1, default: 20 },
  k: { type: 'float', min: 0.1, max: 10, step: 0.1, default: 2 } } };
const MACD = { name: 'macd', outputs: ['macd', 'signal', 'hist'], params: {} };

test('defaultParams: tanımdaki varsayılanlar', () => {
  assert.deepStrictEqual(defaultParams(BOLL), { window: 20, k: 2 });
  assert.deepStrictEqual(defaultParams({ outputs: ['obv'] }), {});
});

test('validateParams: geçerli değerler sayıya çevrilir', () => {
  assert.deepStrictEqual(validateParams(BOLL, { window: '50', k: '2.5' }), { params: { window: 50, k: 2.5 }, errors: [] });
  assert.deepStrictEqual(validateParams(SMA, { window: 30 }), { params: { window: 30 }, errors: [] });
});

test('validateParams: sınır dışı, ondalık ve boş değer hata verir', () => {
  assert.deepStrictEqual(validateParams(SMA, { window: '0' }).errors, ['Uzunluk 1 ile 500 arasında olmalı.']);
  assert.deepStrictEqual(validateParams(SMA, { window: '501' }).errors, ['Uzunluk 1 ile 500 arasında olmalı.']);
  assert.deepStrictEqual(validateParams(SMA, { window: '2.5' }).errors, ['Uzunluk tam sayı olmalı.']);
  assert.deepStrictEqual(validateParams(SMA, { window: '' }).errors, ['Uzunluk bir sayı olmalı.']);
  assert.deepStrictEqual(validateParams(SMA, {}).errors, ['Uzunluk bir sayı olmalı.']);
  const both = validateParams(BOLL, { window: 'x', k: '11' });
  assert.deepStrictEqual(both.errors, ['Uzunluk bir sayı olmalı.', 'Çarpan 0.1 ile 10 arasında olmalı.']);
  assert.strictEqual(both.params, null);
});

test('outputStyle: varsayılan renkler, histogram gri, geçerli stil uygulanır', () => {
  assert.deepStrictEqual(outputStyle(BOLL, null, 'middle', 0), { color: '#2962ff', lineWidth: 1.5 });
  assert.deepStrictEqual(outputStyle(BOLL, null, 'upper', 1), { color: '#ff6d00', lineWidth: 1.5 });
  assert.deepStrictEqual(outputStyle(MACD, null, 'hist', 2), { color: '#787b86', lineWidth: 1.5 });
  const style = { middle: { color: '#FF0000', lineWidth: 3 } };
  assert.deepStrictEqual(outputStyle(BOLL, style, 'middle', 0), { color: '#ff0000', lineWidth: 3 });
});

test('outputStyle: geçersiz stil yok sayılır', () => {
  const style = { sma: { color: 'red', lineWidth: 9 }, yok: { color: '#000000' } };
  assert.deepStrictEqual(outputStyle(SMA, style, 'sma', 0), { color: '#2962ff', lineWidth: 1.5 });
  assert.deepStrictEqual(outputStyle(SMA, 'bozuk', 'sma', 0), { color: '#2962ff', lineWidth: 1.5 });
  assert.deepStrictEqual(LINE_WIDTHS, [1, 1.5, 2, 3, 4]);
});

test('paramLabel: Türkçe adlar, bilinmeyen anahtar aynen', () => {
  assert.strictEqual(paramLabel('window'), 'Uzunluk');
  assert.strictEqual(paramLabel('atr_window'), 'ATR uzunluğu');
  assert.strictEqual(paramLabel('yeni_bir_sey'), 'yeni_bir_sey');
});

test('outputLabel: bilinen çıktılar Türkçe, diğerleri büyük harf', () => {
  assert.strictEqual(outputLabel('upper'), 'Üst');
  assert.strictEqual(outputLabel('mid'), 'Orta');
  assert.strictEqual(outputLabel('plus_di'), '+DI');
  assert.strictEqual(outputLabel('hist'), 'Histogram');
  assert.strictEqual(outputLabel('sma'), 'SMA');
});

test('11.12 (G-200): ikinci paketin etiketleri', () => {
  assert.strictEqual(paramLabel('period'), 'Dönem (0 gün, 1 hafta, 2 ay, 3 yıl)');
  assert.strictEqual(paramLabel('k', 'squeeze'), 'Bollinger çarpanı');
  assert.strictEqual(paramLabel('mult', 'squeeze'), 'Keltner çarpanı');
  assert.strictEqual(outputLabel('r1', 'pivot'), 'R1');
  assert.strictEqual(outputLabel('sikisma', 'squeeze'), 'Sıkışma (1/0)');
  assert.strictEqual(outputLabel('long', 'chandelier'), 'Uzun stop');
  assert.strictEqual(outputLabel('p', 'ozel:benim'), 'P'); // kendi göstergesinin adı değişmez
  assert.strictEqual(outputLabel('upper', 'pivot'), 'Üst');
});


test('11.12 (G-230): üçüncü paketin etiketleri', () => {
  assert.strictEqual(paramLabel('offset'), 'Kaydırma (0–1)');
  assert.strictEqual(paramLabel('long', 'coppock'), 'Uzun ROC');
  assert.strictEqual(paramLabel('long'), 'Uzun'); // başka göstergede genel ad
  assert.strictEqual(paramLabel('rank', 'crsi'), 'Sıra penceresi');
  assert.strictEqual(outputLabel('vi_minus', 'vortex'), 'VI−');
  assert.strictEqual(outputLabel('bull', 'elder'), 'Boğa gücü');
  assert.strictEqual(outputLabel('trigger', 'fisher'), 'Tetik');
  assert.ok(paramLabel('endeks', 'goreli_guc').startsWith('Endeks (0 kendi piyasası, 1 BIST 100')); // G-231
  assert.strictEqual(outputLabel('goreli_guc', 'goreli_guc'), 'Göreli güç %');
});


// 08.12 çoklu zaman dilimi: etiket eki.
import { sourceSuffix } from '../../src/vela/web/static/js/indicators.js';
import { isHigherTimeframe } from '../../src/vela/web/static/js/timeframes.js';

test('sourceSuffix: haftalık/aylık kaynak etikette görünür, etkisizse görünmez', () => {
  assert.equal(sourceSuffix('1w', '1d', isHigherTimeframe), ' · Haftalık');
  assert.equal(sourceSuffix('1mo', '1d', isHigherTimeframe), ' · Aylık');
  assert.equal(sourceSuffix('1w', '1w', isHigherTimeframe), '');
  assert.equal(sourceSuffix(undefined, '1d', isHigherTimeframe), '');
});

test('tarih parametresi (G-1501): takvim kutusu, sayı ve etiket', () => {
  const VWAP = { name: 'vwap_gun', title: 'VWAP', outputs: ['vwap_gun'],
    params: { baslangic: { type: 'int', min: 0, max: 21001231, default: 0, format: 'tarih' } } };
  assert.strictEqual(dateInputValue(20260115), '2026-01-15');
  assert.strictEqual(dateInputValue(0), '');
  assert.deepStrictEqual(validateParams(VWAP, { baslangic: '2026-01-15' }).params, { baslangic: 20260115 });
  assert.deepStrictEqual(validateParams(VWAP, { baslangic: '' }).params, { baslangic: 0 });
  assert.strictEqual(indicatorLabel(VWAP, { baslangic: 20260115 }), 'VWAP (15.01.2026)');
  assert.strictEqual(indicatorLabel(VWAP, { baslangic: 0 }), 'VWAP');
  assert.deepStrictEqual(startParams(VWAP, Date.UTC(2026, 11, 23) / 1000), { baslangic: 20260624 });
  assert.deepStrictEqual(startParams(SMA, 0), { window: 20 });
});
