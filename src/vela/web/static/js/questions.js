// Nedensellik → Soru sor (G-1616, G-1794): "X bir haftada şu kadar oynayınca Y ne yaptı?" Hesap sunucudadır (`/api/questions/ask`).

import { askQuestion } from './api.js';
import { badge } from './causality-file.js';
import { kindBadge } from './forecast-log.js';
import { rangeText, whole } from './causality-parts.js';
import { axis, mark, stat } from './causality-similar.js';
import { $, element, span, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { isoDay, percent, tone } from './format.js';
import { t } from './i18n.js';
import { amount, answerBox, missingLine, named, NAMES, optionList, pill, press, RATES, statusLine, TARGETS } from './series.js';

const PARTS = {
  cause: ['Neden', named(Object.keys(NAMES).filter((id) => !id.endsWith('_rel')))],
  size: ['Ne kadar', [['any', 'az da olsa'], ['clear', 'belirgin'], ['hard', 'sert']]],
  direction: ['Yön', [['up', 'artınca'], ['down', 'düşünce']]],
  target: ['Sonuç', [['stock', 'Hisse'], ['stock_rel', 'Hisse, borsadan farkı'], ...named(TARGETS)]],
  ahead: ['Ne zaman', [['0', 'aynı hafta'], ['1', 'sonraki hafta'], ['4', 'sonraki 4 hafta']]],
};
const SENTENCE = '{cause} bir haftada {size} {direction}, {target} {ahead} ne yaptı?';
const READY = [
  ['Faiz artınca hisse, borsaya göre', { cause: 'us10y', size: 'clear', direction: 'up', target: 'stock_rel', ahead: '0' }],
  ['Petrol artınca hisse, borsaya göre', { cause: 'oil', size: 'clear', direction: 'up', target: 'stock_rel', ahead: '0' }],
  ['Faiz artınca emlak, borsaya göre', { cause: 'us10y', size: 'clear', direction: 'up', target: 'reit_rel', ahead: '0' }],
  ['Borsa etkisi çıkarılmadan', { cause: 'us10y', size: 'clear', direction: 'up', target: 'reit', ahead: '0' }],
  ['Bir hafta sonrası', { cause: 'us10y', size: 'clear', direction: 'up', target: 'reit_rel', ahead: '1' }],
  ['TCMB indirince GYO', { cause: 'tcmb', size: 'any', direction: 'down', target: 'gyo_rel', ahead: '0' }],
  ['Petrol sert düşünce', { cause: 'oil', size: 'hard', direction: 'down', target: 'energy', ahead: '0' }],
];
const FEW = 20;
const LIMIT = 0.05;
const FINEST = 0.0012; // ölçüm bundan küçük olasılığı ayırt edemez (yaklaşık bin kaydırma)
const JITTER = [-12, 6, -6, 12, 0];

const question = { ...READY[0][1] };
let answers; // sorulanların sayısı şans sınırını sıkılaştırır
let subject; // Etkiler'deki seçim: () => {symbol, name}
let shown; // cevabı çizilen hisse
const keyOf = (one) => Object.keys(PARTS).map((name) => one[name]).join('/');

const STOCK = new Set(['stock', 'stock_rel']);
const stockName = (id) => (id === 'stock' ? subject().name : t(`${subject().name}, borsadan farkı`));

const colored = (tag, id, value) => ownText(tag, tone(value), amount(id, value));

function fillSentence() {
  const nodes = t(SENTENCE).split(/\{(\w+)\}/).map((text, i) => {
    if (i % 2 === 0) return ownText('span', '', text);
    const [label, options] = PARTS[text];
    const select = optionList(label, options);
    select.dataset.parca = text;
    return text === 'target' ? [select, $('nedensel-soru-hisse')] : select;
  });
  $('nedensel-cumle').replaceChildren(...nodes.flat());
}

function verdict(answer) {
  const asked = answers.known.size;
  const limit = Math.max(LIMIT / asked, FINEST);
  const chip = answer.n < FEW ? badge('Az örnek') : answer.chance >= limit ? badge('Etki görünmüyor')
    : answer.measured < 2 ? badge('Tek dönemde ölçüldü') : answer.steady ? badge('Tutarlı', 'farkli') : badge('Döneme göre değişiyor', 'sirketten');
  return [chip, tipMark(`Tutarlı: şans sınırını geçti ve ölçülen her dönemde aynı yönde. Sınır her yeni soruda sıkılaşır: şu an ${asked} soru, sınır ${percent(limit)}.`)];
}

function counted({ cause, threshold }) {
  return cause === 'tcmb' ? 'TCMB’nin bu yöndeki her kararı sayılır.'
    : `Sayılan haftalar: ${t(NAMES[cause])} ${amount(cause, threshold)} ve ötesi.`;
}

function cards(answer, ahead) {
  const { target, median, mean, low, high, wide_low: wideLow, wide_high: wideHigh, worst, best, usual, chance } = answer;
  const range = (from, to) => `${amount(target, from)} … ${amount(target, to)}`;
  const box = element('div', 'nedensel-sayilar nedensel-altili');
  box.append(stat('Ortanca', amount(target, median), null, tone(median)), stat('Ortalama', amount(target, mean), null, tone(mean)),
    stat('Orta %50', range(low, high), `Örneklerin ortadaki yarısı bu aralıkta. Orta %80: ${range(wideLow, wideHigh)}`),
    stat('En kötü … en iyi', range(worst, best), STOCK.has(target) && 'Hissenin %60’tan sert oynadığı haftalar sayılmaz: çoğu fiyat verisinin hatasıdır.'),
    stat(ahead === '4' ? 'Olağan 4 hafta' : 'Olağan hafta', amount(target, usual)),
    stat('Şans eseri olma', chance < 0.001 ? `< ${percent(0.001)}` : percent(chance),
      'Aynı haftalar takvimde kaydırılınca bu kadar uzak bir ortalamanın çıkma sıklığı.'));
  return box;
}

function periodRow(period, answer, { at, ticks }) {
  const { cause, target, weeks } = answer;
  const row = element('div', 'nedensel-donem');
  const label = element('div', 'nedensel-soluk');
  label.append(ownText('b', '', rangeText('month', period.since, period.until)), element('br'), span('', `${period.n} örnek`));
  const ray = element('div', 'nedensel-ray');
  ray.translate = false;
  ray.append(...ticks.map((value) => mark(value ? 'cizgi' : 'cizgi sifir', at(value))), mark('bant', at(period.usual_low), at(period.usual_high)));
  weeks.filter(({ date }) => date >= period.since && date <= period.until).forEach((week, i) => {
    const dot = mark(`nokta ${tone(week.value)}`, at(week.value));
    dot.style.top = `calc(50% + ${JITTER[i % JITTER.length]}px)`;
    dot.title = `${isoDay(week.date)}: ${amount(target, week.value)} (${t(NAMES[cause])} ${amount(cause, week.cause)})`;
    ray.append(dot);
  });
  if (period.n > 2) ray.append(mark('ortanca', at(period.mean)));
  row.append(label, ray);
  return row;
}

function periods(answer, ahead) {
  const { target, periods: found, worst, best } = answer;
  const heading = element('h3', 'nedensel-sonra');
  const title = span('', 'Dönem dönem');
  title.append(tipMark(ahead === '0' ? 'Her nokta bir hafta. Gri bant olağan haftaların orta %80’i, dik çizgi örneklerin ortalaması.'
    : 'Her nokta bir hafta. Gri bant olağan haftaların orta %80’i, dik çizgi örneklerin ortalaması. Tahmin sayılır: 29.11.2024 sonrası okunmaz.'));
  heading.append(title);
  const scale = axis([{ wide_low: worst, wide_high: best, usual: 0 }, ...found.map((one) => ({ wide_low: one.usual_low, wide_high: one.usual_high, usual: one.usual }))]);
  const labels = element('div', 'nedensel-donem nedensel-aralik-ekseni');
  const ray = element('div', 'nedensel-ray');
  ray.append(...scale.ticks.map((value) => {
    const node = ownText('span', '', RATES.has(target) ? amount(target, value) : whole(value / 100, true));
    node.style.left = scale.at(value);
    return node;
  }));
  labels.append(ray);
  return [heading, ...found.map((one) => periodRow(one, answer, scale)), labels];
}

function weekTable({ cause, target, weeks }) {
  const table = element('table');
  const [top, body, head] = [element('thead'), element('tbody'), element('tr')];
  head.append(element('th', '', 'Hafta sonu'), element('th', '', NAMES[cause]),
    STOCK.has(target) ? ownText('th', '', stockName(target)) : element('th', '', NAMES[target]));
  body.append(...weeks.map((week) => {
    const row = element('tr');
    row.append(ownText('td', '', isoDay(week.date)), ownText('td', '', amount(cause, week.cause)), colored('td', target, week.value));
    return row;
  }));
  top.append(head);
  table.append(top, body);
  return table;
}

function result(answer, { ahead }) {
  const missing = missingLine(answer);
  const line = element('div', 'nedensel-az');
  if (answer.few) {
    const words = element('strong', '', answer.n ? `Yalnız ${answer.n} örnek var` : 'Hiç örnek yok');
    words.append(tipMark(counted(answer)));
    line.append(words, badge('Ölçülemiyor'), kindBadge(answer.kind, answer.track));
    return [line, ...missing, ...(answer.n ? [weekTable(answer)] : [])];
  }
  const fell = answer.down >= 0.5;
  const count = Math.round((fell ? answer.down : answer.up) * answer.n);
  const words = element('strong', '', `${answer.n} örnekte ${count} kez ${fell ? 'düştü' : 'yükseldi'}`);
  words.append(tipMark(counted(answer)));
  line.append(words, ...verdict(answer), kindBadge(answer.kind, answer.track));
  const more = element('details');
  more.append(element('summary', '', 'Haftaları listele'), weekTable(answer));
  return [line, ...missing, cards(answer, ahead), ...periods(answer, ahead), more];
}

function show() {
  if (question.cause === 'tcmb') question.size = 'any'; // her karar sayılır
  $('nedensel-cumle').querySelectorAll('select').forEach((select) => {
    select.value = question[select.dataset.parca];
    select.disabled = select.dataset.parca === 'size' && question.cause === 'tcmb';
  });
  press($('nedensel-hazir').children, (_, i) => keyOf(READY[i][1]) === keyOf(question));
  const { symbol, name } = subject();
  const stock = STOCK.has(question.target);
  shown = symbol;
  $('nedensel-soru-hisse').hidden = !stock;
  $('nedensel-soru-ara').value = name;
  const same = question.cause === question.target;
  answers.show(same ? null : { ...question, ...(stock && { symbol }) });
  if (same) $('nedensel-cevap').replaceChildren(statusLine('Neden ile sonuç aynı. Başka bir sonuç seç.'));
}

/** Bölüm açılınca ve hisse değişince. */
export function openQuestions() {
  if (shown !== subject().symbol) show();
}

/** `search(kutu, liste)`: hisse arama kutusunu bağlar. */
export function setupQuestions({ current, search }) {
  subject = current;
  answers = answerBox($('nedensel-cevap'), askQuestion, result);
  fillSentence();
  search($('nedensel-soru-ara'), $('nedensel-soru-oneriler'));
  $('nedensel-hazir').append(...READY.map(([name]) => pill(name)));
  $('nedensel-hazir').addEventListener('click', (event) => {
    const place = [...$('nedensel-hazir').children].indexOf(event.target.closest('button'));
    if (place < 0) return;
    Object.assign(question, READY[place][1]);
    show();
  });
  $('nedensel-cumle').addEventListener('change', (event) => {
    if (!event.target.dataset.parca) return; // hisse arama kutusu
    question[event.target.dataset.parca] = event.target.value;
    show();
  });
}
