// Nedensellik'in haftalık serileri (G-1616, G-1617): Soru sor, Sebepler birlikte ve Zincir'in ortak parçaları.

import { errorBox, points } from './causality-parts.js';
import { element } from './dom.js';
import { decimal } from './format.js';
import { locale } from './i18n.js';

export const NAMES = { // sunucudaki `causal/weekly.py` ile aynı kimlikler
  us10y: 'ABD 10 yıllık faizi', us5y: 'ABD 5 yıllık faizi', us3m: 'ABD 3 aylık faizi', tcmb: 'TCMB faizi', spx: 'S&P 500', vix: 'Korku endeksi (VIX)',
  dollar: 'Dolar endeksi', credit: 'Riskli şirket tahvilleri', oil: 'Brent petrol', copper: 'Bakır', gold: 'Altın', usdtry: 'Dolar/TL',
  reit: 'ABD emlak hisseleri', reit_rel: 'ABD emlak, borsadan farkı', builders: 'ABD konut üreticileri', energy: 'ABD enerji hisseleri',
  emerging: 'Gelişen ülke hisseleri', bist: 'BIST 100', banks: 'BIST bankalar', gyo: 'BIST GYO hisseleri', gyo_rel: 'BIST GYO, borsadan farkı',
};
export const RATES = new Set(['us10y', 'us5y', 'us3m', 'tcmb']);
export const TARGETS = ['reit', 'reit_rel', 'gyo', 'gyo_rel', 'builders', 'spx', 'energy', 'emerging', 'bist', 'banks', 'oil', 'gold', 'copper', 'dollar',
  'usdtry', 'us10y', 'us5y'];
export const named = (ids) => ids.map((id) => [id, NAMES[id]]);

const fine = new Intl.NumberFormat(locale(), { style: 'percent', minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: 'exceptZero' });

/** Serinin değişimi kendi biriminde: faiz baz puan, ötekiler yüzde. `small`: %1'den küçük değişim iki haneyle yazılır. */
export function amount(id, value, small = false) {
  if (RATES.has(id)) return `${decimal(Math.round(value), true).replace(/[.,]00$/, '')} bp`;
  return small && Math.abs(value) < 1 ? fine.format(value / 100) : points(value);
}

export function optionList(label, options, chosen) {
  const select = element('select');
  select.setAttribute('aria-label', label);
  select.append(...options.map(([value, name]) => {
    const option = element('option', '', name);
    option.value = value;
    return option;
  }));
  if (chosen) select.value = chosen;
  return select;
}

export function pill(text, key) {
  const button = element('button', '', text);
  button.type = 'button';
  if (key) button.dataset.sec = key;
  return button;
}

export function press(buttons, chosen) {
  [...buttons].forEach((button, i) => button.setAttribute('aria-pressed', String(chosen(button.dataset.sec, i))));
}

export function statusLine(text) {
  const line = element('p', 'nedensel-soluk', text);
  line.setAttribute('role', 'status');
  return line;
}

export const missingLine = ({ prices_missing: missing }) => (missing.length ? [element('p', 'nedensel-soluk', `Fiyatı alınamadı: ${missing.join(', ')}`)] : []);

/**
 * Cevapları saklayan kutu: aynı soru iki kez istenmez, geç gelen cevap yeni sorunun altına yazılmaz.
 * `fetcher(input)` sunucudan alır, `draw(answer, input)` kutunun içeriğini döndürür. `show` null ile çağrılırsa bekleyen cevap çizilmez.
 */
export function answerBox(box, fetcher, draw) {
  const known = new Map();
  let current = null;
  async function show(input) {
    const key = JSON.stringify(input);
    current = key;
    if (!input) return;
    if (!known.has(key)) {
      box.replaceChildren(statusLine('Yükleniyor…'));
      try {
        known.set(key, await fetcher(input));
      } catch (error) {
        if (current === key) box.replaceChildren(errorBox(error.message, () => show(input)));
        return;
      }
    }
    if (current === key) box.replaceChildren(...draw(known.get(key), input));
  }
  return { show, known };
}
