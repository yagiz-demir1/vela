// Endeks sayfası (G-1620, G-1621): grafikte endeks açıkken "Bileşenler" sekmesi. Genel bilgiler ve üyeler `/api/index`'ten
// hemen gelir; ağırlıklar `/api/index/weights`'ten, fiyat ve piyasa değerleri ısı haritasının isteğinden parça parça dolar.
// Oynaklık ve zirveden uzaklık grafikleri ile "Son gün" satırı `index-overview.js`'tedir (G-1725).
// Kaynağın ağırlığı yoksa piyasa değerinden tahmin edilir ve tahmin olduğu yazılır; üye listesi yoksa tablo gösterilmez.

import { fetchHeatmap, fetchIndexPage, fetchIndexStats, fetchIndexWeights } from './api.js';
import { $, card, element, setBoxStatus, span } from './dom.js';
import { formatAmount } from './financials.js';
import { formatPrice, isMissing, isoDay, percent, tone, withPercent } from './format.js';
import { CHUNK } from './heatmap.js';
import { hideCharts, lastDay, renderLastDay, setupIndexOverview, showCharts } from './index-overview.js';
import { packReady } from './pack-ready.js';
import { sortScanResults } from './scan-sort.js';
import { state } from './state.js';

const TOP = 10;
const TEXT_COLUMNS = new Set(['symbol', 'name', 'sector']); // ilk basışta A'dan; sayılar büyükten
let openSymbol = () => {};
let request = 0;
let view = null; // { page, weights, rows, own, change5 }
let sort = { key: 'weight', descending: true };

/** Tahmin: her üyenin piyasa değerinin toplamdaki payı. İki pay sınıfı şirketin değerini bölüşür. Değeri bilinmeyen üye
 * boş kalır; onda birden çoğu bilinmiyorsa tahmin yapılmaz (kalanların payı şişerdi). */
export function estimatedWeights(members, rows) {
  const values = members.map((member) => [member.symbol, (rows.get(member.symbol)?.market_value ?? 0) / member.classes])
    .filter(([, value]) => value > 0);
  if (values.length < 0.9 * members.length) return {};
  const total = values.reduce((sum, [, value]) => sum + value, 0);
  return Object.fromEntries(values.map(([symbol, value]) => [symbol, value / total]));
}

/** Geniş sektörlerin payı, büyükten küçüğe: [[ad, pay, hisse sayısı]]. */
export function sectorShares(members, values) {
  const groups = new Map();
  for (const { symbol, group } of members) {
    const [share, count] = groups.get(group) ?? [0, 0];
    groups.set(group, [share + (values[symbol] ?? 0), count + 1]);
  }
  return [...groups].map(([name, [share, count]]) => [name, share, count]).sort((a, b) => b[1] - a[1]);
}

/** En ağır `count` üyenin toplam payı; ağırlık yoksa null. */
export function topShare(values, count = TOP) {
  const shares = Object.values(values).sort((a, b) => b - a);
  return shares.length ? shares.slice(0, count).reduce((sum, share) => sum + share, 0) : null;
}

const allLoaded = () => view.page.members.every(({ symbol }) => view.rows.has(symbol));

/** Gösterilecek ağırlıklar; tahmin, bütün piyasa değerleri gelmeden yapılmaz (paylar yüklenirken oynardı). */
function shownWeights() {
  if (view.weights?.kind !== 'tahmin') return view.weights?.values ?? {};
  return allLoaded() ? estimatedWeights(view.page.members, view.rows) : {};
}

