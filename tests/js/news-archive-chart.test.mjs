// G-1901: haber arşivi çiziminin gün hesapları (news-archive-chart.js). Python'daki tests/test_web_frontend.py çalıştırır.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { gapSpans, spanOf } from '../../src/vela/web/static/js/news-archive-chart.js';

const DAYS = ['2026-12-14', '2026-12-15', '2026-12-17', '2026-12-18'];

test('sürükleme hangi yöne olursa olsun aralık küçükten büyüğe yazılır', () => {
  assert.deepEqual([spanOf(1, 3), spanOf(3, 1), spanOf(2, 2)], [[1, 3], [1, 3], [2, 2]]);
});

test('eksik kayıt dönemi çizimdeki günlere oturur, çizimde günü olmayan dönem atlanır', () => {
  assert.deepEqual(gapSpans(DAYS, [['2026-12-15', '2026-12-17']]), [[1, 2]]);
  assert.deepEqual(gapSpans(DAYS, [['2026-12-16', '2026-12-30']]), [[2, 3]]);
  assert.deepEqual(gapSpans(DAYS, [['2026-12-16', '2026-12-16'], ['2026-12-20', '2026-12-21']]), []);
});
