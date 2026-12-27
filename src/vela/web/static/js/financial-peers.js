// Finansallar: benzer şirketlerle karşılaştırma (G-204, G-1888). Düğmeyle açılır ve o zaman indirilir (10'a yakın
// şirketin tablosu); aynı şirkette dönem değişince kendiliğinden yenilenir. Başlığa basınca o orana göre sıralanır.

import { fetchFinancialPeers } from './api.js';
import { $, element, span, tipMark } from './dom.js';
import { REFRESH_WAITS, formatAmount, formatRatio } from './financials.js';
import { isMissing } from './format.js';
import { resolveSymbol } from './lists.js';
import { state } from './state.js';
import { attachSuggestions } from './symbol-suggest.js';

const PEER_COLUMNS = [
  ['Piyasa değeri', 'market_cap', 'tutar'],
  ['F/K', 'pe', 'kat'],
  ['PD/DD', 'pb', 'kat'],
  ['FD/FAVÖK', 'ev_to_ebitda', 'kat'],
  ['Net marj', 'net_margin', 'yuzde'],
  ['Özsermaye kârlılığı', 'roe', 'yuzde'],
  ['Hasılat büyümesi', 'revenue_growth', 'yuzde'],
  ['Borç/özsermaye', 'debt_to_equity', 'kat'],
];
const PEER_EXTRA_LIMIT = 5;
const peers = { symbol: null, extras: [], loaded: false, data: null, sort: 'market_cap', descending: true };
let peerSuggestions = null;

/** Ekranda yazan değer ve para birimi: dolar seçiliyse piyasa değeri son kurla dolardır (G-1886). */
function shownStat(row, key) {
  if (key !== 'market_cap' || !state.financialUsd || row.usd_market_cap == null) return [row.stats[key], row.currency];
  return [row.usd_market_cap, 'USD'];
}

const formatStat = (value, kind, currency) => (kind === 'tutar' ? formatAmount(value, currency) : formatRatio(value, kind));
/** Farklı paralardaki piyasa değerleri dolar karşılığıyla karşılaştırılır. */
const comparable = (row, key) => (key === 'market_cap' ? row.usd_market_cap ?? row.stats[key] : row.stats[key]);

/** Seçili başlığa göre sıra; değeri olmayan şirket hep sonda. */
export function sortPeers(rows, key, descending) {
  return [...rows].sort((a, b) => {
    const [x, y] = [comparable(a, key), comparable(b, key)];
    if (isMissing(x) || isMissing(y)) return isMissing(x) - isMissing(y);
    return descending ? y - x : x - y;
  });
}

