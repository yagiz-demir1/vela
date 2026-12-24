// Faktör testi sekmesi (G-390, 11.12): bir listenin hisseleri finansal orana göre (F/K, PD/DD, ROE …) sıralanır;
// en iyi ve en kötü N hisse eşit ağırlıkla tutulur, dönem başında yeniden dengelenir (POST /api/strategy/factor).
// Sonuç: en iyi N, en kötü N, listenin eşit ağırlıklısı ve piyasa endeksi; dönemlerin kaçında en iyi N kazandı,
// son dengelemede seçilenler. Araştırma aracı: emir göndermez, pozisyon tutmaz.
// G-930 (22.12): sayfa üç sekme: Bugünkü sıralama | Teknik temel puanlama | Portföy testi. Öğenin görüneceği
// sekmeler HTML'de `data-faktor-gorunum`da yazar; liste, oran, yön ve N iki kenardaki sekmede ortaktır.

import { createChart, LineSeries } from '../vendor/lightweight-charts.standalone.production.mjs';
import { fetchFactorRatios, fetchUniverses, postFactorCurrent, postStrategyFactor } from './api.js';
import { decimal, formatVolume, isMissing, isoDay, percent, tone, withPercent } from './format.js';
import { $, card, element, setBoxStatus } from './dom.js';
import { fillScoreLists, setupScoreTab } from './factor-score.js';
import { t } from './i18n.js';
import { bindPageButton, showPage } from './pages.js';
import { getAssumptions, assumptionsLabel } from './assumptions.js';
import { chartTheme, fitCurve, themedChart } from './theme.js';

const SETTINGS_KEY = 'vela.faktor.ayarlar';
const TAB_KEY = 'vela.faktor.sekme';
const TABS = ['bugun', 'puan', 'portfoy'];
const LINES = [
  ['best', 'En iyi N', '#26a69a', 2],
  ['worst', 'En kötü N', '#ef5350', 1],
  ['all', 'Listenin eşit ağırlıklısı', '#8f8f8f', 1],
  ['index', 'Endeks', '#2962ff', 1],
];
const EVERY = { ay: 'aylık', ceyrek: 'çeyreklik', yil: 'yıllık' };

const state = { getCost: () => 10, loaded: false, ratios: [], chart: null, waitingChart: null };

const setTestStatus = (text, kind) => setBoxStatus('faktor-durum', text, kind);
const setCurrentStatus = (text, kind) => setBoxStatus('faktor-guncel-durum', text, kind);

function openTab(name) {
  document.querySelectorAll('#faktor-sekmeleri [data-faktor-sekme]').forEach((button) => {
    const open = button.dataset.faktorSekme === name;
    button.classList.toggle('secili', open);
    button.setAttribute('aria-pressed', String(open));
  });
  document.querySelectorAll('#faktor [data-faktor-gorunum]').forEach((item) => {
    item.hidden = !item.dataset.faktorGorunum.split(' ').includes(name);
  });
  hideTestOnlyRatios(name);
  try { localStorage.setItem(TAB_KEY, name); } catch { /* saklama kapalı */ }
  if (name === 'portfoy' && state.waitingChart) renderChart(state.waitingChart);
}

// G-948: 69 puan sadece portföy testinde seçilir; bugünkü puanın kendi sekmesi var. Seçiliyse ilk orana dönülür.
function hideTestOnlyRatios(tab) {
  for (const option of $('faktor-oran').options) {
    const only = Boolean(state.ratios.find((item) => item.key === option.value)?.only_test);
    option.hidden = option.disabled = tab === 'bugun' && only;
  }
  if ($('faktor-oran').selectedOptions[0]?.disabled) {
    $('faktor-oran').selectedIndex = 0;
    defaultDirection();
  }
}

function storedTab() {
  let name = null;
  try { name = localStorage.getItem(TAB_KEY); } catch { /* saklama kapalı */ }
  return TABS.includes(name) ? name : TABS[0];
}

