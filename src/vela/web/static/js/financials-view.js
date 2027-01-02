// Finansallar sekmesi (G-090, G-203, G-1888): büyük rakamlar, ince şerit, geçmiş grafiği ve tablolar. Geçmişi olan rakam
// aynı zamanda grafiğin düğmesidir (financial-trends-view.js); benzer şirketler financial-peers.js'de.

import { formatPrice, isMissing, isoDay, tone } from './format.js';
import { DOLLAR_UNIT_FROM, REFRESH_WAITS, formatAmount, formatRatio, tableUnit, formatInUnit } from './financials.js';
import { fetchEvents, fetchFinancials } from './api.js';
import { barChartSvg, missingNote } from './financial-charts.js';
import { formatDay } from './financial-trends.js';
import { loadTrends, peText, renderTrends, selectPanel, selectedPanel, setupTrends, trendFigure } from './financial-trends-view.js';
import { hidePeers, renderPeers, resetPeers, setupPeers } from './financial-peers.js';
import { state } from './state.js';
import { $, element, span, svgNode, tipMark } from './dom.js';

const MONEY_KEY = 'vela.finansal.para'; // 'usd' ya da 'kendi'

// Büyük rakamlar: ad, API'deki `stats` alanı, geçmiş grafiği (financial-trends.js PANELS).
const FIGURES = [['F/K', 'pe', 'fk'], ['PEG', null, 'peg'], ['PD/DD', 'pb', 'pddd'], ['FD/FAVÖK', 'ev_to_ebitda', 'fd_favok']];
// İnce şerit: başlık, geçmiş grafiği (varsa) ve oranlar (etiket, `stats` alanı, biçim).
const STRIP = [
  ['Kârlılık', 'marj', [['Brüt marj', 'gross_margin', 'yuzde'], ['FAVÖK marjı', 'ebitda_margin', 'yuzde'],
    ['Faaliyet marjı', 'operating_margin', 'yuzde'], ['Net marj', 'net_margin', 'yuzde'], ['Özsermaye', 'roe', 'yuzde']]],
  ['Büyüme', 'tutar', [['Hasılat', 'revenue_growth', 'degisim'], ['Net kâr', 'net_income_growth', 'degisim']]],
  ['Verim', null, [['Serbest nakit', 'fcf_yield', 'yuzde'], ['Temettü', 'dividend_yield', 'yuzde']]],
  ['Borçluluk', null, [['Borç/özsermaye', 'debt_to_equity', 'kat'], ['Net borç/FAVÖK', 'net_debt_to_ebitda', 'kat']]],
];

/** Gösterilen veri: dolar seçiliyse ve çevrilebildiyse dolar karşılığı (G-1886). */
export const inView = (data) => (state.financialUsd && data.usd ? { ...data, ...data.usd } : data);

/** İşaretli yüzde: "+%6,5", "-%4,2"; yoksa "–". */
export function changePercent(value) {
  if (isMissing(value)) return '–';
  return `${value < 0 ? '-' : '+'}${formatRatio(Math.abs(value), 'yuzde')}`;
}

/** Oranların hangi dönemden hesaplandığı (G-203). */
export function basisNote(basis, period, fromTables = false) {
  const market = fromTables
    ? 'Piyasa değeri kaynağın güncel değeridir; PD/DD onun son bilançodaki özkaynağa oranıdır; FD = piyasa değeri + borç − nakit.'
    : 'Piyasa değeri ve PD/DD kaynağın güncel değeridir; FD = piyasa değeri + borç − nakit (SEC verisinde faaliyet kiralaması hariç).';
  if (basis?.kind === 'annual') {
    return `Oranlar ${basis.to} yılı verisinden; büyüme bir önceki yıla göre. ${market}`;
  }
  if (basis?.kind === 'ttm') {
    return `Oranlar son 4 çeyreğin toplamından (${basis.from} – ${basis.to}), bilanço kalemleri son çeyrekten; `
      + `büyüme son çeyreğin geçen yılın aynı çeyreğine göre değişimi. ${market}`;
  }
  return period === 'quarterly'
    ? 'Tablodan hesaplanan oranlar için art arda 4 çeyrek gerekir; bu kaynakta yok.'
    : 'Tablodan hesaplanan oranlar için veri yok.';
}

