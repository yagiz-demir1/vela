// G-1840, G-1841: sembol penceresinin bölümleri ve aramanın sırası.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { countriesOf, headingOf, sectionGroups } from '../../src/vela/web/static/js/symbol-groups.js';
import { containsText, matchSymbols, suggestSymbols } from '../../src/vela/web/static/js/symbol-suggest.js';

const stock = (symbol, name, group, indices = []) => ({ symbol, name, group, indices, asset_class: 'hisse', sector: 'Banka' });
const SYMBOLS = [
  stock('YKBNK.IS', 'Yapı Kredi', 'bist', ['BIST30', 'BIST100']),
  stock('AKBNK.IS', 'Akbank', 'bist', ['BIST30', 'BIST100']),
  stock('ALTNY.IS', 'Altınay Savunma', 'bist', ['BIST100']),
  stock('XYZ.IS', 'Küçük Şirket', 'bist'),
  stock('ES', 'Eversource', 'nyse', ['SP500']),
  stock('AAPL', 'Apple', 'nasdaq', ['NASDAQ100', 'SP100', 'SP500']),
  { symbol: 'GC=F', name: 'Gold', alias: 'Altın', asset_class: 'emtia', sector: 'Değerli metal' },
  { symbol: 'DX-Y.NYB', name: 'Dolar endeksi (DXY)', asset_class: 'endeks', country: 'us' },
  { symbol: '^VIX', name: 'VIX', asset_class: 'endeks', country: 'us' },
  { symbol: '^N225', name: 'Nikkei 225 endeksi', asset_class: 'endeks', country: 'jp' },
  { symbol: '^GDAXI', name: 'DAX endeksi', asset_class: 'endeks', country: 'de' },
  { symbol: 'XU100.IS', name: 'BIST 100 endeksi', asset_class: 'endeks', country: 'tr' },
  { symbol: 'ES=F', name: 'S&P 500 (vadeli)', asset_class: 'endeks', country: 'us' },
  { symbol: 'ZAR=X', name: 'USD/ZAR', asset_class: 'doviz' },
  { symbol: 'EURTRY=X', name: 'EUR/TRY', asset_class: 'doviz' },
  { symbol: 'GBPJPY=X', name: 'GBP/JPY', asset_class: 'doviz' },
];
const first = (text) => matchSymbols(SYMBOLS, text)[0]?.symbol;

test('hisseler yalnız seçilen pazardan, endekse göre bölünür ve ada göre sıralanır', () => {
  const groups = sectionGroups(SYMBOLS, 'hisse', 'BIST').map(([title, rows]) => [title, rows.map((row) => row.symbol)]);
  assert.deepEqual(groups, [['BIST 30', ['AKBNK.IS', 'YKBNK.IS']], ['BIST 100 (BIST 30 dışı)', ['ALTNY.IS']], ['Diğer', ['XYZ.IS']]]);
  assert.deepEqual(sectionGroups(SYMBOLS, 'hisse', 'ABD').map(([title]) => title), ['NASDAQ-100', 'S&P 500 (NASDAQ-100 dışı)']);
});

test('endeksler bölgeye, dövizler paraya göre bölünür', () => {
  assert.deepEqual(sectionGroups(SYMBOLS, 'endeks').map(([title]) => title),
    ['Türkiye', 'Avrupa', 'Amerika', 'Asya ve Pasifik', 'Oynaklık', 'Endeks vadelileri']);
  assert.deepEqual(sectionGroups(SYMBOLS, 'doviz').map(([title]) => title), ['TL', 'Dolar', 'Diğer çapraz kurlar']);
  assert.equal(headingOf({ symbol: 'BTCUSDT', name: 'Bitcoin', asset_class: 'kripto', sector: '' }), '');
});

test('bayrak: dövizde iki para, hissede pazar, endekste ülke; emtiada yok', () => {
  const of = (symbol) => countriesOf(SYMBOLS.find((item) => item.symbol === symbol));
  assert.deepEqual(of('ZAR=X'), ['us', 'za']);
  assert.deepEqual(of('AAPL'), ['us']);
  assert.deepEqual(of('^N225'), ['jp']);
  assert.deepEqual(of('GC=F'), []);
});

test('tam kod, kısa kod ve tam ad başa gelir', () => {
  assert.equal(first('es'), 'ES');
  assert.equal(first('dxy'), 'DX-Y.NYB');
  assert.equal(first('altın'), 'GC=F'); // Altınay değil; iki dildeki adla da bulunur
  assert.equal(first('gold'), 'GC=F');
  const guess = matchSymbols(SYMBOLS, 'akbnak')[0]; // yazım hatası: önerilir ama tahmin sayılır
  assert.equal(guess.symbol, 'AKBNK.IS');
  assert.ok(!containsText(guess, 'akbnak') && containsText(guess, 'akbank'));
  const coins = [stock('BTCIM.IS', 'Batıçim', 'bist'), { symbol: 'BTCUSDT', name: 'Bitcoin (USDT)', asset_class: 'kripto' }];
  assert.equal(matchSymbols(coins, 'btc')[0].symbol, 'BTCUSDT');
});

test('eşleşmelerin hepsi döner, öneri listesi kısa kalır', () => {
  const many = Array.from({ length: 30 }, (_, i) => stock(`BNK${i}`, `Banka ${i}`, 'nyse'));
  assert.equal(matchSymbols(many, 'banka').length, 30);
  assert.equal(suggestSymbols(many, 'banka').length, 8);
  assert.deepEqual(matchSymbols(many, 'yok böyle bir şey'), []);
});
