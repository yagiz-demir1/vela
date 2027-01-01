// Nedensellik → Etkiler (G-1940, G-1941): haberin seçtiği olaylar. Önce bütün borsayı, sonra sektörü, en son şirketi ilgilendirenler.
// Grafikte görünen dönemin en çok yazılan olayları gösterilir; dönem değişince liste ve kutular da değişir.

import { numberText, rangeText, shareRow } from './causality-parts.js';
import { eventTitle } from './causality-blocks.js';
import { $, element, span } from './dom.js';
import { ownText } from './event-parts.js';
import { kindBadge } from './forecast-log.js';
import { percent } from './format.js';
import { t } from './i18n.js';
import { newsChart, sign } from './news-chart.js';
import { leaveNewsEvent, openNewsEvent } from './news-event-window.js';
import { onPageChange } from './pages.js';

const LAYERS = { company: 'Şirket', sector: 'Sektör', market: 'Borsa', commodity: 'Emtia' };
// Endeks ve emtianın payları (G-2051): sunucu adıyla verir; ABD endeksinde sektör adlarıdır.
const ASSET_SHARES = { 'Kendine özel': 'company', 'Ülkeye özel': 'company', 'Öteki emtia': 'market', Dolar: 'market', 'Dünya borsaları': 'market', Borsa: 'market' };
const FILED_BY = { earnings: 'bilanço tarihleri', filings: 'şirket bildirimleri' };
const EACH = { company: 8, sector: 8, market: 12, commodity: 12 }; // görünen dönemde en çok olay
const SPANS = [['3 ay', 63], ['6 ay', 126], ['1 yıl', 252], ['5 yıl', undefined]]; // işlem günü
const FIRST = 2;
const NAMELESS = new Set(['unknown', 'wide']); // haberi olmayan sert hareketler

const state = { answer: null, chart: null, range: [0, 0], hidden: new Set(), wait: 0 };

/** Önceki kapanıştan `to` gününün kapanışına, yüzde (`change` ilk günün hareketini de içerir). */
function moveOf(from, to) {
  const { change } = state.answer;
  return ((1 + change[to] / 100) / (1 + (from ? change[from - 1] : 0) / 100) - 1) * 100;
}

const layerName = (layer) => span('', LAYERS[layer]);
/** [sıra, büyüklük]: borsayı sarsan yazılı gün borsanın payıyla, şirketin olayı şirketin payıyla, öbür haberler site sayısıyla, habersizler en son. */
function weight({ kind, layer, title, read, move, shares, sites }) {
  if (NAMELESS.has(kind)) return [-1, Math.abs(move)];
  if (title && typeof title === 'object' && !read) return [2, Math.abs(shares.market ?? move)];
  return layer === 'company' ? [1, Math.abs(shares.company)] : [0, sites];
}
function byWeight(a, b) {
  const [[first, one], [second, other]] = [weight(a), weight(b)];
  return second - first || other - one || (a.day < b.day ? 1 : -1);
}

/** Görünen dönemin büyük olayları, katman katman; sert hareketlerin (`from`) hepsi, öbürlerinden ayrıca `EACH`e kadar. */
function major() {
  const { events, days } = state.answer;
  const [from, to] = [days[state.range[0]], days[state.range[1]]];
  const inside = events.filter(({ day }) => day >= from && day <= to);
  return Object.keys(LAYERS).flatMap((layer) => {
    const own = inside.filter((event) => event.layer === layer).sort(byWeight);
    return [...own.filter((event) => event.from), ...own.filter((event) => !event.from).slice(0, EACH[layer])];
  });
}

const shown = () => major().filter(({ layer }) => !state.hidden.has(layer)).sort(byWeight);

function shareRows({ shares }) {
  const rows = state.answer.asset ? Object.keys(shares).map((name) => [name, name, ASSET_SHARES[name] ?? 'sector'])
    : Object.keys(LAYERS).filter((layer) => layer in shares).map((layer) => [LAYERS[layer], layer, layer]);
  const most = Math.max(...rows.map(([, key]) => Math.abs(shares[key])));
  const box = element('div', 'nedensel-uc-pay');
  box.append(...rows.map(([name, key, group]) => shareRow(name, shares[key], most, group)));
  return box;
}

const cardOf = (event) => [...$('nedensel-haberler').querySelectorAll('.nedensel-blok')].find((node) => node.newsEvent === event);

function open(event) {
  state.chart.light(event);
  openNewsEvent(event, { answer: state.answer, layerName: layerName(event.layer), shares: shareRows(event), card: () => cardOf(event),
    closed: () => { state.chart?.light(null); cardOf(event)?.querySelector('button').focus({ preventScroll: true }); } });
}

function eventBox(event) {
  const node = element('article', 'nedensel-blok');
  node.newsEvent = event;
  const top = element('div', 'nedensel-ust');
  const day = ownText('span', '', rangeText('full', event.from ?? event.day, event.until ?? event.day));
  day.prepend(sign(event.layer));
  top.append(day, numberText('b', event.move));
  const title = element('h3');
  const button = ownText('button', '', eventTitle(event));
  button.type = 'button';
  button.addEventListener('click', () => open(event));
  title.append(button);
  node.append(top, title, shareRows(event), ...(event.sites ? [element('p', '', `${event.sites} sitede`)] : event.kind === 'filing' ? [element('p', '', 'Resmî bildirim')] : []));
  node.addEventListener('pointerenter', () => state.chart.light(event));
  node.addEventListener('pointerleave', () => state.chart?.light(null));
  return node;
}