function remember() {
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(readForm()));
  } catch { /* saklama kapalı */ }
}

function stored() {
  try {
    return JSON.parse(localStorage.getItem(SETTINGS_KEY) ?? 'null') ?? {};
  } catch {
    return {};
  }
}

function readForm() {
  return {
    universe: $('faktor-liste').value,
    factor: $('faktor-oran').value,
    direction: $('faktor-yon').value,
    n: Number($('faktor-n').value),
    every: $('faktor-siklik').value,
    start: $('faktor-baslangic').value || null,  // G-841: boşsa verinin başı
    end: $('faktor-bitis').value || null,  // boşsa final döneminden önceki son gün
  };
}

// Oran değişince yön oranın varsayılanına döner (F/K düşük iyi, ROE yüksek iyi).
function defaultDirection() {
  const ratio = state.ratios.find((item) => item.key === $('faktor-oran').value);
  if (ratio) $('faktor-yon').value = ratio.lower_better ? 'dusuk' : 'yuksek';
}

/** Sekme açılınca çağrılır: oranlar ve listeler bir kez yüklenir. */
export async function showFactorTab() {
  if (state.loaded) return;
  let universes;
  try {
    [state.ratios, universes] = await Promise.all([fetchFactorRatios(), fetchUniverses()]);
  } catch (problem) {
    for (const box of ['faktor-durum', 'faktor-guncel-durum', 'puan-durum']) {
      setBoxStatus(box, `Oranlar ya da listeler okunamadı: ${problem.message}`, 'hata');
    }
    return;
  }
  state.loaded = true;
  const saved = stored();
  $('faktor-oran').replaceChildren(...state.ratios.map((item) => new Option(item.title, item.key)));
  const lists = universes.filter((item) => item.count > 0 && item.name !== 'Emtia');
  $('faktor-liste').replaceChildren(...lists.map((item) => new Option(`${item.name} (${item.count})`, item.name)));
  fillScoreLists(lists);
  if (saved.factor) $('faktor-oran').value = saved.factor;
  if (saved.universe) $('faktor-liste').value = saved.universe;
  if (!$('faktor-liste').value && lists.length) $('faktor-liste').selectedIndex = 0;
  defaultDirection();
  if (saved.direction) $('faktor-yon').value = saved.direction;
  if (saved.n) $('faktor-n').value = saved.n;
  if (saved.every) $('faktor-siklik').value = saved.every;
  hideTestOnlyRatios(storedTab());
  if (saved.start) $('faktor-baslangic').value = saved.start;
  if (saved.end) $('faktor-bitis').value = saved.end;
}

// --- Sonuç ---------------------------------------------------------------------

function renderSummary(result) {
  const direction = result.direction === 'dusuk' ? 'düşük olan iyi' : 'yüksek olan iyi';
  $('faktor-baslik').textContent = `${result.title} · ${direction} · ${result.universe} · N=${result.n} · `
    + `${EVERY[result.every]} · Geliştirme dönemi ${isoDay(result.start)} – ${isoDay(result.end)} · `
    + `${['market', 'liquidity'].includes(result.assumptions?.costs) ? '' : `${result.cost_bps} bps · `}`
    + assumptionsLabel(result.assumptions);
  const { best, worst, all, periods } = result;
  const items = [
    card(`En iyi ${result.n}`, percent(best.metrics.total_return, true), tone(best.metrics.total_return)),
    card(`En kötü ${result.n}`, percent(worst.metrics.total_return, true), tone(worst.metrics.total_return)),
    card('Eşit ağırlıklı liste', percent(all.metrics.total_return, true), tone(all.metrics.total_return)),
    card('En iyi N kazandı', `${periods.best_wins} / ${periods.count} dönem`),
    card('Şans olasılığı', isMissing(periods.chance) ? '–' : percent(periods.chance)),
    card('Listeye yıllık fark', periods.edge ? percent(periods.edge.annual, true) : '–', tone(periods.edge?.annual)),
  ];
  $('faktor-ozet').replaceChildren(...items);
}

