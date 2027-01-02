// G-1435…G-1438: gösterge görünümünün sayfasız hesapları.
import test from 'node:test';
import assert from 'node:assert';
import {
  UP_COLOR, DOWN_COLOR, bandFill, chartDef, cleanExtras, coloredPoints, colorModes, compactLook, eventMarkers, fillPair, zoneBoxes, levelsOf, levelsText,
  lineLook, oncePerPeriod, parseLevels, readPreset, rowColors, usesOwnColor, withAlpha, writePreset,
} from '../../src/vela/web/static/js/indicator-style.js';

const T3 = { name: 't3', outputs: ['t3'], display: 'fiyat', price_source: false };
const MACD = { name: 'macd', outputs: ['macd', 'signal', 'hist'], display: 'panel', levels: [], price_source: true };
const rowsOf = (key, values) => values.map((value, i) => (value === null ? { time: i } : { time: i, [key]: value }));
const look = (mode, more = {}) => ({ mode, color: '#111111', up: '#00ff00', down: '#ff0000', lineStyle: '0', ...more });
const [G, R, C] = ['#00ff00', '#ff0000', '#111111'];

test('Tillson fabrika görünümü yöne göre renklidir, SMA tek renk', () => {
  const t3 = lineLook(T3, null, 't3', 0);
  assert.equal(t3.mode, 'yon');
  assert.deepEqual([t3.up, t3.down, t3.lineWidth], [UP_COLOR, DOWN_COLOR, 2]);
  assert.equal(lineLook({ name: 'sma', outputs: ['sma'], display: 'fiyat' }, null, 'sma', 0).mode, '');
  assert.equal(lineLook(T3, { t3: { mode: '' } }, 't3', 0).mode, ''); // kapatılabilir
  assert.equal(lineLook(T3, { t3: { mode: 'uydurma', up: 'x' } }, 't3', 0).mode, 'yon'); // bozuk kayıt
});

test('yön rengi: yükselirken yeşil, düşerken kırmızı, eşitken önceki; boş mumda renk yok', () => {
  assert.deepEqual(rowColors(rowsOf('t3', [null, 1, 2, 2, 1, 3]), 't3', look('yon')), [undefined, C, G, G, R, G]);
});

test('fiyata ve öteki çizgiye göre renk', () => {
  assert.deepEqual(rowColors(rowsOf('s', [10, 10, 10]), 's', look('fiyat'), [11, 9, 10]), [G, R, R]);
  assert.deepEqual(rowColors([{ a: 1, b: 2 }, { a: 3, b: 2 }], 'a', look('cikti:b')), [G, R]);
});

test('histogram dört renk: güçlenirken koyu, zayıflarken soluk', () => {
  assert.deepEqual(rowColors(rowsOf('h', [1, 2, 1, -1, -2, -1]), 'h', look('isaret')),
    [G, G, withAlpha(G, 0.45), R, R, withAlpha(R, 0.45)]);
});

test('seviyeye göre renk: üst seviyenin üstü kırmızı, altı yeşil; tek seviyede üstü yeşil', () => {
  assert.deepEqual(rowColors(rowsOf('r', [80, 50, 20]), 'r', look('seviye'), [], [30, 70]), [R, C, G]);
  assert.deepEqual(rowColors(rowsOf('r', [2, 0.5]), 'r', look('seviye'), [], [1]), [G, C]);
  assert.deepEqual(rowColors(rowsOf('r', [2]), 'r', look('seviye'), [], []), [C]);
});

test('çizgi parçası gittiği yönün rengini alır; stop dönüşünde bağlantı saydamdır', () => {
  const colors = (...args) => coloredPoints(...args).map((point) => point.color);
  const rows = rowsOf('t3', [1, 2, 1]);
  assert.deepEqual(colors(rows, 't3', look('yon')), [G, R, R]);
  assert.deepEqual(colors(rows, 't3', look('yon'), [], [], true), [C, G, R]); // daire, histogram, basamak
  assert.deepEqual(colors(rowsOf('s', [10, 10, 12, 12]), 's', look('fiyat'), [11, 11, 9, 9]), [G, withAlpha(R, 0), R, R]);
  assert.deepEqual(coloredPoints(rowsOf('a', [null, 5]), 'a', look('')), [{ time: 1, value: 5 }]);
});

