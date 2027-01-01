// G-1725…G-1728: endeks sayfasının grafikleri ve "Son gün" satırı: eksen, aralık, katkı.
import test from 'node:test';
import assert from 'node:assert';
import { averageText, axisTicks, lastDay, lastYears, timeTicks } from '../../src/vela/web/static/js/index-overview.js';

const near = (actual, expected) => actual.forEach((value, i) => assert.ok(Math.abs(value - expected[i]) < 1e-9, `${actual}`));

test('axisTicks: eksen veriyi kapsar, en çok 6 çizgi', () => {
  near(axisTicks(0, 0.283), [0, 0.1, 0.2, 0.3]);
  near(axisTicks(-0.123, 0), [-0.15, -0.1, -0.05, 0]);
  near(axisTicks(-0.264, 0), [-0.3, -0.2, -0.1, 0]);
  near(axisTicks(0, 0.403), [0, 0.1, 0.2, 0.3, 0.4, 0.5]);
  near(axisTicks(0, 0), [0, 0.01]); // hiç düşüş yok: eksen yine çizilir
  for (const top of [0.013, 0.07, 0.19, 0.42, 0.9, 1.7, 4]) {
    const ticks = axisTicks(0, top);
    assert.ok(ticks.length <= 6 && ticks.at(-1) >= top - 1e-9, `${top}: ${ticks}`);
  }
});

test('lastYears: son günden geriye', () => {
  const days = ['2021-12-23', '2025-12-22', '2025-12-23', '2026-12-23'];
  assert.strictEqual(lastYears(days, 1), 2);
  assert.strictEqual(lastYears(days, 5), 0);
  assert.strictEqual(lastYears(['2023-02-27', '2023-02-28', '2024-02-29'], 1), 1); // 29 Şubat
});

test('timeTicks: 1 yılda çeyrek başları, 5 yılda yıllar', () => {
  const days = Array.from({ length: 365 }, (_, i) => new Date(Date.UTC(2026, 0, 2) + i * 864e5).toISOString().slice(0, 10));
  assert.deepStrictEqual(timeTicks(days, 1).map(({ index }) => days[index]), ['2026-04-01', '2026-07-01', '2026-10-01', '2027-01-01']);
  assert.match(timeTicks(days, 1).at(-1).label, /2027/);
  assert.deepStrictEqual(timeTicks(['2024-12-30', '2025-01-02', '2025-06-01', '2026-01-02'], 5).map(({ label }) => label), ['2025', '2026']);
});

test('averageText: ±%10 içi ortalamaya yakın', () => {
  assert.match(averageText(0.192, 0.16), /üstünde/);
  assert.match(averageText(0.165, 0.16), /yakın/);
  assert.match(averageText(0.1, 0.16), /altında/);
});

const members = ['A', 'B', 'C', 'D', 'E'].map((symbol) => ({ symbol, name: symbol }));
const rows = (changes, day = '2026-12-23') => new Map(changes.map((change, i) => ['ABCDE'[i], { '1g': change, last_date: day }]));
const own = { last: 1010, '1g': 0.01, last_date: '2026-12-23' };
const weights = { A: 0.5, B: 0.2, C: 0.1, D: 0.1, E: 0.1 };

test('lastDay: yükselen, düşen ve endeksi en çok oynatanlar (puan = önceki kapanış × ağırlık × değişim)', () => {
  const day = lastDay(members, rows([0.02, 0.01, -0.03, 0, null]), weights, own);
  assert.deepStrictEqual([day.up, day.down, day.flat], [2, 1, 1]);
  assert.deepStrictEqual(day.leaders.map(({ name }) => name), ['A', 'B']); // endeks yükseldi: yükseltenler
  near(day.leaders.map(({ points }) => points), [10, 2]);
  const fall = lastDay(members, rows([0.02, 0.01, -0.03, -0.5, null]), weights, { ...own, '1g': -0.01, last: 990 });
  assert.deepStrictEqual(fall.leaders.map(({ name }) => name), ['D', 'C']); // düştü: düşürenler
  near(fall.leaders.map(({ points }) => points), [-50, -3]);
});

test('lastDay: son günü endeksinkinden farklı hisse sayılmaz; ağırlık yoksa katkı yok', () => {
  const mixed = rows([0.02, 0.01, 0.01, 0.01, 0.01]);
  mixed.set('A', { '1g': 0.5, last_date: '2026-12-01' }); // işlemi durmuş hisse
  assert.deepStrictEqual([lastDay(members, mixed, weights, own).up, lastDay(members, mixed, {}, own).leaders.length], [4, 0]);
  const late = lastDay(members, rows([0.02, 0.01, 0.01, 0.01, 0.01], '2026-12-24'), weights, own);
  assert.deepStrictEqual([late.day, late.up, late.leaders.length], ['2026-12-24', 5, 0]); // endeksin kendi günü geride
  assert.strictEqual(lastDay(members, new Map(), weights, own), null);
});
