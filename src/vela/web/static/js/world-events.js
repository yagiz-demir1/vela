// Haberler → Olaylar (G-1601): solda tarih cetveli, yanında dünya olayları ve büyük ülke seçimleri. Başlığa basınca
// başlık büyüyerek üste çıkar; altında açıklama, süre ve olaydan sonraki piyasa hareketi açılır.
// Liste `static/olaylar.json`dan, piyasa hareketi `/api/world-events/effects`ten gelir. Sayılar olaydan SONRAKİ
// değişimdir, neden söylemez: ekranda "etkiledi" ya da "neden oldu" yazılmaz.
// "Detaylı" (G-1960) küçük ama önemli olayları da aynı cetvelde gösterir: `static/olaylar-detay.json`, ilk basışta okunur.
// Listeden tür seçilince aynı yerde o türün tablosu açılır (`event-types.js`); tablodan açılan olay tabloya döner.

import { fetchEventDetails, fetchEventDetailEffects, fetchWorldEvents, fetchWorldEventEffects, fetchWorldEventType } from './api.js';
import { $, element, span, svgNode, tipMark } from './dom.js';
import { change, changeText, jumpButton, marketName, ownText } from './event-parts.js';
import { requestButton } from './event-request.js';
import { typeTable } from './event-types.js';
import { isoDay } from './format.js';
import { languageChoice, locale, t } from './i18n.js';
import { bindPageButton, currentPage, showPage } from './pages.js';
import { fold } from './select-search.js';
import { calm, EASE, fontSize, placeOver } from './title-motion.js';

const YEAR_WATCHED = 250; // sunucunun izlediği en uzun süre (`event_effect.MEMORY`), işlem günü
const DAY_MS = 86400000;

const state = { records: [], effects: null, failed: false, missing: [], warning: '', loading: false, kind: 'all', open: null, scroll: 0,
  loadedOn: '', types: [], type: null, tables: {}, market: null, typeScroll: 0, drawn: null,
  details: { records: [], effects: null, failed: false, missing: [], warning: '', loading: false, topic: '', year: '', query: '' } };

export function filterRecords(records, kind) {
  return kind === 'all' ? records : records.filter((record) => record.kind === kind);
}

/** "Detaylı" listesinin konuları. Büyük olaylar öbür süzgeçlerdeki kayıtlardır; konuları yazılmaz, satırları kalındır. */
const TOPICS = { big: 'Büyük olay', market: 'Piyasa', company: 'Şirket', politics: 'Siyaset', conflict: 'Çatışma', disaster: 'Afet', headline: 'Gündem' };

/** Büyük olaylar ve ayrıntılı liste tek sırada, en yenisi üstte; konu, yıl ve aranan sözcüklerle süzülür. */
export function detailRows(records, details, { topic, year, query }, language) {
  const words = fold(query).split(/\s+/).filter(Boolean);
  return [...records, ...details]
    .filter((record) => (!topic || (record.topic ?? 'big') === topic) && record.date.startsWith(year))
    .filter((record) => {
      const text = fold(`${record.title[language]} ${record.text[language]}`);
      return words.every((word) => text.includes(word));
    })
    .sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
}

/** Sayıları ayırt edilemeyen öbür olaylar: aynı gün başlayan büyük olaylar; ayrıntılı listede aynı piyasası aynı
 *  kapanıştan ölçülenler. `rowsOf`: kaydın piyasa satırları. */
export function sameStart(record, records, rowsOf = () => []) {
  const mine = rowsOf(record);
  const shared = (other) => rowsOf(other).some((row) => mine.some(({ symbol, base }) => symbol === row.symbol && base === row.base));
  return records.filter((other) => other !== record
    && (record.kind !== 'detail' && other.kind !== 'detail' ? other.date === record.date : shared(other)));
}

// --- Süreler ------------------------------------------------------------------------------------------------------

/** İki uç gün de sayılır: 13–24 Haziran = 12 gün. */
export function dayCount(from, to) {
  return Math.round((Date.parse(to) - Date.parse(from)) / DAY_MS) + 1;
}

function unitText(value, unit) {
  return new Intl.NumberFormat(locale(), { style: 'unit', unit, unitDisplay: 'long' }).format(value);
}

/** Takvim ayı olarak uzunluk; artan günler en yakın aya yuvarlanır. */
function monthCount(from, to) {
  const start = new Date(`${from}T00:00:00Z`);
  const end = new Date(Date.parse(to) + DAY_MS);
  const after = (months) => { // başlangıçtan bu kadar ay sonrası; 31'i olmayan ayda ayın son günü
    const last = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + months + 1, 0)).getUTCDate();
    return Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + months, Math.min(start.getUTCDate(), last));
  };
  let months = (end.getUTCFullYear() - start.getUTCFullYear()) * 12 + end.getUTCMonth() - start.getUTCMonth();
  if (after(months) > end) months -= 1;
  return end - after(months) >= after(months + 1) - end ? months + 1 : months;
}