function renderTable(result) {
  const rows = LINES.filter(([key]) => result[key]).map(([key, label, color]) => {
    const part = result[key];
    const name = element('td', 'sol');
    const dot = element('span', 'portfoy-renk');
    dot.style.background = color;
    const text = key === 'index' ? `${label} (${part.symbol})` : label.replace('N', String(result.n));
    name.append(dot, document.createTextNode(text));
    const metrics = part.metrics;
    const tr = element('tr');
    tr.append(
      name,
      element('td', tone(metrics.total_return), percent(metrics.total_return, true)),
      element('td', tone(metrics.annual_return), percent(metrics.annual_return, true)),
      element('td', '', decimal(metrics.sharpe)),
      element('td', '', decimal(metrics.sortino)),
      element('td', '', percent(metrics.max_drawdown, true)),
      element('td', '', key === 'index' ? '–' : percent(part.turnover)),
    );
    return tr;
  });
  $('faktor-tablosu').tBodies[0].replaceChildren(...rows);
}

function renderLatest(result) {
  const { latest } = result;
  const format = (symbol) => {
    const value = latest.values[symbol];
    return isMissing(value) ? symbol : `${symbol} (${decimal(value)})`;
  };
  $('faktor-secilenler').replaceChildren(
    element('h3', 'portfoy-alt-baslik', `Son dengeleme (${isoDay(latest.day)})`),
    element('p', 'not', `En iyi: ${latest.best.map(format).join(', ')}`),
    element('p', 'not', `En kötü: ${latest.worst.map(format).join(', ')}`),
  );
}

function renderNotes(result) {
  const notes = [];
  if (result.survivorship) notes.push(element('p', 'uyari-kutusu', result.survivorship));
  const { periods } = result;
  if (!isMissing(periods.chance)) {
    notes.push(element('p', 'not', periods.chance < 0.05
      ? `En iyi ${result.n}, ${periods.count} dönemin ${periods.best_wins}'inde eşit ağırlıklı listeyi geçti; `
        + `yazı-turayla bu kadar uç sonuç olasılığı ${percent(periods.chance)}.`
      : `En iyi ${result.n}, ${periods.count} dönemin ${periods.best_wins}'inde eşit ağırlıklı listeyi geçti; `
        + `şansla ayırt edilemiyor (olasılık ${percent(periods.chance)}).`));
  }
  if (periods.edge) {
    const { annual, low, high } = periods.edge;
    const range = `${percent(low, true)} … ${percent(high, true)}`;
    notes.push(element('p', 'not', low <= 0 && high >= 0
      ? `Listenin eşit ağırlıklısına yıllık fark ${percent(annual, true)}; %95 aralık ${range}. Aralık sıfırı içeriyor: fark şans olabilir.`
      : `Listenin eşit ağırlıklısına yıllık fark ${percent(annual, true)}; %95 aralık ${range}. Aralık sıfırı içermiyor.`));
  } else notes.push(element('p', 'not', 'Listeye yıllık fark ve şans aralığı 5 yıldan kısa testte hesaplanmaz.'));
  const errors = Object.entries(result.errors ?? {});
  if (errors.length) notes.push(element('p', 'uyari-kutusu', `Ölçülemeyen semboller: ${errors.map(([key, text]) => `${key} (${text})`).join('; ')}`));
  const failed = Object.keys(result.failed ?? {});
  if (failed.length) notes.push(element('p', 'not', `Verisi yüklenemeyen: ${failed.join(', ')}`));
  notes.push(...result.notes.map((text) => element('p', 'not', text)));
  notes.push(element('p', 'not', `Final dönemi (${isoDay(result.cutoff)} ve sonrası) kullanılmadı. `
    + `Ekrandan yapılan geliştirme denemesi: ${result.trials ?? '?'}.`));
  $('faktor-notlar').replaceChildren(...notes);
}

