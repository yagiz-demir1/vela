// Uzun Vade sayfalarının ortak para birimi ve para yazısı (G-2317). Seçim bu bilgisayarda hatırlanır.
import { element } from './dom.js';
import { locale } from './i18n.js';

const KEY = 'vela.uzun.para';
const CURRENCIES = ['EUR', 'USD', 'TRY'];

let chosen = null; // saklama kapalıysa da seçim bu açılışta geçerli

export function basketCurrency() {
  let saved = chosen;
  try { saved ??= localStorage.getItem(KEY); } catch { /* saklama kapalı */ }
  return CURRENCIES.includes(saved) ? saved : 'EUR';
}

export function chooseCurrency(value) {
  chosen = value;
  try { localStorage.setItem(KEY, value); } catch { /* saklama kapalı */ }
}

/** Sayfanın bu bilgisayarda hatırlanan seçimleri; yoksa ya da bozuksa boş. */
export function savedChoices(key) {
  try { return JSON.parse(localStorage.getItem(key)) ?? {}; } catch { return {}; }
}

/** 12345.6, EUR → "12.346 €". */
export const money = (value, currency) => value.toLocaleString(locale(), { style: 'currency', currency, maximumFractionDigits: 0 });

/** Kayıtlı sepetlerin seçim düğmeleri; `pick(ad)` basılınca çağrılır. */
export function basketButtons(baskets, chosen, pick) {
  return baskets.map(({ ad }) => {
    const button = element('button', 'secenek', ad);
    button.type = 'button';
    button.translate = false;
    button.setAttribute('aria-pressed', String(ad === chosen));
    button.addEventListener('click', () => pick(ad));
    return button;
  });
}
