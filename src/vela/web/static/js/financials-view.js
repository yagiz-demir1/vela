// Finansallar sekmesi (G-090, G-091, G-092, G-102): özet kartları, grafikler ve tablolar. G-110'da app.js'den ayrıldı.

import { formatPrice } from './format.js';
import { formatAmount, formatRatio, tableUnit, formatInUnit } from './financials.js';
import { fetchFinancials, fetchFinancialPeers } from './api.js';
import { barChartSvg, missingNote } from './financial-charts.js';
import { state } from './state.js';
import { $, span } from './dom.js';

// --- Finansallar (G-090, G-091, G-092) -----------------------------------------

// Özet kartları (G-203: 4 grup): etiket, API'deki `stats` alanı, biçim (financials.js; G-089).
const SUMMARY_GROUPS = [
  ['Değerleme', [
    ['Piyasa değeri', 'market_cap', 'tutar'],
    ['F/K', 'pe', 'kat'],
    ['PD/DD', 'pb', 'kat'],
    ['FD/FAVÖK', 'ev_to_ebitda', 'kat'],
    ['Serbest nakit verimi', 'fcf_yield', 'yuzde'],
    ['Temettü verimi', 'dividend_yield', 'yuzde'],
  ]],
  ['Kârlılık', [
    ['Brüt kâr marjı', 'gross_margin', 'yuzde'],
    ['FAVÖK marjı', 'ebitda_margin', 'yuzde'],
    ['Esas faaliyet marjı', 'operating_margin', 'yuzde'],
    ['Net kâr marjı', 'net_margin', 'yuzde'],
    ['Özsermaye kârlılığı', 'roe', 'yuzde'],
  ]],
  ['Büyüme', [
    ['Hasılat büyümesi', 'revenue_growth', 'yuzde'],
    ['Net kâr büyümesi', 'net_income_growth', 'yuzde'],
  ]],
  ['Borçluluk', [
    ['Borç/özsermaye', 'debt_to_equity', 'kat'],
    ['Net borç/FAVÖK', 'net_debt_to_ebitda', 'kat'],
  ]],
];

