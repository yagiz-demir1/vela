// Tarayıcı sayfası (G-101): formül koşuluyla bir evrendeki bütün sembolleri tarar (G-065 formül dili, G-068).
// Satıra tıklayınca o sembolün grafiği açılır.

import { fetchUniverses, runScan } from './api.js';
import { bindPageButton, showPage } from './pages.js';
import { isMissing, percent, tone } from './format.js';
import { $, element, setBoxStatus } from './dom.js';
import { locale } from './i18n.js';
import { loadScanPresets, setupScanPresets } from './scan-presets.js';
import { setValuationSymbols, setupValuation } from './scan-valuation.js';
import { loadScanSectors, setupScanNatural } from './scan-natural.js';
import { SCAN_COLUMNS, sortScanResults } from './scan-sort.js';

const EXAMPLES = [
  ['200 günlük ortalamanın üstünde', 'close > sma(close, 200)'],
  ['RSI 30\'un altında', 'rsi(close, 14) < 30'],
  ['Altın kesişim bugün', 'crosses_above(sma(close, 50), sma(close, 200))'],
  ['Trendde ama geri çekilmiş', 'close > sma(close, 200) and rsi(close, 14) < 40'],
  ['Hacim ortalamanın 2 katı', 'volume > 2 * sma(volume, 20)'],
  ['20 günün zirvesi', 'close >= highest(high, 20)'],
];