function renderChart(result) {
  const container = $('faktor-grafigi');
  // Test sürerken başka sekmeye geçildiyse grafik 0 genişlikte çizilip döneme sığmazdı: sekme açılınca çizilir.
  const hidden = container.closest('[data-faktor-gorunum]').hidden;
  state.waitingChart = hidden ? result : null;
  if (hidden) return;
  container.hidden = false;
  if (state.chart) state.chart.remove();
  const panelTheme = () => chartTheme({ background: '--panel' });
  state.chart = themedChart(createChart(container, { autoSize: true, ...panelTheme() }), panelTheme);
  for (const [key, label, color, width] of [...LINES].reverse()) {
    if (!result[key]) continue;
    state.chart.addSeries(LineSeries, {
      color, lineWidth: width, title: t(label).replace('N', String(result.n)), priceLineVisible: false,
      lastValueVisible: key === 'best',
    }).setData(result[key].curve);
  }
  fitCurve(state.chart);
}

async function run() {
  if ($('faktor-test-et').disabled) return;
  if (!state.loaded) await showFactorTab();
  const form = readForm();
  if (!form.universe || !form.factor) {
    setTestStatus('Bir liste ve bir oran seç.', 'hata');
    return;
  }
  remember();
  $('faktor-test-et').disabled = true;
  setTestStatus('Faktör testi çalışıyor… (ilk seferde hisselerin fiyat ve finansal verisi indirilir; büyük listede birkaç dakika)', 'calisiyor');
  try {
    const result = await postStrategyFactor({ ...form, cost_bps: state.getCost(), assumptions: getAssumptions() });
    renderSummary(result);
    renderTable(result);
    renderLatest(result);
    renderNotes(result);
    renderChart(result);
    setTestStatus(`${result.symbols} hisse, ${result.rebalances} dengeleme test edildi.`, 'tamam');
  } catch (problem) {
    setTestStatus(`Faktör testi yapılamadı: ${problem.message}`, 'hata');
  } finally {
    $('faktor-test-et').disabled = false;
  }
}

// --- Bugünkü sıralama (G-850, 19.12: "güncel olana göre sonuç, geriye dönük olmasın") -----------------

// G-871 (19.12): oranın hesaplandığı kalemler (ör. PD/DD → piyasa değeri ve defter değeri). Başlık ayrı öğede
// durur ki çeviri sözlüğü birebir eşleşsin; tutarlar kısa yazılır (12,4 Mr), büyüme yüzde olarak.
function inputsCell(inputs) {
  const cell = element('td', 'sol faktor-girdiler');
  (inputs ?? []).forEach((input, index) => {
    if (index) cell.append(' · ');
    const value = input.key === 'kar_buyume' ? (isMissing(input.value) ? '–' : percent(input.value / 100))
      : formatVolume(input.value);
    const item = element('span', 'girdi');
    item.dataset.girdi = input.key;
    item.append(element('span', '', input.title), ': ', element('b', '', value));
    cell.append(item);
  });
  if (!(inputs ?? []).length) cell.textContent = '–';
  return cell;
}

/** Sıralanmayan hisseler, nedenine göre gruplu (G-1498). */
export function missingNodes(missing) {
  const reasons = new Map();
  for (const [symbol, reason] of Object.entries(missing)) reasons.set(reason, [...(reasons.get(reason) ?? []), symbol]);
  if (!reasons.size) return [];
  const list = element('ul', 'eksik-nedenleri');
  for (const [reason, symbols] of reasons) {
    const item = element('li');
    const names = element('span', 'eksik-hisseler', symbols.join(', '));
    names.translate = false;
    item.append(element('span', '', reason), ' ', names);
    list.append(item);
  }
  return [element('span', '', `Sıralanmayan ${Object.keys(missing).length} hisse:`), list];
}