/** "12 gün", "3 ay", "4 yıl 10 ay" (seçili dilde). */
export function lengthText(from, to) {
  const days = dayCount(from, to);
  if (days < 60) return unitText(days, 'day');
  const months = monthCount(from, to);
  const parts = [[Math.floor(months / 12), 'year'], [months % 12, 'month']];
  return parts.filter(([value]) => value).map(([value, unit]) => unitText(value, unit)).join(' ');
}

/** Olayın ya da görevin süresi: büyük yazı ve altındaki tarihler. */
export function eventLength(record, today, language = languageChoice()) {
  const from = record.start ?? record.date;
  if (record.status === 'lasting') return { text: 'Kalıcı değişiklik', detail: isoDay(from) };
  if (from > today) return { text: 'Henüz başlamadı', detail: `Başlangıç: ${isoDay(from)}` };
  if (!record.end) return { text: `Şimdiye kadar ${lengthText(from, today)}`, detail: `${isoDay(from)} – sürüyor` };
  const dates = from === record.end ? isoDay(from) : `${isoDay(from)} – ${isoDay(record.end)}`;
  return {
    text: record.days ? unitText(record.days, 'day') : lengthText(from, record.end),
    detail: [dates, record.until?.[language]].filter(Boolean).join(' · '),
  };
}

/** Olaydan sonra en çok oynayan piyasanın (seçimde ülkenin endeksinin) eski seviyesine dönme süresi. */
export function effectLength(market) {
  const name = marketName(market.symbol);
  if (market.strength === null) return { text: 'Ölçmek için erken', detail: 'En az 5 işlem günü gerekir' };
  if (!market.unusual) return { text: 'Belirgin etki yok', detail: `${name} her zamanki kadar oynadı` };
  if (market.back) return { text: `${market.back} işlem günü`, detail: `${name} bu sürede eski seviyesine döndü` };
  if (market.watched >= YEAR_WATCHED) return { text: '1 yıldan uzun', detail: `${name} eski seviyesine dönmedi` };
  return { text: `En az ${market.watched} işlem günü`, detail: `${name} eski seviyesine henüz dönmedi` };
}

// --- Cetvel -------------------------------------------------------------------------------------------------------

const TOP = 30;
const GAP = { min: 56, max: 130, perMonth: 4 };
const DENSE = { min: 36, max: 60, perMonth: 4 };

/** Tarihin ay olarak yeri: "2026-01-16" → 24312,48. Tam sayı o ayın ilk günüdür. */
function monthOf(day) {
  const [year, month, date] = day.split('-').map(Number);
  return year * 12 + month - 1 + (date - 1) / 31;
}

/** Satırların yüksekliği (piksel): aralık geçen zamanla büyür, ama satırlar binmez ve uzun boşluk sayfayı uzatmaz. */
export function rulerPositions(records, gap = GAP) {
  let y = TOP;
  return records.map((record, i) => {
    if (i) y += Math.min(gap.max, Math.max(gap.min, (monthOf(records[i - 1].date) - monthOf(record.date)) * gap.perMonth));
    return y;
  });
}

/** Cetvelin çizgileri: her ay bir çizgi, `year` yalnız ocakta. Yer, iki satırın arasında orantıyla bulunur. */
export function rulerTicks(records, positions) {
  const ticks = [];
  for (let i = 1; i < records.length; i += 1) {
    const newer = monthOf(records[i - 1].date);
    const older = monthOf(records[i].date);
    for (let month = Math.floor(newer); month >= older; month -= 1) {
      if (ticks.at(-1)?.month === month) continue; // ayın ilk günündeki olay iki aralığın da ucudur
      const share = newer === older ? 0 : (newer - month) / (newer - older);
      const y = positions[i - 1] + share * (positions[i] - positions[i - 1]);
      ticks.push({ month, y, year: month % 12 ? null : month / 12, quarter: month % 3 === 0 });
    }
  }
  return ticks;
}

const visible = () => (state.kind === 'detail' ? detailRows(state.records, state.details.records, state.details, languageChoice())
  : filterRecords(state.records, state.kind));

/** Açık olayın komşuları: tablodan açıldıysa kendi türünün olayları, listeden açıldıysa süzgeçte görünenler. */
const siblings = (record) => (state.type ? state.records.filter(({ type }) => type === record.type) : visible());
const effectsOf = (record) => (record.kind === 'detail' ? state.details : state).effects;
const marketsOf = (record) => effectsOf(record)?.[record.id] ?? [];

