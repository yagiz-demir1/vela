// Stratejinin mumu kodun başındaki yorum satırındadır: "# Mum: 1w" (G-1770). Sunucu aynı satırı okur
// (`research/bars.py` `bar_of`): kaydedilen, gönderilen ya da takibe alınan strateji ölçüldüğü mumda çalışır.

import { $ } from './dom.js';

const LINE = /^# Mum: (1h|2h|4h|1d|1w)\s*$/;
const DISCOVERY = '# Keşif'; // research-saved.js'in satırları kodun en başında kalmalı
export const HOURLY_BARS = ['1h', '2h', '4h'];
const LABELS = { '1h': 'saatlik', '2h': '2 saatlik', '4h': '4 saatlik', '1d': 'günlük', '1w': 'haftalık' };

export const barLabel = (bar) => LABELS[bar ?? '1d'];

/** Birkaç sonucun ortak mum adı. */
export function barsLabel(bars) {
  const kinds = new Set(bars.map((bar) => bar ?? '1d'));
  return kinds.size > 1 ? 'günlük ve haftalık' : barLabel([...kinds][0]);
}

function barIndex(lines) {
  const code = lines.findIndex((line) => !line.startsWith('#'));
  return lines.slice(0, code < 0 ? lines.length : code).findIndex((line) => LINE.test(line));
}

/** Kodda yazan mum; yoksa null. */
export function barOf(code) {
  const lines = code.split('\n');
  const index = barIndex(lines);
  return index < 0 ? null : lines[index].match(LINE)[1];
}

/** Kod, başında verilen mumla; günlükte satır yazılmaz. */
export function withBar(code, bar) {
  const lines = code.split('\n');
  const index = barIndex(lines);
  if (index >= 0) lines.splice(index, 1);
  if (bar && bar !== '1d') lines.splice(Math.max(0, lines.findIndex((line) => !line.startsWith(DISCOVERY))), 0, `# Mum: ${bar}`);
  return lines.join('\n');
}

/** Strateji panelindeki kod, yanında seçili mumla. */
export const editorCode = () => {
  const code = $('strateji-kodu')?.value ?? '';
  return code.trim() ? withBar(code, $('strateji-mum').value) : '';
};
