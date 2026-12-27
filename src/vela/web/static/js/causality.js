// Strateji atölyesi → Nedensellik (G-1791): bir hisseyi (ya da sektörünü) son beş yılda ne oynattı, blok blok.
// Solda arama ve türler, sağda grafik, beş yılın payları ve yıl yıl bloklar. Hesap sunucudadır (`/api/causality/{sembol}`).

import { fetchCausality, fetchWorldEvents } from './api.js';
import { counts, groupOf, matches, partName, sourceLine, chartLabel, titleOf, typeName, typeOf, CAUSES } from './causality-blocks.js';
import { drawCausalityChart } from './causality-chart.js';
import { $, element, span, svgNode, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { percent, tone } from './format.js';
import { locale } from './i18n.js';
import { bindPageButton, currentPage } from './pages.js';
import { state as main } from './state.js';
import { attachSuggestions } from './symbol-suggest.js';

const KEPT = 'vela.nedensellik.hisse';
const EXAMPLE = 'PLD'; // grafikte hisse yokken ilk açılış
const GROUPS = {
  company: ['Şirkete özel', 'Hareketin sektörden gelmeyen payı daha büyük olan bloklar.'],
  outside: ['Dışarıdan gelen', 'Hareketin büyük payı sektörden ya da borsadan gelen bloklar. Neden, yalnız önceki 250 günde bağı ölçülebiliyorsa adıyla yazılır.'],
  same: ['Aynı günlerde', 'Tarih çakışması: neden olduğu ölçülmedi.'],
};
const SOURCES = { earnings: 'bilanço tarihleri', filings: 'şirket bildirimleri', news: 'haberler', rates: 'faiz kararları', world: 'dünya olayları' };

const state = { symbol: null, sector: false, answer: null, error: null, type: null, records: new Map(), loadedOn: '' };
let request = 0; // geç gelen cevap, sonradan seçilen hissenin üstüne yazılmasın

const stocks = () => main.symbols.filter((item) => item.asset_class === 'hisse' && !item.delisted); // borsadan çıkan ölçülmez
const nameOf = (symbol) => main.bySymbol.get(symbol)?.name ?? symbol;
const points = (value) => percent(value / 100, true);
const today = () => new Date().toDateString();

function numberText(tag, value) {
  const node = ownText(tag, tone(value), points(value));
  return node;
}

const dayRange = new Intl.DateTimeFormat(locale(), { day: 'numeric', month: 'short', timeZone: 'UTC' });
const monthRange = new Intl.DateTimeFormat(locale(), { month: 'short', year: 'numeric', timeZone: 'UTC' });
const rangeText = (format, from, to) => format.formatRange(new Date(`${from}T00:00:00Z`), new Date(`${to}T00:00:00Z`));

// --- Sol sütun ----------------------------------------------------------------------------------------------------

function filterRow(type, { count, median }) {
  const button = element('button', 'nedensel-tur');
  button.type = 'button';
  button.dataset.tur = type;
  button.setAttribute('aria-pressed', String(state.type === type));
  button.append(span(`nedensel-renk ${groupOf(type)}`), span('', typeName(type, state.answer)), ownText('span', '', String(count)),
    ownText('span', '', type === 'world' ? '' : percent(median / 100)));
  return button;
}

function fillFilters() {
  const found = counts(state.answer.blocks, state.answer);
  const nodes = [];
  Object.entries(GROUPS).forEach(([group, [name, tip]]) => {
    const rows = [...found].filter(([type]) => groupOf(type) === group);
    if (group !== 'same') rows.sort((a, b) => b[1].count - a[1].count);
    if (!rows.length) return;
    const heading = element('h3');
    const title = span('', name);
    title.append(tipMark(tip));
    heading.append(title);
    if (!nodes.length) heading.append(span('', 'ortanca'));
    nodes.push(heading, ...rows.map(([type, size]) => filterRow(type, size)));
  });
  $('nedensel-suzgec').replaceChildren(...nodes);
}

function fillSources() {
  const { blocks, sources_missing: closed, prices_missing: unpriced } = state.answer;
  const known = blocks.filter((block) => block.sources.length).length;
  const line = element('p');
  line.append(element('b', '', `${blocks.length} blokun ${known} tanesinde kaynak var`), tipMark('Bakılanlar: bilanço tarihleri, resmî bildirimler '
    + '(ABD, Türkiye, İngiltere), faiz kararları, Olaylar ve haber arşivi.'));
  const bar = element('div', 'nedensel-dolu');
  const fill = element('i');
  fill.style.width = `${(known / (blocks.length || 1)) * 100}%`;
  bar.append(fill);
  const nodes = [line, bar];
  if (closed.length) nodes.push(element('p', '', 'Şu an alınamadı:'), ...closed.map((name) => element('p', 'nedensel-kapali', SOURCES[name])));
  if (unpriced.length) nodes.push(element('p', '', `Fiyatı alınamadı: ${unpriced.join(', ')}`));
  $('nedensel-kaynak').replaceChildren(...nodes);
}

// --- Sağ sütun ----------------------------------------------------------------------------------------------------

/** Ortadan iki yana çubuk: `most` bu karttaki en büyük değer. */
function shareRow(name, value, most, group) {
  const row = element('span', 'nedensel-pay');
  const track = element('i');
  const bar = element('i', group);
  bar.style.width = `${Math.min(1, Math.abs(value) / (most || 1)) * 50}%`;
  bar.style[value < 0 ? 'right' : 'left'] = '50%';
  track.append(bar);
  row.append(span('', name), track, ownText('b', '', points(value)));
  return row;
}

function shareRows(block) {
  const { shares } = block;
  const causes = CAUSES.reduce((sum, name) => sum + shares[name], 0);
  const pairs = state.sector ? [['Genel nedenler', causes, 'outside'], ['Kendisi', shares.rest, 'outside']]
    : [['Şirkete özel', shares.own, 'company'], [state.answer.sector ? 'Sektörden' : 'Borsadan', causes + shares.rest, 'outside']];
  const most = Math.max(...pairs.map(([, value]) => Math.abs(value)));
  return pairs.map(([name, value, group]) => shareRow(name, value, most, group));
}

function sourceRow(block) {
  const row = element('p');
  const found = sourceLine(block, state.answer, state.records);
  if (!found) {
    row.textContent = 'Haber kaynağı bulunamadı';
    return row;
  }
  const words = element('b', '', found.text);
  words.translate = !found.own;
  row.append(words);
  const rest = [found.by && ` · ${found.by}`, found.more && ` +${found.more}`].filter(Boolean).join('');
  if (rest) row.append(ownText('span', '', rest));
  return row;
}

function blockCard(block) {
  const node = element('article', 'nedensel-blok');
  node.dataset.gun = block.peak;
  const top = element('div', 'nedensel-ust');
  top.append(ownText('span', '', rangeText(dayRange, block.start, block.end)), numberText('b', block.move));
  node.append(top, element('h3', '', titleOf(block, state.answer)), ...shareRows(block), sourceRow(block));
  return node;
}

function yearRow({ year, move }) {
  const blocks = state.answer.blocks.filter((block) => block.peak.startsWith(String(year)) && matches(block, state.type, state.answer)).reverse();
  if (!blocks.length) return null;
  const row = element('section', 'nedensel-yil');
  const label = element('div', 'nedensel-yil-basi');
  const inner = element('div');
  inner.append(ownText('h2', '', String(year)), numberText('span', move));
  label.append(inner);
  const list = element('div', 'nedensel-bloklar');
  list.append(...blocks.map(blockCard));
  row.append(label, list);
  return row;
}

function fillYears() {
  const rows = [...state.answer.years].reverse().map(yearRow).filter(Boolean);
  $('nedensel-yillar').replaceChildren(...(rows.length ? rows : [element('p', 'nedensel-soluk', 'Bu dönemde sert hareket yok.')]));
}

function drawChart() {
  const svg = $('nedensel-grafik');
  if (!svg || !state.answer) return;
  const marks = state.answer.blocks.map((block) => ({ day: block.peak, move: block.move, title: titleOf(block, state.answer),
    group: groupOf(typeOf(block, state.answer)), shown: matches(block, state.type, state.answer), label: chartLabel(block, state.records) }));
  $('nedensel-log').hidden = !drawCausalityChart(svg, state.answer, marks);
}

function partsBox() {
  const { parts, country } = state.answer;
  const box = element('div', 'nedensel-paylar');
  const most = Math.max(...parts.map((part) => Math.abs(part.points)));
  box.append(...parts.map((part) => {
    const cell = element('div');
    const bar = element('i', part.name === 'own' ? 'company' : 'outside');
    bar.style.width = `${Math.max(3, (Math.abs(part.points) / (most || 1)) * 100)}%`;
    cell.append(element('small', '', partName(part.name, country)), ownText('b', '', points(part.points)), bar);
    return cell;
  }));
  return box;
}

function linkButton(id, text, own) {
  const button = own ? ownText('button', 'nedensel-gecis', text) : element('button', 'nedensel-gecis', text);
  button.type = 'button';
  button.id = id;
  return button;
}

function headingRow() {
  const { sector, move, since, until } = state.answer;
  const row = element('div', 'nedensel-baslik');
  const name = state.sector ? element('h1', '', `${sector.name} sektörü`) : ownText('h1', '', nameOf(state.symbol));
  row.append(name, numberText('b', move), ownText('span', '', rangeText(monthRange, since, until)));
  if (!sector) {
    const missing = span('', 'Sektörü ölçülemedi');
    missing.append(tipMark('Ülkesinde ölçülebilen en az 6 benzer şirket yok; hareket borsa ve şirket diye ayrıldı.'));
    row.append(missing);
  } else if (!state.sector) row.append(linkButton('nedensel-sektor', 'Sektörün blokları ›'));
  return row;
}

function legendKey(group, name) {
  const key = span('');
  key.append(span(`nedensel-renk ${group}`), span('', name));
  return key;
}

function fillAnswer() {
  const chart = svgNode('svg', { id: 'nedensel-grafik', role: 'img', 'aria-label': 'Beş yıllık değişim ve bloklar' });
  const key = element('div', 'nedensel-anahtar');
  const log = span('', 'Logaritmik ölçek');
  log.id = 'nedensel-log';
  if (!state.sector) key.append(legendKey('company', GROUPS.company[0]));
  key.append(legendKey('outside', GROUPS.outside[0]), log);
  const heading = element('h2', '', '5 yıl neyden geldi?');
  heading.append(tipMark('Günlük payların toplamı, yüzde puan. Bağı günlerin yarısından azında ölçülebilen nedenler "Diğer nedenler"dedir.'));
  const years = element('div');
  years.id = 'nedensel-yillar';
  const back = state.sector ? [linkButton('nedensel-hisse', `‹ ${nameOf(state.symbol)}`, true)] : [];
  $('nedensel-icerik').replaceChildren(...back, headingRow(), chart, key, heading, partsBox(), years);
  fillFilters();
  fillSources();
  fillYears();
  drawChart();
}

function fillWaiting() {
  $('nedensel-suzgec').replaceChildren();
  $('nedensel-kaynak').replaceChildren();
  const status = element('p', 'nedensel-soluk', state.error ?? 'Yükleniyor…');
  status.setAttribute('role', 'status');
  if (state.error) {
    const retry = element('button', 'dugme', 'Yeniden dene');
    retry.type = 'button';
    retry.addEventListener('click', load);
    const box = element('div', 'nedensel-hata');
    box.append(status, retry);
    $('nedensel-icerik').replaceChildren(ownText('h1', '', nameOf(state.symbol)), box);
    return;
  }
  const shadows = element('div', 'nedensel-bloklar nedensel-golgeler');
  shadows.append(...Array.from({ length: 6 }, () => element('div', 'nedensel-blok')));
  $('nedensel-icerik').replaceChildren(ownText('h1', '', nameOf(state.symbol)), status, shadows);
}

// --- Yükleme ve olaylar -------------------------------------------------------------------------------------------

/** Olaylar listesinin adları; alınamazsa blok yine görünür ("Dünya olayı" yazar). */
async function loadRecords() {
  if (state.records.size) return;
  try {
    const { records } = await fetchWorldEvents();
    state.records = new Map(records.map((record) => [record.id, record]));
  } catch { /* adsız kalır */ }
}

async function load() {
  const mine = ++request;
  Object.assign(state, { answer: null, error: null, type: null });
  $('nedensel-ara').value = nameOf(state.symbol);
  fillWaiting();
  const done = {};
  try {
    [done.answer] = await Promise.all([fetchCausality(state.symbol, state.sector), loadRecords()]);
  } catch (error) {
    done.error = error.message;
  }
  if (mine !== request) return;
  Object.assign(state, done, { loadedOn: today() });
  if (state.answer) fillAnswer(); else fillWaiting();
}

function choose(symbol, sector = false) {
  Object.assign(state, { symbol, sector });
  try { localStorage.setItem(KEPT, symbol); } catch { /* saklama kapalı */ }
  $('nedensel-kaydirma').scrollTop = 0;
  load();
}

function firstStock() {
  let kept = null;
  try { kept = localStorage.getItem(KEPT); } catch { /* saklama kapalı */ }
  const known = new Set(stocks().map((item) => item.symbol));
  return [kept, main.symbol, EXAMPLE].find((symbol) => known.has(symbol)) ?? EXAMPLE;
}

function onOpen() {
  if (!state.symbol) choose(firstStock());
  else if (state.error || (state.answer && state.loadedOn !== today())) load();
  else drawChart(); // sayfa kapalıyken pencere değişmiş olabilir
}

function setupSearch() {
  const box = $('nedensel-ara');
  const list = $('nedensel-oneriler');
  attachSuggestions(box, list, stocks, (symbol) => { choose(symbol); box.blur(); });
  box.addEventListener('focus', () => box.select());
  box.addEventListener('blur', () => { box.value = state.symbol ? nameOf(state.symbol) : ''; });
  box.addEventListener('keydown', (event) => { // ok tuşuyla seçilmemişse Enter ilk öneriyi açar
    if (event.key === 'Enter') list.firstElementChild?.click();
    if (event.key === 'Escape') box.blur();
  });
}

export function setupCausalityPage() {
  bindPageButton('nedensellik', onOpen);
  setupSearch();
  $('nedensel-suzgec').addEventListener('click', (event) => {
    const type = event.target.closest('[data-tur]')?.dataset.tur;
    if (!type) return;
    state.type = state.type === type ? null : type;
    fillFilters();
    $('nedensel-suzgec').querySelector(`[data-tur="${type}"]`).focus({ preventScroll: true });
    fillYears();
    drawChart();
  });
  $('nedensel-icerik').addEventListener('click', (event) => {
    if (event.target.closest('#nedensel-sektor')) choose(state.symbol, true);
    if (event.target.closest('#nedensel-hisse')) choose(state.symbol);
  });
  new ResizeObserver(() => { if (currentPage() === 'nedensellik') drawChart(); }).observe($('nedensel-icerik'));
}