// G-951: enflasyon muhasebesi yapan BIST şirketinde bütün sütunlar son dönemin parasına çevrilir.
export function moneyNote(month, realGrowth = false) {
  if (!month) {
    return realGrowth ? 'Rakamlar açıklandığı gibi; büyüme enflasyondan arındırılmıştır (TÜFE).' : '';
  }
  const [year, number] = month.split('-');
  return `Bütün dönemler ${number}.${year} parasıyla (TÜFE ile çevrildi); büyüme enflasyondan arındırılmıştır.`;
}

/** G-1493: kaynak piyasa değerini boş döndürünce son bilinen değer gösterilir. */
export function marketNote(day) {
  return day ? `Kaynak şu an piyasa değerini vermiyor: ${isoDay(day)} tarihli değer ve oranlar gösteriliyor.` : '';
}

export const dollarNote = (bist) => (bist
  ? "Tutarlar bilançonun KAP'ta açıklandığı günün dolar kuruyla çevrilir; büyüme dolar tutarlarından (kur farkı içinde), piyasa değeri son kurla hesaplanır."
  : 'Tutarlar bilançonun açıklandığı günün dolar kuruyla çevrilir; büyüme dolar tutarlarından (kur farkı içinde), piyasa değeri son kurla hesaplanır.');

function renderHeader(data) {
  const info = state.bySymbol.get(data.symbol);
  const name = element('h1', '', info?.name || data.symbol);
  name.translate = false;
  const code = span('sembol', data.symbol);
  code.translate = false;
  $('finansal-baslik').replaceChildren(name, code);
  const choices = data.usd ? [['usd', 'USD'], ['kendi', data.currency]] : [['kendi', data.currency]];
  const selected = data.usd && state.financialUsd ? 'usd' : 'kendi';
  $('finansal-para').replaceChildren(...choices.filter(([, text]) => text).map(([key, text]) => {
    const button = element('button', '', text);
    button.type = 'button';
    button.dataset.para = key;
    button.setAttribute('aria-pressed', String(key === selected));
    button.addEventListener('click', () => chooseMoney(key === 'usd'));
    return button;
  }));
  $('finansal-para').hidden = false;
}

function chooseMoney(dollars) {
  if (!state.financialData?.usd || dollars === state.financialUsd) return;
  state.financialUsd = dollars;
  try { localStorage.setItem(MONEY_KEY, dollars ? 'usd' : 'kendi'); } catch { /* saklama kapalı */ }
  const data = state.financialData;
  renderHeader(data);
  renderSummary();
  renderFinancialTable(data, true);
  renderTrends();
  renderPeers();
  $('finansal-para').querySelector('[aria-pressed="true"]').focus({ preventScroll: true });
}

function figure(name, key, value) {
  const button = element('button', 'rakam');
  button.type = 'button';
  button.dataset.grafik = key;
  button.setAttribute('aria-pressed', String(selectedPanel() === key));
  const trend = trendFigure(key);
  const spark = span('kucuk-gecmis');
  if (trend) spark.innerHTML = trend.spark;
  const text = formatRatio(trend?.value ?? value, 'kat');
  button.append(span('etiket', name), element('strong', 'deger', key === 'fk' ? peText(text) : text),
    element('small', '', trend?.median == null ? '' : `ortanca ${formatRatio(trend.median, 'kat')}`), spark);
  return button;
}

const FORMATS = { degisim: changePercent };

function stripGroup([title, key, items], stats, dollars) {
  const group = element('div');
  const heading = key ? element('button', 'bas') : span('bas');
  if (key) {
    heading.type = 'button';
    heading.dataset.grafik = key;
    heading.setAttribute('aria-pressed', String(selectedPanel() === key));
    const icon = svgNode('svg', { width: 14, height: 10, 'aria-hidden': 'true' });
    icon.append(svgNode('path', { d: 'M1 9 5 5l3 2 5-6' }));
    heading.append(icon);
  }
  heading.append(span('', dollars && key === 'tutar' ? 'Büyüme ($)' : title)); // kur değişimi de içinde (G-2109)
  const list = element('div', 'oranlar');
  list.append(...items.map(([label, field, kind]) => {
    const item = element('div');
    item.dataset.oran = field;
    const value = stats[field];
    item.append(span('etiket', label), span(`deger ${kind === 'degisim' ? tone(value) : ''}`.trim(), (FORMATS[kind] ?? formatRatio)(value, kind)));
    return item;
  }));
  group.append(heading, list);
  return group;
}

let shownTip = '';

