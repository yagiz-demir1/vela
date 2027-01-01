// G-923: oran geçmişi grafikleri (aralık, ortanca, eksen, SVG).
import test from 'node:test';
import assert from 'node:assert';
import { PANELS, RANGES, formatDay, formatNumber, formatPanelValue, linePath, longTermStats, monthsBefore, nearest,
  panelSvg, positions, sparklineSvg, timeLabels, visibleRange, wheelRange } from '../../src/vela/web/static/js/financial-trends.js';

const panel = (key) => PANELS.find((item) => item.key === key);
function days(first, count) {
  const start = Date.parse(`${first}T00:00:00Z`);
  return Array.from({ length: count }, (_, i) => new Date(start + i * 864e5).toISOString().slice(0, 10));
}

test('monthsBefore: ayın olmayan günü ayın sonuna iner', () => {
  assert.strictEqual(monthsBefore('2026-12-18', 3), '2026-09-18');
  assert.strictEqual(monthsBefore('2026-03-31', 1), '2026-02-28');
  assert.strictEqual(monthsBefore('2024-02-29', 12), '2023-02-28');
});

test('süre düğmeleri: istenen 1, 3, 6 ay ve 1, 2, 5, 10 yıl', () => {
  assert.deepStrictEqual(RANGES.map(([, , months]) => months), [1, 3, 6, 12, 24, 60, 120, 0]);
});

test('visibleRange: süre, yakınlaştırma ve çeyreklik panelde en az 2 yıl', () => {
  const dates = days('2015-01-01', 4000);
  const at = ([a, b]) => [dates[a], dates[b]];
  const last = dates.at(-1);
  assert.deepStrictEqual(at(visibleRange(dates, '3a', null, panel('fk'))), [monthsBefore(last, 3), last]);
  assert.deepStrictEqual(at(visibleRange(dates, '3a', null, panel('tutar'))), [monthsBefore(last, 24), last]);
  assert.deepStrictEqual(at(visibleRange(dates, 'tum', null, panel('fk'))), [dates[0], last]);
  const zoom = ['2020-02-01', '2020-05-01'];
  assert.deepStrictEqual(at(visibleRange(dates, '5y', zoom, panel('peg'))), zoom);
  assert.deepStrictEqual(at(visibleRange(dates, '5y', zoom, panel('marj'))), ['2018-05-01', '2020-05-01']);
  // Geçmiş istenen süreden kısaysa baştan başlar.
  assert.deepStrictEqual(visibleRange(days('2026-01-01', 30), '10y', null, panel('fk')), [0, 29]);
});

test('longTermStats: ortanca hep son 10 yıldan; kısa geçmişte gerçek yıl sayısı', () => {
  const dates = days('2010-01-01', 5000);
  const values = dates.map((day) => (day < monthsBefore(dates.at(-1), 120) ? 1000 : 20));
  values[4999] = 30;
  const stats = longTermStats(dates, values, 30);
  assert.strictEqual(stats.median, 20); // 10 yıldan eski 1000'ler sayılmaz
  assert.strictEqual(stats.years, 10);
  assert.strictEqual(stats.lower, 100);
  assert.strictEqual(longTermStats(days('2023-01-01', 1096), Array(1096).fill(5), 5).years, 3);
  assert.strictEqual(longTermStats(dates, dates.map(() => null), null), null);
  assert.strictEqual(longTermStats(dates, values, null).lower, null); // bugün zararda: karşılaştırma yok
});

test('linePath: eksik günde çizgi kopar', () => {
  assert.strictEqual((linePath([1, 2, null, 3, 4], (v) => v).match(/M/g) || []).length, 2);
});

test('panelSvg: oranda ortanca ve bant, ölçek sıfıra inmez; tutarda sıfırdan başlar', () => {
  const dates = days('2026-01-01', 60);
  const values = dates.map((_, i) => 20 + (i % 7));
  const ratio = panelSvg(panel('fk'), dates, [values], longTermStats(dates, values, 22));
  assert.ok(ratio.svg.includes('class="ortanca"') && ratio.svg.includes('class="bant"'));
  assert.ok(!ratio.svg.includes('>0</text>') && !ratio.svg.includes('NaN'));
  assert.strictEqual(ratio.clipped, null);
  const total = panelSvg(panel('tutar'), dates, [values, values, values].map((v) => v.map((x) => x * 1e9)), null, { divisor: 1e9 });
  assert.ok(total.svg.includes('>0</text>') && !total.svg.includes('class="ortanca"'));
  assert.strictEqual((total.svg.match(/class="bag"/g) || []).length, 3);
});

test('panelSvg: tek bir uç değer ölçeği bozmaz, gerçek tepe bildirilir; değer yoksa null', () => {
  const dates = days('2026-01-01', 100);
  const values = dates.map((_, i) => (i === 50 ? 900 : 1 + (i % 5) / 10));
  const { svg, clipped } = panelSvg(panel('peg'), dates, [values], longTermStats(dates, values, 1));
  assert.strictEqual(clipped, 900);
  const scale = [...svg.matchAll(/class="olcek"[^>]*>([^<]*)</g)].map((m) => Number.parseFloat(m[1].replace(',', '.')));
  assert.ok(Math.max(...scale) < 5, String(scale));
  assert.strictEqual(panelSvg(panel('peg'), dates, [dates.map(() => null)], null), null);
  // Hiç değişmeyen oran (tek değer) da çizilir.
  assert.ok(!panelSvg(panel('fk'), dates, [dates.map(() => 5)], null).svg.includes('NaN'));
});