function renderCurrent(result) {
  const best = new Set(result.best);
  const worst = new Set(result.worst);
  const direction = result.direction === 'dusuk' ? 'düşük olan iyi' : 'yüksek olan iyi';
  $('faktor-guncel-baslik').textContent = `${result.title} · ${direction} · ${result.universe} · `
    + `bugünkü sıralama (${isoDay(result.day)})`;
  const rows = result.rows.map((row) => {
    const group = best.has(row.symbol) ? `En iyi ${result.n}` : (worst.has(row.symbol) ? `En kötü ${result.n}` : '');
    const tr = element('tr');
    tr.dataset.sembol = row.symbol;
    tr.append(
      element('td', '', String(row.rank)),
      element('td', 'sol', row.group ? `${row.symbol} (Banka)` : row.symbol),
      element('td', '', result.unit === '%' ? withPercent(decimal(row.value)) : decimal(row.value)),
      element('td', '', decimal(row.close)),
      element('td', '', row.period ? isoDay(row.period) : '–'),
      inputsCell(row.inputs),
      element('td', best.has(row.symbol) ? 'yukari' : (worst.has(row.symbol) ? 'asagi' : ''), group),
    );
    return tr;
  });
  const empty = element('tr');
  const cell = element('td', 'soluk-not', 'Bu oran listedeki hiçbir hissede bugün yok.');
  cell.colSpan = 7;
  empty.append(cell);
  $('faktor-guncel-tablosu').tBodies[0].replaceChildren(...(rows.length ? rows : [empty]));
  $('faktor-guncel-eksik').replaceChildren(...missingNodes(result.missing ?? {}));
  $('faktor-guncel').hidden = false;
  $('faktor-guncel-bos').hidden = true;
  $('faktor-guncel-notlar').replaceChildren(...result.notes.map((text) => element('p', 'not', text)));
}

async function runCurrent() {
  if ($('faktor-guncel-et').disabled) return;
  if (!state.loaded) await showFactorTab();
  const form = readForm();
  if (!form.universe || !form.factor) {
    setCurrentStatus('Bir liste ve bir oran seç.', 'hata');
    return;
  }
  remember();
  $('faktor-guncel-et').disabled = true;
  setCurrentStatus('Bugünkü sıralama hesaplanıyor… (ilk seferde hisselerin verisi indirilir)', 'calisiyor');
  try {
    const result = await postFactorCurrent({ universe: form.universe, factor: form.factor,
      direction: form.direction, n: form.n });
    renderCurrent(result);
    const skipped = Object.keys(result.missing ?? {}).length;
    setCurrentStatus(`${result.rows.length} hisse bugünkü orana göre sıralandı.`
      + (skipped ? ` ${skipped} hisse sıralanamadı: nedeni tablonun altında.` : ''), 'tamam');
  } catch (problem) {
    setCurrentStatus(`Sıralama yapılamadı: ${problem.message}`, 'hata');
  } finally {
    $('faktor-guncel-et').disabled = false;
  }
}

// Maliyet ve varsayımlar hâlâ strateji panelinin "Test ayarları"ndan okunur (geçmiş testi için).
export function setupFactorTab({ getCost }) {
  bindPageButton('faktor', showFactorTab);
  document.querySelectorAll('#faktor-sekmeleri [data-faktor-sekme]').forEach((button) => {
    button.addEventListener('click', () => openTab(button.dataset.faktorSekme));
  });
  openTab(storedTab());
  setupScoreTab();
  $('faktor-geri').addEventListener('click', () => showPage(null));
  $('faktor-guncel-et').addEventListener('click', runCurrent);
  state.getCost = getCost;
  $('faktor-oran').addEventListener('change', defaultDirection);
  $('faktor-test-et').addEventListener('click', run);
}
