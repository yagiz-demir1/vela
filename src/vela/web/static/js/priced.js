// Nedensellik → Ne kadarı fiyatlandı (G-1619): hisse hangi verilere bağlı, verinin son değişimi fiyatına yansıdı mı.
// Hisse ve "sektörü" seçimi Etkiler bölümüyle ortaktır (`subject`, `choose`).

import { fetchLinkedData } from './api.js';
import { badge } from './causality-file.js';
import { linkButton, points, rangeText, shareRow, whole } from './causality-parts.js';
import { stat } from './causality-similar.js';
import { $, element, span, svgNode, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { kindBadge, showForecasts } from './forecast-log.js';
import { percent, tone } from './format.js';
import { t } from './i18n.js';
import { drawPriced } from './priced-chart.js';
import { amount, answerBox, missingLine, NAMES, pill, press } from './series.js';

const DATA = { oil: NAMES.oil, gas: 'Doğal gaz', copper: NAMES.copper, gold: NAMES.gold, iron: 'Demir cevheri', tcmb: NAMES.tcmb };
const YIELDS = { rate10: [NAMES.us10y, 'Euro 10 yıllık faizi'], rate2: ['ABD 2 yıllık faizi', 'Euro 2 yıllık faizi'] };
const CURRENCIES = { us: NAMES.dollar, tr: NAMES.usdtry, de: 'Euro/dolar', uk: 'Sterlin/dolar', jp: 'Dolar/yen' };
const SIZES = { rate10: [25, 200, 5], rate2: [25, 200, 5], tcmb: [250, 1000, 50], currency: [5, 20, 1] }; // [düğmedeki değişim, kaydırıcının sınırı, adımı]
const USUAL_SIZE = [10, 50, 1];
const SPANS = [['1w', '1 hafta', 1, 26], ['1m', '1 ay', 4, 26], ['3m', '3 ay', 13, 52], ['6m', '6 ay', 26, 104]]; // [kimlik, ad, hafta, grafikte görünen hafta]
const VERDICTS = { reflected: ['Yansımış', 'farkli'], more: ['Beklenenden fazla', 'sirketten'], less: ['Tam yansımamış', 'sirketten'], unclear: ['Ayırt edilemiyor'],
  other: ['Başka nedenler baskın'] };
const Z90 = 1.645;

const state = { link: null, span: '1m' };
let answers;
let subject; // Etkiler'deki seçim: () => {symbol, name, sector, picked}

const isRate = (name) => name in YIELDS || name === 'tcmb';
const nameOf = (name, country) => DATA[name] ?? (name === 'currency' ? CURRENCIES[country] : YIELDS[name][country === 'de' ? 1 : 0]);
const COUNTRIES = { IS: 'tr', DE: 'de', L: 'uk', T: 'jp' };
/** Kayıttaki bağın adı; kur ve faizin adı hissenin ülkesine göredir. */
export const linkName = (name, symbol) => nameOf(name, COUNTRIES[symbol.split('.')[1]] ?? 'us');
/** Seçili süre; etkisi o kadar sürmeyen veride 1 ay (sunucu uzun süreyi göndermez). */
const spanOf = (link) => (link.spans[state.span] ? state.span : '1m');
/** Yolun son bölümü, başladığı haftada sıfır. */
const fromStart = (path, start) => path.slice(start).map((value) => ((100 + value) / (100 + path[start]) - 1) * 100);
const sizeOf = (name, value) => (isRate(name) ? amount('tcmb', value) : whole(value / 100, true));
/** Veri `size` kadar oynayınca hissenin değişimi, yüzde (`causal/linked.py` ile aynı logaritmik ölçek). */
const effect = (beta, name, size) => Math.expm1((beta * (isRate(name) ? size : 100 * Math.log1p(size / 100))) / 100) * 100;

function linkPill({ name, beta }, country) {
  const button = pill('', name);
  const [size] = SIZES[name] ?? USUAL_SIZE;
  const does = effect(beta, name, size);
  const line = ownText('span', '', `${sizeOf(name, size)} → `);
  line.append(ownText('em', tone(does), points(does)));
  button.append(element('b', '', nameOf(name, country)), line);
  return button;
}

function badges(link, { country, unlinked, weeks }) {
  const row = element('div', 'nedensel-az');
  const steady = badge(link.steady ? 'Tutarlı bağ' : 'Değişken bağ', link.steady ? 'farkli' : 'sirketten');
  const first = span('', '');
  first.append(steady, tipMark(link.steady ? 'Önceki iki beş yılda da aynı yönde.' : 'Son 5 yılda ölçülüyor; önceki yıllarda aynı değil ya da ölçülemiyor.'));
  row.append(first);
  if (link.from_sector) {
    const second = span('', '');
    second.append(badge('Sektöründen'), tipMark('Hissenin kendi bağı tek başına ölçülemiyor. Sektörünün bağı, hissenin sektörünü izlediği kadar alındı.'));
    row.append(second);
  }
  if (link.until !== weeks.at(-1)) row.append(span('nedensel-soluk', `Verinin son haftası: ${rangeText('full', link.until, link.until)}`));
  if (unlinked.length) {
    const rest = span('nedensel-soluk', `Bağı ölçülemeyen: ${unlinked.length}`);
    rest.append(tipMark(unlinked.map((name) => t(nameOf(name, country))).join(', ')));
    row.append(rest);
  }
  return row;
}

function chartBox(answer, link) {
  const [, , marked, seen] = SPANS.find(([id]) => id === spanOf(link));
  const start = Math.max(0, answer.weeks.length - 1 - seen);
  const weeks = answer.weeks.slice(start);
  const box = element('div');
  const svg = svgNode('svg', { class: 'nedensel-iki-yol', role: 'img', 'aria-label': 'Beklenen ve gerçekleşen' });
  const key = element('div', 'nedensel-anahtar');
  const paths = [['beklenen', fromStart(link.path, start), 'Beklenen'], ['gerceklesen', fromStart(answer.actual, start), 'Gerçekleşen']];
  const day = ownText('span', '', '');
  const values = paths.map(([className, , name]) => {
    const item = span('');
    const value = ownText('b', '', '');
    item.append(span(`nedensel-renk ${className}`), span('', name), value);
    key.append(item);
    return value;
  });
  key.append(day);
  const show = (i) => {
    paths.forEach(([, path], at) => { values[at].textContent = i === null || i >= path.length ? '' : ` ${points(path[i])}`; });
    day.textContent = i === null ? '' : rangeText('full', weeks[i], weeks[i]);
  };
  let drawn = 0;
  new ResizeObserver(() => {
    if (svg.clientWidth === drawn) return;
    drawn = svg.clientWidth;
    drawPriced(svg, { weeks, paths, marked }, show);
  }).observe(svg);
  box.append(svg, key);
  return box;
}

function pricedCard(answer, link) {
  const { moved, expected, actual, usual, verdict, kind } = link.spans[spanOf(link)];
  const card = element('section', 'nedensel-kutu');
  const head = element('div', 'nedensel-kutu-basi');
  const heading = element('h2', '', 'Şimdiye kadar ne kadarı yansıdı?');
  heading.append(tipMark('Beklenen: verinin değişimi × ölçülen bağ. Gerçekleşen: borsadan fark. Aradaki fark öteki nedenlerden gelir.'));
  const spans = element('div', 'nedensel-hap');
  spans.setAttribute('role', 'group');
  spans.setAttribute('aria-label', 'Süre');
  spans.append(...SPANS.filter(([id]) => link.spans[id]).map(([id, name]) => pill(name, id)));
  press(spans.children, (id) => id === spanOf(link));
  head.append(heading, kindBadge(kind, answer.track), spans);
  const numbers = element('div', 'nedensel-sayilar');
  const result = stat('Sonuç', '');
  result.lastChild.replaceWith(badge(...VERDICTS[verdict]));
  numbers.append(stat(nameOf(link.name, answer.country), amount(isRate(link.name) ? 'tcmb' : 'oil', moved)), result,
    stat('Olağan oynama', `±${whole(usual / 100)}`, 'Bu sürede kendiliğinden bu kadar oynar (haftaların %80’i). Beklenen etki bundan küçükse yansıyıp yansımadığı ayırt edilemez.'));
  const most = Math.max(Math.abs(expected), Math.abs(actual));
  const left = element('div');
  left.append(numbers, shareRow('Beklenen', expected, most, 'beklenen'), shareRow('Gerçekleşen', actual, most, 'gerceklesen'));
  const pair = element('div', 'nedensel-ikili');
  pair.append(left, chartBox(answer, link));
  card.append(head, pair);
  return card;
}

function tryCard(answer, { name, beta, error }) {
  const [size, most, step] = SIZES[name] ?? USUAL_SIZE;
  const card = element('section', 'nedensel-kutu nedensel-dene');
  const label = element('label');
  const chosen = ownText('b', '', '');
  const range = element('input');
  Object.assign(range, { type: 'range', min: -most, max: most, step, value: size });
  label.append(span('', nameOf(name, answer.country)), chosen, range);
  const line = element('p');
  const found = ownText('b', '', '');
  const around = ownText('span', 'nedensel-soluk', '');
  line.append(found, around, tipMark('Borsa yerinde kalırsa. Parantez içi %90 aralık. Aynı haftanın ilişkisi, gelecek haftanın tahmini değildir.'));
  const draw = () => {
    const value = Number(range.value);
    const does = effect(beta, name, value);
    const ends = [beta - Z90 * error, beta + Z90 * error].map((one) => effect(one, name, value)).sort((a, b) => a - b);
    chosen.textContent = sizeOf(name, value);
    range.setAttribute('aria-valuetext', chosen.textContent);
    found.textContent = points(does);
    found.className = tone(does);
    around.textContent = ` (${ends.map(points).join(' … ')})`;
  };
  range.addEventListener('input', draw);
  draw();
  const head = element('div', 'nedensel-kutu-basi');
  head.append(element('h2', '', 'Kendin dene'), kindBadge('relation'));
  card.append(head, label, line);
  return card;
}

function result(answer) {
  const { links, country, unlinked } = answer;
  $('nedensel-fiyat-kim').hidden = !answer.sector || subject().picked;
  if (!links.length) {
    const card = element('section', 'nedensel-kutu');
    const words = element('h2', '', 'Ölçülebilen bir veri bağı yok');
    words.append(tipMark(`${t('Son 5 yılın haftalık hareketi, borsanın etkisi çıkarılarak ölçüldü. Bakılanlar:')} ${unlinked.map((name) => t(nameOf(name, country))).join(', ')}`));
    card.append(words, linkButton('nedensel-fiyat-etkiler', 'Etkilerini gör ›'));
    return [...missingLine(answer), card];
  }
  const link = links.find(({ name }) => name === state.link) ?? links[0];
  const choices = element('div', 'nedensel-hap nedensel-veriler');
  choices.setAttribute('role', 'group');
  choices.setAttribute('aria-label', 'Bağlı olduğu veri');
  choices.append(...links.map((one) => linkPill(one, country)));
  press(choices.children, (name) => name === link.name);
  return [choices, badges(link, answer), ...missingLine(answer), pricedCard(answer, link), tryCard(answer, link)];
}

const show = async () => {
  const { symbol, name, sector, picked } = subject();
  $('nedensel-fiyat-ara').value = name;
  if (picked) $('nedensel-fiyat-kim').hidden = true; // cevabı beklemez: aranan sektörün tek hissesi yok
  press($('nedensel-fiyat-kim').children, (id) => (id === 'sector') === sector);
  await answers.show({ symbol, sector, day: new Date().toDateString() }); // açık kalan program ertesi gün yeniden sorar
  showForecasts();
};

/** Bölüm açılınca ve hisse değişince. */
export const openPriced = show;

/** `search(kutu, liste)`: hisse arama kutusunu bağlar; `choose(symbol, sector)`: ortak seçimi değiştirir. */
export function setupPriced({ current, search, choose, openEffects }) {
  subject = current;
  answers = answerBox($('nedensel-fiyat-cevap'), fetchLinkedData, result);
  const [before, after] = t('{stock} neye bağlı?').split('{stock}');
  $('nedensel-fiyat-once').textContent = before;
  $('nedensel-fiyat-sonra').textContent = after;
  $('nedensel-fiyat-kim').append(pill('Hisse', 'stock'), pill('Sektörü', 'sector'));
  search($('nedensel-fiyat-ara'), $('nedensel-fiyat-oneriler'));
  $('nedensel-fiyat-kim').addEventListener('click', (event) => {
    const who = event.target.closest('button')?.dataset.sec;
    if (who) choose(subject().symbol, who === 'sector');
  });
  $('nedensel-fiyat-cevap').addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (button?.id === 'nedensel-fiyat-etkiler') openEffects();
    const chosen = button?.dataset.sec;
    if (!chosen) return;
    if (SPANS.some(([id]) => id === chosen)) state.span = chosen;
    else state.link = chosen;
    show();
    $('nedensel-fiyat-cevap').querySelector(`[data-sec="${chosen}"]`).focus({ preventScroll: true });
  });
}
