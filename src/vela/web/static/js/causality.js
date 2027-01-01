// Strateji atölyesi → Nedensellik (G-1791): bir hisseyi, sektörü, endeksi ya da emtiayı son beş yılda ne oynattı.
// Solda arama ve türler, sağda grafik, beş yılın payları ve yıl yıl bloklar. Hesap sunucudadır (`/api/causality/{sembol}`).

import { fetchCausality, fetchSearchable, fetchSimilarDays, fetchWorldEvents } from './api.js';
import { counts, groupOf, matches, measuredBy, partName, sourceLine, chartLabel, titleOf, typeName, typeOf } from './causality-blocks.js';
import { drawCausalityChart } from './causality-chart.js';
import { fillBlock, noteBox, noteOf } from './causality-file.js';
import { setupLook } from './causality-look.js';
import { causesSum, errorBox, linkButton, numberText, points, rangeText, shareRow } from './causality-parts.js';
import { fillSimilar } from './causality-similar.js';
import { currentSection, openSection, setupSections } from './causality-sections.js';
import { openChain, setupChain } from './chain.js';
import { kindBadge, setupForecasts } from './forecast-log.js';
import { clearNews, fillNews, setupNews } from './news-events.js';
import { $, element, span, svgNode, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { percent } from './format.js';
import { t } from './i18n.js';
import { bindPageButton, currentPage } from './pages.js';
import { state as main } from './state.js';
import { headingOf } from './symbol-groups.js';
import { attachSuggestions } from './symbol-suggest.js';
import { setupSymbolWindow } from './symbol-window.js';
import { openWorldEvent } from './world-events.js';
import { linkName, openPriced, setupPriced } from './priced.js';
import { openQuestions, setupQuestions } from './questions.js';
import { openTogether, setupTogether } from './together.js';
import { calm, EASE, fontSize, placeOver } from './title-motion.js';

const GROUPS = {
  company: ['Şirkete özel', 'Hareketin sektörden gelmeyen payı daha büyük olan bloklar.'],
  outside: ['Dışarıdan gelen', 'Hareketin büyük payı sektörden ya da borsadan gelen bloklar. Neden, yalnız önceki 250 günde bağı ölçülebiliyorsa adıyla yazılır.'],
  same: ['Aynı günlerde', 'Tarih çakışması: neden olduğu ölçülmedi.'],
};
const SOURCES = { earnings: 'bilanço tarihleri', filings: 'şirket bildirimleri', news: 'haberler', rates: 'faiz kararları', world: 'dünya olayları' };

const state = { symbol: null, sector: false, picked: null, answer: null, error: null, type: null, records: new Map(), loadedOn: '',
  open: null, scroll: 0, peers: false, similar: new Map(), year: null,
  stale: false }; // picked: aramadan seçilen sektör ({name, country}); stale: hisse başka bölümde değişti, blokları Etkiler açılınca yüklenir
let look; // "MCP ile incele" paneli
let request = 0; // geç gelen cevap, sonradan seçilen hissenin üstüne yazılmasın

const stocks = () => main.symbols.filter((item) => item.asset_class === 'hisse' && !item.delisted); // borsadan çıkan ölçülmez
const isStock = (symbol) => (main.bySymbol.get(symbol)?.asset_class ?? 'hisse') === 'hisse';
/** Şirketin adı çevrilmez; endeksin ve emtianınki seçili dildedir. */
function nameOf(symbol) {
  const name = main.bySymbol.get(symbol)?.name ?? symbol;
  return isStock(symbol) ? name : t(name.replace(/ \(vadeli\)$/, ''));
}
/** Ekrandaki ad, seçili dilde. */
function title() {
  const { symbol, sector, picked, answer } = state;
  if (picked) return `${t(`${picked.name} sektörü`)} · ${t(headingOf({ ...picked, asset_class: 'sektor' }))}`;
  return sector && answer ? t(`${answer.sector.name} sektörü`) : nameOf(symbol);
}
const today = () => new Date().toDateString();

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
  const { blocks, sources_missing: missing, prices_missing: unpriced } = state.answer;
  const closed = missing.filter((name) => name in SOURCES); // haber paketi blokların kaynağı değil; Etkiler kendisi söyler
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

function shareRows(block) {
  const { shares } = block;
  const causes = causesSum(shares);
  const pairs = state.sector ? [['Genel nedenler', causes, 'outside'], ['Kendisi', shares.rest, 'outside']]
    : [['Şirkete özel', shares.own, 'company'], [measuredBy(block, state.answer) ? 'Sektörden' : 'Borsadan', causes + shares.rest, 'outside']];
  const most = Math.max(...pairs.map(([, value]) => Math.abs(value)));
  return pairs.map(([name, value, group]) => shareRow(name, value, most, group));
}

const siteOf = ({ sources: [{ title, url }] }) => (URL.canParse(url) ? new URL(url).hostname.replace(/^www\./, '') : title);

function sourceRow(block) {
  const row = element('p');
  const found = sourceLine(block, state.answer, state.records);
  if (!found) {
    const note = noteOf(block, state.answer.notes);
    if (note) row.append(element('b', '', 'Yapay zekânın notu'), ownText('span', '', ` · ${siteOf(note)}`));
    else row.textContent = 'Haber kaynağı bulunamadı';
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
  top.append(ownText('span', '', rangeText('day', block.start, block.end)), numberText('b', block.move));
  const title = element('h3');
  const open = element('button', '', titleOf(block, state.answer)); // tıklama alanı bütün karttır (app.css)
  open.type = 'button';
  title.append(open);
  node.append(top, title, ...shareRows(block), sourceRow(block));
  return node;
}

function yearRow({ year, move }) {
  const blocks = state.answer.blocks.filter((block) => block.peak.startsWith(String(year)) && matches(block, state.type, state.answer)).reverse();
  if (!blocks.length) return null;
  const row = element('section', 'nedensel-yil');
  row.dataset.yil = year;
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
  if (svg.clientWidth) state.drawnWidth = svg.clientWidth;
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

function headingRow() {
  const { sector, move, since, until } = state.answer;
  const row = element('div', 'nedensel-baslik');
  row.append(ownText('h1', '', title()), numberText('b', move), ownText('span', '', rangeText('month', since, until)), kindBadge('explanation'));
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
  fillNews(state.answer, ownText('h1', '', title()));
  if (state.answer.asset) return; // endeks ve emtianın bloğu yok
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
  waitIn($('nedensel-icerik'));
  waitIn($('nedensel-haberler'));
}

function waitIn(box) {
  if (state.error) {
    box.replaceChildren(ownText('h1', '', title()), errorBox(state.error, load));
    return;
  }
  const status = element('p', 'nedensel-soluk', 'Yükleniyor…');
  status.setAttribute('role', 'status');
  const shadows = element('div', 'nedensel-bloklar nedensel-golgeler');
  shadows.append(...Array.from({ length: 6 }, () => element('div', 'nedensel-blok')));
  box.replaceChildren(ownText('h1', '', title()), status, shadows);
}

// --- Açılan blok --------------------------------------------------------------------------------------------------

const cardTitle = (day) => $('nedensel-icerik').querySelector(`.nedensel-blok[data-gun="${day}"] h3 button`);

/** Benzer günler bir kez istenir; başka bloka geçilmişse geç gelen cevap yalnız saklanır. */
async function showSimilar() {
  const { open: block, sector, peers, similar } = state;
  const key = `${block.peak}/${peers}`;
  const box = $('nedensel-dosya').querySelector('.nedensel-benzer');
  const draw = (found) => {
    if (state.open !== block || state.peers !== peers) return;
    const chosen = box.contains(document.activeElement) && document.activeElement.dataset.benzer; // düğmeler yenilenir, odak kalsın
    fillSimilar(box, block, { peers, ...found }, { choices: !sector && Boolean(state.answer.sector), nameOf, retry: showSimilar });
    if (chosen) box.querySelector(`[data-benzer="${chosen}"]`).focus({ preventScroll: true });
  };
  draw({ answer: similar.get(key) });
  if (similar.has(key)) return;
  try {
    similar.set(key, await fetchSimilarDays(state.symbol, { day: block.peak, sector, peers }));
    draw({ answer: similar.get(key) });
  } catch (error) {
    draw({ error: error.message });
  }
}

function openBlock(day) {
  look.close();
  const scroller = $('nedensel-kaydirma');
  const from = state.open ? null : cardTitle(day);
  const start = from?.getBoundingClientRect();
  const small = from ? fontSize(from) : 0;
  if (!state.open) state.scroll = scroller.scrollTop;
  Object.assign(state, { open: state.answer.blocks.find((block) => block.peak === day), peers: false });
  const file = $('nedensel-dosya');
  fillBlock(file, state.open, { answer: state.answer, records: state.records, inSector: state.sector,
    name: title() }, element('section', 'nedensel-kutu nedensel-benzer'));
  showSimilar();
  $('nedensel-liste').hidden = true;
  file.hidden = false;
  scroller.scrollTop = 0;
  if (!calm()) {
    const heading = file.querySelector('h1');
    heading.animate([start ? { transform: placeOver(start, heading.getBoundingClientRect(), small / fontSize(heading)) }
      : { opacity: 0, transform: 'translateY(20px)' }, { opacity: 1, transform: 'none' }], { duration: start ? 480 : 320, easing: EASE });
  }
  $('nedensel-geri').focus({ preventScroll: true });
}

function hideBlock() {
  state.open = null;
  $('nedensel-dosya').hidden = true;
  $('nedensel-dosya').replaceChildren();
  $('nedensel-liste').hidden = false;
}

function closeBlock() {
  look.close();
  const day = state.open.peak;
  const heading = $('nedensel-dosya').querySelector('h1');
  const [from, big] = [heading.getBoundingClientRect(), fontSize(heading)];
  hideBlock();
  $('nedensel-kaydirma').scrollTop = state.scroll;
  const title = cardTitle(day); // süzgeç kartı gizlemiş olabilir
  if (!title) return;
  title.focus({ preventScroll: true });
  if (!calm()) {
    title.animate([{ transform: placeOver(from, title.getBoundingClientRect(), big / fontSize(title)) }, { transform: 'none' }], { duration: 400, easing: EASE });
  }
}

// --- Yapay zekânın notları ----------------------------------------------------------------------------------------

const current = () => ({ symbol: state.symbol, name: title(), sector: state.sector, picked: Boolean(state.picked), asset: !isStock(state.symbol) });
/** İsteğin konusu: ekrandaki hisse, sektör ve açık blok. */
const subject = () => ({ ...current(), block: state.open,
  notes: state.answer?.notes ?? null });

function showNotes(notes) {
  const before = state.open && JSON.stringify(noteOf(state.open, state.answer.notes));
  state.answer.notes = notes;
  fillYears();
  if (!state.open || JSON.stringify(noteOf(state.open, notes)) === before) return; // başka blokun notu geldi: okunan yer kaymasın
  const file = $('nedensel-dosya');
  const box = noteBox(state.open, notes);
  file.querySelector('.nedensel-not')?.remove();
  file.querySelector('.nedensel-benzer').before(box);
  look.close();
  box.scrollIntoView({ block: 'nearest', behavior: calm() ? 'auto' : 'smooth' });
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

/** Eski hissenin blokları ekrandan kalkar; yoldaki cevabı da gelince çizilmez. */
function clear() {
  look.close();
  clearNews();
  request += 1;
  Object.assign(state, { answer: null, error: null, type: null, similar: new Map(), stale: true });
  hideBlock();
  $('nedensel-ara').value = title();
  $('nedensel-yeni').lastElementChild.textContent = title();
  fillWaiting();
}

async function load() {
  clear();
  state.stale = false;
  const mine = request;
  const done = {};
  try {
    [done.answer] = await Promise.all([fetchCausality(state.symbol, state.sector), loadRecords()]);
  } catch (error) {
    done.error = error.message;
  }
  if (mine !== request) return;
  Object.assign(state, done, { loadedOn: today() });
  if (state.answer) fillAnswer(); else fillWaiting();
  if (state.year) $('nedensel-icerik').querySelector(`[data-yil="${state.year}"]`)?.scrollIntoView();
  state.year = null;
}

const showing = { 'nedensel-haber': openEffects, 'nedensel-sert': openEffects, 'nedensel-soru': openQuestions, 'nedensel-fiyat': openPriced };

/** Seçilen; Etkiler, Sert hareketler, Soru sor ve "Ne kadarı fiyatlandı"da ortaktır. `year`: yüklenince o yılın bloklarına gidilir (açık bloktan sektöre geçiş).
    `picked`: aramadan seçilen sektör. */
function choose(symbol, sector = false, year = null, picked = null) {
  Object.assign(state, { symbol, sector, year, picked });
  $('nedensel-kaydirma').scrollTop = 0;
  clear();
  $('nedensel-sekmeler').querySelector('[data-bolum="nedensel-fiyat"]').hidden = !isStock(symbol); // yalnız hisse ve sektörde ölçülür
  if (isStock(symbol) || currentSection() === 'nedensel-haber') showing[currentSection()]();
  else openSection('nedensel-haber');
}

function openEffects() {
  if (state.stale || state.error || (state.answer && state.loadedOn !== today())) load();
  else drawChart(); // bölüm kapalıyken pencere değişmiş olabilir
}

// --- Açılış: yalnız arama kutusu (G-1942) ---------------------------------------------------------------------------

let openWindow = null; // ilk açılışta kurulur: sembol listesi sonradan gelir
let listed = null; // aranabilenler: hisseler, sonra sektörler, endeksler ve emtia

/** `searching`: sayfada yalnız arama kutusu; değilse bölümler. */
function showGate(searching) {
  $('nedensel-kapi').hidden = !searching;
  $('nedensellik').querySelector('.nedensel-tepe').hidden = searching;
  $('nedensel-kaydirma').hidden = searching;
}

/** Alınamazsa yalnız hisseler aranır, sonraki açılışta yeniden sorulur. */
async function addOthers() {
  const { sectors, assets } = await fetchSearchable();
  listed = [...stocks(), ...sectors.map((sector) => ({ ...sector, symbol: '', asset_class: 'sektor' })), ...assets.map((symbol) => main.bySymbol.get(symbol)).filter(Boolean)];
  if (!$('nedensel-kapi').hidden && $('nedensel-sembol-penceresi').classList.contains('acik')) openWindow(); // açık pencere yenilenir
}

function pick(symbol, item) {
  showGate(false);
  if (item.asset_class === 'sektor') choose(item.stock, true, null, { name: item.alias, country: item.country });
  else choose(symbol);
}

function search() {
  if (!listed || !listed.some(({ asset_class: kind }) => kind !== 'hisse')) {
    listed = stocks();
    addOthers().catch(() => {});
  }
  openWindow ??= setupSymbolWindow(() => listed, pick, { name: 'nedensel-sembol',
    // G-1485: pencere ekranın ortasında; kısa ekranda başlıkların hemen altında
    top: () => Math.max($('nedensellik').getBoundingClientRect().top + 10, (window.innerHeight - 640) / 2), onClose: () => { if (state.symbol) showGate(false); } });
  $('nedensel-sembol-ara').value = '';
  showGate(true);
}

function onOpen() {
  if (state.symbol) showing[currentSection()]?.();
  else search();
}

function setupSearch(box, list) {
  attachSuggestions(box, list, stocks, (symbol) => { choose(symbol); box.blur(); });
  box.addEventListener('focus', () => box.select());
  box.addEventListener('blur', () => { box.value = state.symbol ? title() : ''; });
  box.addEventListener('keydown', (event) => { // ok tuşuyla seçilmemişse Enter ilk öneriyi açar
    if (event.key === 'Enter') list.firstElementChild?.click();
    if (event.key === 'Escape') box.blur();
  });
}

export function setupCausalityPage() {
  bindPageButton('nedensellik', onOpen);
  setupSearch($('nedensel-ara'), $('nedensel-oneriler'));
  setupNews();
  $('nedensel-yeni').addEventListener('click', () => {
    search();
    openWindow();
    $('nedensel-sembol-ara').focus();
  });
  setupTogether();
  setupChain();
  look = setupLook(subject, showNotes);
  setupQuestions({ current, search: setupSearch });
  setupForecasts({ symbol: nameOf, link: linkName });
  setupPriced({ current, search: setupSearch, choose,
    openEffects: () => openSection('nedensel-haber') });
  setupSections({ ...showing, 'nedensel-birlikte': openTogether, 'nedensel-zincir': openChain }, look.close);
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
    const day = event.target.closest('[data-gun]')?.dataset.gun;
    if (day) openBlock(day);
  });
  $('nedensel-dosya').addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (!button) return;
    const { git, olay, benzer } = button.dataset;
    if (button.id === 'nedensel-geri') closeBlock();
    else if (button.id === 'nedensel-sektor') choose(state.symbol, true, state.open.peak.slice(0, 4));
    else if (git) openBlock(git);
    else if (olay) openWorldEvent(olay);
    else if (benzer) {
      state.peers = benzer === 'peers';
      showSimilar();
    }
  });
  new ResizeObserver(() => { // yalnız genişlik: geri dönünce noktalar basılırken yenilenmesin
    const width = $('nedensel-grafik')?.clientWidth;
    if (width && width !== state.drawnWidth && currentPage() === 'nedensellik') drawChart();
  }).observe($('nedensel-icerik'));
}
