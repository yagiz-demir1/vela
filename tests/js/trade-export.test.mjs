// G-1420, G-1421: işlem listesinin CSV dosyası ve kâr faktörünün yazısı (node --test).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { tradesCsv } from '../../src/vela/web/static/js/trade-export.js';
import { reportFileName } from '../../src/vela/web/static/js/report-export.js';
import { profitFactorText } from '../../src/vela/web/static/js/trade-measures.js';

const TRADES = [
  { yon: 'uzun', giris_tarihi: '2024-01-02', giris_fiyati: 1234.5, cikis_tarihi: '2024-01-05', cikis_fiyati: 1300, getiri: 0.0530579, net_getiri: 0.051, en_kotu: -0.02, en_iyi: 0.08, gun: 3 },
  { yon: 'kisa', giris_tarihi: '2024-02-01', giris_fiyati: 10, cikis_tarihi: null, cikis_fiyati: null, getiri: -0.1, net_getiri: -0.101, en_kotu: -0.1, en_iyi: 0, gun: 0 },
];
const side = (trade) => (trade.yon === 'kisa' ? 'Kısa' : 'Uzun');
const same = (text) => text;

test('tradesCsv: Türkçede noktalı virgül ve ondalık virgül; açık işlemde çıkış boş', () => {
  const lines = tradesCsv(TRADES, side, same, 'tr').split('\r\n');
  assert.equal(lines[0], '\ufeff#;Yön;Giriş tarihi;Giriş fiyatı;Çıkış tarihi;Çıkış fiyatı;Getiri (%);Net getiri (%);En kötü nokta (%);En iyi nokta (%);Gün');
  assert.equal(lines[1], '1;Uzun;2024-01-02;1234,5;2024-01-05;1300;5,30579;5,1;-2;8;3');
  assert.equal(lines[2], '2;Kısa;2024-02-01;10;;;-10;-10,1;-10;0;0');
  assert.equal(lines.length, 4); // son satır boş
});

test('tradesCsv: İngilizcede virgül ve ondalık nokta; ayraç içeren metin tırnaklı', () => {
  const lines = tradesCsv(TRADES, () => 'a, "b"', same, 'en').split('\r\n');
  assert.equal(lines[1], '1,"a, ""b""",2024-01-02,1234.5,2024-01-05,1300,5.30579,5.1,-2,8,3');
});

test('tradesCsv: gün içi emirli testte çıkış nedeni sütunu', () => {
  const lines = tradesCsv([{ ...TRADES[0], neden: 'zarar kes' }, { ...TRADES[1], neden: '' }], side, same, 'tr').split('\r\n');
  assert.ok(lines[0].endsWith(';Gün;Çıkış nedeni'));
  assert.ok(lines[1].endsWith(';3;Zarar kes') && lines[2].endsWith(';0;'));
});

test('tradesCsv: başka parada ölçülen testte sütunların parası başlıkta', () => {
  const head = tradesCsv(TRADES, side, same, 'tr', { price: 'USD', result: 'TRY' }).split('\r\n')[0];
  assert.ok(head.includes(';Giriş fiyatı USD;') && head.includes(';Çıkış fiyatı USD;Getiri (%) TRY;Net getiri (%) TRY;'));
  assert.ok(head.endsWith('En iyi nokta (%) TRY;Gün'));
});

test('dosya adı işlem listesini söyler', () => {
  assert.equal(reportFileName('Kış yarısı', '^GDAXI', '2026-12-24', 'islemler', 'csv'), 'velmast-islemler-kis-yarisi-GDAXI-2026-12-24.csv');
});

test('profitFactorText: zarar eden işlem yoksa yazıyla, işlem yoksa –', () => {
  assert.equal(profitFactorText(null, 1), 'zararlı işlem yok');
  assert.equal(profitFactorText(null, null), '–');
  assert.notEqual(profitFactorText(1.5, 0.4), '–');
});

test('G-1472: saatlik testte gün yerine saat sütunu, tarihler saatiyle', () => {
  const trade = { ...TRADES[0], giris_tarihi: '2024-01-02 07:00', saat: 12, gun: 0 };
  const lines = tradesCsv([trade], side, same, 'tr').split('\r\n');
  assert.ok(lines[0].endsWith(';Süre (saat)') && lines[1].endsWith(';12'));
  assert.ok(lines[1].includes(';2024-01-02 07:00;'));
});
