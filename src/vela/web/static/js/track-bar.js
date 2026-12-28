// 0–100 arasındaki değer: çizgide yeri ve yanında yazısı (G-1992). RSI ve ucuzluktaki yüzdelik için.

import { element } from './dom.js';

/** `kind`: noktanın rengi ("yukari", "asagi", "uyari" ya da boş). */
export function trackBar(value, text, kind = '') {
  const box = element('span', `olcek ${kind}`.trim());
  const line = element('i');
  line.style.setProperty('--yer', `${Math.max(0, Math.min(100, value))}%`);
  box.append(line, element('b', '', text));
  return box;
}
