// Nedensellik (G-1792): açılan blokun altında ona benzeyen geçmiş günler ve sonrasında ne olduğu.
// Sayılar `/api/causality/{sembol}/similar`dan gelir; 8'den az örnekte aralık verilmez, günler listelenir.

import { element, span, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { decimal, isMissing, isoDay } from './format.js';
import { badge } from './causality-file.js';
import { kindBadge } from './forecast-log.js';
import { errorBox, numberText, points, rangeText, whole } from './causality-parts.js';

const RARE = 0.01; // dört aralığa birden bakıldığı için %5 değil
const STEPS = [1, 2, 5, 10, 20, 50, 100, 200, 500];
const MOST_TICKS = 5;

function choice(peers) {
  const box = element('div', 'nedensel-hap');
  box.setAttribute('role', 'group');
  box.setAttribute('aria-label', 'Kimin günleri');
  box.append(...[['own', 'Bu hisse', !peers], ['peers', 'Sektördeki hisseler', peers]].map(([id, text, chosen]) => {
    const button = element('button', '', text);
    button.type = 'button';
    button.dataset.benzer = id;
    button.setAttribute('aria-pressed', String(chosen));
    return button;
  }));
  return box;
}

export function stat(name, value, tip, className = '') {
  const cell = element('div');
  const label = element('small', '', name);
  if (tip) label.append(tipMark(tip));
  cell.append(label, element('b', className, value));
  return cell;
}

function stats({ n, down, milder, typical, back }) {
  const box = element('div', 'nedensel-sayilar');
  const [hard, soft] = down ? [typical.low, typical.high] : [typical.high, typical.low];
  const returned = !back ? 'yok' : back.median === null ? '1 yılı aşıyor' : `${back.median} gün`;
  box.append(stat('Örnek', `${n} gün`),
    stat(down ? 'O günkü düşüş, ortanca' : 'O günkü çıkış, ortanca', points(typical.median), `En sert ${points(hard)}, en hafif ${points(soft)}`, down ? 'asagi' : 'yukari'),
    stat('Bu günün yeri', `${milder} örnekten sert`),
    stat(down ? 'Toparlanma, ortanca' : 'Geri verme, ortanca', returned, back
      && `Hareketten önceki fiyata dönene kadar geçen işlem günü. 20 günde dönen ${whole(back.month)}, 1 yılda dönen ${whole(back.within)}.`));
  return box;
}

/** Bütün satırların ortak ekseni: 0 her zaman içindedir. */
export function axis(rows) {
  const low = Math.min(0, ...rows.map((row) => Math.min(row.wide_low, row.usual)));
  const high = Math.max(0, ...rows.map((row) => Math.max(row.wide_high, row.usual)));
  const room = (high - low || 1) * 0.06;
  const [from, to] = [low - room, high + room];
  const step = STEPS.find((size) => (to - from) / size <= MOST_TICKS) ?? STEPS.at(-1);
  const ticks = [];
  for (let value = Math.ceil(from / step) * step; value <= to; value += step) ticks.push(value);
  return { at: (value) => `${((value - from) / (to - from)) * 100}%`, ticks };
}

export function mark(className, left, right) {
  const node = element('i', className);
  node.style.left = left;
  if (right !== undefined) node.style.width = `calc(${right} - ${left})`;
  return node;
}

function rangeRow(row, { at, ticks }) {
  const node = element('div', 'nedensel-aralik');
  const ray = element('div', 'nedensel-ray');
  ray.append(...ticks.map((value) => mark(value ? 'cizgi' : 'cizgi sifir', at(value))), mark('genis', at(row.wide_low), at(row.wide_high)),
    mark('orta', at(row.low), at(row.high)), mark('ortanca', at(row.median)), mark('olagan', at(row.usual)));
  const words = element('div', 'nedensel-soluk');
  words.append(span('', 'ortanca'), ' ', ownText('b', '', points(row.median)), ' · ', span('', `${whole(row.down)} düştü`), element('br'),
    span('', `en kötü ${points(row.worst)}`), ' · ', span('', `en iyi ${points(row.best)}`));
  node.append(element('b', '', `${row.days} gün`), ray, words);
  return node;
}

function ranges(rows) {
  const heading = element('h3', 'nedensel-sonra');
  const title = span('', 'Sonrasında ne oldu?');
  title.append(tipMark('Parlak bant örneklerin orta yarısı, soluk bant orta %80’i. Çizgi ortanca, halka olağan günlerin ortancası. Farklı: rastgele günlerde %1’den az çıkar.'));
  const rare = rows.filter((row) => row.chance < RARE);
  heading.append(title, ...(rare.length ? rare.map((row) => badge(`${row.days} gün sonrası olağandan farklı`, 'farkli')) : [badge('Olağan günlerden farkı yok')]));
  const scale = axis(rows);
  const labels = element('div', 'nedensel-aralik-ekseni');
  const ray = element('div', 'nedensel-ray');
  ray.append(...scale.ticks.map((value) => {
    const node = ownText('span', '', whole(value / 100, true));
    node.style.left = scale.at(value);
    return node;
  }));
  labels.append(ray);
  return [heading, ...rows.map((row) => rangeRow(row, scale)), labels];
}

function dayTable(days, peers, nameOf) {
  const table = element('table');
  const head = element('tr');
  head.append(...['Tarih', 'O gün', '5 gün sonra', '20 gün sonra'].map((text) => element('th', '', text)));
  const rows = days.map((day) => {
    const row = element('tr');
    const first = ownText('td', '', isoDay(day.date));
    if (peers) first.append(' ', span('nedensel-soluk', `${nameOf(day.symbol)}${day.count > 1 ? ` +${day.count - 1}` : ''}`));
    row.append(first, ...[day.move, day.after['5'], day.after['20']].map((value) => (isMissing(value) ? element('td', 'nedensel-soluk', 'yok') : numberText('td', value))));
    return row;
  });
  const [top, body] = [element('thead'), element('tbody')];
  top.append(head);
  body.append(...rows);
  table.append(top, body);
  return table;
}

function found(answer, peers, nameOf) {
  if (answer.few) {
    const line = element('p', 'nedensel-az');
    line.append(element('strong', '', answer.n ? `${answer.n} benzer gün var` : 'Benzer gün yok'), badge('Örnek az', 'sirketten'));
    return answer.n ? [line, dayTable(answer.days, peers, nameOf)] : [line];
  }
  const more = element('details');
  more.append(element('summary', '', 'Son örnekleri listele'), dayTable(answer.days, peers, nameOf));
  return [stats(answer), ...(answer.after.length ? ranges(answer.after) : []), more];
}

/** `state`: {peers, answer, error}; ikisi de yoksa yükleniyordur. `choices`: sektördeki hisselere de bakılabilir. */
export function fillSimilar(box, block, state, { choices, nameOf, retry }) {
  const { peers, answer, error } = state;
  const top = element('div', 'nedensel-kutu-basi');
  const title = element('h2', '', 'Benzer geçmiş günler');
  const size = answer ? ` Bu gün olağanın ${decimal(answer.times)} katı.` : '';
  title.append(tipMark(`Aynı yönde, aynı kaynaktan (şirket ya da sektör) ve benzer boyda günler. Boy, hissenin kendi olağan gününe göre ölçülür.${size}`
    + ' Yalnız bu günden ve 29.11.2024’ten önceki örnekler sayılır; 5 günden yakın iki örnek tektir.'));
  top.append(title, ...(answer ? [kindBadge(answer.kind, answer.track)] : []));
  if (block.start !== block.end) top.append(span('nedensel-soluk', `en sert güne göre: ${rangeText('full', block.peak, block.peak)}`));
  if (choices) top.append(choice(peers));
  const waiting = element('p', 'nedensel-soluk', 'Yükleniyor…');
  waiting.setAttribute('role', 'status');
  box.replaceChildren(top, ...(error ? [errorBox(error, retry)] : answer ? found(answer, peers, nameOf) : [waiting]));
}