test('compactLook sadece değişen ayarları saklar', () => {
  assert.deepEqual(compactLook(T3, lineLook(T3, null, 't3', 0), 't3', 0), { color: '#2962ff', lineWidth: 2 });
  assert.deepEqual(compactLook(T3, { ...lineLook(T3, null, 't3', 0), hidden: true, mode: '' }, 't3', 0),
    { color: '#2962ff', lineWidth: 2, mode: '', hidden: true });
  assert.equal('lineWidth' in compactLook(MACD, lineLook(MACD, null, 'hist', 2), 'hist', 2), false);
});

test('renk kuralları çizgiye uygun', () => {
  const codes = (def, output) => colorModes(def, output).map(([code]) => code);
  assert.deepEqual(codes(T3, 't3'), ['', 'yon', 'fiyat']);
  assert.deepEqual(codes(MACD, 'macd'), ['', 'yon', 'seviye', 'cikti:signal']);
  assert.deepEqual(codes(MACD, 'hist'), ['', 'isaret']);
  assert.deepEqual([usesOwnColor(''), usesOwnColor('seviye'), usesOwnColor('yon')], [true, true, false]);
});

test('seviye kutusu', () => {
  assert.deepEqual(parseLevels('70; 30'), [30, 70]);
  assert.deepEqual(parseLevels('-1,5 1.5'), [-1.5, 1.5]);
  assert.deepEqual(parseLevels(''), []);
  assert.equal(parseLevels('a'), null);
  assert.equal(parseLevels('1;2;3;4;5;6;7;8;9'), null);
  assert.equal(levelsText([30, 70]), '30; 70');
  assert.deepEqual(levelsOf({ levels: [], def: { levels: [30] } }), []);
  assert.deepEqual(levelsOf({ def: { levels: [30] } }), [30]);
});

test('kayıttan sadece geçerli ek ayarlar okunur', () => {
  assert.deepEqual(cleanExtras(MACD, { levels: [1], priceSource: 'hl2', fill: false, source: '1w' }),
    { levels: [1], priceSource: 'hl2', fill: false, source: '1w' });
  assert.deepEqual(cleanExtras(T3, { levels: ['x'], priceSource: 'hl2', fill: 1, source: '5m', style: 3 }), {});
  assert.deepEqual(cleanExtras(T3, null), {});
});

test('varsayılanım kaydı yazılır, okunur, silinir; bozuk kayıt boş sayılır', () => {
  const box = new Map();
  const storage = { getItem: (key) => box.get(key) ?? null, setItem: (key, value) => box.set(key, value) };
  writePreset('sma', { params: { window: 50 } }, storage);
  assert.deepEqual(readPreset('sma', storage), { params: { window: 50 } });
  writePreset('sma', null, storage);
  assert.equal(readPreset('sma', storage), null);
  storage.setItem('vela.gostergeVarsayilan', '[broken');
  assert.equal(readPreset('sma', storage), null);
});

test('bant dolgusu: her mum aralığı bir dörtgen, üst çizgi alta inince öteki renk', () => {
  assert.deepEqual(fillPair('ichimoku'), ['senkou_a', 'senkou_b']);
  assert.equal(fillPair('sma'), null);
  const fills = [];
  const context = { beginPath() {}, moveTo() {}, lineTo() {}, closePath() {}, fill() { fills.push(this.fillStyle); } };
  const layer = bandFill({ timeScale: () => ({ timeToCoordinate: (time) => (time > 3 ? null : time * 10) }) },
    { priceToCoordinate: (price) => -price },
    [{ time: 1, top: 5, bottom: 3 }, { time: 2, top: 5, bottom: 4 }, { time: 3, top: 2, bottom: 4 }, { time: 4, top: 2, bottom: 4 }],
    'yesil', 'kirmizi');
  layer.paneViews()[0].renderer().draw({ useMediaCoordinateSpace: (draw) => draw({ context, mediaSize: { width: 100 } }) });
  assert.deepEqual(fills, ['yesil', 'kirmizi']);
});

test('G-1580: boşluk kendi rengindedir, sayım ve yapı kendi rengindedir, çizgi türü sonradan değişebilir', () => {
  const gap = { name: 'deger_boslugu', outputs: ['boga_ust', 'boga_alt', 'ayi_ust', 'ayi_alt'], display: 'fiyat' };
  assert.strictEqual(lineLook(gap, null, 'boga_ust', 0).color, UP_COLOR); // G-2346: nokta yerine arası boyanır
  assert.strictEqual(lineLook(gap, null, 'ayi_alt', 3).color, DOWN_COLOR);
  assert.strictEqual(lineLook(gap, { boga_ust: { lineStyle: '2' } }, 'boga_ust', 0).lineStyle, '2');
  const structure = { name: 'piyasa_yapisi', outputs: ['yapi', 'kirilim'], display: 'panel', levels: [0] };
  const look = lineLook(structure, null, 'yapi', 0);
  assert.deepStrictEqual(rowColors([{ yapi: 1 }, { yapi: -1 }], 'yapi', look, [], [0]), [UP_COLOR, DOWN_COLOR]);
});