/** Büyük rakamlar ve şerit; oran geçmişi gelince ortanca ve küçük çizgilerle yeniden çizilir. */
function renderSummary() {
  if (!state.financialData) return;
  const data = inView(state.financialData);
  const stats = data.stats || {};
  const focused = document.activeElement?.dataset?.grafik;
  const market = element('div', 'rakam');
  market.dataset.oran = 'market_cap';
  market.append(span('etiket', 'Piyasa değeri'), element('strong', 'deger', formatAmount(stats.market_cap, data.currency)),
    element('small', '', data.market_from ? isoDay(data.market_from) : ''));
  $('finansal-rakamlar').replaceChildren(market, ...FIGURES.map(([name, field, key]) => {
    const button = figure(name, key, field ? stats[field] : null);
    if (field) button.dataset.oran = field;
    return button;
  }));
  $('finansal-serit').replaceChildren(...STRIP.map((group) => stripGroup(group, stats, data !== state.financialData)));
  if (focused) document.querySelector(`#finansal-ozet [data-grafik="${focused}"]`)?.focus({ preventScroll: true });
  const dollars = data !== state.financialData;
  const tip = tipMark(...[basisNote(data.stats_basis, data.period, data.ratios_from_tables),
    dollars ? dollarNote(data.symbol.endsWith('.IS')) : moneyNote(data.money_month, data.real_growth),
    'Büyük rakamlar grafikteki son değerdir: bugünkü piyasa değeri ve son 4 çeyrek.',
    marketNote(data.market_from), data.source ? `Kaynak: ${data.source}` : '']
    .filter(Boolean).map((text) => span('', text)));
  if (tip.textContent === shownTip) return; // aynıysa kalır: okunan ipucu kapanmasın (G-2334)
  shownTip = tip.textContent; // çevrilmeden önceki metin
  $('finansal-dayanak').replaceChildren(tip);
}

/** Kaynağın temettü verimi yoksa ya da güvenilmezse (Londra, 0) son 12 ayın temettüsünden yazılır (G-1244). */
async function fillDividendYield(data) {
  if (data.stats?.dividend_yield != null) return;
  const events = await fetchEvents(data.symbol).catch(() => null); // olaylar gelmezse – kalır
  if (events?.dividend_yield == null || state.financialData !== data) return;
  for (const stats of [data.stats, data.usd?.stats]) if (stats) stats.dividend_yield = events.dividend_yield;
  renderSummary();
}

// Tablo düğmesi → API alanı (G-092).
const TABLE_FIELDS = { gelir: 'income', bilanco: 'balance', nakit: 'cashflow' };
const ITEM_UNITS = { per_share: ['hisse başı', 1], shares: ['milyon pay', 1e6], rate: ['%', 0.01] };

// G-900 "Ayrıntılı": kaynakta dolu olan bütün kalemler aynı tabloya eklenir.
let detailOpen = false;
// Kalem grafiği (G-923): kaleme basınca bütün dönemleri satırın altında açılır. Dönem değişince açık kalır.
let openItem = null;

function detailText(kind, value, unit) {
  if (kind === 'per_share') return formatPrice(value, 2);
  if (kind === 'shares') return value == null ? '–' : `${formatInUnit(value, 1e6)} mn`;
  return kind === 'rate' ? formatRatio(value, 'yuzde') : formatInUnit(value, unit.divisor);
}

/** Kalemin son 10 dönemi, adının yanında küçük çubuklar. */
function miniBars(values) {
  const last = values.slice(-10);
  const top = Math.max(0, ...last.map((value) => Math.abs(value ?? 0))) || 1;
  const down = last.some((value) => value < 0);
  const up = last.some((value) => value > 0);
  const zero = down && up ? 9 : down ? 0 : 18;
  const room = down && up ? 9 : 18;
  const svg = svgNode('svg', { width: 68, height: 18, 'aria-hidden': 'true' });
  svg.append(...last.flatMap((value, i) => {
    if (isMissing(value)) return [];
    const height = Math.max(1, (Math.abs(value) / top) * room);
    return [svgNode('rect', { x: (10 - last.length + i) * 7, y: value < 0 ? zero : zero - height, width: 5, height, rx: 1,
      class: value < 0 ? 'eksi' : i === last.length - 1 ? 'son' : '' })];
  }));
  return svg;
}

