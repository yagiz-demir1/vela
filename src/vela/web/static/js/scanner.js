// Tarayıcı sayfası (G-101; ekran G-1992): seçilen koşullarla (G-065 formül dili, G-068) bir evrendeki bütün sembolleri
// tarar. Sonuç aynı yerde teknik ya da ucuzluk tablosu olarak görünür; satıra basınca o sembolün grafiği açılır.

import { fetchUniverses, runScan } from './api.js';
import { bindPageButton, showPage } from './pages.js';
import { isMissing, isoDay, percent, tone } from './format.js';
import { $, element, messageRow, setBoxStats, setBoxStatus, statBox } from './dom.js';
import { ownText } from './event-parts.js';
import { locale } from './i18n.js';
import { dayText } from './news-days.js';
import { commitFormula, conditionText, hasConditions, loadScanPresets, openScanPanel, setConditions, setupScanPresets } from './scan-presets.js';
import { setValuationSymbols, setupValuation } from './scan-valuation.js';
import { loadScanSectors, setupScanRequest } from './scan-request.js';
import { sortableTable } from './sort-table.js';
import { trackBar } from './track-bar.js';

const EXAMPLES = [ // hazır koşulun kimliği ve sayıları (vela.scan.presets)
  ['200 günlük ortalamanın üstünde', [['fiyat_sma_ustu', [200]]]],
  ['RSI 30\'un altında', [['rsi_alti', [14, 30]]]],
  ['Altın kesişim bugün', [['sma_kesisim_yukari', [50, 200]]]],
  ['Trendde ama geri çekilmiş', [['fiyat_sma_ustu', [200]], ['rsi_alti', [14, 40]]]],
  ['Hacim ortalamanın 2 katı', [['hacim_kat', [2, 20]]]],
  ['20 günün zirvesi', [['zirve', [20]]]],
];
const MAX_SCORE = 69; // G-603: puandaki koşul sayısı
const COLUMNS = ['symbol', 'name', 'close', 'degisim', 'rsi14', 'sma200_uzaklik', 'puan'];

const priceFormat = new Intl.NumberFormat(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 });

let openSymbol = () => {};
let universes = null; // evren listesinin sözü; okunamazsa yeniden denenir
let results = []; // son taramanın satırları
let lastDay = ''; // en yeni satırın günü
let marketDays = new Map(); // pazar → o pazarın en yeni günü; kendi pazarının gerisinde kalan satır işaretlenir
let sorting = null;
let request = 0; // geç gelen eski tarama yenisini ezmesin

function setStatus(text, kind) {
  setBoxStatus('tarama-durum', text, kind);
}

// Borsaların tatili farklıdır, kripto hafta sonu da işlem görür: gün, sembolün ekine göre ("THYAO.IS" → ".IS") karşılaştırılır.
const marketOf = (symbol) => /(?:\.[A-Z]+|-[A-Z]+|=[A-Z])$/.exec(symbol)?.[0] ?? '';

function setDays() {
  marketDays = new Map();
  for (const { symbol, date } of results) {
    const market = marketOf(symbol);
    if (date > (marketDays.get(market) ?? '')) marketDays.set(market, date);
  }
  lastDay = [...marketDays.values()].sort().at(-1) ?? '';
}

async function fillUniverses() {
  const select = $('tarama-evren');
  const lists = await fetchUniverses().catch(() => []);
  for (const universe of lists) {
    const option = element('option', '', `${universe.name} (${universe.count})`);
    option.value = universe.name;
    select.append(option);
  }
  if (lists.some((u) => u.name === 'BIST30')) select.value = 'BIST30';
  if (!lists.length) universes = null;
}

const loadUniverses = () => (universes ??= fillUniverses());

function resultRow(result) {
  const row = element('tr');
  row.dataset.sembol = result.symbol;
  row.title = `${result.symbol} grafiğini aç`;
  const name = ownText('td', 'ad-hucresi', result.name);
  if (result.date && result.date < lastDay) {
    const old = result.date < marketDays.get(marketOf(result.symbol));
    const day = element('small', `satir-gunu${old ? ' eski' : ''}`, isoDay(result.date));
    if (old) day.title = `Son verisi ${isoDay(result.date)} tarihinde: güncel değil.`;
    name.append(day);
  }
  const rsi = element('td');
  if (isMissing(result.rsi14)) rsi.textContent = '–';
  else rsi.append(trackBar(result.rsi14, String(Math.round(result.rsi14)), result.rsi14 <= 30 ? 'yukari' : result.rsi14 >= 70 ? 'asagi' : ''));
  const score = element('td', 'sag deger', isMissing(result.puan) ? '–' : String(Math.round(result.puan))); // G-603
  if (!isMissing(result.puan)) score.append(element('small', '', ` / ${MAX_SCORE}`));
  row.append(ownText('td', 'sembol-hucresi', result.symbol), name,
    element('td', 'sag deger', isMissing(result.close) ? '–' : priceFormat.format(result.close)),
    element('td', `sag ${tone(result.degisim)}`, percent(result.degisim, true)), rsi,
    element('td', `sag ${tone(result.sma200_uzaklik)}`, percent(result.sma200_uzaklik, true)), score);
  row.addEventListener('click', () => openChart(result.symbol));
  return row;
}

