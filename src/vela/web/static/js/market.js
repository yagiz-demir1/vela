// Piyasa özeti sayfası (06.12): endeksler, döviz, emtia, tahvil getirileri (07.12) ve politika faizleri tek ekranda.
// G-1675…G-1679: üstte ana göstergelerin kartları ve günün en çok artan/düşenleri, altta seçilen grubun tablosu.
// Hesaplar sunucuda (vela.data.market_summary, G-134). Her grup ayrı istenir: biri gecikirse ötekiler beklemez.

import { fetchMarketGroup, fetchMarketRates } from './api.js';
import { changeText, decimal, tone, isoDay, formatPrice, withPercent, rateText, fedRange } from './format.js';
import { $, element, setBoxStatus } from './dom.js';
import { flag } from './flags.js';
import { bindPageButton, showPage } from './pages.js';

const GROUPS = [['endeksler', 'Endeksler'], ['doviz', 'Döviz'], ['emtia', 'Emtia'], ['tahvil', 'Tahvil ve faiz']];
const CARDS = [['XU100.IS', 'BIST 100'], ['^GDAXI', 'DAX'], ['^NDX', 'NASDAQ-100'], ['^GSPC', 'S&P 500'],
  ['USDTRY=X', 'Dolar / TL'], ['GC=F', 'Altın'], ['BZ=F', 'Brent petrol'], ['^TNX', 'ABD 10 yıllık faiz']];
const TAB_KEY = 'vela.piyasa.sekme';
const CURRENCY_KEY = 'vela.piyasa.para';
// G-1801: seçim düğmelerinin adı ve sırası; burada olmayan para koduyla yazılır.
const CURRENCY_NAMES = new Map([['USD', 'Dolar'], ['TRY', 'TL'], ['EUR', 'Euro'], ['GBP', 'Sterlin'], ['JPY', 'Yen'],
  ['CHF', 'İsviçre frangı'], ['AUD', 'Avustralya doları'], ['NZD', 'Yeni Zelanda doları'], ['SEK', 'İsveç kronu'],
  ['NOK', 'Norveç kronu']]);
const MOVERS = 5;
const PERIODS = [['1g', '1g'], ['1h', '1h'], ['1a', '1a'], ['3a', '3a'], ['ybb', 'YBB'], ['1y', '1y']];
const SVG = 'http://www.w3.org/2000/svg';
const UP = '#26a69a';
const DOWN = '#ef5350';
let openSymbol = () => {};
let request = 0;
const loaded = new Map(); // grup → satırlar

function setStatus(text, kind) {
  setBoxStatus('piyasa-durum', text, kind);
}

