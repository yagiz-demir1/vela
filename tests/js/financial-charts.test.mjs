// G-102: Finansallar sekmesinin çubuk grafikleri (saf SVG üretimi).
import test from 'node:test';
import assert from 'node:assert';
import { axisTicks, barChartSvg, missingNote } from '../../src/vela/web/static/js/financial-charts.js';

const count = (svg, pattern) => (svg.match(pattern) || []).length;
const bars = (svg) => [...svg.matchAll(/<rect class="cubuk"[^>]*>/g)].map((m) => m[0]);
const attr = (tag, name) => Number.parseFloat(tag.match(new RegExp(`${name}="([-\\d.]+)"`))[1]);

test('her değer için bir çubuk; seri ve kategori işaretli', () => {
  const svg = barChartSvg({
    categories: ['2022', '2023', '2024'], divisor: 1e9,
    series: [{ name: 'Hasılat', color: '#8f8f8f', values: [260e9, 474e9, 690e9] },
             { name: 'Net kâr', color: '#26a69a', values: [80e9, 160e9, 227e9] }],
  });
  assert.ok(svg.startsWith('<svg'));
  assert.strictEqual(bars(svg).length, 6);
  assert.strictEqual(count(svg, /data-seri="Hasılat"/g), 3);
  assert.strictEqual(count(svg, /data-kategori="2024"/g), 2);
  // Büyük değer daha yüksek çubuk.
  const revenue = bars(svg).filter((b) => b.includes('Hasılat'));
  assert.ok(attr(revenue[2], 'height') > attr(revenue[0], 'height'));
});

test('eksi değer sıfır çizgisinin altında ve kırmızı; eksik değerde çubuk yok, – yazılı', () => {
  const svg = barChartSvg({
    categories: ['2020', '2021', '2022'], divisor: 1e9, valueLabels: true,
    signColors: { positive: '#26a69a', negative: '#ef5350' },
    series: [{ name: 'Serbest nakit akışı', values: [null, 31e9, -14e9] }],
  });
  const [positive, negative] = bars(svg);
  assert.strictEqual(bars(svg).length, 2);
  const zero = attr(svg.match(/<line class="sifir"[^>]*>/)[0], 'y1');
  assert.ok(attr(positive, 'y') + attr(positive, 'height') <= zero + 1e-9); // artı: sıfırın üstünde
  assert.ok(Math.abs(attr(negative, 'y') - zero) < 1e-9); // eksi: sıfırdan aşağı
  assert.ok(negative.includes('#ef5350') && positive.includes('#26a69a'));
  assert.ok(svg.includes('>31<') && svg.includes('>-14<') && svg.includes('>–<'));
});

test('hiç veri yoksa çubuk yok; metinler kaçışlı', () => {
  const svg = barChartSvg({ categories: ['<b>'], divisor: 1, series: [{ name: 'X', values: [null] }] });
  assert.strictEqual(bars(svg).length, 0);
  assert.ok(svg.includes('&lt;b&gt;') && !svg.includes('<b>'));
});

test('missingNote', () => {
  assert.strictEqual(missingNote(['2020', '2021'], [null, 5]), '2020 verisi bulunamadı: çubuk yok, değer –');
  assert.strictEqual(missingNote(['2020', '2021', '2022'], [null, null, 1]),
    '2020, 2021 verileri bulunamadı: çubuk yok, değer –');
  assert.strictEqual(missingNote(['2020'], [3]), '');
});

// 06.12: sağda ölçek (0'dan tepeye) ve eksi değerlerde kesikli sıfır çizgisi.
const scale = (svg) => [...svg.matchAll(/<text class="olcek"[^>]*>([^<]*)<\/text>/g)]
  .map((m) => ({ label: m[1], x: attr(m[0], 'x'), y: attr(m[0], 'y') }));
const zeroLine = (svg) => svg.match(/<line class="sifir"[^>]*>/)[0];

test('axisTicks: yuvarlak adımlar, sıfırı içerir, uçlar değerleri kapsar', () => {
  assert.deepStrictEqual(axisTicks(0, 690), [0, 200, 400, 600, 800]);
  assert.deepStrictEqual(axisTicks(-14, 31), [-20, 0, 20, 40]);
  assert.deepStrictEqual(axisTicks(0, 0.9), [0, 0.25, 0.5, 0.75, 1]);
  assert.deepStrictEqual(axisTicks(-7, 0), [-8, -6, -4, -2, 0]);
  assert.deepStrictEqual(axisTicks(0, 0), [0]); // veri yok
});