function reaction(record) {
  const cell = span('olaylar-tepki');
  const [first] = marketsOf(record);
  if (first?.unusual) cell.append(span('', marketName(first.symbol)), ' ', change(first.d5, first.points));
  return cell;
}

const isOngoing = (record) => record.kind === 'event' && record.status === 'ongoing';

function rowButton(record, y) {
  const row = element('button', record.kind === 'detail' ? 'olaylar-satir kucuk' : 'olaylar-satir');
  row.type = 'button';
  row.dataset.kayit = record.id;
  row.style.setProperty('--y', `${y}px`);
  const kind = isOngoing(record) ? 'suren' : record.kind === 'election' ? 'secim' : '';
  const name = span('olaylar-baslik');
  name.append(ownText('span', 'olaylar-ad', record.title[languageChoice()]));
  if (isOngoing(record)) name.append(span('olaylar-hap', 'Sürüyor'));
  row.append(span(`olaylar-nokta ${kind}`.trim()), ownText('span', 'olaylar-tarih', isoDay(record.date)), name);
  if (state.kind === 'detail') row.append(span('olaylar-konu', record.kind === 'election' ? 'Seçim' : record.topic ? TOPICS[record.topic] : ''));
  row.append(reaction(record));
  return row;
}

function placed(node, y) {
  node.style.setProperty('--y', `${y}px`);
  return node;
}

function yearMarks(records, positions) {
  return rulerTicks(records, positions).flatMap(({ y, year, quarter }) => {
    const tick = placed(element('i', `olaylar-cizgi ${year ? 'yilbasi' : quarter ? 'ceyrek' : ''}`.trim()), y);
    return year ? [tick, placed(ownText('span', 'olaylar-yil', String(year)), y)] : [tick];
  });
}

/** Sık listede her ayın ilk satırının yanına ayın adı, yılın ilk satırının yanına yıl yazılır. */
function monthMarks(records, positions) {
  const monthName = new Intl.DateTimeFormat(locale(), { month: 'short', timeZone: 'UTC' });
  return records.flatMap(({ date }, i) => {
    const before = records[i - 1]?.date ?? '';
    if (before.slice(0, 7) === date.slice(0, 7)) return [];
    const newYear = before.slice(0, 4) !== date.slice(0, 4);
    const text = newYear ? date.slice(0, 4) : monthName.format(new Date(date));
    return [placed(element('i', `olaylar-cizgi ${newYear ? 'yilbasi' : 'ceyrek'}`), positions[i]),
      placed(ownText('span', newYear ? 'olaylar-yil' : 'olaylar-ay', text), positions[i])];
  });
}

function drawRuler() {
  const dense = state.kind === 'detail';
  const records = visible();
  const positions = rulerPositions(records, dense ? DENSE : GAP);
  const marks = (dense ? monthMarks : yearMarks)(records, positions);
  const ruler = $('olaylar-cetvel');
  ruler.classList.toggle('sik', dense);
  ruler.replaceChildren(...marks, ...records.map((record, i) => rowButton(record, positions[i])));
  if (!records.length && (!dense || state.details.records.length)) ruler.append(element('p', 'olaylar-soluk olaylar-bos', 'Bu seçimde olay yok.'));
  ruler.style.setProperty('--y', `${(positions.at(-1) ?? 0) + TOP + 10}px`);
  $('olaylar-sayi').textContent = `${records.length} kayıt`;
}

/** Kaydın piyasa satırı yokken yazılacak neden: yükleniyor, alınamadı ya da o tarihin fiyatı yok. */
function whyEmpty(record) {
  const { effects, failed, missing } = record.kind === 'detail' ? state.details : state;
  // VIX tek başına satır açmaz: yalnız o eksikse neden o değildir.
  const lost = record.markets ? record.markets.some((symbol) => missing.includes(symbol)) : missing.some((symbol) => symbol !== '^VIX');
  if (failed || lost) return 'Fiyatlar alınamadı';
  return effects ? 'Bu tarihin fiyatı yok' : 'Fiyatlar yükleniyor…';
}

// --- Açılan olay --------------------------------------------------------------------------------------------------

function box(title, { text, detail }, tip) {
  const node = element('div', 'olaylar-kutu');
  const heading = element('small', '', title);
  if (tip) heading.append(tipMark(tip));
  node.append(heading, element('strong', '', text), element('span', 'olaylar-soluk', detail));
  return node;
}

function marketTable(markets) {
  const table = element('table');
  const head = element('tr');
  head.append(...['Piyasa', '1 gün', '1 hafta', '1 ay'].map((text) => element('th', '', text)));
  const body = element('tbody');
  body.append(...markets.map((market) => {
    const row = element('tr');
    const name = element('td');
    const button = element('button', '', marketName(market.symbol));
    button.type = 'button';
    button.dataset.cizgi = market.symbol;
    name.append(button);
    if (market.symbol === '^VIX') name.append(tipMark('S&P 500 için beklenen dalgalanma. Yükselmesi piyasanın tedirgin olduğunu gösterir.'));
    row.append(name, ...[market.d1, market.d5, market.d20].map((value) => {
      const cell = element('td');
      cell.append(change(value, market.points));
      return cell;
    }));
    return row;
  }));
  const top = element('thead');
  top.append(head);
  table.append(top, body);
  return table;
}