function renderRows() {
  const rows = sorting.sort(results).map(resultRow);
  $('tarama-sonuclari').tBodies[0].replaceChildren(...(rows.length ? rows : [messageRow('Son mumda sağlayan sembol yok.', COLUMNS.length)]));
}

function renderSummary(data) {
  const parts = [`/ ${data.total}`, data.universe, data.sector, lastDay && `${dayText(lastDay, { day: 'numeric', month: 'long' })} kapanışı`];
  $('tarama-ozet').replaceChildren(ownText('strong', '', String(data.count)), ...parts.filter(Boolean).map((part) => element('span', '', part)));
}

async function run() {
  commitFormula();
  const condition = $('tarama-kosulu').value.trim();
  if (!condition) {
    setStatus('Önce bir koşul seç ya da formül yaz.', 'hata');
    return;
  }
  const mine = ++request;
  $('tarama-baslat').disabled = true;
  await loadUniverses(); // sayfa yeni açıldıysa liste henüz gelmemiş olabilir
  if (mine !== request) return;
  const universe = $('tarama-evren').value;
  setStatus(`${universe} taranıyor… (ilk taramada eksik veriler indirilir)`, 'calisiyor');
  try {
    const data = await runScan(condition, universe, $('tarama-sektor').value);
    if (mine !== request) return;
    results = data.results;
    setDays();
    sorting.reset();
    renderSummary(data);
    renderRows();
    $('tarama-sonuc').hidden = false;
    $('tarama-gorunum').hidden = !results.length;
    setValuationSymbols(results);
    const failed = Object.keys(data.errors);
    setBoxStats('tarama-durum', failed.length ? [statBox('Veri/hesap hatası', failed.length, 'uyari'), ownText('span', '', failed.join(', '))] : [], 'tamam');
  } catch (error) {
    if (mine !== request) return;
    $('tarama-sonuc').hidden = true; // eski taramanın satırları hata satırının altında kalmasın (G-1204)
    results = [];
    renderRows();
    setValuationSymbols([]);
    setStatus(error.message, 'hata');
  } finally {
    if (mine === request) $('tarama-baslat').disabled = false;
  }
}

function clearError() {
  if ($('tarama-durum').dataset.durum === 'hata') setStatus('', 'bos');
}

function renderExamples() {
  $('tarama-ornekleri').replaceChildren(...EXAMPLES.map(([label, conditions]) => {
    const button = element('button', 'arsiv-dugme', label);
    button.type = 'button';
    button.title = conditionText(conditions);
    button.addEventListener('click', () => { if (setConditions(conditions)) run(); });
    return button;
  }));
}

function openChart(symbol) {
  showPage(null);
  openSymbol(symbol);
}

async function loadPage() {
  const ready = await loadScanPresets(); // G-520: kutucuklar evren listesinden önce gelir (sayfa hazır olduğunda geri yüklenmiş olsun)
  if (ready && !$('tarama-ornekleri').children.length) {
    renderExamples();
    if (!hasConditions()) openScanPanel('ornek'); // ilk açılışta seçilecek bir şey görünsün
  }
  await loadUniverses();
  await loadScanSectors();
}

export function setupScannerPage({ onOpenSymbol } = {}) {
  openSymbol = onOpenSymbol ?? (() => {});
  sorting = sortableTable($('tarama-sonuclari'), COLUMNS, { ascending: [0, 1], onChange: renderRows });
  bindPageButton('tarayici', loadPage);
  $('tarama-baslat').addEventListener('click', run);
  $('tarama-kosulu').addEventListener('input', clearError);
  $('tarama-kosulu').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') run();
  });
  setupScanPresets({ onConditionChange: clearError });
  setupScanRequest();
  setupValuation({ onOpenSymbol: openChart });
}