test('sağda ölçek: zeminde 0, tepede en büyük değeri kapsayan sayı', () => {
  const svg = barChartSvg({
    categories: ['2022', '2023', '2024'], divisor: 1e9,
    series: [{ name: 'Hasılat', color: '#8f8f8f', values: [260e9, 474e9, 690e9] }],
  });
  const ticks = scale(svg);
  assert.deepStrictEqual(ticks.map((t) => t.label), ['0', '200', '400', '600', '800']);
  // Ölçek çubukların sağında.
  const rightmost = Math.max(...bars(svg).map((b) => attr(b, 'x') + attr(b, 'width')));
  assert.ok(ticks.every((t) => t.x > rightmost));
  // 0 etiketi sıfır çizgisinin hizasında, sayılar yukarı doğru artar.
  const zero = attr(zeroLine(svg), 'y1');
  assert.ok(Math.abs(ticks[0].y - 4 - zero) < 1);
  assert.ok(ticks.every((t, i) => i === 0 || t.y < ticks[i - 1].y));
  // Çubuk boyu ölçeğe oturur: 690, 0–800 aralığının 690/800'ü.
  const plot = zero - (ticks.at(-1).y - 4);
  assert.ok(Math.abs(attr(bars(svg)[2], 'height') - plot * (690 / 800)) < 0.5);
  // Her ölçek sayısının soluk bir kılavuz çizgisi var (0 hariç: orada sıfır çizgisi).
  assert.strictEqual(count(svg, /<line class="izgara"/g), 4);
});

test('eksi değer varsa ölçek eksiye iner ve sıfır çizgisi kesikli', () => {
  const svg = barChartSvg({
    categories: ['2020', '2021', '2022'], divisor: 1e9, valueLabels: true,
    signColors: { positive: '#26a69a', negative: '#ef5350' },
    series: [{ name: 'Serbest nakit akışı', values: [null, 31e9, -14e9] }],
  });
  assert.deepStrictEqual(scale(svg).map((t) => t.label), ['-20', '0', '20', '40']);
  assert.match(zeroLine(svg), /stroke-dasharray="/);
  const zero = attr(zeroLine(svg), 'y1');
  assert.ok(Math.abs(scale(svg)[1].y - 4 - zero) < 1); // "0" yazısı kesikli çizginin hizasında
});

test('eksi değer yoksa sıfır çizgisi düz', () => {
  const svg = barChartSvg({ categories: ['2024'], divisor: 1, series: [{ name: 'X', color: '#fff', values: [5] }] });
  assert.doesNotMatch(zeroLine(svg), /stroke-dasharray/);
});

// G-923: "Tüm geçmiş" + çeyreklik (62 dönem): hasılat çubukları görünmüyor, yazılar üst üste biniyordu.
test('62 çeyrekte çubuklar görünür, yazılar birbirine binmez', () => {
  const categories = Array.from({ length: 62 }, (_, i) => `${2011 + Math.floor((i + 1) / 4)} Ç${((i + 1) % 4) + 1}`);
  const values = categories.map((_, i) => (i + 1) * 1e9);
  const svg = barChartSvg({ categories, divisor: 1e9, valueLabels: true,
    series: [{ name: 'Hasılat', color: '#8f8f8f', values }, { name: 'Net kâr', color: '#26a69a', values }] });
  assert.strictEqual(bars(svg).length, 124);
  assert.ok(bars(svg).every((bar) => attr(bar, 'width') > 0));
  assert.strictEqual(count(svg, /class="deger"/g), 0); // sığmaz: değer çubuğun ipucunda
  const labels = [...svg.matchAll(/<text class="kategori"[^>]*>([^<]*)</g)].map((m) => ({ text: m[1], x: attr(m[0], 'x') }));
  assert.ok(labels.length >= 4 && labels.every(({ text }) => /^\d{4}$/.test(text)));
  labels.slice(1).forEach((label, i) => assert.ok(label.x - labels[i].x >= 30));
  assert.strictEqual(labels.at(-1).text, categories.at(-1).slice(0, 4));
});

test('axisTicks: sıfırsız ölçek (oranlar)', () => {
  assert.deepStrictEqual(axisTicks(21, 34, 4, false), [20, 25, 30, 35]);
  assert.ok(axisTicks(5, 5, 4, false).length > 1);
});

test('decimals: hisse başı kâr iki ondalıkla yazılır', () => {
  const svg = barChartSvg({ categories: ['2023', '2024'], valueLabels: true, decimals: 2, series: [{ name: 'HBK', color: '#fff', values: [0.04, 0.23] }] });
  assert.ok(svg.includes('>0,04<') && svg.includes('>0,23<'));
});
