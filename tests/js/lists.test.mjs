// G-075: lists.js (node --test): sağ paneldeki hazır listeler ve sembol arama.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  buildLists, DEFAULT_LIST, resolveSymbol, displayCode, userLists, chooseList, listNameError, orderSymbols, tabLists,
} from '../../src/vela/web/static/js/lists.js';

const SYMBOLS = [
  { symbol: 'THYAO.IS', name: 'Türk Hava Yolları', asset_class: 'hisse', indices: ['BIST30', 'BIST100'] },
  { symbol: 'ISCTR.IS', name: 'Türkiye İş Bankası (C)', asset_class: 'hisse', indices: ['BIST30', 'BIST100'] },
  { symbol: 'INTC', name: 'Intel', asset_class: 'hisse', indices: ['NASDAQ100'] },
  { symbol: 'SAP.DE', name: 'SAP', asset_class: 'hisse', indices: ['DAX40'] },
  { symbol: 'AAPL', name: 'Apple', asset_class: 'hisse', indices: ['NASDAQ100'] },
  { symbol: 'GC=F', name: 'Altın (vadeli)', asset_class: 'emtia', indices: [] },
  { symbol: 'USDTRY=X', name: 'USD/TRY', asset_class: 'doviz', indices: [] },
  { symbol: 'XU100.IS', name: 'BIST 100 endeksi', asset_class: 'endeks', indices: [] },
  { symbol: '^TNX', name: 'ABD 10 yıllık tahvil getirisi', asset_class: 'tahvil', indices: [] },
];
// 07.12: endeks üyeleri
const WIDE = [
  ...SYMBOLS,
  { symbol: 'HALKB.IS', name: 'Halkbank', asset_class: 'hisse', indices: ['BIST100'] },
  { symbol: 'LHA.DE', name: 'Lufthansa', asset_class: 'hisse', indices: ['MDAX'] },
  { symbol: 'MSFT', name: 'Microsoft', asset_class: 'hisse', indices: ['NASDAQ100', 'SP100'] },
  { symbol: 'JPM', name: 'JPMorgan Chase', asset_class: 'hisse', indices: ['SP100'] },
  { symbol: 'BT-A.L', name: 'BT Group', asset_class: 'hisse', indices: ['FTSE100'] },
  { symbol: '7203.T', name: 'Toyota Motor', asset_class: 'hisse', indices: ['N225'] },
];

test('hazır listeler: sıra, adlar ve üyeler', () => {
  const lists = buildLists(SYMBOLS);
  assert.deepEqual(lists.map((l) => l.label), ['BIST 30', 'BIST 100', 'DAX 40', 'MDAX', 'NASDAQ 100', 'S&P 100',
    'S&P 500', 'FTSE 100', 'Nikkei 225', 'Emtia', 'Döviz', 'Endeksler', 'Vadeli', 'Tahvil', 'Fonlar', 'Avro fonları', 'Kripto']);
  assert.deepEqual(lists.map((l) => l.symbols.map((s) => s.symbol)),
    [['THYAO.IS', 'ISCTR.IS'], ['THYAO.IS', 'ISCTR.IS'], ['SAP.DE'], [], ['INTC', 'AAPL'], [], [], [], [],
      ['GC=F'], ['USDTRY=X'], ['XU100.IS'], [], ['^TNX'], [], [], []]);
  assert.equal(DEFAULT_LIST, 'BIST30');
});

test('endeks üyeleri (07.12): yeni listeler ve sembol hangi listeyi açar', () => {
  const lists = buildLists(WIDE);
  const members = (key) => lists.find((l) => l.key === key).symbols.map((s) => s.symbol);
  assert.deepEqual(members('BIST100'), ['THYAO.IS', 'ISCTR.IS', 'HALKB.IS']);
  assert.deepEqual(members('MDAX'), ['LHA.DE']);
  assert.deepEqual(members('SP100'), ['MSFT', 'JPM']);
  assert.deepEqual(members('FTSE100'), ['BT-A.L']);
  assert.deepEqual(members('N225'), ['7203.T']);
  // Arama ile açılan sembol kendi listesini seçer; iki listede olan ilkinde kalır.
  assert.equal(chooseList(lists, 'BIST30', 'HALKB.IS'), 'BIST100');
  assert.equal(chooseList(lists, 'BIST30', 'MSFT'), 'NASDAQ100');
  assert.equal(chooseList(lists, 'BIST30', 'JPM'), 'SP100');
  assert.equal(chooseList(lists, 'BIST30', '7203.T'), 'N225');
  assert.equal(displayCode('BT-A.L'), 'BT-A');
  assert.equal(displayCode('7203.T'), '7203');
  assert.equal(resolveSymbol(WIDE, '7203'), '7203.T');
  assert.equal(resolveSymbol(WIDE, 'bt-a'), 'BT-A.L');
});

