// Nedensellik → Zincir (G-1617): A → B → C yolunda her halka ne kadar aktarıyor, sonunda ne kalıyor.

import { followChain } from './api.js';
import { badge } from './causality-file.js';
import { kindBadge } from './forecast-log.js';
import { rangeText, whole } from './causality-parts.js';
import { stat } from './causality-similar.js';
import { $, element, span, svgNode, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { percent, tone } from './format.js';
import { t } from './i18n.js';
import { amount, answerBox, missingLine, named, NAMES, optionList, pill, press, statusLine } from './series.js';

const READY = [
  ['Merkez faizinden emlağa', ['us3m', 'us5y', 'us10y', 'reit_rel']], ['Faiz beklentisinden emlağa', ['us5y', 'us10y', 'reit_rel']],
  ['Petrolden S&P 500’e', ['oil', 'energy', 'spx']], ['TCMB’den GYO’ya', ['tcmb', 'banks', 'gyo']],
];
const [FEWEST, MOST] = [2, 5];
const STATES = { strong: ['Güçlü', 'farkli'], middle: ['Orta', 'farkli'], weak: ['Zayıf', 'sirketten'], varies: ['Değişken', 'sirketten'], broken: ['Kopuk'] };

let links = [...READY[0][1]];
let answers;

const spread = (id, { low, high }) => `${amount(id, low, true)} … ${amount(id, high, true)}`;

function summary(answer) {
  const { step, total, direct, weakest, fit, since, until } = answer;
  const [first, last] = [links[0], links.at(-1)];
  const line = element('div', 'nedensel-az');
  const words = ownText('strong', '', `${t(NAMES[first])} ${amount(first, step)} → ${t(NAMES[last])} `);
  words.append(ownText('span', tone(total.value), amount(last, total.value, true)));
  line.append(words, tipMark(`Aynı haftanın hareketi, ${rangeText('month', since, until)}. Tahmin için kullanılmaz.`), kindBadge(answer.kind));
  const box = element('div', 'nedensel-sayilar');
  box.append(stat('Toplam belirsizlik', spread(last, total), 'Bütün halkaların belirsizliği birlikte, %90 aralık.'),
    stat('Doğrudan ölçüm', amount(last, direct.value, true), `İlk halka ile sonuç arasında, zincir kurmadan. %90 aralık: ${spread(last, direct)}. Zincirden çok uzaksa etki başka yoldan geçiyor.`),
    stat('En zayıf bağ', `${weakest + 1}. bağ`), stat('İlk halkanın payı', fit < 0.001 ? `< ${percent(0.001)}` : percent(fit), 'Sonucun oynamasının ne kadarını ilk halka tek başına açıklıyor.'));
  return [line, ...missingLine(answer), box];
}

function arrow() {
  const icon = svgNode('svg', { viewBox: '0 0 24 24', class: 'nedensel-ok', 'aria-hidden': 'true' });
  icon.append(svgNode('path', { d: 'M12 3v17M5 13l7 7 7-7' }));
  return icon;
}

/** İki halkanın arası: `found` yokken (ölçülmemişse) yalnız ok ve boş satır durur. */
function bond(id, found) {
  const row = element('div', 'nedensel-aktarim');
  row.append(arrow());
  if (!found) return row;
  const words = element('p');
  const range = element('small', 'nedensel-soluk');
  range.append(ownText('span', '', spread(id, found)), ' · ', span('', `oynamanın ${whole(found.fit)} kadarı`));
  words.append(ownText('b', tone(found.value), amount(id, found.value, true)), range);
  const [text, className] = STATES[found.state];
  row.append(words, badge(text, className));
  return row;
}

/** Yalnız araları yeniler: seçim kutuları yerinde kalır, açık liste kapanmaz ve odak kaybolmaz. */
function fillBonds(found = []) {
  $('nedensel-halkalar').querySelectorAll('.nedensel-aktarim').forEach((row, i) => row.replaceWith(bond(links[i + 1], found[i])));
}

function fillLinks() {
  const nodes = links.flatMap((id, i) => {
    const row = element('div', 'nedensel-durak');
    const select = optionList(`${i + 1}. halka`, named(Object.keys(NAMES)), id);
    select.dataset.halka = i;
    row.append(select);
    if (links.length > FEWEST) {
      const remove = pill('×');
      remove.dataset.cikar = i;
      remove.setAttribute('aria-label', 'Halkayı çıkar');
      row.append(remove);
    }
    return i ? [bond(id), row] : [row];
  });
  if (links.length < MOST) {
    const add = pill('+ Halka ekle');
    add.id = 'nedensel-halka-ekle';
    nodes.push(add);
  }
  $('nedensel-halkalar').replaceChildren(...nodes);
}

function result(answer) {
  fillBonds(answer.links);
  return answer.few ? [statusLine('Bu dönemde yeterli veri yok.'), ...missingLine(answer)] : summary(answer);
}

function show() {
  press($('nedensel-zincirler').children, (_, i) => READY[i][1].join() === links.join());
  fillBonds();
  if (new Set(links).size === links.length) {
    answers.show(links);
    return;
  }
  answers.show(null);
  $('nedensel-zincir-cevap').replaceChildren(statusLine('Aynı halka iki kez var. Birini değiştir.'));
}

export function openChain() {
  if ($('nedensel-zincir-cevap').firstChild) return;
  fillLinks();
  show();
}

export function setupChain() {
  answers = answerBox($('nedensel-zincir-cevap'), followChain, result);
  $('nedensel-zincirler').append(...READY.map(([name]) => pill(name)));
  $('nedensel-zincirler').addEventListener('click', (event) => {
    const place = [...$('nedensel-zincirler').children].indexOf(event.target.closest('button'));
    if (place < 0) return;
    links = [...READY[place][1]];
    fillLinks();
    show();
  });
  $('nedensel-halkalar').addEventListener('change', (event) => {
    links[event.target.dataset.halka] = event.target.value;
    show();
  });
  $('nedensel-halkalar').addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (!button) return;
    const adding = button.id === 'nedensel-halka-ekle';
    const place = adding ? links.length - 1 : Number(button.dataset.cikar);
    if (adding) links.splice(place, 0, Object.keys(NAMES).find((id) => !links.includes(id) && !id.endsWith('_rel')));
    else links.splice(place, 1);
    fillLinks();
    $('nedensel-halkalar').querySelector(`[data-halka="${Math.min(place, links.length - 1)}"]`).focus({ preventScroll: true });
    show();
  });
}
