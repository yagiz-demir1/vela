// 11.12: strateji testinin raporu dosya olarak (önceden sadece komut satırında vardı).
// Rapor ekranda görünenden kurulur: özet satırı, kartlar, notlar, Sonuç sekmesindeki tablolar ve kod. Biçim
// Markdown (.md): her yerde açılır, metin düzenleyicide okunur, GitHub ve not uygulamaları tabloyu çizer.

const FOLD = { ç: 'c', ğ: 'g', ı: 'i', ö: 'o', ş: 's', ü: 'u', â: 'a', î: 'i', û: 'u' };

function cell(value) {
  const text = String(value ?? '').replace(/\s+/g, ' ').trim();
  return text === '' ? '–' : text.replace(/\|/g, '\\|');
}

/** Başlık ve satırlardan Markdown tablosu; satır yoksa boş metin. */
export function markdownTable(head, rows) {
  if (!rows.length) return '';
  const line = (values) => `| ${values.map(cell).join(' | ')} |`;
  return [line(head), `| ${head.map(() => '---').join(' | ')} |`, ...rows.map(line)].join('\n');
}

/**
 * Raporun metni. parts: {title, header, cards: [[ad, değer]], notes: [metin], tables: [{title, head, rows}],
 * code, created}. Boş tablo atlanır.
 */
export function reportMarkdown({ title, header, cards = [], notes = [], tables = [], code = '', created = '' }) {
  const out = [`# ${title || 'Strateji testi'}`, ''];
  if (header) out.push(header, '');
  if (cards.length) out.push(...cards.map(([label, value]) => `- **${label}:** ${value}`), '');
  if (notes.length) out.push('## Notlar', '', ...notes.map((text) => `- ${text.replace(/\s+/g, ' ').trim()}`), '');
  for (const table of tables) {
    const text = markdownTable(table.head, table.rows);
    if (text) out.push(`## ${table.title}`, '', text, '');
  }
  if (code.trim()) out.push('## Kod', '', '```python', code.replace(/\s+$/, ''), '```', '');
  out.push('---', '', `Velmast strateji testi raporu · ${created}. Geçmiş veride yapılmış bir testtir; `
    + 'gelecekteki sonucu göstermez ve yatırım tavsiyesi değildir.', '');
  return out.join('\n');
}

/** Dosya adı: velmast-rapor-<strateji>-<sembol>-<gün>.md (Türkçe harfler sadeleşir, işaretler tire olur). */
export function reportFileName(name, symbol, day, kind = 'rapor', extension = 'md') {
  const slug = String(name || '').toLocaleLowerCase('tr').replace(/[çğıöşüâîû]/g, (ch) => FOLD[ch] ?? ch)
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'strateji';
  const safeSymbol = String(symbol || '').replace(/[^A-Za-z0-9.=-]+/g, '') || 'sembol';
  return `velmast-${kind}-${slug}-${safeSymbol}-${day}.${extension}`;
}

/** Ekrandaki tablo → {head, rows} (thead ve tbody'deki görünen metin). */
export function tableParts(table) {
  if (!table || table.hidden) return { head: [], rows: [] };
  const head = [...table.querySelectorAll('thead th')].map((th) => th.textContent);
  const rows = [...table.querySelectorAll('tbody tr:not(.bugun-satiri)')] // "Bugün" satırı testin sonucu değil (G-1705)
    .map((tr) => [...tr.children].map((td) => td.textContent))
    .filter((row) => row.length === head.length);
  return { head, rows };
}

/** Metni dosya olarak indirir (tarayıcı ve uygulama penceresi). */
export function downloadText(text, fileName, type = 'text/markdown') {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