/** Oranların hangi dönemden hesaplandığı (G-203). */
export function basisNote(basis, period) {
  const market = 'Piyasa değeri, F/K ve PD/DD kaynağın güncel değeridir; FD = piyasa değeri + borç − nakit.';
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

function renderFinancialSummary(data) {
  const stats = data.stats || {};
  $('finansal-ozet').replaceChildren(...SUMMARY_GROUPS.map(([title, cards]) => {
    const group = document.createElement('section');
    group.className = 'oran-grubu';
    const heading = document.createElement('h3');
    heading.textContent = title;
    const list = document.createElement('div');
    list.className = 'kartlar';
    list.append(...cards.map(([label, key, kind]) => {
      const value = kind === 'tutar' ? formatAmount(stats[key], data.currency) : formatRatio(stats[key], kind);
      const card = document.createElement('div');
      card.className = 'kart';
      card.dataset.oran = key;
      card.append(span('etiket', label), span('deger', value));
      return card;
    }));
    group.append(heading, list);
    return group;
  }));
  $('finansal-dayanak').textContent = basisNote(data.stats_basis, data.period);
}

// Tablo düğmesi → API alanı (G-092).
const TABLE_FIELDS = { gelir: 'income', bilanco: 'balance', nakit: 'cashflow' };

function cell(tag, text) {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
}

// G-900 "Ayrıntılı": seçili tablonun kaynakta dolu bütün kalemleri, varsayılan tablonun altında ayrı kapta.
let detailOpen = false;

function detailText(kind, value, unit) {
  if (kind === 'per_share') return formatPrice(value, 2);
  if (kind === 'shares') return value == null ? '–' : `${formatInUnit(value, 1e6)} mn`;
  return kind === 'rate' ? formatRatio(value, 'yuzde') : formatInUnit(value, unit.divisor);
}

function renderFinancialDetail(data, unit) {
  $('finansal-ayrintili').setAttribute('aria-pressed', String(detailOpen));
  $('finansal-ayrinti').hidden = !detailOpen;
  if (!detailOpen) return;
  const rows = data.detail?.[TABLE_FIELDS[state.financialTable]] ?? [];
  $('ayrinti-birim').textContent = unit.label;
  $('ayrinti-mesaj').hidden = rows.length > 0;
  $('ayrinti-tablo').hidden = rows.length === 0;
  const header = document.createElement('tr');
  header.append(cell('th', 'Kalem'), ...data.columns.map((column) => cell('th', column)));
  const thead = document.createElement('thead');
  thead.append(header);
  const tbody = document.createElement('tbody');
  tbody.append(...rows.map((row) => {
    const tr = document.createElement('tr');
    const name = cell('td', row.title);
    name.title = row.title; // uzun ad kesilirse
    tr.append(name, ...row.values.map((value) => cell('td', detailText(row.kind, value, unit))));
    return tr;
  }));
  $('ayrinti-tablo').replaceChildren(thead, tbody);
}

function renderFinancialTable(data) {
  for (const button of document.querySelectorAll('#finansal-secimi button[data-tablo]')) {
    button.setAttribute('aria-pressed', String(button.dataset.tablo === state.financialTable));
  }
  const rows = data[TABLE_FIELDS[state.financialTable]] || [];
  // Birim gelir tablosundan seçilir (varsa): üç tabloda aynı birim olsun; bilançonun büyük kalemleri
  // (ör. 1.250 milyar) trilyona yuvarlanıp ayrıntı kaybetmesin.
  const unit = tableUnit(data.income?.length ? data.income : rows, data.currency);
  $('finansal-birim').textContent = unit.label;

  const header = document.createElement('tr');
  header.append(cell('th', 'Kalem'), ...(data.columns || []).map((column) => cell('th', column)));
  const body = rows.map((row) => {
    const tr = document.createElement('tr');
    tr.dataset.kalem = row.key;
    tr.append(cell('td', row.title), ...(row.values || []).map((value) => cell('td',
      // Hisse başı kâr birimsiz, 2 ondalık; diğerleri tablonun biriminde.
      row.key === 'eps' ? formatPrice(value, 2) : formatInUnit(value, unit.divisor))));
    const growth = data.growth?.[row.key];
    if (!growth || TABLE_FIELDS[state.financialTable] !== 'income') return [tr];
    // G-203: hasılat ve net kârın altında bir yıl önceki döneme göre değişim (çeyreklikte geçen yılın aynı çeyreği).
    const change = document.createElement('tr');
    change.className = 'degisim-satiri';
    change.dataset.kalem = `${row.key}_growth`;
    change.append(cell('td', 'Yıllık değişim'), ...growth.map((value) => cell('td', formatRatio(value, 'yuzde'))));
    return [tr, change];
  }).flat();
  const thead = document.createElement('thead');
  thead.append(header);
  const tbody = document.createElement('tbody');
  tbody.append(...body);
  $('finansal-tablo').replaceChildren(thead, tbody);
  renderFinancialDetail(data, unit);
}

// Hasılat ve net kâr; serbest nakit akışı (G-102). Birim tablonunkiyle aynı.
function renderFinancialCharts(data) {
  const row = (rows, key) => (rows || []).find((item) => item.key === key)?.values ?? [];
  const categories = data.columns || [];
  const unit = tableUnit(data.income?.length ? data.income : data.cashflow || [], data.currency);
  const revenue = row(data.income, 'revenue');
  const netIncome = row(data.income, 'net_income');
  const freeCash = row(data.cashflow, 'free_cash_flow');
  $('hasilat-birim').textContent = unit.label;
  $('nakit-birim').textContent = unit.label;
  $('hasilat-grafigi').innerHTML = barChartSvg({
    categories, divisor: unit.divisor,
    series: [{ name: 'Hasılat', color: '#8f8f8f', values: revenue }, { name: 'Net kâr', color: '#26a69a', values: netIncome }],
  });
  $('hasilat-notu').textContent = missingNote(categories, revenue);
  $('nakit-grafigi').innerHTML = barChartSvg({
    categories, divisor: unit.divisor, valueLabels: true,
    signColors: { positive: '#26a69a', negative: '#ef5350' },
    series: [{ name: 'Serbest nakit akışı', values: freeCash }],
  });
  $('nakit-notu').textContent = missingNote(categories, freeCash);
}

// --- Benzer şirketlerle karşılaştırma (G-204) ---------------------------------------
// Düğmeyle indirilir (10'a yakın şirketin tablosu); aynı şirkette dönem değişince kendiliğinden yenilenir.

const PEER_COLUMNS = [
  ['Piyasa değeri', 'market_cap', 'tutar'],
  ['F/K', 'pe', 'kat'],
  ['PD/DD', 'pb', 'kat'],
  ['FD/FAVÖK', 'ev_to_ebitda', 'kat'],
  ['Net kâr marjı', 'net_margin', 'yuzde'],
  ['Özsermaye kârlılığı', 'roe', 'yuzde'],
  ['Hasılat büyümesi', 'revenue_growth', 'yuzde'],
  ['Borç/özsermaye', 'debt_to_equity', 'kat'],
];
const PEER_EXTRA_LIMIT = 5;
const peers = { symbol: null, extras: [], loaded: false };

const formatStat = (value, kind, currency) => (kind === 'tutar' ? formatAmount(value, currency) : formatRatio(value, kind));

function peerRow(row, extra) {
  const tr = document.createElement('tr');
  tr.dataset.sembol = row.symbol;
  if (row.selected) tr.className = 'secili';
  const name = document.createElement('td');
  const link = document.createElement('a');
  link.href = `#${row.symbol}/finansallar`;
  link.title = row.name;
  link.append(row.name, span('sembol', row.symbol));
  name.append(link);
  tr.append(name, ...PEER_COLUMNS.map(([, key, kind]) => cell('td', formatStat(row.stats[key], kind, row.currency))));
  const last = document.createElement('td');
  if (extra) {
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'kaldir';
    remove.title = 'Karşılaştırmadan çıkar';
    remove.textContent = '×';
    remove.addEventListener('click', () => {
      peers.extras = peers.extras.filter((item) => item !== row.symbol);
      loadPeers();
    });
    last.append(remove);
  }
  tr.append(last);
  return tr;
}

function renderPeers(data) {
  const header = document.createElement('tr');
  header.append(cell('th', 'Şirket'), ...PEER_COLUMNS.map(([label]) => cell('th', label)), cell('th', ''));
  const thead = document.createElement('thead');
  thead.append(header);
  const tbody = document.createElement('tbody');
  const rows = data.rows || [];
  tbody.append(...rows.map((row) => peerRow(row, peers.extras.includes(row.symbol))));
  const others = rows.filter((row) => !row.selected);
  if (others.length) {
    // Para birimleri karışıksa piyasa değerinin ortancası anlamsız: yazılmaz.
    const currencies = new Set(rows.map((row) => row.currency));
    const median = document.createElement('tr');
    median.dataset.sembol = 'ortanca';
    median.className = 'ortanca';
    median.append(cell('td', 'Benzerlerin ortancası'), ...PEER_COLUMNS.map(([, key, kind]) => cell('td',
      key === 'market_cap' && currencies.size > 1 ? '–' : formatStat(data.median?.[key], kind, rows[0]?.currency))),
    cell('td', ''));
    tbody.append(median);
  }
  $('karsilastirma-tablo').replaceChildren(thead, tbody);
  const notes = [];
  if (!others.length) notes.push('Bu sektörde listede başka şirket yok; "Sembol ekle" ile karşılaştırılacak şirket ekleyebilirsin.');
  if (data.failed?.length) notes.push(`Okunamayan: ${data.failed.map((item) => item.symbol).join(', ')}`);
  // Her not ayrı öğe: çeviri sözlüğü cümleleri tek tek tanır.
  $('karsilastirma-mesaj').replaceChildren(...notes.map((note) => span('not', note)));
}

async function loadPeers() {
  const symbol = state.symbol;
  const period = state.financialPeriod;
  peers.symbol = symbol;
  peers.loaded = true;
  $('karsilastirma-mesaj').textContent = 'Karşılaştırma yükleniyor…';
  $('karsilastir').disabled = true;
  try {
    const data = await fetchFinancialPeers(symbol, period, peers.extras);
    if (symbol !== state.symbol || period !== state.financialPeriod) return;
    renderPeers(data);
  } catch (error) {
    if (symbol !== state.symbol || period !== state.financialPeriod) return;
    $('karsilastirma-mesaj').textContent = 'Karşılaştırma alınamadı: ' + error.message;
  } finally {
    $('karsilastir').disabled = false;
  }
}

/** Sembol kutusundaki yazıyı karşılaştırmaya ekler; geçersizse nedeni yazılır. */
function addPeer() {
  const input = $('karsilastirma-ekle');
  const symbol = input.value.trim().toUpperCase();
  if (!symbol) return;
  const info = state.bySymbol.get(symbol);
  const message = $('karsilastirma-mesaj');
  if (!info) {
    message.textContent = `Bilinmeyen sembol: ${symbol}`;
    return;
  }
  if (info.asset_class !== 'hisse') {
    message.textContent = 'Sadece hisseler karşılaştırılır.';
    return;
  }
  if (symbol !== state.symbol && !peers.extras.includes(symbol)) {
    if (peers.extras.length >= PEER_EXTRA_LIMIT) {
      message.textContent = `En çok ${PEER_EXTRA_LIMIT} şirket eklenebilir.`;
      return;
    }
    peers.extras.push(symbol);
  }
  input.value = '';
  loadPeers();
}

/** Finansallar yüklenince: başka şirkete geçildiyse karşılaştırma sıfırlanır, aynı şirkette yenilenir. */
function resetPeers(data) {
  const section = $('finansal-karsilastirma');
  if (!section) return;
  const info = state.bySymbol.get(state.symbol);
  section.hidden = data?.available === false || !data;
  $('karsilastirma-sektor').textContent = info?.sector ? `Sektör: ${info.sector}` : '';
  if (peers.symbol !== state.symbol) {
    peers.symbol = state.symbol;
    peers.extras = [];
    peers.loaded = false;
  }
  if (section.hidden) return;
  if (peers.loaded) {
    loadPeers();
  } else {
    $('karsilastirma-tablo').replaceChildren();
    $('karsilastirma-mesaj').textContent = '';
  }
}

function showFinancialContent(visible) {
  for (const id of ['finansal-kontroller', 'finansal-ozet', 'finansal-dayanak', 'finansal-grafikler', 'finansal-tablo-konteyner']) {
    const el = $(id);
    if (el) el.hidden = !visible;
  }
  $('finansal-ayrinti').hidden = !(visible && detailOpen);
}

function updatePeriodButtons() {
  for (const button of document.querySelectorAll('#finansal-kontroller button[data-donem]')) {
    button.setAttribute('aria-pressed', String(button.dataset.donem === state.financialPeriod));
  }
  $('finansal-tum')?.setAttribute('aria-pressed', String(state.financialFull));
}


export async function loadFinancials() {
  const box = $('finansal-mesaj');
  const baslik = $('finansal-baslik');
  if (!box || !baslik) return;
  const symbol = state.symbol;
  const info = state.bySymbol.get(symbol);
  baslik.textContent = info ? `${info.name} · ${info.symbol}` : symbol;
  if (state.tab !== 'finansallar') return;
  const period = state.financialPeriod;
  const full = state.financialFull;
  showFinancialContent(false);
  if ($('finansal-karsilastirma')) $('finansal-karsilastirma').hidden = true;
  // Başka şirkete geçildiyse eski şirketin karşılaştırma satırları hemen silinir (cevabı beklemeden).
  if (peers.symbol !== symbol && $('karsilastirma-tablo')) $('karsilastirma-tablo').replaceChildren();
  $('finansal-kaynak').textContent = '';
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
    const parts = [info?.name || data.symbol, data.symbol, data.currency].filter(Boolean);
    baslik.textContent = parts.join(' · ');
    if (data.available === false) {
      box.textContent = data.message || 'Finansal veriler bu sembol için uygun değil.';
      resetPeers(data);
    } else {
      box.textContent = '';
      box.style.display = 'none';
      state.financialData = data;
      renderFinancialSummary(data);
      // 08.12: BIST tabloları İş Yatırım'dan (KAP'a gönderilen tablolar), diğerleri Yahoo'dan.
      // G-360: süresi geçmiş kayıt beklemeden gösterilir; yenisi arka planda indirilir (sonraki açılışta görünür).
      $('finansal-kaynak').textContent = !data.source ? ''
        : data.stale ? `Kaynak: ${data.source} · eski kayıt gösteriliyor, arka planda yenileniyor`
          : `Kaynak: ${data.source}`;
      renderFinancialCharts(data);
      renderFinancialTable(data);
      showFinancialContent(true);
      resetPeers(data);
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
  $('finansal-ayrintili').addEventListener('click', () => {
    detailOpen = !detailOpen;
    if (state.financialData) renderFinancialTable(state.financialData);
    if (detailOpen) $('finansal-ayrinti').scrollIntoView({ block: 'start' }); // düğme üstte, tablo ekranın altında
  });
  $('karsilastir')?.addEventListener('click', loadPeers);
  $('karsilastirma-ekle-dugme')?.addEventListener('click', addPeer);
  $('karsilastirma-ekle')?.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') addPeer();
  });
  for (const button of document.querySelectorAll('#finansal-secimi button[data-tablo]')) {
    button.addEventListener('click', () => {
      state.financialTable = button.dataset.tablo;
      if (state.financialData) renderFinancialTable(state.financialData);
    });
  }
}