const CHART = { height: 190, left: 50, right: 6, top: 14, bottom: 30 };

/** Seçilen piyasanın çizgisi: olaydan 20 işlem günü önce, 60 gün sonra; sıfır = olay öncesi kapanış. */
function drawChart(svg, { path, path_at: eventAt, points }) {
  const width = svg.clientWidth;
  if (!width) return;
  const [low, high] = [Math.min(0, ...path), Math.max(0, ...path)];
  const after = path.length - 1 - eventAt;
  const y = (value) => CHART.top + ((high - value) / (high - low || 1)) * (CHART.height - CHART.top - CHART.bottom);
  const label = (text, at, anchor, className) => {
    const node = svgNode('text', { x: at[0], y: at[1], 'text-anchor': anchor, class: className });
    node.textContent = t(text); // çevrilmiş boyu hemen ölçülür
    return node;
  };
  const levels = [0, ...[high, low].filter((value) => Math.abs(y(value) - y(0)) > 16)];
  const nodes = levels.map((value) => {
    const node = label(changeText(value, points), [0, y(value) + 4], 'start', 'olaylar-eksen');
    node.setAttribute('translate', 'no');
    return node;
  });
  svg.replaceChildren(...nodes);
  const left = Math.max(CHART.left, ...nodes.map((node) => node.getComputedTextLength() + 8)); // yazının eni yazı tipine göre değişir
  const x = (i) => left + (i / (eventAt + 60)) * (width - left - CHART.right);
  const bottom = CHART.height - 8;
  nodes.push(
    svgNode('line', { x1: left, x2: width - CHART.right, y1: y(0), y2: y(0), class: 'olaylar-sifir' }),
    svgNode('line', { x1: x(eventAt), x2: x(eventAt), y1: 6, y2: CHART.height - 24, class: 'olaylar-an' }),
    svgNode('path', { d: `M${path.map((value, i) => `${x(i).toFixed(1)} ${y(value).toFixed(1)}`).join('L')}`, pathLength: 1 }),
  );
  const event = label('Olay', [x(eventAt), bottom], 'middle', 'olaylar-an-adi');
  const last = label(`${after} işlem günü sonra`, [x(path.length - 1), bottom], 'end', 'olaylar-eksen');
  svg.replaceChildren(...nodes, event, last);
  const [near, far] = [event.getBBox(), last.getBBox()];
  if (far.x < near.x + near.width + 12) last.remove(); // yeni olayda ya da dar ekranda iki yazı üst üste biner
}

function marketCard(record) {
  const card = element('div', 'olaylar-kutu olaylar-piyasa');
  const heading = element('h2', '', 'Sonrasında piyasalar');
  heading.append(tipMark('Olaydan önceki son kapanışa göre değişim. Aynı günlerde başka nedenler de olabilir; nedeni kanıtlamaz.'));
  card.append(heading);
  const markets = marketsOf(record);
  if (!markets.length) {
    card.append(element('p', 'olaylar-soluk', whyEmpty(record)));
    return card;
  }
  const columns = element('div', 'olaylar-iki');
  columns.append(marketTable(markets));
  const chart = element('div');
  chart.append(element('div', 'olaylar-soluk'), svgNode('svg', { role: 'img' }));
  columns.append(chart);
  card.append(columns);
  const twins = sameStart(record, state.kind === 'detail' ? [...state.records, ...state.details.records] : state.records, marketsOf);
  if (twins.length) {
    const line = element('p', 'olaylar-aynigun olaylar-soluk');
    line.append(span('', 'Aynı gün başladı, sayılar ayrılamaz:'));
    for (const twin of twins) line.append(' ', jumpButton(twin, twin.title[languageChoice()]));
    card.append(line);
  }
  return card;
}

function sourceLine(record) {
  const line = element('p', 'olaylar-kaynak olaylar-soluk');
  line.append(span('', 'Kaynak:'));
  for (const url of record.sources) {
    const link = ownText('a', '', new URL(url).hostname.replace(/^www\./, ''));
    link.href = url;
    link.target = '_blank';
    link.rel = 'noopener';
    line.append(' ', link);
  }
  return line;
}

