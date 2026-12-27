// Nedensellik → Soru sor (G-1616): "X bir haftada şu kadar oynayınca Y ne yaptı?" Hesap sunucudadır (`/api/questions/ask`).

import { askQuestion } from './api.js';
import { badge } from './causality-file.js';
import { errorBox, points, rangeText, whole } from './causality-parts.js';
import { axis, mark, stat } from './causality-similar.js';
import { $, element, span, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { decimal, isoDay, percent, tone } from './format.js';
import { t } from './i18n.js';

const NAMES = { // sunucudaki `causal/weekly.py` ile aynı kimlikler
  us10y: 'ABD 10 yıllık faizi', us5y: 'ABD 5 yıllık faizi', us3m: 'ABD 3 aylık faizi', tcmb: 'TCMB faizi', spx: 'S&P 500', vix: 'Korku endeksi (VIX)',
  dollar: 'Dolar endeksi', credit: 'Riskli şirket tahvilleri', oil: 'Brent petrol', copper: 'Bakır', gold: 'Altın', usdtry: 'Dolar/TL',
  reit: 'ABD emlak hisseleri', reit_rel: 'ABD emlak, borsadan farkı', builders: 'ABD konut üreticileri', energy: 'ABD enerji hisseleri',
  emerging: 'Gelişen ülke hisseleri', bist: 'BIST 100', banks: 'BIST bankalar', gyo: 'BIST GYO hisseleri', gyo_rel: 'BIST GYO, borsadan farkı',
};
const RATES = new Set(['us10y', 'us5y', 'us3m', 'tcmb']);
const TARGETS = ['reit', 'reit_rel', 'gyo', 'gyo_rel', 'builders', 'spx', 'energy', 'emerging', 'bist', 'banks', 'oil', 'gold', 'copper', 'dollar',
  'usdtry', 'us10y', 'us5y'];
const named = (ids) => ids.map((id) => [id, NAMES[id]]);
const PARTS = {
  cause: ['Neden', named(Object.keys(NAMES).filter((id) => !id.endsWith('_rel')))],
  size: ['Ne kadar', [['any', 'az da olsa'], ['clear', 'belirgin'], ['hard', 'sert']]],
  direction: ['Yön', [['up', 'artınca'], ['down', 'düşünce']]],
  target: ['Sonuç', named(TARGETS)],
  ahead: ['Ne zaman', [['0', 'aynı hafta'], ['1', 'sonraki hafta'], ['4', 'sonraki 4 hafta']]],
};
const SENTENCE = '{cause} bir haftada {size} {direction}, {target} {ahead} ne yaptı?';
const READY = [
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
const answers = new Map(); // sorulanlar; sayısı şans sınırını sıkılaştırır
const keyOf = (one) => Object.keys(PARTS).map((name) => one[name]).join('/');

const amount = (id, value) => (RATES.has(id) ? `${decimal(Math.round(value), true).replace(/[.,]00$/, '')} bp` : points(value));
const colored = (tag, id, value) => ownText(tag, tone(value), amount(id, value));

function fillSentence() {
  const nodes = t(SENTENCE).split(/\{(\w+)\}/).map((text, i) => {
    if (i % 2 === 0) return ownText('span', '', text);
    const [label, options] = PARTS[text];
    const select = element('select');
    select.dataset.parca = text;
    select.setAttribute('aria-label', label);
    select.append(...options.map(([value, name]) => {
      const option = element('option', '', name);
      option.value = value;
      return option;
    }));
    return select;
  });
  $('nedensel-cumle').replaceChildren(...nodes);
}

function verdict(answer) {
  const limit = Math.max(LIMIT / answers.size, FINEST);
  const chip = answer.n < FEW ? badge('Az örnek') : answer.chance >= limit ? badge('Etki görünmüyor')
    : answer.measured < 2 ? badge('Tek dönemde ölçüldü') : answer.steady ? badge('Tutarlı', 'farkli') : badge('Döneme göre değişiyor', 'sirketten');
  return [chip, tipMark(`Tutarlı: şans sınırını geçti ve ölçülen her dönemde aynı yönde. Sınır her yeni soruda sıkılaşır: şu an ${answers.size} soru, sınır ${percent(limit)}.`)];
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
    stat('En kötü … en iyi', range(worst, best)), stat(ahead === '4' ? 'Olağan 4 hafta' : 'Olağan hafta', amount(target, usual)),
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
  head.append(...['Hafta sonu', NAMES[cause], NAMES[target]].map((text) => element('th', '', text)));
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
  const missing = answer.prices_missing.length ? [element('p', 'nedensel-soluk', `Fiyatı alınamadı: ${answer.prices_missing.join(', ')}`)] : [];
  const line = element('div', 'nedensel-az');
  if (answer.few) {
    const words = element('strong', '', answer.n ? `Yalnız ${answer.n} örnek var` : 'Hiç örnek yok');
    words.append(tipMark(counted(answer)));
    line.append(words, badge('Ölçülemiyor'));
    return [line, ...missing, ...(answer.n ? [weekTable(answer)] : [])];
  }
  const fell = answer.down >= 0.5;
  const count = Math.round((fell ? answer.down : answer.up) * answer.n);
  const words = element('strong', '', `${answer.n} örnekte ${count} kez ${fell ? 'düştü' : 'yükseldi'}`);
  words.append(tipMark(counted(answer)));
  line.append(words, ...verdict(answer));
  const more = element('details');
  more.append(element('summary', '', 'Haftaları listele'), weekTable(answer));
  return [line, ...missing, cards(answer, ahead), ...periods(answer, ahead), more];
}

function status(text) {
  const line = element('p', 'nedensel-soluk', text);
  line.setAttribute('role', 'status');
  return line;
}

async function ask() {
  const asked = { ...question };
  const key = keyOf(asked);
  const still = () => keyOf(question) === key; // geç gelen cevap yeni sorunun altına yazılmasın
  const box = $('nedensel-cevap');
  if (asked.cause === asked.target) {
    box.replaceChildren(status('Neden ile sonuç aynı. Başka bir sonuç seç.'));
    return;
  }
  if (!answers.has(key)) {
    box.replaceChildren(status('Yükleniyor…'));
    try {
      answers.set(key, await askQuestion(asked));
    } catch (error) {
      if (still()) box.replaceChildren(errorBox(error.message, ask));
      return;
    }
  }
  if (still()) box.replaceChildren(...result(answers.get(key), asked));
}

function show() {
  if (question.cause === 'tcmb') question.size = 'any'; // her karar sayılır
  $('nedensel-cumle').querySelectorAll('select').forEach((select) => {
    select.value = question[select.dataset.parca];
    select.disabled = select.dataset.parca === 'size' && question.cause === 'tcmb';
  });
  [...$('nedensel-hazir').children].forEach((button, i) => button.setAttribute('aria-pressed', String(keyOf(READY[i][1]) === keyOf(question))));
  ask();
}

export function openQuestions() {
  if (!$('nedensel-cevap').firstChild) show();
}

export function setupQuestions() {
  fillSentence();
  $('nedensel-hazir').append(...READY.map(([name]) => {
    const button = element('button', '', name);
    button.type = 'button';
    return button;
  }));
  $('nedensel-hazir').addEventListener('click', (event) => {
    const place = [...$('nedensel-hazir').children].indexOf(event.target.closest('button'));
    if (place < 0) return;
    Object.assign(question, READY[place][1]);
    show();
  });
  $('nedensel-cumle').addEventListener('change', (event) => {
    question[event.target.dataset.parca] = event.target.value;
    show();
  });
}
