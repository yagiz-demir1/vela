// 11.12: strateji sonucunun Markdown raporu (report-export.js; node --test).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { markdownTable, reportMarkdown, reportFileName } from '../../src/vela/web/static/js/report-export.js';

test('markdownTable: başlık, ayraç ve satırlar; | kaçışlı, boş hücre –', () => {
  const text = markdownTable(['Metrik', 'Strateji'], [['Toplam getiri', '+%12,0'], ['a|b', '']]);
  assert.equal(text, '| Metrik | Strateji |\n| --- | --- |\n| Toplam getiri | +%12,0 |\n| a\\|b | – |');
});

test('markdownTable: satır yoksa boş metin', () => {
  assert.equal(markdownTable(['A'], []), '');
});

test('reportMarkdown: başlık, özet, notlar, tablolar ve kod sırayla', () => {
  const text = reportMarkdown({
    title: 'Ortalama kesişimi',
    header: 'THYAO.IS · Geliştirme dönemi',
    cards: [['Toplam getiri', '+%12,0'], ['Sharpe', '0,85']],
    notes: ['Not bir', 'Not iki'],
    tables: [{ title: 'Metrikler', head: ['Metrik', 'Strateji'], rows: [['Sharpe', '0,85']] },
      { title: 'Boş', head: ['A'], rows: [] }],
    code: 'def s(f, g, p):\n    return 1',
    created: '11.12.2026 06:00',
  });
  assert.match(text, /^# Ortalama kesişimi\n/);
  assert.ok(text.includes('THYAO.IS · Geliştirme dönemi'));
  assert.ok(text.includes('- **Toplam getiri:** +%12,0'));
  assert.ok(text.includes('## Notlar\n\n- Not bir\n- Not iki'));
  assert.ok(text.includes('## Metrikler\n\n| Metrik | Strateji |'));
  assert.ok(!text.includes('## Boş'));
  assert.ok(text.includes('```python\ndef s(f, g, p):\n    return 1\n```'));
  assert.ok(text.indexOf('## Notlar') < text.indexOf('## Metrikler'));
  assert.ok(text.includes('Velmast strateji testi raporu · 11.12.2026 06:00'));
  assert.ok(text.includes('yatırım tavsiyesi değildir'));
});

test('reportFileName: güvenli ad, sembol ve tarih', () => {
  assert.equal(reportFileName('Ortalama kesişimi / v2', 'THYAO.IS', '2026-12-11'),
    'velmast-rapor-ortalama-kesisimi-v2-THYAO.IS-2026-12-11.md');
  assert.equal(reportFileName('', '^GSPC', '2026-12-11'), 'velmast-rapor-strateji-GSPC-2026-12-11.md');
});