test('resolveSymbol: tam kod, soneksiz kod, büyük-küçük harf, ad', () => {
  assert.equal(resolveSymbol(SYMBOLS, 'THYAO.IS'), 'THYAO.IS');
  assert.equal(resolveSymbol(SYMBOLS, 'thyao'), 'THYAO.IS');
  assert.equal(resolveSymbol(SYMBOLS, '  usdtry '), 'USDTRY=X');
  assert.equal(resolveSymbol(SYMBOLS, 'apple'), 'AAPL');
  assert.equal(resolveSymbol(SYMBOLS, 'yok böyle'), null);
  assert.equal(resolveSymbol(SYMBOLS, ''), null);
});

test('resolveSymbol: Türkçe i/İ/ı kodları bozmaz', () => {
  // tr-TR'de "i" büyüyünce "İ" olur; "intc" ve "isctr" bulunamıyordu (29.11 kontrolü).
  assert.equal(resolveSymbol(SYMBOLS, 'intc'), 'INTC');
  assert.equal(resolveSymbol(SYMBOLS, 'isctr'), 'ISCTR.IS');
  assert.equal(resolveSymbol(SYMBOLS, 'İSCTR'), 'ISCTR.IS');
  assert.equal(resolveSymbol(SYMBOLS, 'ıntc'), 'INTC');
  assert.equal(resolveSymbol(SYMBOLS, 'türkiye iş bankası (c)'), 'ISCTR.IS');
  assert.equal(resolveSymbol(SYMBOLS, 'intel'), 'INTC');
});

test('displayCode: listede kısa kod', () => {
  assert.equal(displayCode('THYAO.IS'), 'THYAO');
  assert.equal(displayCode('SAP.DE'), 'SAP');
  assert.equal(displayCode('USDTRY=X'), 'USDTRY');
  assert.equal(displayCode('GC=F'), 'GC=F');
  assert.equal(displayCode('AAPL'), 'AAPL');
});

test('displayCode: endeks işaretleri görünmez, kısa kodla arama gerçek sembolü bulur (G-892)', () => {
  assert.equal(displayCode('^STOXX50E'), 'STOXX50E');
  assert.equal(displayCode('DX-Y.NYB'), 'DXY');
  const indices = [{ symbol: '^NDX', name: 'NASDAQ-100 endeksi' }, { symbol: 'DX-Y.NYB', name: 'Dolar endeksi (DXY)' }];
  assert.equal(resolveSymbol(indices, 'ndx'), '^NDX');
  assert.equal(resolveSymbol(indices, '^NDX'), '^NDX');
  assert.equal(resolveSymbol(indices, 'dxy'), 'DX-Y.NYB');
});

// --- G-105: kendi listelerim -------------------------------------------------------------------

const API_LISTS = [
  { name: 'BIST30', symbols: ['THYAO.IS'], builtin: true },
  { name: 'Bankalar', symbols: ['ISCTR.IS', 'YOKBOYLE', 'THYAO.IS'], builtin: false },
  { name: 'Boş', symbols: [], builtin: false },
];

test('userLists: sadece kullanıcı listeleri, bilinmeyen sembol atlanır', () => {
  const lists = userLists(API_LISTS, SYMBOLS);
  assert.deepEqual(lists.map((l) => [l.key, l.label, l.name, l.user]),
    [['kullanici:Bankalar', 'Bankalar', 'Bankalar', true], ['kullanici:Boş', 'Boş', 'Boş', true]]);
  assert.deepEqual(lists[0].symbols.map((s) => s.symbol), ['ISCTR.IS', 'THYAO.IS']);
  assert.equal(lists[0].symbols[0].name, 'Türkiye İş Bankası (C)');
  assert.deepEqual(userLists(null, SYMBOLS), []);
});

test('chooseList: seçili liste sembolü içeriyorsa ya da kullanıcı listesiyse değişmez', () => {
  const lists = [...buildLists(SYMBOLS), ...userLists(API_LISTS, SYMBOLS)];
  assert.equal(chooseList(lists, 'kullanici:Boş', 'AAPL'), 'kullanici:Boş');
  assert.equal(chooseList(lists, 'kullanici:Bankalar', 'THYAO.IS'), 'kullanici:Bankalar');
  assert.equal(chooseList(lists, 'NASDAQ100', 'AAPL'), 'NASDAQ100');
});