test('zaman yazıları seyrek ve aralığa göre yıl, ay ya da gün', () => {
  for (const count of [20, 200, 4000]) {
    const labels = timeLabels(days('2014-06-01', count));
    assert.ok(labels.length >= 2, String(count));
    labels.slice(1).forEach((label, i) => assert.ok(label.x - labels[i].x >= 60));
  }
  assert.match(timeLabels(days('2014-06-01', 4000))[0].text, /^\d{4}$/);
});

test('nearest, positions ile tersine döner ve kenarda kalır; değer biçimleri', () => {
  const xs = positions(days('2026-01-01', 100));
  for (const i of [0, 17, 99]) assert.strictEqual(nearest(xs[i], xs), i);
  assert.strictEqual(nearest(-50, xs), 0);
  assert.strictEqual(nearest(1e5, xs), 99);
  assert.strictEqual(formatPanelValue(-9.61, panel('marj')), '-%9,6');
  assert.strictEqual(formatPanelValue(null, panel('fk')), '–');
  assert.strictEqual(formatPanelValue(0.954, panel('peg')), '0,95');
  assert.strictEqual(formatPanelValue(235e9, panel('tutar'), 1e9), '235');
  assert.strictEqual(formatPanelValue(31.94, panel('marj')), '%31,9');
  assert.strictEqual(formatNumber(1234.56), '1.234,6');
  assert.match(formatDay('2024-08-09'), /9 Ağu 2024/);
});

test('panelSvg: uç değerler günlerin %8\'iyse de kesilir; eksi oranlar kesilmez', () => {
  const dates = days('2026-01-01', 100);
  const values = dates.map((_, i) => (i < 8 ? 900 : 10 + (i % 3)));
  const { svg, clipped } = panelSvg(panel('fk'), dates, [values], longTermStats(dates, values, 10));
  const scale = [...svg.matchAll(/class="olcek"[^>]*>([^<]*)</g)].map((m) => Number.parseFloat(m[1]));
  assert.ok(clipped === 900 && Math.max(...scale) <= 20, String(scale));
  const negative = dates.map((_, i) => -5 + (i % 5));
  assert.strictEqual(panelSvg(panel('fd_favok'), dates, [negative], longTermStats(dates, negative, -5)).clipped, null);
});

test('wheelRange: yakınlaşınca aralık daralır, imlecin günü içinde kalır; sınırlar aşılmaz', () => {
  assert.deepStrictEqual(wheelRange(100, 200, 150, 0.5, 1000), [125, 175]);
  assert.deepStrictEqual(wheelRange(900, 999, 950, 4, 1000), [750, 999]);
  // Çeyreklik panelde imleç ortak aralığın dışındaysa aralık geçmişe kaymaz, kendi içinde daralır.
  assert.deepStrictEqual(wheelRange(800, 900, 500, 0.5, 1000), [800, 850]);
});

test('G-1195: tahmini FAVÖK noktalı çizgi, yıllık kesin değer dolu nokta', async () => {
  const { splitEstimated } = await import('../../src/vela/web/static/js/financial-trends.js');
  const values = [null, 20, 20, 21, 22, 23, 19, 19, 18];
  const flags = [false, false, false, true, true, true, false, false, true];
  const { exact, guess, dots } = splitEstimated(values, flags);
  assert.deepStrictEqual(exact, [null, 20, 20, null, null, null, 19, 19, null]);
  assert.deepStrictEqual(guess, [null, null, 20, 21, 22, 23, 19, 19, 18]); // iki yandaki kesin günle birleşir
  assert.deepStrictEqual(dots, [1, 6]);
  assert.deepStrictEqual(splitEstimated(values, values.map(() => false)), { exact: values, guess: null, dots: [] });
  const dates = days('2026-01-01', values.length);
  const drawn = panelSvg(panel('fd_favok'), dates, [values], null, { estimated: { fd_favok: flags } }).svg;
  assert.strictEqual((drawn.match(/class="egilim tahmini"/g) ?? []).length, 1);
  assert.strictEqual((drawn.match(/class="kesin"/g) ?? []).length, 2);
  assert.ok(!panelSvg(panel('fd_favok'), dates, [values], null).svg.includes('tahmini')); // bayrak yoksa eskisi gibi
});

test('G-1887: büyüme ve kârlılık bilanço başına bir nokta; tahmini FAVÖK içi boş', () => {
  const axis = days('2025-01-01', 400);
  const reports = [axis[60], axis[150], axis[240]];
  const { svg } = panelSvg(panel('marj'), reports, [[20, 21, 22], [10, null, 12], [5, -6, 7]], null,
    { axis, estimated: { favok_marj: [false, false, true] } });
  assert.strictEqual((svg.match(/<circle class="nokta/g) ?? []).length, 8); // eksik değer nokta olmaz
  assert.strictEqual((svg.match(/class="nokta bos" data-seri="favok_marj"/g) ?? []).length, 1);
  assert.ok(!svg.includes('class="egilim"') && svg.includes('-%'));
  // Noktanın yeri bilançonun açıklandığı gündür: eksen bütün günleri kapsar.
  const xs = positions(reports, 900, axis);
  const all = positions(axis, 900);
  assert.deepStrictEqual(xs, [all[60], all[150], all[240]]);
});

test('küçük geçmiş çizgisi: tek değerde çizilmez', () => {
  assert.strictEqual(sparklineSvg(days('2026-01-01', 2), [null, 5]), '');
  assert.ok(sparklineSvg(days('2026-01-01', 3), [4, 5, 6]).includes('<path'));
});
