// G-1385, G-1388: haber sayfalarının saat ve başlık yardımcıları (node --test).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { dayStart, setClockSettings } from '../../src/vela/web/static/js/clock.js';
import { headlineText } from '../../src/vela/web/static/js/format.js';

test('dayStart: gün, ayarlanan saat diliminde başlar', () => {
  setClockSettings({ zone: 'Europe/Istanbul' });
  assert.equal(dayStart('2026-12-23'), '2026-12-22T21:00:00Z');
  assert.equal(dayStart('2026-12-31', 1), '2026-12-31T21:00:00Z');
  setClockSettings({ zone: 'UTC' });
  assert.equal(dayStart('2026-12-23'), '2026-12-23T00:00:00Z');
  setClockSettings({ zone: 'Europe/Berlin' }); // 29.03.2026 02:00 yaz saatine geçiş
  assert.equal(dayStart('2026-03-29'), '2026-03-28T23:00:00Z');
  assert.equal(dayStart('2026-03-29', 1), '2026-03-29T22:00:00Z');
  setClockSettings({ zone: 'America/New_York' });
  assert.equal(dayStart('2026-11-01', 1), '2026-11-02T05:00:00Z');
});

test('headlineText: yalnız SEC etiketleri çevrilir, sembol ve madde numarası kalır', () => {
  const words = { 'Yönetici değişikliği': 'Management change', 'Kamuya açıklama (Reg FD)': 'Public disclosure (Reg FD)', 'Yıllık rapor (Kanada)': 'Annual report (Canada)' };
  const translate = (text) => words[text] ?? text;
  assert.equal(headlineText({ source: 'sec_edgar', title: 'CHD 8-K: Yönetici değişikliği (5.02); Kamuya açıklama (Reg FD) (7.01)' }, translate),
    'CHD 8-K: Management change (5.02); Public disclosure (Reg FD) (7.01)');
  assert.equal(headlineText({ source: 'sec_edgar', title: 'RY 40-F: Yıllık rapor (Kanada)' }, translate), 'RY 40-F: Annual report (Canada)');
  assert.equal(headlineText({ source: 'kap', title: 'THYAO Bildirim: Yönetici değişikliği' }, translate), 'THYAO Bildirim: Yönetici değişikliği');
});