function sourceText({ kind, source, day }, known) {
  if (kind === 'fon') return `Ağırlıklar: ${source} fonunun açıkladığı paylar (${isoDay(day)}). Fon endeksi birebir izler; resmî ağırlıkla farkı çok küçüktür.`;
  if (kind === 'resmi') return `Ağırlıklar: ${source} tarafından yayımlanan dosya (${isoDay(day)}).`;
  if (kind === 'halka_acik') return `Ağırlıklar: piyasa değeri × halka açık pay oranı (${source}, ${isoDay(day)}). Endeksin kuralıyla hesaplanır, resmî dosya değildir.`;
  if (kind === 'sabit') return 'Ağırlıklar endeksin kuralında sabittir.';
  if (kind === 'tahmin' && !allLoaded()) return 'Ağırlıklar piyasa değerlerinden tahmin ediliyor…';
  if (kind === 'tahmin' && !known) return 'Ağırlıklar şu an okunamadı; tahmin için gereken piyasa değerleri de henüz yok.';
  if (kind === 'tahmin') return 'Tahmin: ağırlıklar okunamadı, piyasa değerinden hesaplandı; halka açıklık '
    + 'bilinmediği için birkaç puan sapabilir.';
  return 'Ağırlıklar şu an okunamadı. Bu endekste ağırlık hisse fiyatına göredir; piyasa değerinden tahmin edilmez.';
}

function renderSummary() {
  const { page, own, change5 } = view;
  const change = (key) => [percent(own?.[key], true), tone(own?.[key])];
  const cards = [card('Son değer', formatPrice(own?.last)), card('1 gün', ...change('1g')), card('1 ay', ...change('1a')),
    card('Yıl başı', ...change('ybb')), card('1 yıl', ...change('1y')),
    ...(page.kind === 'olcu' ? [] : [card('5 yıl', percent(change5, true), tone(change5))])];
  const box = element('div', 'kartlar');
  box.append(...cards);
  $('endeks-ozet').replaceChildren(box);
}

function line(label, value, { name = false, className = '' } = {}) {
  const row = element('div', 'endeks-satir');
  const first = span('', label);
  first.title = label;
  first.translate = !name; // şirket adı çevrilmez
  row.append(first, span(className, value));
  return row;
}

function renderFacts(values) {
  const { facts, currency, kind, members } = view.page;
  const box = $('endeks-bilgi');
  if (!facts) {
    box.replaceChildren();
    return;
  }
  const base = facts.base_date && isoDay(facts.base_date) + (facts.base_value ? ` = ${formatPrice(facts.base_value, facts.base_value < 1000 ? 2 : 0)}` : '');
  const count = members.length || facts.size;
  const rows = [['Bileşen sayısı', count && String(count)],
    ['İlk 10 bileşenin payı', members.length > TOP && percent(topShare(values))], ['Hesaplayan', facts.provider], [kind === 'olcu' ? 'Ölçtüğü' : 'Ağırlık ölçüsü', facts.method],
    ...(kind === 'hisse' ? [['Temettü', facts.total_return ? 'Dahil (performans endeksi)' : 'Hariç (fiyat endeksi)']] : []),
    ['Gözden geçirme', facts.review], ['Başlangıç', base], ['Para birimi', kind === 'olcu' ? null : currency]];
  box.replaceChildren(element('strong', '', 'Genel bilgiler'),
    ...rows.filter(([, value]) => value).map(([label, value]) => line(label, value)),
    ...(facts.note ? [element('p', 'soluk-not', facts.note)] : []));
}

function renderSectors(values) {
  const { page } = view;
  const box = $('endeks-sektorler');
  if (page.kind !== 'hisse' || !page.members.length) {
    box.replaceChildren();
    return;
  }
  const known = Object.keys(values).length > 0;
  const rows = sectorShares(page.members, values);
  if (!known) rows.sort((a, b) => b[2] - a[2]);
  box.replaceChildren(element('strong', '', 'Sektör dağılımı'),
    ...rows.map(([name, share, count]) => line(name, known ? `${percent(share)} · ${count}` : String(count))),
    element('p', 'soluk-not', known ? 'Pay · hisse sayısı.' : 'Hisse sayısı.'));
}

function renderChanges() {
  const { changes } = view.page;
  $('endeks-degisiklikler').replaceChildren(...(changes.length ? [element('strong', '', 'Son giren ve çıkanlar'),
    ...changes.map(({ date, name, change }) => {
      const row = line(name, '', { name: true });
      row.lastChild.append(span(change === 'giris' ? 'yukari' : 'asagi', change === 'giris' ? 'Girdi' : 'Çıktı'), ` ${isoDay(date)}`);
      return row;
    })] : []));
}