function localToday() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function lengthCards(record) {
  const cards = element('div', 'olaylar-iki');
  const [first] = marketsOf(record);
  const effect = first ? effectLength(first) : { text: state.effects ? 'Ölçülemedi' : '–', detail: whyEmpty(record) };
  cards.append(
    box(record.kind === 'election' ? 'Yönetim ne kadar sürdü?' : 'Olay ne kadar sürdü?', eventLength(record, localToday())),
    box('Piyasa etkisi ne kadar sürdü?', effect,
      'İlk haftada her zamankinin en az 2 katı oynayan piyasa, olay öncesi fiyatına kaç işlem gününde döndü?'),
  );
  return cards;
}

/** Süre ve piyasa kutuları; fiyat sonradan gelince yalnız bunlar yenilenir (başlık, odak ve animasyon yerinde kalır). */
function fillCards(record) {
  const focused = document.activeElement?.dataset.cizgi;
  // Küçük olayın süresi yazılmaz; piyasa kutusu yalnız kendi piyasası olan olayda çıkar.
  const cards = record.kind !== 'detail' ? [lengthCards(record), marketCard(record)] : record.markets ? [marketCard(record)] : [];
  $('olaylar-kutular').replaceChildren(...cards);
  drawOpenChart();
  if (focused) $('olaylar-kutular').querySelector(`[data-cizgi="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
}

function backButton() {
  const back = element('button', 'olaylar-geri');
  back.type = 'button';
  back.id = 'olaylar-geri';
  back.append('‹ ', state.open && state.type ? ownText('span', '', state.type.title[languageChoice()]) : span('', 'Olaylar'));
  return back;
}

function fillRecord(record) {
  const language = languageChoice();
  const marks = element('div', 'olaylar-alt');
  marks.append(ownText('span', '', isoDay(record.date)));
  if (record.kind === 'election') marks.append(span('olaylar-hap secim', 'Seçim ve yönetim'));
  if (record.topic) marks.append(span('olaylar-soluk', TOPICS[record.topic]));
  if (isOngoing(record)) marks.append(span('olaylar-hap', 'Sürüyor'));
  const list = siblings(record);
  const at = list.indexOf(record);
  const [newer, older] = [list[at - 1], at < 0 ? undefined : list[at + 1]];
  const neighbours = element('div', 'olaylar-komsu');
  neighbours.append(newer ? jumpButton(newer, `↑ ${newer.title[language]}`, 'yeni') : span());
  if (older) neighbours.append(jumpButton(older, `${older.title[language]} ↓`, 'eski'));
  const cards = element('div');
  cards.id = 'olaylar-kutular';
  $('olaylar-dosya').replaceChildren(backButton(), ownText('h1', '', record.title[language]), marks,
    ownText('p', 'olaylar-metin', record.text[language]), cards, sourceLine(record), neighbours);
  fillCards(record);
}

/** Tabloda seçilen piyasanın grafiği; seçim yoksa ilk satırın. */
function drawOpenChart() {
  const svg = $('olaylar-dosya').querySelector('svg');
  if (!svg) return;
  const markets = marketsOf(state.open);
  const market = markets.find(({ symbol }) => symbol === state.drawn) ?? markets[0];
  const title = `${marketName(market.symbol)}, olay öncesine göre`;
  svg.setAttribute('aria-label', title);
  svg.previousElementSibling.textContent = title;
  for (const button of $('olaylar-dosya').querySelectorAll('[data-cizgi]')) {
    button.setAttribute('aria-pressed', String(button.dataset.cizgi === market.symbol));
  }
  drawChart(svg, market);
}

function drawLine(delay = 0) {
  $('olaylar-dosya').querySelector('svg path')?.animate(
    [{ strokeDasharray: '1 1', strokeDashoffset: 1 }, { strokeDasharray: '1 1', strokeDashoffset: 0 }],
    { duration: 900, delay, easing: 'ease-out', fill: 'backwards' },
  );
}

// --- Tür tablosu --------------------------------------------------------------------------------------------------

/** Tür ekranının içi; `focus`: çizimden sonra odaklanacak öğenin seçicisi (basılan düğme yenisiyle değişir). */
function fillType(focus) {
  const answer = state.tables[state.type.id];
  let parts = [element('p', 'olaylar-metin olaylar-soluk', 'Fiyatlar yükleniyor…')];
  if (answer?.error) {
    const retry = element('button', 'dugme', 'Yeniden dene');
    retry.type = 'button';
    retry.addEventListener('click', () => loadType(state.type));
    parts = [element('div', 'olaylar-kutu')];
    parts[0].append(element('p', '', answer.error), retry);
  } else if (answer) {
    const { id, title } = state.type;
    parts = typeTable(answer, state.market, byId, (symbol) => requestButton(id, title[languageChoice()], symbol));
  }
  $('olaylar-tur-icerik').replaceChildren(...parts);
  if (focus) $('olaylar-tur-icerik').querySelector(focus)?.focus({ preventScroll: true });
}

const typeRequests = {}; // tür → son isteğin sırası; önceki isteklerin geç gelen cevabı atılır

/** Tabloyu ister. Eldeki tablo cevap gelene kadar durur; yenisi alınamazsa da silinmez. */
async function loadType(type) {
  const mine = typeRequests[type.id] = (typeRequests[type.id] ?? 0) + 1;
  if (state.tables[type.id]?.error) delete state.tables[type.id];
  if (!state.tables[type.id]) fillType();
  let answer;
  try {
    answer = await fetchWorldEventType(type.id);
  } catch (error) {
    answer = state.tables[type.id] ?? { error: error.message };
  }
  if (mine !== typeRequests[type.id]) return;
  state.tables[type.id] = answer;
  if (state.type !== type || state.open) return;
  const held = document.activeElement;
  const { git, piyasa } = held?.dataset ?? {};
  fillType(git ? `[data-git="${git}"]` : piyasa ? `[data-piyasa="${piyasa}"]` : held?.id && `#${held.id}`);
}

/** Eldeki tablo yeniden istenmeli mi: hiç yok, alınamadı, bir piyasası eksik ya da fiyatlar o günden sonra yenilendi. */
const needsLoading = (answer) => !answer || answer.error || answer.missing.length || answer.old;

/** Türün tablosu; `from`: açık olaydan dönülüyorsa o kayıt. */
function showType(type, from) {
  if (!state.type) hideList();
  Object.assign(state, { type, open: null });
  const content = element('div');
  content.id = 'olaylar-tur-icerik';
  $('olaylar-dosya').replaceChildren(backButton(), ownText('h1', '', type.title[languageChoice()]), content);
  fillType(from && `[data-git="${from.id}"]`);
  $('olaylar-kaydirma').scrollTop = from ? state.typeScroll : 0;
  if (!content.contains(document.activeElement)) $('olaylar-geri').focus({ preventScroll: true });
  if (needsLoading(state.tables[type.id])) loadType(type);
  if (!calm()) appear();
}

function closeType() {
  state.type = null;
  showList();
  $('olaylar-turu').focus({ preventScroll: true });
}

function goBack() {
  if (state.open && state.type) showType(state.type, state.open);
  else if (state.open) closeRecord();
  else if (state.type) closeType();
}

function fillTypeChoice() {
  const language = languageChoice();
  $('olaylar-turu').replaceChildren(new Option('Olay türü seç', ''), ...state.types.map((type) => {
    const option = ownText('option', '', type.title[language]);
    option.value = type.id;
    return option;
  }));
}

// --- Açılma ve kapanma animasyonu ---------------------------------------------------------------------------------

const rowTitle = (record) => document.querySelector(`#olaylar-cetvel [data-kayit="${record.id}"] .olaylar-ad`);

function appear() {
  const parts = [...$('olaylar-dosya').children].filter((node) => node.tagName !== 'H1');
  parts.forEach((node, i) => node.animate(
    [{ opacity: 0, transform: 'translateY(18px)' }, { opacity: 1, transform: 'none' }],
    { duration: 380, delay: 120 + i * 60, easing: EASE, fill: 'backwards' },
  ));
  drawLine(520);
}

/** Listenin yerine dosya bölümü gelir; liste sönerken yerinden oynamaz, dönünce aynı yerde açılır. */
function hideList() {
  const scroller = $('olaylar-kaydirma');
  state.scroll = scroller.scrollTop;
  $('olaylar-liste').style.top = `${-state.scroll}px`;
  $('olaylar-dosya').hidden = false;
  scroller.classList.add('acik');
}

function showList() {
  $('olaylar-dosya').hidden = true;
  $('olaylar-kaydirma').classList.remove('acik');
  $('olaylar-liste').style.top = '';
  $('olaylar-kaydirma').scrollTop = state.scroll;
}

function openRecord(record, fromRow) {
  const scroller = $('olaylar-kaydirma');
  const title = fromRow ? rowTitle(record) : null;
  const start = title?.getBoundingClientRect();
  const small = title ? fontSize(title) : 0;
  if (!state.open && state.type) state.typeScroll = scroller.scrollTop;
  else if (!state.open) hideList();
  Object.assign(state, { open: record, drawn: null });
  fillRecord(record);
  scroller.scrollTop = 0;
  if (!calm()) {
    const heading = $('olaylar-dosya').querySelector('h1');
    const first = start ? { transform: placeOver(start, heading.getBoundingClientRect(), small / fontSize(heading)) }
      : { opacity: 0, transform: 'translateY(20px)' };
    heading.animate([first, start ? { transform: 'none' } : { opacity: 1, transform: 'none' }],
      { duration: start ? 560 : 360, easing: EASE });
    appear();
  }
  $('olaylar-geri').focus({ preventScroll: true });
}

function closeRecord() {
  const record = state.open;
  if (!record) return;
  const heading = $('olaylar-dosya').querySelector('h1');
  const [from, big] = [heading.getBoundingClientRect(), fontSize(heading)];
  state.open = null;
  const scroller = $('olaylar-kaydirma');
  showList();
  const title = rowTitle(record);
  if (!title) return;
  const row = title.closest('button');
  const [seen, place] = [scroller.getBoundingClientRect(), row.getBoundingClientRect()];
  if (place.top < seen.top || place.bottom > seen.bottom) row.scrollIntoView({ block: 'center' });
  if (!calm()) {
    title.classList.add('kuculen');
    title.animate([{ transform: placeOver(from, title.getBoundingClientRect(), big / fontSize(title)) }, { transform: 'none' }],
      { duration: 460, easing: EASE }).finished.catch(() => {}).then(() => title.classList.remove('kuculen'));
  }
  row.focus({ preventScroll: true });
}

// --- Veri ---------------------------------------------------------------------------------------------------------

const NAMED = 6; // uyarıda adı yazılan en çok piyasa; kalanı sayıyla
const missingText = (symbols) => (symbols.length ? `Fiyatı alınamayan piyasalar: ${symbols.slice(0, NAMED).map(marketName).join(', ')}${
  symbols.length > NAMED ? ` +${symbols.length - NAMED}` : ''}` : '');

/** Uyarı satırı: ana listenin, "Detaylı" açıkken onun da uyarısı. "Yeniden dene" yalnız eksik kalanı ister. */
function showWarnings() {
  const parts = [[state, load], ...(state.kind === 'detail' ? [[state.details, loadDetails]] : [])].filter(([part]) => part.warning);
  const line = $('olaylar-durum');
  line.replaceChildren(...[...new Set(parts.map(([{ warning }]) => warning))].map((text) => span('', text)));
  line.dataset.durum = parts.length ? 'uyari' : 'bos';
  line.hidden = !parts.length;
  if (!parts.length) return;
  const button = element('button', 'dugme', 'Yeniden dene');
  button.type = 'button';
  button.addEventListener('click', () => parts.forEach(([, retry]) => retry()));
  line.append(button);
}

function redraw() {
  const focused = document.activeElement?.dataset.kayit;
  drawRuler();
  if (focused) $('olaylar-cetvel').querySelector(`[data-kayit="${focused}"]`)?.focus({ preventScroll: true });
  if (state.open) fillCards(state.open);
}

async function loadList() {
  if (state.records.length) return;
  const { records, types } = await fetchWorldEvents();
  Object.assign(state, { records, types });
  fillTypeChoice();
  if (state.details.records.length) fillYears(); // ayrıntılı liste önce geldiyse eski yıllar eksiktir
}

async function load() {
  if (state.loading) return;
  state.loading = true;
  Object.assign(state, { failed: false, warning: '' });
  showWarnings();
  try {
    await loadList();
    redraw();
    const { effects, missing } = await fetchWorldEventEffects();
    const renewed = Boolean(state.loadedOn);
    Object.assign(state, { effects, missing, loadedOn: localToday() });
    if (renewed) { // fiyatlar yenilendi: tür tabloları da yenilensin
      for (const answer of Object.values(state.tables)) answer.old = true;
      if (state.type && !state.open) loadType(state.type);
    }
    state.warning = missingText(missing);
  } catch (error) {
    state.failed = true;
    state.warning = state.records.length ? 'Piyasa fiyatları alınamadı.' : error.message;
  } finally {
    state.loading = false;
  }
  showWarnings();
  if (state.records.length) redraw();
}

function fillTopics() {
  const buttons = Object.entries({ '': 'Hepsi', ...TOPICS }).map(([topic, name]) => {
    const button = element('button', '', name);
    button.type = 'button';
    button.dataset.konu = topic;
    button.setAttribute('aria-pressed', String(topic === state.details.topic));
    return button;
  });
  $('olaylar-konular').prepend(...buttons);
}

function fillYears() {
  const years = [...new Set(detailRows(state.records, state.details.records, { topic: '', year: '', query: '' }, languageChoice())
    .map(({ date }) => date.slice(0, 4)))];
  $('olaylar-yil-sec').replaceChildren(new Option('Bütün yıllar', ''), ...years.map((year) => new Option(year, year)));
  $('olaylar-yil-sec').value = state.details.year;
}

/** "Detaylı" ilk açıldığında listeyi, ardından kendi piyasalarının hareketini alır; fiyatlar gelene kadar liste okunur. */
async function loadDetails() {
  const { details } = state;
  if (details.loading || (details.loadedOn === localToday() && !details.missing.length)) return;
  Object.assign(details, { loading: true, failed: false, warning: '' });
  showWarnings();
  try {
    if (!details.records.length) {
      details.records = (await fetchEventDetails()).records;
      fillYears();
      redraw();
    }
    const { effects, missing } = await fetchEventDetailEffects();
    Object.assign(details, { effects, missing, warning: missingText(missing), loadedOn: localToday() });
  } catch (error) {
    details.failed = true;
    details.warning = details.records.length ? 'Piyasa fiyatları alınamadı.' : error.message;
  } finally {
    details.loading = false;
  }
  showWarnings();
  redraw();
}

/** Sayfa açılınca: süreler bugüne göre yazıldığı için ekran yeniden çizilir; fiyat günde bir, eksikse her açılışta alınır. */
function openPage() {
  if (state.loadedOn === localToday() && !state.missing.length) redraw();
  else load();
  if (state.kind === 'detail') loadDetails();
}

const byId = (id) => [...state.records, ...state.details.records].find((record) => record.id === id);

/** Kaydı Olaylar ekranında açar (grafikteki işaretten). Liste okunamazsa ekran nedenini kendisi yazar. */
export async function openWorldEvent(id) {
  try {
    await loadList();
  } catch { /* sayfa açılınca yeniden denenir */ }
  // Büyütülmüş grafikte üst çubuk gizlidir: sayfa çıkış yolu olmadan açılmasın.
  if (document.body.classList.contains('grafik-buyuk')) $('grafik-buyut').click();
  showPage('olaylar');
  const record = byId(id);
  if (!record) return;
  if (state.type && !state.open) showList();
  state.type = null;
  openRecord(record, false);
}

export function setupWorldEventsPage() {
  bindPageButton('olaylar', openPage);
  $('olaylar-cetvel').addEventListener('click', (event) => {
    const row = event.target.closest('[data-kayit]');
    if (row) openRecord(byId(row.dataset.kayit), true);
  });
  $('olaylar-dosya').addEventListener('click', (event) => {
    const jump = event.target.closest('[data-git]');
    const market = event.target.closest('[data-piyasa]');
    const line = event.target.closest('.soru') ? null : event.target.closest('tr')?.querySelector('[data-cizgi]');
    if (jump) openRecord(byId(jump.dataset.git), false);
    else if (line) {
      state.drawn = line.dataset.cizgi;
      drawOpenChart();
      line.focus({ preventScroll: true });
      if (!calm()) drawLine();
    }
    else if (market) {
      state.market = market.dataset.piyasa;
      fillType(`[data-piyasa="${CSS.escape(state.market)}"]`);
    } else if (event.target.closest('#olaylar-geri')) goBack();
  });
  $('olaylar-turu').addEventListener('keydown', (event) => { // kapalı listede ok tuşu Windows'ta hemen ilk türü seçerdi
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End', 'PageUp', 'PageDown'].includes(event.key) || event.altKey || !event.target.showPicker) return;
    event.preventDefault();
    event.target.showPicker();
  });
  $('olaylar-turu').addEventListener('change', ({ target }) => {
    const type = state.types.find((one) => one.id === target.value);
    target.value = ''; // seçim ekranı açar, süzgeç gibi basılı kalmaz
    if (type) showType(type);
  });
  $('olaylar-suzgec').addEventListener('click', (event) => {
    const chosen = event.target.closest('[data-tur]');
    if (!chosen) return;
    state.kind = chosen.dataset.tur;
    for (const button of $('olaylar-suzgec').querySelectorAll('[data-tur]')) button.setAttribute('aria-pressed', String(button === chosen));
    $('olaylar-konular').hidden = state.kind !== 'detail';
    drawRuler();
    showWarnings();
    if (state.kind === 'detail') loadDetails();
  });
  fillTopics();
  $('olaylar-konular').addEventListener('click', (event) => {
    const chosen = event.target.closest('[data-konu]');
    if (!chosen) return;
    state.details.topic = chosen.dataset.konu;
    for (const button of $('olaylar-konular').querySelectorAll('[data-konu]')) button.setAttribute('aria-pressed', String(button === chosen));
    drawRuler();
  });
  $('olaylar-yil-sec').addEventListener('change', ({ target }) => {
    state.details.year = target.value;
    drawRuler();
  });
  $('olaylar-ara').addEventListener('input', ({ target }) => {
    state.details.query = target.value;
    drawRuler();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || event.defaultPrevented || currentPage() !== 'olaylar') return;
    if (!document.querySelector('dialog[open]')) goBack();
  });
  let width = 0;
  new ResizeObserver(([entry]) => { // yalnız genişlik: açılan olayın çizgisi yeni ene göre çizilir
    if (entry.contentRect.width === width) return;
    width = entry.contentRect.width;
    if (state.open && width) drawOpenChart();
  }).observe($('olaylar-kaydirma'));
}