test('G-1690: seviye üstü panik kırmızıdır; uyumsuzluk iki yönde, VWAP bandı ve CPR arası dolu', () => {
  const term = { name: 'vix_vade', outputs: ['vix_vade'], display: 'panel', levels: [1] };
  const look = lineLook(term, null, 'vix_vade', 0);
  assert.strictEqual(rowColors([{ vix_vade: 1.1 }], 'vix_vade', look, [], [1])[0], DOWN_COLOR);
  const divergence = { name: 'macd_uyumsuzluk', outputs: ['boga', 'ayi', 'gizli_boga', 'gizli_ayi'], display: 'panel' };
  assert.deepStrictEqual(divergence.outputs.map((output, i) => lineLook(divergence, null, output, i).color),
    [UP_COLOR, DOWN_COLOR, UP_COLOR, DOWN_COLOR]);
  assert.deepStrictEqual([fillPair('vwap_bant'), fillPair('cpr')], [['upper', 'lower'], ['ust', 'alt']]);
  const mama = { name: 'mama', outputs: ['mama', 'fama'], display: 'fiyat' };
  assert.deepStrictEqual(rowColors([{ mama: 10, fama: 9 }, { mama: 8, fama: 9 }], 'fama', lineLook(mama, null, 'fama', 1)),
    [UP_COLOR, DOWN_COLOR]); // MAMA üstte: yükseliş
});

test('G-2344: puanların yalnız toplamı çizilir, parçası ayardan açılır ve kapalılığı gibi açıklığı da saklanır', () => {
  const score = { name: 'ekosistem', outputs: ['toplam', 'hacim'], display: 'panel' };
  assert.deepStrictEqual(score.outputs.map((col, i) => lineLook(score, null, col, i).hidden), [false, true]);
  const saved = compactLook(score, { ...lineLook(score, null, 'hacim', 1), hidden: false }, 'hacim', 1);
  assert.strictEqual(saved.hidden, false);
  assert.strictEqual(lineLook(score, { hacim: saved }, 'hacim', 1).hidden, false);
});

test('G-2345: olay göstergesi panel açmaz; aynı mumdaki olaylar tek noktadır, gizlenen çıkmaz', () => {
  assert.strictEqual(chartDef({ name: 'likidite_avi', display: 'panel' }).display, 'isaret');
  assert.strictEqual(chartDef({ name: 'rsi', display: 'panel' }).display, 'panel');
  const rows = [{ time: 1, yutan_ayi: 1, kayan_yildiz: 1 }, { time: 2, yutan_ayi: 0 }, { time: 3, harami_ayi: 1 }];
  const marks = eventMarkers(rows, 'ayi_mum', (col) => col === 'harami_ayi', (col) => col);
  assert.deepStrictEqual(marks.map(({ time, text, position }) => [time, text, position]), [[1, 'yutan_ayi + kayan_yildiz', 'aboveBar']]);
  assert.strictEqual(eventMarkers(rows, 'ayi_mum', () => false, (col) => col, false)[0].text, undefined);
});

test('G-2346: sınırları değişen bölge yeni kutudur, boşlukta kesilir', () => {
  const rows = [[5, 4], [5, 4], [6, 4], [undefined, 4], [6, 4]].map(([u, a]) => ({ u, a }));
  assert.deepStrictEqual(zoneBoxes(rows, 'u', 'a').map(({ from, to, top }) => [from, to, top]), [[0, 1, 5], [2, 2, 6], [4, 4, 6]]);
});

test('oncePerPeriod: haftalık olay günlük grafikte haftanın yalnız ilk mumunda kalır', () => {
  const rows = [3, 4, 7, 8, 9, 14].map((d) => ({ time: 1704067200 + d * 86400, nr7: 1 })); // pazartesi = 0, 7, 14
  assert.deepEqual(oncePerPeriod(rows, '1w').map((row) => row.nr7), [1, undefined, 1, undefined, undefined, 1]);
});