/** Londra'da hisseler peni, birkaçı dolar ya da avroyla işlem görür: birim yazılmazsa fiyatlar karışır. */
function priceText(row, decimals) {
  const price = formatPrice(row.last, decimals);
  if (view.page.currency !== 'GBP' || isMissing(row.last)) return price;
  return `${price} ${{ GBP: 'p', USD: '$', EUR: '€' }[row.currency] ?? row.currency}`;
}

function weightCell(weight, largest) {
  const cell = element('td');
  if (isMissing(weight)) {
    cell.textContent = '–';
    return cell;
  }
  const bar = span('endeks-pay');
  const fill = element('i');
  fill.style.width = `${(100 * weight) / largest}%`;
  bar.append(fill);
  cell.append(bar, span('', withPercent(formatPrice(weight * 100, 2)))); // iki hane: küçük üyenin payı %0,0 görünmesin
  return cell;
}

function renderTable(values) {
  const { page, rows } = view;
  $('endeks-cerceve').hidden = page.members.length === 0;
  $('endeks-tablosu').classList.toggle('sepet', page.kind === 'sepet');
  for (const head of $('endeks-tablosu').querySelectorAll('th')) {
    if (head.dataset.sirala === sort.key) head.setAttribute('aria-sort', sort.descending ? 'descending' : 'ascending');
    else head.removeAttribute('aria-sort');
  }
  const largest = Math.max(...Object.values(values), 0);
  const lines = page.members.map((member) => ({ ...rows.get(member.symbol), ...member, weight: values[member.symbol] }));
  $('endeks-tablosu').tBodies[0].replaceChildren(...sortScanResults(lines, sort.key === 'last' ? 'comparable' : sort.key, sort.descending).map((row) => {
    const tr = element('tr');
    tr.dataset.sembol = row.symbol;
    tr.tabIndex = 0;
    tr.title = `${row.symbol} grafiğini aç`;
    const name = element('td', '', row.name);
    name.translate = page.kind !== 'hisse';
    name.title = row.name;
    const sector = element('td', '', row.sector);
    sector.title = row.sector ?? '';
    const decimals = page.kind === 'sepet' ? 4 : 2;
    tr.append(element('td', '', row.symbol), name, sector, weightCell(row.weight, largest),
      element('td', '', priceText(row, decimals)), element('td', tone(row['1g']), percent(row['1g'], true)),
      element('td', tone(row['1y']), percent(row['1y'], true)),
      element('td', '', row.market_value ? formatAmount(row.market_value, row.value_currency) : '–'));
    return tr;
  }));
}

function render() {
  const values = shownWeights();
  renderSummary();
  renderFacts(values);
  renderLastDay(view.page.kind === 'hisse' ? lastDay(view.page.members, view.rows, allLoaded() ? values : {}, view.own) : null);
  renderSectors(values);
  renderTable(values);
  const { page, weights, rows } = view;
  const note = $('endeks-kaynak');
  note.hidden = !page.members.length;
  note.classList.toggle('uyari-kutusu', Boolean(weights) && [null, 'tahmin'].includes(weights.kind));
  note.textContent = !page.members.length ? '' : weights ? sourceText(weights, Object.keys(values).length > 0) : 'Ağırlıklar yükleniyor…';
  const failed = page.members.filter(({ symbol }) => rows.get(symbol)?.error).length;
  const noPrice = view.own?.error ? 'Endeksin kendi fiyatı alınamadı' : '';
  const status = (text) => [text, noPrice].filter(Boolean).join(' · ');
  if (!page.members.length) {
    setBoxStatus('endeks-durum', status(page.kind === 'olcu' ? '' : 'Bu endeksin üye listesi programda yok; bileşenleri ve ağırlıkları gösterilemiyor.'), noPrice ? 'uyari' : 'tamam');
  } else if (!allLoaded()) {
    setBoxStatus('endeks-durum', `Fiyatlar yükleniyor… ${rows.size}/${page.members.length} hisse`, 'calisiyor');
  } else {
    setBoxStatus('endeks-durum', status(failed ? `${failed} hissenin verisi alınamadı` : ''), failed || noPrice ? 'uyari' : 'tamam');
  }
}