/** Seçili tablonun satırları: ana kalemler, "Ayrıntılı" açıksa kaynaktaki öteki kalemler. */
function tableRows(data) {
  const field = TABLE_FIELDS[state.financialTable];
  const main = (data[field] || []).map((row) => ({ ...row, kind: row.key === 'eps' ? 'per_share' : 'money' }));
  if (!detailOpen) return main;
  const names = new Set(main.map((row) => row.title));
  return [...main, ...(data.detail?.[field] ?? []).filter((row) => !names.has(row.title)).map((row) => ({ ...row, detail: true }))];
}

function columnHeader(data, label, i) {
  const th = element('th', '', label);
  if (!data.days) return th;
  const day = element('small', '', `${data.guessed[i] ? '≈ ' : ''}${formatDay(data.days[i])}`);
  if (data.rates[i]) day.title = `1 $ = ${formatPrice(1 / data.rates[i], 2)} ${state.financialData.currency}`;
  th.append(day);
  return th;
}

function itemRow(row, data, unit) {
  const open = openItem === row.title;
  const tr = element('tr', [row.detail ? 'ince' : '', open ? 'acik' : ''].filter(Boolean).join(' '));
  tr.dataset.kalem = row.key ?? row.title;
  const name = element('td');
  const button = element('button', 'kalem-dugmesi');
  button.type = 'button';
  button.title = row.title; // uzun ad kesilirse
  button.setAttribute('aria-expanded', String(open));
  button.append(span('', row.title), miniBars(row.values));
  button.addEventListener('click', () => toggleItem(row.title));
  name.append(button);
  // G-203: hasılat ve net kârın altında bir yıl önceki döneme göre değişim (çeyreklikte geçen yılın aynı çeyreği).
  const changes = state.financialTable === 'gelir' ? data.growth?.[row.key] : null;
  const growth = changes?.some((value) => !isMissing(value)) ? changes : null; // hiçbiri bilinmiyorsa satır boş yer tutmasın
  tr.append(name, ...row.values.map((value, i) => {
    const td = element('td', '', detailText(row.kind, value, unit));
    if (growth) td.append(element('small', `degisim ${tone(growth[i])}`.trim(), changePercent(growth[i])));
    return td;
  }));
  return tr;
}

function chartRow(row, data, unit) {
  const tr = element('tr', 'kalem-karti');
  const td = element('td');
  td.colSpan = data.columns.length + 1;
  const slide = element('div', 'kayan acik');
  const inner = element('div');
  const plot = element('div', 'cubuk-grafik');
  plot.id = 'kalem-grafigi';
  const [label, divisor] = ITEM_UNITS[row.kind] ?? [unit.label, unit.divisor];
  const frame = $('finansal-tablo').parentElement;
  plot.innerHTML = barChartSvg({
    categories: data.columns, divisor, valueLabels: true, decimals: row.kind === 'per_share' ? 2 : 1,
    width: Math.max(320, frame.clientWidth - 24), height: 220,
    signColors: { positive: 'var(--suren)', negative: 'var(--asagi)' }, series: [{ name: row.title, values: row.values }],
  });
  const unitText = span('soluk', label);
  unitText.id = 'kalem-birim';
  const note = element('p', 'grafik-notu', missingNote(data.columns, row.values));
  note.id = 'kalem-notu';
  inner.append(unitText, plot, note);
  slide.append(inner);
  td.append(slide);
  tr.append(td);
  return tr;
}