test('chooseList: değilse sembolü içeren ilk hazır liste, o da yoksa seçili ya da varsayılan', () => {
  const lists = [...buildLists(SYMBOLS), ...userLists(API_LISTS, SYMBOLS)];
  assert.equal(chooseList(lists, 'BIST30', 'AAPL'), 'NASDAQ100');
  assert.equal(chooseList(lists, 'kullanici:Silinmiş', 'SAP.DE'), 'DAX40');
  assert.equal(chooseList(lists, 'BIST30', 'YOKBOYLE'), 'BIST30');
  assert.equal(chooseList(lists, 'kullanici:Silinmiş', 'YOKBOYLE'), DEFAULT_LIST);
});

test('listNameError: boş, uzun, "/" içeren ve var olan ad reddedilir', () => {
  const lists = [...buildLists(SYMBOLS), ...userLists(API_LISTS, SYMBOLS)];
  assert.equal(listNameError('   ', lists), 'Listenin adı boş olamaz.');
  assert.equal(listNameError('x'.repeat(41), lists), 'Listenin adı en fazla 40 karakter olabilir.');
  assert.equal(listNameError('a/b', lists), 'Listenin adında "/" olamaz.');
  assert.equal(listNameError(' Bankalar ', lists), 'Bu adla bir liste var: Bankalar');
  assert.equal(listNameError('Teknoloji', lists), null);
});

test('orderSymbols: kayıtlı sıra; yeni sembol sona, listeden kalkan atlanır (G-890)', () => {
  const items = ['A', 'B', 'C', 'D'].map((symbol) => ({ symbol }));
  const codes = (saved) => orderSymbols(items, saved).map((s) => s.symbol);
  assert.deepEqual(codes(['C', 'YOK', 'A']), ['C', 'A', 'B', 'D']);
  assert.deepEqual(codes(undefined), ['A', 'B', 'C', 'D']);
  assert.deepEqual(codes('bozuk'), ['A', 'B', 'C', 'D']);
  assert.deepEqual(items.map((s) => s.symbol), ['A', 'B', 'C', 'D']); // girdi değişmez
});

test('endeks vadelileri Endeksler yerine Vadeli listesinde; kısa kod gerçek sembolü bulur (G-893)', () => {
  const future = { symbol: 'ES=F', name: 'S&P 500 (vadeli)', asset_class: 'endeks', indices: [] };
  const members = Object.fromEntries(buildLists([...SYMBOLS, future]).map((l) => [l.key, l.symbols.map((s) => s.symbol)]));
  assert.deepEqual([members.endeks, members.vadeli, members.emtia], [['XU100.IS'], ['ES=F'], ['GC=F']]);
  assert.equal(displayCode('ES=F'), 'ES');
  assert.equal(resolveSymbol([...SYMBOLS, future], 'es'), 'ES=F');
});

test('tabLists: varsayılan altı liste, kayıtlı seçim ve silinmiş liste (G-895)', () => {
  const lists = [...buildLists(SYMBOLS), { key: 'kullanici:Benim', label: 'Benim', user: true, symbols: [] }];
  const labels = (saved) => tabLists(lists, saved).shown.map((l) => l.label);
  assert.deepEqual(labels(null), ['NASDAQ 100', 'S&P 500', 'DAX 40', 'FTSE 100', 'Emtia', 'Tahvil', 'Benim']);
  assert.deepEqual(labels(['tahvil', 'kullanici:Silinen', 'BIST30']), ['Tahvil', 'BIST 30']);
  assert.deepEqual(labels([]), []);
  const { shown, hidden } = tabLists(lists, ['tahvil']);
  assert.equal(shown.length + hidden.length, lists.length);
});

test('listNameError: büyük-küçük harf farkı yeni ad sayılmaz (G-1374)', () => {
  const lists = [{ name: 'Gecici10', user: true }, { name: 'Favoriler', user: true }];
  assert.equal(listNameError('gecici10', lists), 'Bu adla bir liste var: gecici10');
  assert.equal(listNameError('FAVORİLER', lists), 'Bu adla bir liste var: FAVORİLER');
  assert.equal(listNameError('Gecici1', lists), null);
});

test('G-1722: endeks listesinin başında endeksin kendisi; üyelere girmez, basınca liste değişmez', () => {
  const lists = buildLists(SYMBOLS);
  const by = (key) => lists.find((list) => list.key === key);
  assert.equal(by('BIST100').head.symbol, 'XU100.IS');
  assert.ok(!by('BIST100').symbols.some((s) => s.symbol === 'XU100.IS'));
  assert.equal(by('BIST30').head, undefined); // XU030.IS bu veride yok: satır çıkmaz
  assert.equal(by('emtia').head, undefined);
  assert.equal(chooseList(lists, 'BIST100', 'XU100.IS'), 'BIST100');
  assert.equal(chooseList(lists, 'BIST30', 'XU100.IS'), 'endeks');
});