/** Fiyatlar 60'ar gelir; gelmeyen parça ötekileri durdurmaz. */
async function loadPrices(ready, wanted) {
  const { page, rows } = view;
  if (!(await ready)) return;
  const ask = (symbols) => fetchHeatmap(symbols)
    .catch((error) => symbols.map((symbol) => ({ symbol, error: `Veri alınamadı: ${error.message}` })));
  const [own] = await ask([page.index]);
  if (!wanted()) return;
  view.own = own;
  render();
  const symbols = page.members.map(({ symbol }) => symbol);
  for (let start = 0; start < symbols.length; start += CHUNK) {
    const part = await ask(symbols.slice(start, start + CHUNK));
    if (!wanted()) return;
    for (const row of part) rows.set(row.symbol, row);
    render();
  }
}

export async function loadIndexPage() {
  const symbol = state.symbol;
  const current = ++request;
  const wanted = () => current === request && state.tab === 'finansallar' && state.symbol === symbol;
  view = null;
  $('endeks-baslik').textContent = [state.bySymbol.get(symbol)?.name, symbol].filter(Boolean).join(' · ');
  for (const id of ['endeks-ozet', 'endeks-kaynak', 'endeks-bilgi', 'endeks-sektorler', 'endeks-degisiklikler']) $(id).replaceChildren();
  hideCharts();
  $('endeks-kaynak').hidden = true;
  $('endeks-cerceve').hidden = true;
  setBoxStatus('endeks-durum', 'Yükleniyor…', 'calisiyor');
  try {
    const page = await fetchIndexPage(symbol);
    if (!wanted()) return;
    view = { page, weights: null, rows: new Map(), own: null, change5: null };
  } catch (error) {
    if (wanted()) setBoxStatus('endeks-durum', `Endeks bilgileri alınamadı: ${error.message}`, 'hata');
    return;
  }
  if (view.page.future) $('endeks-baslik').textContent += ` · ${view.page.index}`; // vadelide dayanak endeksin üyeleri
  renderChanges();
  render();
  const weights = view.page.members.length
    ? fetchIndexWeights(symbol).catch(() => ({ kind: view?.page.facts?.method === 'Hisse fiyatı' ? null : 'tahmin', values: {} })).then((answer) => {
      if (!wanted()) return;
      view.weights = answer;
      render();
    }) : null;
  const ready = packReady(wanted, { onWait: (text) => setBoxStatus('endeks-durum', text, 'calisiyor') });
  await Promise.all([weights, loadPrices(ready, wanted), view.page.kind === 'olcu' ? null : loadCharts(symbol, ready, wanted)]);
}

async function loadCharts(symbol, ready, wanted) {
  showCharts(null);
  if (!(await ready)) return;
  const answer = await fetchIndexStats(symbol).then((stats) => ({ stats }), (error) => ({ error: error.message }));
  if (!wanted()) return;
  view.change5 = answer.stats?.change_5y;
  showCharts(answer);
  renderSummary();
}

export function setupIndexPage({ onOpenSymbol }) {
  openSymbol = onOpenSymbol;
  setupIndexOverview();
  const table = $('endeks-tablosu');
  for (const head of table.querySelectorAll('th')) {
    const button = element('button', '', head.textContent);
    button.type = 'button';
    button.addEventListener('click', () => {
      const key = head.dataset.sirala;
      sort = { key, descending: sort.key === key ? !sort.descending : !TEXT_COLUMNS.has(key) };
      if (view) renderTable(shownWeights());
    });
    head.replaceChildren(button);
  }
  const open = (event) => {
    const symbol = event.target.closest('tr[data-sembol]')?.dataset.sembol;
    if (symbol) openSymbol(symbol);
  };
  table.tBodies[0].addEventListener('click', open);
  table.tBodies[0].addEventListener('keydown', (event) => { if (event.key === 'Enter') open(event); });
}
