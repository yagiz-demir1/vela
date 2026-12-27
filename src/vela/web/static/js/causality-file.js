// Nedensellik (G-1792): açılan blok. Genel nedenlerden sektöre, sektörden hisseye zincir ve o günlerin olayları.
// Benzer geçmiş günler `causality-similar.js`dedir.

import { element, span, svgNode, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { decimal } from './format.js';
import { CAUSES, measuredBy, partName, sourceText, titleOf } from './causality-blocks.js';
import { causesSum, linkButton, numberText, points, rangeText, shareRow } from './causality-parts.js';

const SHOWN = 3; // adıyla yazılan en çok neden
const HALF = 0.4; // iki pay da hareketin bu kadarını aşarsa blok "yarı yarıya"dır
const INDEXES = { us: 'S&P 500', tr: 'BIST 100', de: 'DAX', uk: 'FTSE 100', jp: 'Nikkei 225' };
const CURRENCIES = { us: 'Dolar endeksi', tr: 'Dolar/TL', de: 'Euro/dolar', uk: 'Sterlin/dolar', jp: 'Dolar/yen' };
const CAUSE_NAMES = { rate: 'ABD 10 yıllık faizi', oil: 'Brent petrol', gold: 'Altın' };
const KINDS = { earnings: 'Bilanço', filing: 'Şirketin resmî bildirimi', news: 'Haber', rate: 'Faiz kararı' };

export const badge = (text, kind = '') => span(`nedensel-rozet ${kind}`.trim(), text);

/** Blok nereden geldi: [yazı, renk]. */
function origin(block, sector, inSector) {
  const { shares, move, kind } = block;
  const causes = causesSum(shares);
  const field = causes + shares.rest;
  if (!inSector && Math.sign(shares.own) === Math.sign(field) && Math.min(Math.abs(shares.own), Math.abs(field)) > HALF * Math.abs(move)) {
    return ['Yarısı dışarıdan, yarısı şirketten', 'sirketten'];
  }
  if (kind === 'company') return ['Şirkete özel', 'sirketten'];
  if (kind === 'against') return [sector ? 'Sektörden ayrıştı' : 'Borsadan ayrıştı', 'disaridan'];
  if (!sector) return ['Borsadan', 'disaridan'];
  if (Math.sign(causes) === Math.sign(field) && Math.abs(causes) > Math.abs(shares.rest)) return ['Genel nedenlerden', 'disaridan'];
  return [inSector ? 'Sektörün kendisi' : 'Sektörden', 'disaridan'];
}

function summary(block, { answer, inSector, name }) {
  const line = element('div', 'nedensel-kunye');
  const title = element('strong');
  title.append(inSector ? span('', name) : ownText('span', '', name), ' ', numberText('b', block.move));
  const back = badge(block.back_after ? `${block.back_after} günde geri döndü` : `${block.waited} gündür geri dönmedi`);
  back.append(tipMark('Fiyatın hareketten önceki düzeye ilk dönüşü, işlem günü.'));
  line.append(title, ownText('span', 'nedensel-soluk', rangeText('full', block.start, block.end)), badge(...origin(block, measuredBy(block, answer), inSector)), back);
  return line;
}

// --- Zincir -------------------------------------------------------------------------------------------------------

function link(heading, ...rows) {
  const box = element('section', 'nedensel-halka');
  box.append(heading, ...rows);
  return box;
}

function heading(name, value) {
  const node = element('h2');
  node.append(name);
  if (value !== undefined) node.append(numberText('b', value));
  return node;
}

function arrow() {
  const node = svgNode('svg', { viewBox: '0 0 24 24', class: 'nedensel-ok', 'aria-hidden': 'true' });
  node.append(svgNode('path', { d: 'M2 12h19M14 5l7 7-7 7' }));
  return node;
}

function causeRow(name, block, country) {
  const row = element('p', 'nedensel-neden');
  const own = name === 'market';
  const words = own ? INDEXES[country] : name === 'currency' ? CURRENCIES[country] : CAUSE_NAMES[name];
  const value = block.moves[name];
  row.append(own ? ownText('span', '', words) : span('', words),
    name === 'rate' ? element('b', '', `${value > 0 ? '+' : ''}${Math.round(value)} baz puan`) : ownText('b', '', points(value)));
  return row;
}

function chain(block, { answer, inSector, name }) {
  const { country } = answer;
  const sector = measuredBy(block, answer);
  const field = inSector ? block : block.field; // sektörün kendi hareketi ve payları; ölçülemediyse yok
  const { shares } = field ?? block;
  const named = (sector ? CAUSES.filter((cause) => cause === 'market' || block.known[cause]) : ['market'])
    .sort((a, b) => Math.abs(shares[b]) - Math.abs(shares[a])).slice(0, SHOWN);
  const general = heading(span('', 'Genel nedenler'));
  if (sector) general.firstChild.append(tipMark('Yalnız önceki 250 günde sektörle bağı ölçülebilen nedenler yazılır; ötekiler "Diğer nedenler"dedir.'));
  const links = [link(general, ...named.map((cause) => causeRow(cause, block, country)))];

  if (sector && field) {
    const other = causesSum(shares) - named.reduce((sum, cause) => sum + shares[cause], 0);
    const rows = [...named.map((cause) => [partName(cause, country), shares[cause]]), ['Diğer nedenler', other], ['Sektörün kendisi', shares.rest]];
    const most = Math.max(...rows.map(([, value]) => Math.abs(value)));
    links.push(link(heading(span('', `${sector.name} sektörü`), field.move), ...rows.map(([words, value]) => shareRow(words, value, most, 'outside')),
      ...(inSector ? [] : [linkButton('nedensel-sektor', 'Sektörün blokları ›')])));
  }
  if (!inSector) {
    const outside = causesSum(block.shares) + block.shares.rest;
    const most = Math.max(Math.abs(outside), Math.abs(block.shares.own));
    const title = span('');
    title.append(ownText('span', '', name), tipMark(sector ? `Sektör %1 oynadığında hisse %${decimal(block.beta)} oynuyordu.` : `Borsa %1 oynadığında hisse %${decimal(block.beta)} oynuyordu.`));
    links.push(link(heading(title, block.move), shareRow(sector ? 'Sektörden' : 'Borsadan', outside, most, 'outside'),
      shareRow('Şirkete özel', block.shares.own, most, 'company')));
  }
  const box = element('div', 'nedensel-zincir');
  box.append(...links.flatMap((node, i) => (i ? [arrow(), node] : [node])));
  return box;
}

// --- O günlerin olayları ------------------------------------------------------------------------------------------

function eventRow(source, block, { answer, records }) {
  const row = element('p', 'nedensel-kayit');
  const record = source.kind === 'world' ? records.get(source.id) : null;
  const kind = source.kind === 'world' ? (record?.kind === 'election' ? 'Seçim' : 'Dünya olayı') : KINDS[source.kind];
  const { text, own, by } = sourceText(source, answer, records);
  const linked = /^https?:\/\//.test(source.url ?? '');
  const words = element(linked ? 'a' : 'b', '', text);
  words.translate = !own;
  if (linked) Object.assign(words, { href: source.url, target: '_blank', rel: 'noopener' });
  row.append(span('nedensel-soluk', kind), words);
  if (record) {
    const open = linkButton('', 'Olaylar’da aç ›');
    open.dataset.olay = source.id;
    row.append(open);
  } else {
    const day = block.start === block.end || !source.date ? '' : rangeText('day', source.date, source.date);
    row.append(ownText('span', 'nedensel-soluk', [day, by].filter(Boolean).join(' · ')));
  }
  return row;
}

function events(block, context) {
  const box = element('section', 'nedensel-kutu');
  const title = element('h2', '', 'O günlerde ne oldu?');
  title.append(tipMark('Aynı günlere denk gelen kayıtlar. Tarihin tutması, nedenin bu olduğunu kanıtlamaz.'));
  box.append(title, ...(block.sources.length ? block.sources.map((source) => eventRow(source, block, context))
    : [element('p', 'nedensel-soluk', 'Kaynak bulunamadı')]));
  return box;
}

/** Bağlı yapay zekânın bu bloka yazdığı not; yoksa null. */
export const noteOf = (block, notes) => notes.find((note) => block.start <= note.day && note.day <= block.end) ?? null;

export function noteBox(block, notes) {
  const note = noteOf(block, notes);
  if (!note) return null;
  const box = element('section', 'nedensel-kutu nedensel-not');
  const title = element('h2', '', 'Yapay zekânın notu');
  title.append(tipMark('Bağladığın yapay zekâ yazdı, program doğrulamadı. Kaynağı açıp bakabilirsin.'));
  box.append(title, ownText('p', '', note.text));
  if (note.other) {
    const other = element('p');
    other.append(span('nedensel-soluk', 'Başka neden adayı'), ' ', ownText('span', '', note.other));
    box.append(other);
  }
  const links = element('p', 'nedensel-kaynaklar');
  links.append(...note.sources.filter(({ url }) => /^https?:\/\//.test(url)).map(({ title: name, url }) => {
    const link = ownText('a', '', name);
    Object.assign(link, { href: url, target: '_blank', rel: 'noopener' });
    return link;
  }));
  box.append(links);
  return box;
}

// --- Komşu bloklar ------------------------------------------------------------------------------------------------

function neighbour(block, answer, before) {
  if (!block) return span('');
  const button = linkButton('', '');
  button.dataset.git = block.peak;
  button.append(...(before ? ['‹ ', span('', titleOf(block, answer))] : [span('', titleOf(block, answer)), ' ›']));
  return button;
}

/** `context`: {answer, records, inSector, name}; `similar`: benzer günlerin kutusu (sonradan dolar). */
export function fillBlock(box, block, context, similar) {
  const { answer } = context;
  const i = answer.blocks.indexOf(block);
  const nav = element('nav', 'nedensel-komsu');
  nav.setAttribute('aria-label', 'Komşu bloklar');
  nav.append(neighbour(answer.blocks[i - 1], answer, true), neighbour(answer.blocks[i + 1], answer, false));
  box.replaceChildren(...[linkButton('nedensel-geri', '‹ Etkiler'), element('h1', '', titleOf(block, answer)), summary(block, context),
    chain(block, context), events(block, context), noteBox(block, answer.notes), similar, nav].filter(Boolean));
}