export function median(values) {
  const sorted = values.filter((value) => !isMissing(value)).sort((a, b) => a - b);
  if (!sorted.length) return null;
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function peerRow(row, largest) {
  const tr = element('tr', row.selected ? 'secili' : '');
  tr.dataset.sembol = row.symbol;
  const name = element('td');
  const link = element('a', '', row.name);
  link.href = `#${row.symbol}/finansallar`;
  link.title = row.symbol;
  link.translate = false;
  const line = element('div', 'sirket');
  line.append(span('tur-noktasi'), link);
  if (peers.extras.includes(row.symbol)) {
    const remove = element('button', 'kaldir', '×');
    remove.type = 'button';
    remove.title = 'Karşılaştırmadan çıkar';
    remove.addEventListener('click', () => {
      peers.extras = peers.extras.filter((item) => item !== row.symbol);
      loadPeers();
    });
    line.append(remove);
  }
  name.append(line);
  tr.append(name, ...PEER_COLUMNS.map(([, key, kind]) => {
    const [value, currency] = shownStat(row, key);
    const td = element('td', '', formatStat(value, kind, currency));
    const size = comparable(row, key);
    if (key === peers.sort && !isMissing(size) && largest > 0) {
      const bar = element('i');
      bar.style.width = `${Math.max(2, (Math.abs(size) / largest) * 100)}%`;
      td.append(bar);
    }
    return td;
  }));
  return tr;
}

function headerCell([label, key]) {
  const th = element('th');
  const button = element('button');
  button.type = 'button';
  button.dataset.sirala = key;
  button.append(span('', label));
  if (key === peers.sort) {
    th.setAttribute('aria-sort', peers.descending ? 'descending' : 'ascending');
    button.append(span('ok', peers.descending ? '↓' : '↑'));
  }
  button.addEventListener('click', () => {
    peers.descending = key === peers.sort ? !peers.descending : true;
    peers.sort = key;
    renderPeers();
    $('karsilastirma-tablo').querySelector(`[data-sirala="${key}"]`).focus({ preventScroll: true });
  });
  th.append(button);
  return th;
}

/** Tabloyu eldeki veriyle çizer (sıra ya da para birimi değişince yeniden istenmez). */
export function renderPeers() {
  const { data } = peers;
  if (!data) return;
  const header = element('tr');
  header.append(element('th', '', 'Şirket'), ...PEER_COLUMNS.map(headerCell));
  const thead = element('thead');
  thead.append(header);
  const tbody = element('tbody');
  const rows = sortPeers(data.rows || [], peers.sort, peers.descending);
  const largest = Math.max(0, ...rows.map((row) => Math.abs(comparable(row, peers.sort) ?? 0)));
  tbody.append(...rows.map((row) => peerRow(row, largest)));
  const others = rows.filter((row) => !row.selected);
  if (others.length) {
    // Para birimleri karışıksa piyasa değerinin ortancası anlamsız: yazılmaz.
    const currencies = new Set(rows.map((row) => shownStat(row, 'market_cap')[1]));
    const values = others.map((row) => shownStat(row, 'market_cap')[0]);
    const line = element('tr', 'ortanca');
    line.dataset.sembol = 'ortanca';
    line.append(element('td', '', 'Benzerlerin ortancası'), ...PEER_COLUMNS.map(([, key, kind]) => element('td', '',
      key !== 'market_cap' ? formatStat(data.median?.[key], kind)
        : currencies.size > 1 ? '–' : formatAmount(median(values), [...currencies][0]))));
    tbody.append(line);
  }
  $('karsilastirma-tablo').replaceChildren(thead, tbody);
  const notes = [];
  if (!others.length) notes.push('Bu sektörde listede başka şirket yok; "Sembol ekle" ile karşılaştırılacak şirket ekleyebilirsin.');
  if (data.failed?.length) notes.push(`Okunamayan: ${data.failed.map((item) => item.symbol).join(', ')}`);
  if (rows.some((row) => row.stale)) notes.push('Bazı şirketlerin eski kaydı gösteriliyor, arka planda yenileniyor.');
  // Her not ayrı öğe: çeviri sözlüğü cümleleri tek tek tanır.
  $('karsilastirma-mesaj').replaceChildren(...notes.map((note) => span('not', note)));
}

function showPeerData(data) {
  peers.data = data;
  renderPeers();
}

/** Bölümü açar ya da kapatır (kayarak); açılınca karşılaştırma istenir. */
function openPeers(open) {
  peers.loaded = open;
  $('karsilastir').setAttribute('aria-expanded', String(open));
  $('karsilastirma-ekleme').hidden = !open;
  $('karsilastirma-kayan').classList.toggle('acik', open);
}

// G-1369: eski kaydı gösterilen şirket varsa tablo, yenileri indikçe sessizce yeniden okunur (yazı ve düğme değişmez).
let peerTimer = null;

function refreshPeers(attempt = 0) {
  clearTimeout(peerTimer);
  if (attempt >= REFRESH_WAITS.length) return;
  const { symbol, financialPeriod: period } = state;
  const extras = peers.extras.join();
  const same = () => state.tab === 'finansallar' && peers.loaded && peers.symbol === symbol && symbol === state.symbol
    && period === state.financialPeriod && extras === peers.extras.join();
  peerTimer = setTimeout(async () => {
    if (!same()) return;
    const data = await fetchFinancialPeers(symbol, period, peers.extras).catch(() => null);
    if (!same()) return;
    if (data) showPeerData(data);
    if (!data || data.rows?.some((row) => row.stale)) refreshPeers(attempt + 1);
  }, REFRESH_WAITS[attempt] * 1000);
}

async function loadPeers() {
  clearTimeout(peerTimer);
  const symbol = state.symbol;
  const period = state.financialPeriod;
  peers.symbol = symbol;
  peers.loaded = true;
  $('karsilastirma-mesaj').textContent = 'Karşılaştırma yükleniyor…';
  $('karsilastir').disabled = true;
  try {
    const data = await fetchFinancialPeers(symbol, period, peers.extras);
    if (symbol !== state.symbol || period !== state.financialPeriod) return;
    showPeerData(data);
    if (data.rows?.some((row) => row.stale)) refreshPeers();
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
  const text = input.value.trim();
  if (!text) return;
  const symbol = resolveSymbol(state.symbols, text) ?? text.toUpperCase();
  const info = state.bySymbol.get(symbol);
  const message = $('karsilastirma-mesaj');
  if (!info) {
    if (peerSuggestions?.show()) { // yarım yazı: hata yerine seçenekler (G-1635)
      message.textContent = '';
      input.focus();
    } else message.textContent = `Bilinmeyen sembol: ${symbol}`;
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
  peerSuggestions?.close();
  loadPeers();
}

/** Karşılaştırmaya eklenebilecek semboller: hisseler; seçili ve eklenmiş olanlar hariç. */
function peerCandidates() {
  return state.symbols.filter((item) => item.asset_class === 'hisse' && item.symbol !== state.symbol
    && !peers.extras.includes(item.symbol));
}

/** Yeni şirket ya da dönem yüklenirken bölüm gizlenir; başka şirkete geçildiyse eski satırlar hemen silinir. */
export function hidePeers() {
  $('finansal-karsilastirma').hidden = true;
  if (peers.symbol === state.symbol) return;
  peers.data = null;
  $('karsilastirma-tablo').replaceChildren();
}

/** Finansallar yüklenince: başka şirkete geçildiyse karşılaştırma sıfırlanır, aynı şirkette yenilenir. */
export function resetPeers(data) {
  const info = state.bySymbol.get(state.symbol);
  $('finansal-karsilastirma').hidden = data?.available === false || !data;
  $('karsilastirma-sektor').textContent = info?.sector ?? '';
  if (peers.symbol !== state.symbol) {
    Object.assign(peers, { symbol: state.symbol, extras: [], data: null });
    openPeers(false);
  }
  if ($('finansal-karsilastirma').hidden) return;
  if (peers.loaded) loadPeers();
  else $('karsilastirma-mesaj').textContent = '';
}

export function setupPeers() {
  $('karsilastirma-soru').replaceChildren(tipMark(...['Aynı pazar ve sektördeki hisseler. Başlığa basınca o orana göre sıralanır; alttaki çizgi değerin büyüklüğüdür.',
    'Bilgi içindir, yatırım tavsiyesi değildir.'].map((text) => span('', text))));
  $('karsilastir').addEventListener('click', () => {
    openPeers(!peers.loaded);
    if (peers.loaded) loadPeers();
  });
  const box = $('karsilastirma-ekle');
  // Enter dinleyicisinden önce bağlanır: okla seçilen seçenek önceliklidir
  peerSuggestions = attachSuggestions(box, $('karsilastirma-oneriler'), peerCandidates, (symbol) => {
    box.value = symbol;
    addPeer();
  });
  box.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') addPeer();
  });
}
