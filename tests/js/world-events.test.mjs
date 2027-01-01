// G-1601: Haberler → Olaylar ekranının hesapları (world-events.js): süre, etki süresi, cetvel. Python'daki
// tests/test_web_frontend.py çalıştırır.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  dayCount, lengthText, eventLength, effectLength, rulerPositions, rulerTicks, filterRecords, sameStart,
} from '../../src/vela/web/static/js/world-events.js';
import { marketName } from '../../src/vela/web/static/js/event-parts.js';

const LIST = JSON.parse(readFileSync(new URL('../../src/vela/web/static/olaylar.json', import.meta.url), 'utf8')).records;
const record = (id) => LIST.find((row) => row.id === id);
const TODAY = '2026-12-26';

test('dayCount: iki uç gün de sayılır', () => {
  assert.equal(dayCount('2025-06-13', '2025-06-24'), 12);
  assert.equal(dayCount('2026-01-03', '2026-01-03'), 1);
  assert.equal(dayCount('2024-02-28', '2024-03-01'), 3); // artık yıl
});

test('lengthText: gün, ay, yıl ve ay; ay en yakına yuvarlanır', () => {
  assert.equal(lengthText('2025-06-13', '2025-06-24'), '12 gün');
  assert.equal(lengthText('2020-01-01', '2020-02-28'), '59 gün');
  assert.equal(lengthText('2026-04-08', '2026-07-08'), '3 ay');
  assert.equal(lengthText('2017-01-20', '2021-01-20'), '4 yıl'); // görev süresi
  assert.equal(lengthText('2022-02-24', '2026-12-26'), '4 yıl 10 ay');
  assert.equal(lengthText('2020-01-30', '2023-05-05'), '3 yıl 3 ay');
  assert.equal(lengthText('2020-01-10', '2020-12-30'), '1 yıl'); // 11 ay 21 gün
  assert.equal(lengthText('2020-01-31', '2021-02-28'), '1 yıl 1 ay'); // ay sonu taşmaz
});

test('eventLength: biten olay süresiyle, kaynaktaki gün sayısı ve bitişin ne olduğu ile', () => {
  assert.deepEqual(eventLength(record('israel-iran-2025'), TODAY, 'tr'),
    { text: '12 gün', detail: '13.06.2025 – 24.06.2025' });
  assert.equal(eventLength(record('karabakh-2020'), TODAY, 'tr').text, '44 gün'); // kaynak bir gün az sayar
  assert.deepEqual(eventLength(record('venezuela-2026'), TODAY, 'tr'), { text: '1 gün', detail: '03.01.2026' });
  const ceasefire = eventLength(record('iran-ceasefire-2026'), TODAY, 'tr');
  assert.deepEqual(ceasefire, { text: '3 ay', detail: '08.04.2026 – 08.07.2026 · Ateşkesin çöküşüne kadar' });
  assert.match(eventLength(record('iran-ceasefire-2026'), TODAY, 'en').detail, /Until the ceasefire collapsed$/);
});

test('eventLength: süren, kalıcı ve henüz başlamamış kayıtlar', () => {
  assert.deepEqual(eventLength(record('iran-war-2026'), TODAY, 'tr'),
    { text: 'Şimdiye kadar 10 ay', detail: '28.02.2026 – sürüyor' });
  const lasting = LIST.find((row) => row.status === 'lasting');
  assert.equal(eventLength(lasting, TODAY, 'tr').text, 'Kalıcı değişiklik');
  assert.deepEqual(eventLength(record('us-midterm-2026'), TODAY, 'tr'),
    { text: 'Henüz başlamadı', detail: 'Başlangıç: 03.01.2027' });
  assert.equal(eventLength(record('us-midterm-2026'), '2027-01-03', 'tr').text, 'Şimdiye kadar 1 gün');
  assert.match(eventLength(record('us-2024'), TODAY, 'tr').detail, /^20\.01\.2025/); // seçim günü değil görevin başı
});

test('eventLength: listedeki her kaydın süresi yazılabilir', () => {
  for (const row of LIST) {
    for (const language of ['tr', 'en', 'de']) {
      const { text, detail } = eventLength(row, TODAY, language);
      assert.ok(text && !/NaN|undefined|null|Invalid/.test(text + detail), `${row.id}: ${text} ${detail}`);
      assert.doesNotMatch(text, /(^|\D)0 /, row.id);
    }
  }
});

const market = (fields) => ({ symbol: '^GSPC', strength: 3, unusual: true, back: null, watched: 250, ...fields });

test('effectLength: dönen, dönmeyen, süren ve belirgin olmayan hareket', () => {
  assert.deepEqual(effectLength(market({ back: 28 })),
    { text: '28 işlem günü', detail: 'S&P 500 bu sürede eski seviyesine döndü' });
  assert.deepEqual(effectLength(market({})), { text: '1 yıldan uzun', detail: 'S&P 500 eski seviyesine dönmedi' });
  assert.deepEqual(effectLength(market({ watched: 40 })),
    { text: 'En az 40 işlem günü', detail: 'S&P 500 eski seviyesine henüz dönmedi' });
  assert.deepEqual(effectLength(market({ unusual: false, back: 6 })),
    { text: 'Belirgin etki yok', detail: 'S&P 500 her zamanki kadar oynadı' });
  assert.deepEqual(effectLength(market({ watched: 3, d1: -0.08, strength: null, unusual: false })), // bir hafta dolmadı
    { text: 'Ölçmek için erken', detail: 'En az 5 işlem günü gerekir' });
});

test('cetvel: yeni üstte, aralık zamana göre ama sınırlı', () => {
  const rows = [{ date: '2026-12-01' }, { date: '2026-11-30' }, { date: '2026-01-01' }, { date: '2001-01-01' }];
  const y = rulerPositions(rows);
  const gaps = y.slice(1).map((value, i) => value - y[i]);
  assert.ok(gaps[0] >= 52, 'satırlar üst üste binmez');
  assert.ok(gaps[1] >= gaps[0] && gaps[2] >= gaps[1]);
  assert.ok(gaps[2] <= 140, 'uzun boşluk sayfayı uzatmaz');
  assert.deepEqual(rulerPositions([]), []);
});

test('cetvel: her yıl başı bir kez çizilir ve yılı yazar', () => {
  const ticks = rulerTicks(LIST, rulerPositions(LIST));
  const years = ticks.filter((tick) => tick.year).map((tick) => tick.year);
  assert.deepEqual(years, Array.from({ length: 26 }, (_, i) => 2026 - i));
  assert.equal(new Set(ticks.map((tick) => tick.month)).size, ticks.length); // aynı ay iki kez çizilmez
  assert.ok(ticks.every((tick, i) => !i || tick.y >= ticks[i - 1].y));
});

test('süzgeç, aynı gün başlayan olaylar ve piyasa adları', () => {
  assert.equal(filterRecords(LIST, 'all').length, 71);
  assert.equal(filterRecords(LIST, 'event').length + filterRecords(LIST, 'election').length, 71);
  assert.deepEqual(sameStart(record('hormuz-2026'), LIST).map((row) => row.id), ['iran-war-2026']);
  assert.deepEqual(sameStart(record('israel-iran-2025'), LIST), []);
  for (const symbol of ['^GSPC', '^GDAXI', '^N225', 'BZ=F', 'CL=F', 'GC=F', '^FTSE', '^FCHI', '^BSESN', '000001.SS']) {
    assert.notEqual(marketName(symbol), symbol);
  }
});