function yearRow(year, events) {
  const row = element('section', 'nedensel-yil');
  const label = element('div', 'nedensel-yil-basi');
  const inner = element('div');
  inner.append(ownText('h2', '', year), numberText('span', state.answer.years.find((row) => String(row.year) === year).move));
  label.append(inner);
  const list = element('div', 'nedensel-bloklar');
  list.append(...events.map(eventBox));
  row.append(label, list);
  return row;
}

function median(events) {
  const sizes = events.map(({ move }) => Math.abs(move)).sort((a, b) => a - b);
  return sizes.length ? percent(sizes[sizes.length >> 1] / 100) : '';
}

function fillLayers() {
  if (state.answer.asset) return; // tek katman: seçilecek bir şey yok
  const events = major();
  const heading = element('h3');
  heading.append(span('', 'Kimi etkiledi'), span('', 'ortanca'));
  const present = Object.keys(LAYERS).filter((layer) => state.answer.events.some((event) => event.layer === layer));
  $('nedensel-kim').replaceChildren(...(present.length ? [heading] : []), ...present.map((layer) => {
    const own = events.filter((event) => event.layer === layer);
    const button = element('button', 'nedensel-tur');
    button.type = 'button';
    button.dataset.katman = layer;
    button.setAttribute('aria-pressed', String(!state.hidden.has(layer)));
    button.append(sign(layer), layerName(layer), ownText('span', '', String(own.length)), ownText('span', '', median(own)));
    return button;
  }));
}

function fillRange() {
  const { days } = state.answer;
  const [from, to] = state.range;
  $('nedensel-donem').replaceChildren(numberText('b', moveOf(from, to)), ownText('span', '', rangeText('full', days[from], days[to])));
  fillLayers();
  const events = shown().sort((a, b) => (a.day < b.day ? 1 : -1));
  const years = [...new Set(events.map(({ day }) => day.slice(0, 4)))];
  const missing = state.answer.sources_missing;
  const closed = missing.includes('pack');
  const unread = Object.keys(FILED_BY).filter((name) => missing.includes(name)).map((name) => t(FILED_BY[name]));
  $('nedensel-olaylar').replaceChildren(
    ...(closed || !years.length ? [element('p', 'nedensel-soluk', closed ? 'Haber paketi şu an alınamadı' : 'Bu dönemde büyük olay yok')] : []),
    ...(unread.length ? [ownText('p', 'nedensel-soluk', `${t('Şu an alınamadı:')} ${unread.join(', ')}`)] : []),
    ...years.map((year) => yearRow(year, events.filter(({ day }) => day.startsWith(year)))));
}

const press = (chosen) => [...$('nedensel-sure').children].forEach((button) => button.setAttribute('aria-pressed', String(button === chosen)));

function spanButtons() {
  const box = element('div', 'nedensel-hap');
  box.id = 'nedensel-sure';
  box.setAttribute('role', 'group');
  box.setAttribute('aria-label', 'Dönem');
  box.append(...SPANS.map(([name, count]) => {
    const button = element('button', '', name);
    button.type = 'button';
    button.addEventListener('click', () => { state.chart.show(count); press(button); });
    return button;
  }));
  return box;
}

export function clearNews() {
  leaveNewsEvent();
  state.chart?.remove();
  Object.assign(state, { answer: null, chart: null, hidden: new Set() });
  clearTimeout(state.wait);
  $('nedensel-kim').replaceChildren();
}

/** `name`: başlıktaki ad (çevrilmeyen şirket adı ya da sektör). */
export function fillNews(answer, name) {
  clearNews();
  state.answer = answer;
  const heading = element('div', 'nedensel-baslik');
  const range = span('');
  range.id = 'nedensel-donem';
  heading.append(name, range, kindBadge('explanation'), spanButtons());
  const box = element('div');
  box.id = 'nedensel-haber-grafik';
  const list = element('div');
  list.id = 'nedensel-olaylar';
  $('nedensel-haberler').replaceChildren(heading, box, list);
  state.chart = newsChart(box, answer, {
    events: () => (state.answer ? shown() : []),
    onRange: (from, to) => {
      state.range = [from, to];
      clearTimeout(state.wait); // sürüklerken kutular her karede yeniden kurulmasın
      state.wait = setTimeout(fillRange, 120);
    },
    onHover: (event) => $('nedensel-olaylar').querySelectorAll('.nedensel-blok').forEach((node) => node.classList.toggle('secili', node.newsEvent === event)),
    onPick: open,
  });
  for (const type of ['wheel', 'pointerdown']) box.addEventListener(type, () => press(null), { passive: true });
  $('nedensel-sure').children[FIRST].click();
}

export function setupNews() {
  onPageChange(leaveNewsEvent);
  $('nedensel-kim').addEventListener('click', (event) => {
    const layer = event.target.closest('[data-katman]')?.dataset.katman;
    if (!layer) return;
    if (!state.hidden.delete(layer)) state.hidden.add(layer);
    fillRange();
    state.chart.draw();
    $('nedensel-kim').querySelector(`[data-katman="${layer}"]`).focus({ preventScroll: true });
  });
}
