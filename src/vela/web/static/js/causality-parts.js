// Nedensellik (G-1792): blok listesi ile açılan blokun ortak parçaları.

import { element, span } from './dom.js';
import { ownText } from './event-parts.js';
import { percent, tone } from './format.js';
import { CAUSES } from './causality-blocks.js';
import { locale } from './i18n.js';

/** Payı ya da hareketi (yüzde puan) işaretiyle yazar. */
export const points = (value) => percent(value / 100, true);
/** Virgülden sonrası olmayan yüzde. */
export const whole = (value, signed = false) => percent(Math.round(value * 100) / 100, signed).replace(/[.,]0(?=\s?%?$)/, '');
export const numberText = (tag, value) => ownText(tag, tone(value), points(value));

const utc = (options) => new Intl.DateTimeFormat(locale(), { ...options, timeZone: 'UTC' });
const FORMATS = { day: utc({ day: 'numeric', month: 'short' }), full: utc({ day: 'numeric', month: 'short', year: 'numeric' }), month: utc({ month: 'short', year: 'numeric' }) };

/** `kind`: day (17 Nis), full (17 Nis 2024), month (Nis 2024). */
export const rangeText = (kind, from, to) => FORMATS[kind].formatRange(new Date(`${from}T00:00:00Z`), new Date(`${to}T00:00:00Z`));

export function linkButton(id, text, own) {
  const button = own ? ownText('button', 'nedensel-gecis', text) : element('button', 'nedensel-gecis', text);
  button.type = 'button';
  if (id) button.id = id;
  return button;
}

/** Ortadan iki yana çubuk: `most` bu karttaki en büyük değer. */
export function shareRow(name, value, most, group) {
  const row = element('span', 'nedensel-pay');
  const track = element('i');
  const bar = element('i', group);
  bar.style.width = `${Math.min(1, Math.abs(value) / (most || 1)) * 50}%`;
  bar.style[value < 0 ? 'right' : 'left'] = '50%';
  track.append(bar);
  row.append(span('', name), track, ownText('b', '', points(value)));
  return row;
}

export const causesSum = (shares) => CAUSES.reduce((sum, name) => sum + shares[name], 0);

export function errorBox(message, retry) {
  const status = element('p', 'nedensel-soluk', message);
  status.setAttribute('role', 'status');
  const button = element('button', 'dugme', 'Yeniden dene');
  button.type = 'button';
  button.addEventListener('click', retry);
  const box = element('div', 'nedensel-hata');
  box.append(status, button);
  return box;
}