/** `keep`: tablo olduğu yerde kalır (sağdan uzaklığı); yoksa en yeni dönem görünür. */
function renderFinancialTable(source, keep = false) {
  const data = inView(source);
  for (const button of document.querySelectorAll('#finansal-secimi button[data-tablo]')) {
    button.setAttribute('aria-pressed', String(button.dataset.tablo === state.financialTable));
  }
  $('finansal-ayrintili').setAttribute('aria-pressed', String(detailOpen));
  const rows = tableRows(data);
  // Birim gelir tablosundan seçilir (varsa): üç tabloda aynı birim olsun; bilançonun büyük kalemleri
  // (ör. 1.250 milyar) trilyona yuvarlanıp ayrıntı kaybetmesin.
  const unit = tableUnit(data.income?.length ? data.income : rows, data.currency, Infinity, data.days ? DOLLAR_UNIT_FROM : 1e9);
  $('finansal-birim').textContent = unit.label;
  const tips = [];
  if (state.financialTable === 'gelir') {
    tips.push(data.period === 'quarterly' ? 'Küçük yüzde: geçen yılın aynı çeyreğine göre değişim.' : 'Küçük yüzde: bir önceki yıla göre değişim.');
  }
  if (data.days) tips.push('Başlığın altındaki gün: bilançonun açıklandığı ve dolar kurunun alındığı gün.');
  if (data.guessed?.some(Boolean)) tips.push('≈ işaretli gün tahmindir: gerçek açıklanma günü bilinmiyor.');
  $('finansal-tablo-soru').replaceChildren(...(tips.length ? [tipMark(...tips.map((text) => span('', text)))] : []));

  const frame = $('finansal-tablo').parentElement;
  const fromRight = frame.scrollWidth - frame.scrollLeft;
  const header = element('tr');
  header.append(element('th', '', 'Kalem'), ...(data.columns || []).map((label, i) => columnHeader(data, label, i)));
  const thead = element('thead');
  thead.append(header);
  const tbody = element('tbody');
  if (!rows.some((row) => row.title === openItem)) openItem = null;
  tbody.append(...rows.flatMap((row) => (row.title === openItem
    ? [itemRow(row, data, unit), chartRow(row, data, unit)] : [itemRow(row, data, unit)])));
  $('finansal-tablo').replaceChildren(thead, tbody);
  $('finansal-tablo').style.setProperty('--en', `${frame.clientWidth}px`);
  $('ayrinti-mesaj').hidden = !detailOpen || Boolean(data.detail?.[TABLE_FIELDS[state.financialTable]]?.length);
  frame.scrollLeft = keep ? frame.scrollWidth - fromRight : frame.scrollWidth;
}

const SLIDE_MS = 320; // css: .kayan

function toggleItem(title) {
  const redraw = () => {
    renderFinancialTable(state.financialData, true);
    [...document.querySelectorAll('#finansal-tablo .kalem-dugmesi')].find((el) => el.title === title)?.focus({ preventScroll: true });
  };
  if (openItem === title) {
    openItem = null;
    document.querySelector('#finansal-tablo .kalem-karti .kayan')?.classList.remove('acik');
    setTimeout(() => { if (openItem === null && state.financialData) redraw(); }, SLIDE_MS);
    return;
  }
  openItem = title;
  redraw();
  const slide = document.querySelector('#finansal-tablo .kalem-karti .kayan');
  if (!slide) return;
  slide.classList.remove('acik');
  slide.getBoundingClientRect(); // kapalı hali bir kez ölçülsün: açılış kayarak görünür
  slide.classList.add('acik');
}

function showFinancialContent(visible) {
  for (const id of ['finansal-kontroller', 'finansal-ozet', 'finansal-tablo-bolumu']) $(id).hidden = !visible;
  if (!visible) for (const id of ['finansal-egilim', 'finansal-para']) $(id).hidden = true;
}

function updatePeriodButtons() {
  for (const button of document.querySelectorAll('#finansal-kontroller button[data-donem]')) {
    button.setAttribute('aria-pressed', String(button.dataset.donem === state.financialPeriod));
  }
  $('finansal-tum')?.setAttribute('aria-pressed', String(state.financialFull));
}


// G-1369: eski kayıt gösterilirken yenisi arka planda iner; hazır olunca sayfa kendiliğinden değişir.
let refreshTimer = null;

function waitForFresh(attempt = 0) {
  clearTimeout(refreshTimer);
  if (attempt >= REFRESH_WAITS.length) return;
  const { symbol, financialPeriod: period, financialFull: full } = state;
  const same = () => state.tab === 'finansallar' && symbol === state.symbol && period === state.financialPeriod
    && full === state.financialFull;
  refreshTimer = setTimeout(async () => {
    if (!same()) return;
    const data = await fetchFinancials(symbol, period, full).catch(() => null);
    if (!same()) return;
    if (!data || data.stale || data.available === false) waitForFresh(attempt + 1);
    else showFinancials(data, true);
  }, REFRESH_WAITS[attempt] * 1000);
}

