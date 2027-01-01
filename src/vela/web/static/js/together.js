// Nedensellik → Sebepler birlikte (G-1617): bir varlığın haftalık oynamasını hangi sebep ne kadar açıklıyor.

import { explainTogether } from './api.js';
import { badge } from './causality-file.js';
import { kindBadge } from './forecast-log.js';
import { rangeText, whole } from './causality-parts.js';
import { $, element, span, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { percent, tone } from './format.js';
import { t } from './i18n.js';
import { amount, answerBox, missingLine, named, NAMES, optionList, pill, press, statusLine, TARGETS } from './series.js';

const CAUSES = ['us10y', 'spx', 'credit', 'dollar', 'vix', 'oil', 'copper', 'gold', 'usdtry', 'bist', 'emerging', 'tcmb'];
const MOST = 4;
const PERIODS = [['0', '2005–2017'], ['1', '2018–2024'], ['2', 'Son dönem']];
const STATES = { single: ['Tek dönemde ölçüldü'], steady: ['Tutarlı', 'farkli'], varies: ['Değişken', 'sirketten'], unclear: ['Belirsiz'] };
const REST = 'Açıklanamayan';

const state = { target: 'reit', period: '1', slots: ['spx', 'us10y', 'credit', 'dollar'] }; // yer = renk: sebep çıkınca ötekilerin rengi değişmez
const possible = (target) => CAUSES.filter((cause) => cause !== target && !(target === 'us5y' && cause === 'credit')); // tahvil serisi bu faizden hesaplanır
const chosen = () => state.slots.filter(Boolean);
const slotOf = (cause) => state.slots.indexOf(cause);

function usualCauses(target) {
  const wanted = ['gyo', 'gyo_rel', 'banks', 'bist', 'usdtry'].includes(target) ? ['bist', 'usdtry', 'spx', 'tcmb', 'emerging']
    : ['energy', 'oil', 'copper', 'gold'].includes(target) ? ['spx', 'oil', 'dollar', 'us10y', 'copper'] : ['spx', 'us10y', 'credit', 'dollar', 'oil'];
  return wanted.filter((cause) => possible(target).includes(cause)).slice(0, MOST);
}

const swatch = (cause) => span(`nedensel-renk ${cause ? `sebep-${slotOf(cause)}` : 'sebep-yok'}`);

function shareBar({ explained, causes }) {
  const bar = element('div', 'nedensel-pay-seridi');
  bar.append(...[...causes.map(({ name, share }) => [name, share]), [null, 1 - explained]].map(([name, share]) => {
    const part = swatch(name);
    part.style.flex = String(Math.max(share, 0.004));
    part.title = `${t(name ? NAMES[name] : REST)}: ${whole(share)}`;
    return part;
  }));
  bar.translate = false;
  return bar;
}

function causeRow(target, { name, share, size, effect, low, high, state: found }) {
  const row = element('div', 'nedensel-sebep');
  const does = element('span', 'nedensel-soluk');
  does.translate = false;
  does.append(`${amount(name, size)} → `, ownText('b', tone(effect), amount(target, effect)), ownText('span', '', ` (${amount(target, low)} … ${amount(target, high)})`));
  const [text, className] = STATES[found];
  row.append(swatch(name), element('b', '', NAMES[name]), ownText('b', '', whole(share)), does, badge(text, className));
  return row;
}

function headRow() {
  const row = element('div', 'nedensel-sebep nedensel-soluk');
  const effect = span('', 'Tek başına etkisi');
  effect.append(tipMark('Öteki sebepler aynı kalırken, bu sebebin olağan bir haftalık artışında varlığın ortalama değişimi. Parantez içi %90 aralık.'));
  const label = span('', 'Dönemler');
  label.append(tipMark('Tutarlı: her dönemde aynı yönde. Değişken: yönü dönmüş. Belirsiz: etkinin yönü bu dönemde ayırt edilemiyor.'));
  row.append(span(''), span('', 'Sebep'), span('', 'Pay'), effect, label);
  return row;
}

function barRow(label, value, most, text, className) {
  const row = element('div', 'nedensel-pay');
  const track = element('i');
  const bar = element('i', className);
  bar.style.width = `${(Math.abs(value) / (most || 1)) * 50}%`;
  bar.style[value < 0 ? 'right' : 'left'] = '50%';
  track.append(bar);
  row.append(label, track, ownText('b', '', text));
  return row;
}

function againstCard({ target, against }) {
  const card = element('section', 'nedensel-kutu');
  const heading = element('h2', '', 'Kaç sebep aynı hafta ters?');
  heading.append(tipMark('Ters: sebebin, bu varlığı aşağı iten yönde belirgin oynaması. Çubuk o haftaların ortalama değişimi, parantez hafta sayısı.'));
  const most = Math.max(...against.map(({ mean }) => Math.abs(mean)));
  card.append(heading, ...against.map(({ count, n, mean, down }) => {
    const label = element('span', '');
    label.append(span('', count ? `${count} sebep` : 'Hiçbiri'), ownText('span', 'nedensel-soluk', ` (${n})`));
    const row = barRow(label, mean, most, amount(target, mean), tone(mean));
    row.title = `${n} haftanın ${whole(down)} kadarında düştü`;
    return row;
  }));
  return card;
}

function weekCard({ target, causes, weeks }) {
  const card = element('section', 'nedensel-kutu');
  const list = optionList('Hafta', weeks.map(({ date, move }) => [date, `${rangeText('full', date, date)}: ${amount(target, move)}`]));
  list.translate = false;
  const body = element('div');
  const draw = () => {
    const { parts, rest } = weeks[list.selectedIndex];
    const rows = [...causes.map(({ name }, i) => [name, parts[i]]), [null, rest]];
    const most = Math.max(...rows.map(([, value]) => Math.abs(value)));
    body.replaceChildren(...rows.map(([name, value]) => barRow(span('', name ? NAMES[name] : REST), value, most, amount(target, value),
      name ? `sebep-${slotOf(name)}` : 'sebep-yok')));
  };
  list.addEventListener('change', draw);
  draw();
  card.append(element('h2', '', 'O hafta ne oldu?'), list, body);
  return card;
}

function result(answer) {
  if (answer.few) return [statusLine('Bu dönemde yeterli veri yok.'), ...missingLine(answer)];
  const { target, causes, explained, low, high } = answer;
  const line = element('div', 'nedensel-az');
  const words = element('strong', '', `${causes.length} sebep oynamanın ${whole(explained)} kadarını açıklıyor`);
  words.append(tipMark(`%90 aralık: ${percent(low)} … ${percent(high)}. Aynı haftanın hareketi ölçülür, sonraki haftanın tahmini değildir.`));
  line.append(words, kindBadge(answer.kind));
  const last = element('div', 'nedensel-sebep');
  last.append(swatch(null), element('b', '', REST), ownText('b', '', whole(1 - explained)));
  const main = element('section', 'nedensel-kutu');
  main.append(line, ...missingLine(answer), shareBar(answer), headRow(), ...causes.map((cause) => causeRow(target, cause)), last);
  const pair = element('div', 'nedensel-ikili');
  pair.append(againstCard(answer), weekCard(answer));
  return [main, pair];
}

let answers;

function show() {
  const full = chosen().length === MOST;
  $('nedensel-sebepler').replaceChildren(...named(possible(state.target)).map(([id, name]) => pill(name, id)));
  press($('nedensel-sebepler').children, (id) => slotOf(id) >= 0);
  [...$('nedensel-sebepler').children].forEach((button) => {
    const on = slotOf(button.dataset.sec) >= 0;
    button.disabled = on ? chosen().length === 1 : full;
    if (on) button.prepend(swatch(button.dataset.sec));
  });
  press($('nedensel-donemler').children, (id) => id === state.period);
  answers.show({ target: state.target, causes: chosen(), period: state.period });
}

export function openTogether() {
  if (!$('nedensel-birlikte-cevap').firstChild) show();
}

export function setupTogether() {
  answers = answerBox($('nedensel-birlikte-cevap'), explainTogether, result);
  const [before, after] = t('{target} neyle oynuyor?').split('{target}');
  const target = optionList('Sonuç', named(TARGETS), state.target);
  $('nedensel-varlik').replaceChildren(ownText('span', '', before), target, ownText('span', '', after));
  $('nedensel-donemler').append(...PERIODS.map(([id, name]) => pill(name, id)));
  target.addEventListener('change', () => {
    Object.assign(state, { target: target.value, slots: usualCauses(target.value) });
    show();
  });
  $('nedensel-sebepler').addEventListener('click', (event) => {
    const cause = event.target.closest('button')?.dataset.sec;
    if (!cause) return;
    const place = slotOf(cause);
    if (place >= 0) state.slots[place] = null;
    else state.slots[state.slots.indexOf(null)] = cause;
    show();
    $('nedensel-sebepler').querySelector(`[data-sec="${cause}"]`).focus({ preventScroll: true });
  });
  $('nedensel-donemler').addEventListener('click', (event) => {
    const period = event.target.closest('button')?.dataset.sec;
    if (!period) return;
    state.period = period;
    show();
  });
}
