// Uzun Vade sayfalarının ortak para birimi ve para yazısı (G-2317). Seçim bu bilgisayarda hatırlanır.
import { locale } from './i18n.js';

const KEY = 'vela.uzun.para';
const CURRENCIES = ['EUR', 'USD', 'TRY'];

export function basketCurrency() {
  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch { /* saklama kapalı */ }
  return CURRENCIES.includes(saved) ? saved : 'EUR';
}

export function chooseCurrency(value) {
  try { localStorage.setItem(KEY, value); } catch { /* saklama kapalı */ }
}

/** 12345.6, EUR → "12.346 €". */
export const money = (value, currency) => value.toLocaleString(locale(), { style: 'currency', currency, maximumFractionDigits: 0 });