/** `refreshed`: kullanıcı okurken arka planda yenilendi; tablo olduğu yerde kalır, karşılaştırma kendi yenilenir. */
function showFinancials(data, refreshed = false) {
  state.financialData = data;
  renderHeader(data);
  $('finansal-durum').textContent = data.stale ? 'Eski kayıt gösteriliyor, arka planda yenileniyor'
    : data.usd_failed && state.financialUsd ? 'Dolar kuru okunamadı: tutarlar şirketin kendi parasıyla' : '';
  showFinancialContent(true); // önce görünür olsun: grafik genişliği ve kaydırma ölçülür
  renderSummary();
  fillDividendYield(data);
  renderFinancialTable(data, refreshed);
  const trends = loadTrends();
  if (!refreshed) {
    resetPeers(data);
    trends.then(() => readReportDays(data));
  }
}

/** BIST dışında açıklanma günleri oran geçmişiyle birlikte iner: gelince tablo gerçek günlerle yeniden okunur. */
async function readReportDays(data) {
  if (!data.usd?.guessed.some(Boolean) || data.symbol.endsWith('.IS') || state.financialData !== data) return;
  const fresh = await fetchFinancials(data.symbol, data.period, state.financialFull).catch(() => null);
  if (state.financialData !== data || !fresh?.usd || fresh.usd.days.join() === data.usd.days.join()) return;
  data.usd = fresh.usd;
  data.usd.stats.dividend_yield ??= data.stats?.dividend_yield; // olaylardan yazılmış olabilir
  renderSummary();
  renderFinancialTable(data, true);
}

export async function loadFinancials() {
  clearTimeout(refreshTimer);
  const box = $('finansal-mesaj');
  const baslik = $('finansal-baslik');
  const symbol = state.symbol;
  const info = state.bySymbol.get(symbol);
  const name = element('h1', '', info?.name ?? symbol);
  name.translate = false;
  const code = span('sembol', info ? symbol : '');
  code.translate = false;
  baslik.replaceChildren(name, code);
  if (state.tab !== 'finansallar') return;
  const period = state.financialPeriod;
  const full = state.financialFull;
  showFinancialContent(false);
  hidePeers();
  $('finansal-durum').textContent = '';
  updatePeriodButtons();
  // G-360: BIST tabloları İş Yatırım'dan gelir; site yavaş (istek başı ~10 sn). İlk açılışta beklemenin nedeni yazılır.
  box.textContent = symbol.endsWith('.IS')
    ? "Yükleniyor… (BIST tabloları İş Yatırım'dan okunur, ilk açılış 10–25 sn sürebilir)"
    : 'Yükleniyor…';
  box.style.display = 'block';
  try {
    const data = await fetchFinancials(symbol, period, full);
    // Bu arada başka sembol ya da dönem seçildiyse onun cevabı gelecek.
    if (symbol !== state.symbol || period !== state.financialPeriod || full !== state.financialFull) return;
    if (data.available === false) {
      box.textContent = data.message || 'Finansal veriler bu sembol için uygun değil.';
      resetPeers(data);
    } else {
      box.textContent = '';
      box.style.display = 'none';
      showFinancials(data);
      if (data.stale) waitForFresh(); // G-360: süresi geçmiş kayıt beklemeden gösterilir
    }
  } catch (error) {
    if (symbol !== state.symbol || period !== state.financialPeriod) return;
    box.textContent = 'Finansal tablolar alınamadı: ' + error.message;
  }
}

export function setupFinancialControls() {
  for (const button of document.querySelectorAll('#finansal-kontroller button[data-donem]')) {
    button.addEventListener('click', () => {
      if (button.dataset.donem === state.financialPeriod) return;
      state.financialPeriod = button.dataset.donem;
      loadFinancials();
    });
  }
  $('finansal-tum')?.addEventListener('click', () => {
    state.financialFull = !state.financialFull;
    loadFinancials();
  });
  try {
    state.financialUsd = localStorage.getItem(MONEY_KEY) !== 'kendi';
  } catch { /* saklama kapalı: varsayılan dolar */ }
  $('finansal-ayrintili').addEventListener('click', () => {
    detailOpen = !detailOpen;
    if (state.financialData) renderFinancialTable(state.financialData, true);
  });
  $('finansal-ozet').addEventListener('click', (event) => {
    const key = event.target.closest('[data-grafik]')?.dataset.grafik;
    if (key) selectPanel(key);
  });
  setupTrends(renderSummary);
  setupPeers();
  for (const button of document.querySelectorAll('#finansal-secimi button[data-tablo]')) {
    button.addEventListener('click', () => {
      state.financialTable = button.dataset.tablo;
      openItem = null;
      if (state.financialData) renderFinancialTable(state.financialData);
    });
  }
}