/** Küçük çizgi grafik: değerler kutuya sığdırılır; son değer ilkten büyükse yeşil, küçükse kırmızı. */
export function sparkPoints(values, width = 110, height = 26, pad = 2) {
  if (!Array.isArray(values) || values.length < 2) return '';
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const step = (width - 2 * pad) / (values.length - 1);
  return values.map((value, i) => {
    const x = pad + i * step;
    const y = pad + (height - 2 * pad) * (1 - (value - min) / span);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');
}

export function sparkline(values, width = 110, height = 26) {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('class', 'kivilcim');
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  svg.setAttribute('aria-hidden', 'true');
  const points = sparkPoints(values, width, height);
  if (points) {
    const line = document.createElementNS(SVG, 'polyline');
    line.setAttribute('points', points);
    line.setAttribute('stroke', values.at(-1) >= values[0] ? UP : DOWN);
    svg.append(line);
  }
  return svg;
}

// Tahvil getirisi (unit "puan"): son değer yüzde, değişimler puan.
const lastText = (item) => (item.unit === 'puan' ? withPercent(decimal(item.last))
  : formatPrice(item.last, item.last < 10 ? 4 : 2));

function open(symbol) {
  showPage(null);
  openSymbol(symbol);
}

/** Grafiği açan düğme (kart ve artan/düşen etiketi). */
function symbolButton(item, className) {
  const button = element('button', className);
  button.type = 'button';
  button.dataset.sembol = item.symbol;
  button.title = `${item.symbol} grafiğini aç`;
  button.addEventListener('click', () => open(item.symbol));
  return button;
}

/** Sayfanın günü: satırlarda en sık görülen son kapanış tarihi (eşitlikte en yenisi). */
export function commonDate(rows) {
  const counts = new Map();
  for (const row of rows) if (row.last_date) counts.set(row.last_date, (counts.get(row.last_date) ?? 0) + 1);
  return [...counts].sort((a, b) => b[1] - a[1] || b[0].localeCompare(a[0]))[0]?.[0] ?? null;
}

/** Günün en çok artan ve düşenleri. Getiri (puan), VIX ve grafiği olmayan resmî seri (spot petrol) sayılmaz; o güne ait olmayan eski kapanış da sayılmaz. */
export function movers(rows, date, count = MOVERS) {
  const pool = rows.filter((row) => !row.error && row.unit !== 'puan' && !row.source && row.symbol !== '^VIX'
    && row.last_date >= date && Number.isFinite(row['1g'])).sort((a, b) => b['1g'] - a['1g']);
  return {
    up: pool.filter((row) => row['1g'] > 0).slice(0, count),
    down: pool.filter((row) => row['1g'] < 0).reverse().slice(0, count),
  };
}

/** Dövizde seçilebilen paralar: en az iki paritede geçenler (tek paritelik para "Hepsi"nde zaten bir satırdır). */
export function currencyChoices(rows) {
  const counts = new Map();
  for (const row of rows) for (const code of row.name.split('/')) counts.set(code, (counts.get(code) ?? 0) + 1);
  const order = [...CURRENCY_NAMES.keys()];
  const rank = (code) => (order.includes(code) ? order.indexOf(code) : order.length);
  return [...counts].filter(([, count]) => count > 1).map(([code]) => code)
    .sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
}

export const hasCurrency = (row, code) => !code || row.name.split('/').includes(code);

function summaryCard(item, label) {
  const button = symbolButton(item, 'piyasa-karti');
  const text = element('span', 'metin');
  const title = element('span', 'soluk-not');
  if (item.country) title.append(flag(item.country));
  title.append(element('span', '', label));
  text.append(title, element('strong', '', lastText(item)),
    element('span', tone(item['1g']), changeText(item['1g'], item.unit)));
  button.append(text, sparkline(item.spark));
  return button;
}

function chip(item) {
  const button = symbolButton(item, 'dugme piyasa-etiketi');
  button.append(element('span', '', item.name), element('b', tone(item['1g']), changeText(item['1g'], item.unit)));
  return button;
}

/** Tarih, kartlar ve artan/düşenler: o ana kadar gelen gruplardan yeniden çizilir. */
function renderSummary() {
  const rows = [...loaded.values()].flat().filter((row) => !row.error);
  const date = commonDate(rows);
  $('piyasa-tarih').textContent = date ? `Son kapanış ${isoDay(date)} · gecikmeli` : '';
  const bySymbol = new Map(rows.map((row) => [row.symbol, row]));
  $('piyasa-kartlar').replaceChildren(...CARDS.filter(([symbol]) => bySymbol.has(symbol))
    .map(([symbol, label]) => summaryCard(bySymbol.get(symbol), label)));
  const { up, down } = movers(rows, date);
  $('piyasa-artan').replaceChildren(...up.map(chip));
  $('piyasa-dusen').replaceChildren(...down.map(chip));
  for (const row of document.querySelectorAll('#piyasa-gruplari tr[data-tarih]')) {
    row.querySelector('.eski-tarih').textContent = row.dataset.tarih === date ? '' : isoDay(row.dataset.tarih);
  }
}

function groupTable(group) {
  const table = element('table', 'veri-tablosu aday-tablosu piyasa-tablosu');
  table.dataset.grup = group.group;
  const head = element('tr');
  for (const title of ['Ad', 'Son', ...PERIODS.map(([, label]) => label), 'Son 90 gün']) {
    head.append(element('th', title === 'Ad' || title === 'Son 90 gün' ? 'sola' : '', title));
  }
  const thead = element('thead');
  thead.append(head);
  const body = element('tbody');
  for (const item of group.rows) {
    const row = element('tr');
    const name = element('td', 'ad');
    name.title = item.name ?? item.symbol;
    if (item.country) name.append(flag(item.country));
    const code = element('small', '', item.source ?? item.symbol);
    code.setAttribute('translate', 'no');
    name.append(element('span', '', item.name ?? ''), code, element('small', 'eski-tarih'));
    row.append(name);
    if (group.group === 'doviz') row.dataset.parite = item.name;
    if (item.error) {
      const cell = element('td', 'soluk-not', item.error);
      cell.colSpan = PERIODS.length + 2;
      row.append(cell);
    } else {
      row.dataset.tarih = item.last_date;
      if (item.source) {
        row.dataset.seri = item.symbol;
        row.title = `Kaynak: ${item.source}`;
      } else {
        row.dataset.sembol = item.symbol;
        row.title = [`${item.symbol} grafiğini aç`, item.note].filter(Boolean).join(' · ');
        row.addEventListener('click', () => open(item.symbol));
      }
      row.append(element('td', '', lastText(item)));
      for (const [key] of PERIODS) row.append(element('td', tone(item[key]), changeText(item[key], item.unit)));
      const spark = element('td');
      spark.append(sparkline(item.spark));
      row.append(spark);
    }
    body.append(row);
  }
  table.append(thead, body);
  const frame = element('div', 'tablo-cercevesi');
  frame.append(table);
  return frame;
}

/** Döviz tablosunun üstündeki para düğmeleri; seçim saklanır, satırlar yeniden istenmeden gizlenir. */
function currencyFilter(rows, frame) {
  const bar = element('div', 'piyasa-para');
  bar.setAttribute('role', 'group');
  bar.setAttribute('aria-label', 'Para birimi');
  const codes = currencyChoices(rows);
  const show = (selected) => {
    for (const button of bar.children) button.setAttribute('aria-pressed', String(button.dataset.para === selected));
    for (const row of frame.querySelectorAll('tr[data-parite]')) row.hidden = !hasCurrency({ name: row.dataset.parite }, selected);
  };
  bar.append(...['', ...codes].map((code) => {
    const button = element('button', 'dugme', code ? CURRENCY_NAMES.get(code) ?? code : 'Hepsi');
    button.type = 'button';
    button.dataset.para = code;
    button.addEventListener('click', () => {
      try { localStorage.setItem(CURRENCY_KEY, code); } catch { /* sadece bu açılışta */ }
      show(code);
    });
    return button;
  }));
  let stored = null;
  try { stored = localStorage.getItem(CURRENCY_KEY); } catch { /* saklama kapalı */ }
  show(codes.includes(stored) ? stored : '');
  return bar;
}

function rateCard(item) {
  const card = element('div', 'faiz-karti');
  card.dataset.para = item.currency;
  card.append(element('div', 'ad', `Politika faizi · ${item.title}`));
  if (item.rate === null || item.rate === undefined) {
    card.append(element('div', 'ayrinti', item.error ?? 'Veri yok.'));
    return card;
  }
  const text = item.currency === 'USD' ? fedRange : (rate) => withPercent(rateText(rate)); // takvimle aynı yazım (G-2107)
  card.append(element('div', 'oran', text(item.rate)));
  let detail = `${isoDay(item.since)} tarihinden beri yürürlükte`; // karar günü değil: takvim karar gününü yazar
  if (item.change) detail += ` · önceki ${text(item.previous)} (${decimal(item.change, true)} puan)`;
  card.append(element('div', 'ayrinti', detail));
  return card;
}

function selectedTab() {
  let stored = null;
  try { stored = localStorage.getItem(TAB_KEY); } catch { /* saklama kapalı */ }
  return GROUPS.some(([group]) => group === stored) ? stored : GROUPS[0][0];
}

function showTab(selected) {
  for (const button of $('piyasa-grup-sekmeleri').children) {
    button.setAttribute('aria-pressed', String(button.dataset.grup === selected));
  }
  for (const panel of $('piyasa-gruplari').children) panel.hidden = panel.dataset.grup !== selected;
  $('piyasa-faizler').hidden = selected !== 'tahvil';
}

function setupTabs() {
  $('piyasa-grup-sekmeleri').replaceChildren(...GROUPS.map(([group, title]) => {
    const button = element('button', 'dugme');
    button.type = 'button';
    button.dataset.grup = group;
    button.append(element('span', '', title), element('small'));
    button.addEventListener('click', () => {
      try { localStorage.setItem(TAB_KEY, group); } catch { /* sadece bu açılışta */ }
      showTab(group);
    });
    return button;
  }));
}

async function load() {
  const current = ++request;
  setStatus('Yükleniyor… (ilk açılışta veriler indirilir, biraz sürebilir)', 'calisiyor');
  fetchMarketRates()
    .then((rates) => { if (current === request) $('piyasa-faizler').replaceChildren(...rates.map(rateCard)); })
    .catch(() => {});
  loaded.clear();
  const slots = new Map(GROUPS.map(([group]) => {
    const panel = element('div');
    panel.dataset.grup = group;
    return [group, panel];
  }));
  $('piyasa-gruplari').replaceChildren(...slots.values());
  showTab(selectedTab());
  renderSummary();
  let failed = 0;
  let done = 0;
  await Promise.all(GROUPS.map(async ([group]) => {
    const count = $('piyasa-grup-sekmeleri').querySelector(`[data-grup="${group}"] small`);
    count.textContent = '';
    try {
      const data = await fetchMarketGroup(group);
      if (current !== request) return;
      const table = groupTable(data);
      slots.get(group).replaceChildren(...(group === 'doviz' ? [currencyFilter(data.rows, table), table] : [table]));
      count.textContent = String(data.rows.length);
      loaded.set(group, data.rows);
      renderSummary();
      failed += data.rows.filter((row) => row.error).length;
    } catch (error) {
      if (current !== request) return;
      failed += 1;
      slots.get(group).replaceChildren(element('p', 'soluk-not', `${group}: ${error.message}`));
    }
    done += 1;
    if (done < GROUPS.length) setStatus(`${done} / ${GROUPS.length} bölüm yüklendi…`, 'calisiyor');
  }));
  if (current !== request) return;
  setStatus(failed ? `${failed} satırın verisi alınamadı.` : '', failed ? 'hata' : 'tamam');
}

export function setupMarketPage({ onOpenSymbol } = {}) {
  openSymbol = onOpenSymbol ?? (() => {});
  setupTabs();
  $('piyasa-yenile').addEventListener('click', load);
  bindPageButton('piyasa', load);
}
