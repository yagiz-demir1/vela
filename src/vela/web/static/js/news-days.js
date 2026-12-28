// Güne bölünen haber listelerinin (Başlıklar, Haber arşivi) ortak yazımları.

import { dayKey } from './calendar.js';
import { element } from './dom.js';
import { ownText } from './event-parts.js';
import { locale } from './i18n.js';

export const numberText = (value) => value.toLocaleString(locale());
export const dayText = (day, options) => new Intl.DateTimeFormat(locale(), { ...options, timeZone: 'UTC' }).format(new Date(`${day}T12:00:00Z`));
export const yearOf = (day) => (day.slice(0, 4) === dayKey(new Date()).slice(0, 4) ? {} : { year: 'numeric' }); // başka yılın tarihi yılıyla (G-1983)
export const longDay = (day) => dayText(day, { day: 'numeric', month: 'long', weekday: 'long', ...yearOf(day) });

/** Günün başlık satırı: tarih ve o günün başlık sayısı. */
export function dayRow(day, count, columns) {
  const cell = ownText('th', '', longDay(day));
  cell.colSpan = columns;
  cell.append(ownText('small', '', numberText(count)));
  const tr = element('tr', 'arsiv-gun-basligi');
  tr.dataset.gun = day;
  tr.append(cell);
  return tr;
}