const priceFormat = new Intl.NumberFormat(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const decimalFormat = new Intl.NumberFormat(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const dateFormat = new Intl.DateTimeFormat(locale(), { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'UTC' });


let openSymbol = () => {};
let universesLoaded = false;
let shown = null; // son tarama yanıtı (sütuna göre yeniden sıralamak için)
let sorted = { key: null, descending: false };

function setStatus(text, kind) {
  setBoxStatus('tarama-durum', text, kind);
}

async function loadUniverses() {
  if (universesLoaded) return;
  const select = $('tarama-evren');
  const universes = await fetchUniverses().catch(() => []);
  for (const universe of universes) {
    const option = element('option', '', `${universe.name} (${universe.count})`);
    option.value = universe.name;
    select.append(option);
  }
  if (universes.some((u) => u.name === 'BIST30')) select.value = 'BIST30';
  universesLoaded = universes.length > 0;
}

/** Başlığa tıklanınca o sütuna göre sıralar; aynı başlığa ikinci tıklama yönü çevirir (G-1173). */
function sortBy(key) {
  if (!shown?.results.length) return;
  sorted = { key, descending: sorted.key === key ? !sorted.descending : !['symbol', 'name'].includes(key) };
  const results = sortScanResults(shown.results, key, sorted.descending);
  renderResults({ ...shown, results }, false);  // ucuzluk analizi aynı sembollerle sürer: sıralama onu sıfırlamaz
}

function markSorted() {
  $('tarama-sonuclari').querySelectorAll('thead th').forEach((head, index) => {
    const active = SCAN_COLUMNS[index] === sorted.key;
    if (active) head.setAttribute('aria-sort', sorted.descending ? 'descending' : 'ascending');
    else head.removeAttribute('aria-sort');
  });
}

function renderResults(data, fresh = true) {
  if (fresh) [shown, sorted] = [data, { key: null, descending: false }];
  markSorted();
  const body = $('tarama-sonuclari').querySelector('tbody');
  const rows = data.results.map((result) => {
    const row = element('tr');
    row.dataset.sembol = result.symbol;
    row.title = `${result.symbol} grafiğini aç`;
    row.append(
      element('td', 'sembol-hucresi', result.symbol),
      element('td', 'ad-hucresi', result.name),
      element('td', '', result.date ? dateFormat.format(new Date(`${result.date}T00:00:00Z`)) : '–'),
      element('td', '', isMissing(result.close) ? '–' : priceFormat.format(result.close)),
      element('td', tone(result.degisim), percent(result.degisim, true)),
      element('td', '', isMissing(result.rsi14) ? '–' : decimalFormat.format(result.rsi14)),
      element('td', tone(result.sma200_uzaklik), percent(result.sma200_uzaklik, true)),
      element('td', '', isMissing(result.puan) ? '–' : String(Math.round(result.puan))), // G-603
    );
    row.addEventListener('click', () => {
      showPage(null);
      openSymbol(result.symbol);
    });
    return row;
  });
  if (rows.length === 0) {
    const row = element('tr');
    const cell = element('td', 'soluk-not', 'Koşulu sağlayan sembol yok.');
    cell.colSpan = 8;
    row.append(cell);
    rows.push(row);
  }
  body.replaceChildren(...rows);
}

async function run() {
  const condition = $('tarama-kosulu').value.trim();
  if (!condition) {
    setStatus('Önce bir koşul yaz (ör. close > sma(close, 200)).', 'hata');
    return;
  }
  const universe = $('tarama-evren').value;
  const sector = $('tarama-sektor').value;
  const button = $('tarama-baslat');
  button.disabled = true;
  setStatus(`${universe} taranıyor… (ilk taramada eksik veriler indirilir)`, 'calisiyor');
  try {
    const data = await runScan(condition, universe, sector);
    renderResults(data);
    setValuationSymbols(data.results);
    const failed = Object.keys(data.errors).length;
    const note = failed ? ` · ${failed} sembolde veri ya da hesap hatası (${Object.keys(data.errors).join(', ')})` : '';
    const where = data.sector ? `${data.universe} · ${data.sector}` : data.universe;
    setStatus(`${where}: koşulu son mumda sağlayan ${data.count} / ${data.total} sembol${note}`, 'tamam');
  } catch (error) {
    $('tarama-sonuclari').querySelector('tbody').replaceChildren(); // eski taramanın satırları hata satırının altında kalmasın (G-1204)
    setValuationSymbols([]);
    setStatus(error.message, 'hata');
  } finally {
    button.disabled = false;
  }
}

function clearError() {
  if ($('tarama-durum').dataset.durum === 'hata') setStatus('', 'bos');
}

function renderExamples() {
  const box = $('tarama-ornekleri');
  for (const [label, formula] of EXAMPLES) {
    const button = element('button', 'ornek', label);
    button.type = 'button';
    button.dataset.formul = formula;
    button.title = formula;
    button.addEventListener('click', () => {
      $('tarama-kosulu').value = formula;
      $('tarama-kosulu').focus();
      clearError(); // önceki "önce bir koşul yaz" uyarısı yeni koşulla kalmasın
    });
    box.append(button);
  }
}

export function setupScannerPage({ onOpenSymbol } = {}) {
  $('tarama-sonuclari').querySelectorAll('thead th').forEach((head, index) => {
    head.classList.add('siralanir');
    head.tabIndex = 0;
    head.addEventListener('click', () => sortBy(SCAN_COLUMNS[index]));
    head.addEventListener('keydown', (event) => { if (event.key === 'Enter') sortBy(SCAN_COLUMNS[index]); });
  });
  openSymbol = onOpenSymbol ?? (() => {});
  // G-520: kutucuklar evren listesinden önce gelir (sayfa hazır olduğunda geri yüklenmiş olsun)
  bindPageButton('tarayici', () => loadScanPresets().then(loadUniverses).then(loadScanSectors));
  $('tarama-geri').addEventListener('click', () => showPage(null));
  $('tarama-baslat').addEventListener('click', run);
  $('tarama-kosulu').addEventListener('input', clearError);
  $('tarama-kosulu').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') run();
  });
  renderExamples();
  setupScanPresets({ onConditionChange: clearError });
  setupScanNatural();
  setupValuation({ onOpenSymbol: (symbol) => { showPage(null); openSymbol(symbol); } });
}
