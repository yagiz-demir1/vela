// G-340: Grafik ayarları (chart-settings.js, node --test): Heikin-Ashi, saklanan ayarlar, istenen para birimi.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  heikinAshi, readChartSettings, requestCurrency, seriesData, withChartColors, DEFAULTS,
} from '../../src/vela/web/static/js/chart-settings.js';

const bars = [
  { time: 1, open: 10, high: 12, low: 9, close: 11 },
  { time: 2, open: 11, high: 14, low: 10, close: 13 },
  { time: 3, open: 13, high: 13, low: 8, close: 9 },
];

test('heikinAshi: kapanış OHLC ortalaması, açılış önceki HA mumunun ortası', () => {
  const ha = heikinAshi(bars);
  assert.equal(ha[0].close, 10.5);
  assert.equal(ha[0].open, 10.5);
  assert.equal(ha[1].close, 12);
  assert.equal(ha[1].open, (ha[0].open + ha[0].close) / 2);
  assert.equal(ha[1].high, 14);
  assert.equal(ha[2].low, 8);
});

test('heikinAshi geleceğe bakmaz: sonraki mum değişince önceki HA mumları aynı kalır', () => {
  const changed = [...bars.slice(0, 2), { time: 3, open: 50, high: 60, low: 40, close: 55 }];
  assert.deepEqual(heikinAshi(changed).slice(0, 2), heikinAshi(bars).slice(0, 2));
});

test('seriesData: çizgi ve alanda kapanış, mumda mumların kendisi', () => {
  assert.deepEqual(seriesData({ type: 'cizgi' }, bars).map((p) => p.value), [11, 13, 9]);
  assert.deepEqual(seriesData({ type: 'alan' }, bars)[0], { time: 1, value: 11 });
  assert.equal(seriesData({ type: 'mum' }, bars), bars);
});

test('readChartSettings: bozuk ya da bilinmeyen değer varsayılana döner', () => {
  const store = (value) => ({ getItem: () => value });
  assert.deepEqual(readChartSettings(store(null)), { ...DEFAULTS });
  assert.deepEqual(readChartSettings(store('{bozuk')), { ...DEFAULTS });
  const read = readChartSettings(store(JSON.stringify({ currency: 'USD', type: 'heikin', up: '#112233', down: 'kirmizi',
    background: '#ffffff', gridVisible: false, currencyX: 1 })));
  assert.equal(read.currency, 'USD');
  assert.equal(read.type, 'heikin');
  assert.equal(read.up, '#112233');
  assert.equal(read.down, DEFAULTS.down);
  assert.equal(read.background, '#ffffff');
  assert.equal(read.gridVisible, false);
  assert.equal(readChartSettings(store(JSON.stringify({ currency: 'JPY', type: 'renko' }))).currency, '');
});

test('readChartSettings: son değer çizgileri kapalı gelir, yalnız elle açılınca açık okunur (G-2189)', () => {
  const read = (value) => readChartSettings({ getItem: () => JSON.stringify(value) }).lastLines;
  assert.equal(read({}), false);
  // Eski kayıtta true, kullanıcı seçmeden de yazılırdı (renk değişince bütün ayarlar saklanır): seçim sayılmaz.
  assert.equal(read({ lastLines: true, up: '#112233' }), false);
  assert.equal(read({ lastLinesChosen: true }), true);
});

test('requestCurrency: kendi parası ve döviz kuru çevrilmez', () => {
  const thy = { currency: 'TRY', asset_class: 'hisse' };
  assert.equal(requestCurrency({ currency: 'USD' }, thy), 'USD');
  assert.equal(requestCurrency({ currency: 'TRY' }, thy), '');
  assert.equal(requestCurrency({ currency: '' }, thy), '');
  assert.equal(requestCurrency({ currency: 'EUR' }, { currency: 'TRY', asset_class: 'doviz' }), '');
  assert.equal(requestCurrency({ currency: 'TRY' }, { currency: 'USD', asset_class: 'hisse' }), 'TRY');
});

test('requestCurrency: tahvil getirisi (yüzde) çevrilmez (G-1096)', () => {
  assert.equal(requestCurrency({ currency: 'TRY' }, { symbol: '^TNX', currency: 'USD', asset_class: 'tahvil' }), '');
});


test('withChartColors: boş renk temanınkini korur, seçilen renk üstüne yazar', () => {
  const theme = { layout: { background: { type: 'solid', color: '#000' }, textColor: '#aaa' },
    grid: { vertLines: { color: '#111' }, horzLines: { color: '#111' } } };
  const same = withChartColors(theme, { ...DEFAULTS });
  assert.equal(same.layout.background.color, '#000');
  assert.equal(same.grid.vertLines.color, '#111');
  const custom = withChartColors(theme, { ...DEFAULTS, background: '#ffffff', grid: '#222222', gridVisible: false });
  assert.equal(custom.layout.background.color, '#ffffff');
  assert.equal(custom.grid.horzLines.color, '#222222');
  assert.equal(custom.grid.horzLines.visible, false);
  assert.equal(theme.grid.vertLines.color, '#111'); // tema nesnesi değişmez
});
