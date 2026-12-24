// Strateji karması, Strateji atölyesinin sayfası (07.12, istek; 10.12'ye kadar adı "Portföy"; G-1430: grafikten taşındı): birden çok strateji aynı hesapta, ortak sermayeyle test edilir
// (POST /api/strategy/portfolio). Her satır bir strateji: kod (editör, hazır ya da kayıtlı), nerede çalışacağı
// (bir liste ya da grafikteki sembol) ve isteğe bağlı sermaye payı. Sonuç: hesabın özeti, her stratejinin tek başına
// sonucu, stratejilerin günlük getiri korelasyonu (birbirine çok benzeyenler) ve sermaye eğrileri.

import { createChart, LineSeries } from '../vendor/lightweight-charts.standalone.production.mjs';
import {
  fetchSavedStrategies, fetchSavedStrategy, fetchStrategyTemplates, fetchUniverses, postStrategyPortfolio,
} from './api.js';
import { decimal, isMissing, isoDay, percent, tone } from './format.js';
import { $, card, element, statRow, setBoxStatus, resultNote } from './dom.js';
import { t } from './i18n.js'; // G-160: grafik (tuval) seri adları
import { getAssumptions, assumptionsLabel } from './assumptions.js';
import { getRisk, riskLabel, ordersRow } from './risk.js';
import { profitFactorText } from './trade-measures.js';
import { chartTheme, themedChart } from './theme.js';
import { bindPageButton, showPage } from './pages.js';

const ROWS_KEY = 'vela.portfoy.kollar';
const MAX_SLEEVES = 8;
const PORTFOLIO_COLOR = '#2962ff';
const BENCHMARK_COLOR = '#8f8f8f';
const SLEEVE_COLORS = ['#26a69a', '#ff9800', '#ab47bc', '#ef5350', '#26c6da', '#d4e157', '#8d6e63', '#ec407a'];
const SYMBOL_TARGET = 'sembol:';

const state = {
  getCode: () => '', getSymbol: () => '',
  loaded: false, running: false, templates: [], saved: [], universes: [], chart: null, result: null,
};

function setStatus(text, kind) {
  setBoxStatus('portfoy-durum', text, kind);
}

// --- Satırlar ------------------------------------------------------------------

function storedRows() {
  try {
    const rows = JSON.parse(localStorage.getItem(ROWS_KEY) ?? 'null');
    return Array.isArray(rows) && rows.length ? rows : null;
  } catch {
    return null;
  }
}

function rememberRows() {
  try {
    localStorage.setItem(ROWS_KEY, JSON.stringify(readRows()));
  } catch { /* saklama kapalı: seçim bu oturumda kalır */ }
}

function strategySelect(value) {
  const select = element('select', 'kucuk-kontrol portfoy-strateji');
  select.setAttribute('aria-label', 'Strateji');
  select.append(new Option('Editördeki kod', 'editor'));
  const templates = element('optgroup');
  templates.label = 'Hazır stratejiler';
  templates.append(...state.templates.map((item) => new Option(item.title, `hazir:${item.key}`)));
  select.append(templates);
  if (state.saved.length) {
    const saved = element('optgroup');
    saved.label = 'Kayıtlı stratejilerim';
    saved.append(...state.saved.map((item) => new Option(item.name, `kayitli:${item.file}`)));
    select.append(saved);
  }
  select.value = value;
  if (select.value !== value) select.value = 'editor';
  return select;
}

function targetSelect(value) {
  const select = element('select', 'kucuk-kontrol portfoy-hedef');
  select.setAttribute('aria-label', 'Nerede çalışacak');
  const symbol = state.getSymbol();
  if (symbol) select.append(new Option(`Grafikteki sembol (${symbol})`, `${SYMBOL_TARGET}${symbol}`));
  if (value?.startsWith(SYMBOL_TARGET) && value !== `${SYMBOL_TARGET}${symbol}`) {
    select.append(new Option(value.slice(SYMBOL_TARGET.length), value));
  }
  const lists = element('optgroup');
  lists.label = 'Listeler';
  lists.append(...state.universes.filter((item) => item.count > 0)
    .map((item) => new Option(`${item.name} (${item.count})`, item.name)));
  select.append(lists);
  select.value = value ?? '';
  if (!select.value && select.options.length) select.selectedIndex = 0;
  return select;
}

function addRow(row = {}) {
  const box = $('portfoy-kollar');
  if (box.children.length >= MAX_SLEEVES) return;
  const line = element('div', 'portfoy-kol');
  const weight = element('input', 'kucuk-kontrol sayi portfoy-pay');
  weight.type = 'number';
  weight.min = '1';
  weight.max = '100';
  weight.step = '1';
  weight.placeholder = 'eşit';
  weight.title = 'Sermaye payı (%). Hepsi boşsa eşit bölünür; doluysa oranlanır.';
  weight.setAttribute('aria-label', 'Sermaye payı');
  weight.value = row.weight ?? '';
  const remove = element('button', 'dugme kucuk-dugme portfoy-sil', '×');
  remove.type = 'button';
  remove.title = 'Bu stratejiyi çıkar';
  remove.addEventListener('click', () => {
    line.remove();
    rememberRows();
  });
  line.append(strategySelect(row.strategy ?? 'editor'), targetSelect(row.target), weight, remove);
  line.addEventListener('change', rememberRows);
  box.append(line);
}

function readRows() {
  return [...$('portfoy-kollar').querySelectorAll('.portfoy-kol')].map((line) => ({
    strategy: line.querySelector('.portfoy-strateji').value,
    target: line.querySelector('.portfoy-hedef').value,
    weight: line.querySelector('.portfoy-pay').value,
  }));
}

/** Sayfa açılınca çağrılır: stratejiler ve listeler bir kez yüklenir. */
export async function showPortfolioTab() {
  if (state.loaded) return;
  try {
    [state.templates, state.saved, state.universes] = await Promise.all([
      fetchStrategyTemplates(), fetchSavedStrategies(), fetchUniverses()]);
  } catch (problem) {
    setStatus(`Stratejiler ya da listeler okunamadı: ${problem.message}`, 'hata');
    return;
  }
  state.loaded = true;
  const firstList = state.universes.find((item) => item.count > 0)?.name ?? '';
  const rows = storedRows() ?? [
    { strategy: 'editor', target: firstList },
    { strategy: state.templates[0] ? `hazir:${state.templates[0].key}` : 'editor', target: firstList },
  ];
  $('portfoy-kollar').replaceChildren();
  for (const row of rows) addRow(row);
}

async function codeFor(value) {
  if (value === 'editor') return state.getCode();
  if (value.startsWith('hazir:')) return state.templates.find((item) => `hazir:${item.key}` === value).code;
  return (await fetchSavedStrategy(value.slice('kayitli:'.length))).code;
}

// --- Sonuç ---------------------------------------------------------------------

function renderSummary(result) {
  const { portfolio, benchmark, diversification } = result;
  $('portfoy-baslik').textContent = `${result.sleeves.length} strateji · Geliştirme dönemi ${isoDay(result.start)} – `
    + `${isoDay(result.end)} · ${['market', 'liquidity'].includes(result.assumptions?.costs) ? '' : `${result.cost_bps} bps · `}`
    + `${assumptionsLabel(result.assumptions)} · günlük` + (result.risk ? ` · ${riskLabel(result.risk.settings)}` : '');
  const items = [
    card('Karma getirisi', percent(portfolio.total_return, true), tone(portfolio.total_return)),
    card('Karma Sharpe', decimal(portfolio.sharpe)),
    card('Karma Sortino', decimal(portfolio.sortino)), // G-1460
    card('Karma kâr faktörü', profitFactorText(portfolio.profit_factor, portfolio.hit_rate)),
    card('Karma düşüşü', percent(portfolio.max_drawdown, true), tone(portfolio.max_drawdown)),
    card('Al-tut (aynı listeler)', percent(benchmark.total_return, true), tone(benchmark.total_return)),
    card('Ort. strateji Sharpe', decimal(diversification.average_sharpe)),
    card('En kötü strateji düşüşü', percent(diversification.worst_drawdown, true), tone(diversification.worst_drawdown)),
  ];
  $('portfoy-ozet').replaceChildren(...items);
  if (result.orders) $('portfoy-ozet').append(ordersRow(result.orders)); // G-1450: emirli stratejilerin toplamı
  if (!isMissing(portfolio.real_total_return)) {
    $('portfoy-ozet').append(statRow([
      ['Reel karma', percent(portfolio.real_total_return, true), tone(portfolio.real_total_return)],
      ['Reel al-tut', percent(benchmark.real_total_return, true), tone(benchmark.real_total_return)],
    ]));
  }
}

function renderNotes(result) {
  const notes = [];
  if (result.lookahead) {
    notes.push(element('p', 'uyari-kutusu ciddi', 'Uyarı: en az bir strateji gelecekteki veriye bakıyor; sonuçlar geçersizdir.'));
  }
  for (const pair of result.similar.filter((item) => item.level === 'yuksek')) {
    notes.push(element('p', 'uyari-kutusu', `Çok benzer: ${result.sleeves[pair.a].name} ve ${result.sleeves[pair.b].name} `
      + `(korelasyon ${decimal(pair.correlation)}). Aynı günlerde birlikte kazanıp kaybediyorlar.`));
  }
  const diversification = result.diversification;
  if (!isMissing(diversification.average_sharpe) && !isMissing(result.portfolio.sharpe)) {
    const better = result.portfolio.sharpe > diversification.average_sharpe;
    notes.push(element('p', 'not', better
      ? `Birlikte daha iyi: karmanın Sharpe'ı (${decimal(result.portfolio.sharpe)}) stratejilerin ortalamasından `
        + `(${decimal(diversification.average_sharpe)}) yüksek; farklı günlerde kazanıp kaybetmeleri riski dağıtıyor.`
      : `Birlikte belirgin bir kazanç yok: karmanın Sharpe'ı (${decimal(result.portfolio.sharpe)}) stratejilerin `
        + `ortalamasından (${decimal(diversification.average_sharpe)}) yüksek değil.`));
  }
  const errors = Object.entries(result.errors ?? {});
  if (errors.length) notes.push(element('p', 'uyari-kutusu', `Hata veren semboller: ${errors.map(([key, text]) => `${key} (${text})`).join('; ')}`));
  const failed = Object.entries(result.failed ?? {});
  if (failed.length) notes.push(element('p', 'not', `Verisi yüklenemeyen: ${failed.map(([symbol]) => symbol).join(', ')}`));
  // G-360: hayatta kalma uyarısı (bugünkü üyeler geçmişe uygulandı) belirgin kutuda.
  if (result.survivorship) notes.push(element('p', 'uyari-kutusu hayatta-kalma', result.survivorship));
  for (const text of result.notes) if (text !== result.survivorship) notes.push(resultNote(text));
  notes.push(element('p', 'not', `Korelasyon nedensellik değildir. Final dönemi (${isoDay(result.cutoff)} ve sonrası) `
    + `kullanılmadı. Ekrandan yapılan geliştirme denemesi: ${result.trials ?? '?'}.`));
  $('portfoy-notlar').replaceChildren(...notes);
}

function renderTable(result) {
  const rows = result.sleeves.map((sleeve, index) => {
    const tr = element('tr');
    const name = element('td', 'sol');
    const dot = element('span', 'portfoy-renk');
    dot.style.background = SLEEVE_COLORS[index % SLEEVE_COLORS.length];
    name.append(dot, document.createTextNode(sleeve.name));
    name.title = sleeve.name; // dar pencerede kısalır
    const metrics = sleeve.metrics;
    tr.append(
      name,
      element('td', 'sol', sleeve.symbols > 1 ? `${sleeve.target} (${sleeve.symbols})` : sleeve.target),
      element('td', '', percent(sleeve.weight)),
      element('td', tone(metrics.total_return), percent(metrics.total_return, true)),
      element('td', tone(sleeve.benchmark.total_return), percent(sleeve.benchmark.total_return, true)),
      element('td', '', decimal(metrics.sharpe)),
      element('td', '', decimal(metrics.sortino)),
      element('td', '', profitFactorText(metrics.profit_factor, metrics.hit_rate)),
      element('td', '', percent(metrics.max_drawdown, true)),
      element('td', '', String(metrics.trades)),
    );
    return tr;
  });
  const total = element('tr', 'portfoy-toplam');
  total.append(
    element('td', 'sol', 'Hepsi birlikte'), element('td', 'sol', 'aynı hesap'), element('td', '', percent(1)),
    element('td', tone(result.portfolio.total_return), percent(result.portfolio.total_return, true)),
    element('td', tone(result.benchmark.total_return), percent(result.benchmark.total_return, true)),
    element('td', '', decimal(result.portfolio.sharpe)),
    element('td', '', decimal(result.portfolio.sortino)),
    element('td', '', profitFactorText(result.portfolio.profit_factor, result.portfolio.hit_rate)),
    element('td', '', percent(result.portfolio.max_drawdown, true)),
    element('td', '', String(result.portfolio.trades)),
  );
  $('portfoy-tablosu').tBodies[0].replaceChildren(...rows, total);
}

function correlationColor(value) {
  // Yüksek pozitif (birlikte hareket) kırmızımsı, negatif (birbirini dengeleyen) yeşilimsi.
  if (isMissing(value)) return '';
  const strength = Math.min(1, Math.abs(value)) * 0.55;
  return value >= 0 ? `rgba(239, 83, 80, ${strength})` : `rgba(38, 166, 154, ${strength})`;
}

function renderCorrelation(result) {
  const { names, matrix } = result.correlation;
  const head = element('tr');
  head.append(element('th', '', ''), ...names.map((name, index) => element('th', '', `${index + 1}`)));
  const thead = element('thead');
  thead.append(head);
  const tbody = element('tbody');
  names.forEach((name, i) => {
    const tr = element('tr');
    tr.append(element('td', 'sol', `${i + 1}. ${name}`));
    matrix[i].forEach((value, j) => {
      const cell = element('td', 'portfoy-korelasyon-hucre', i === j ? '–' : decimal(value));
      if (i !== j) {
        cell.style.background = correlationColor(value);
        cell.title = isMissing(value) ? 'Hesaplanamadı (strateji hiç işlem yapmadı ya da ortak gün az)'
          : `${names[i]} – ${names[j]}: ${decimal(value)}`;
      }
      tr.append(cell);
    });
    tbody.append(tr);
  });
  $('portfoy-korelasyon').replaceChildren(thead, tbody);
  $('portfoy-korelasyon').hidden = false;
  $('portfoy-korelasyon-baslik').hidden = false;
}

function renderChart(result) {
  const container = $('portfoy-grafigi');
  container.hidden = false;
  if (state.chart) state.chart.remove();
  const panelTheme = () => chartTheme({ background: '--panel' }); // 10.12: renkler temadan
  state.chart = themedChart(createChart(container, { autoSize: true, ...panelTheme() }), panelTheme);
  result.curves.sleeves.forEach((points, index) => {
    state.chart.addSeries(LineSeries, {
      color: SLEEVE_COLORS[index % SLEEVE_COLORS.length], lineWidth: 1, title: `${index + 1}`,
      priceLineVisible: false, lastValueVisible: false,
    }).setData(points);
  });
  state.chart.addSeries(LineSeries, { color: BENCHMARK_COLOR, lineWidth: 1, title: t('Al-tut'), priceLineVisible: false })
    .setData(result.curves.benchmark);
  state.chart.addSeries(LineSeries, { color: PORTFOLIO_COLOR, lineWidth: 2, title: t('Karma') })
    .setData(result.curves.portfolio);
  state.chart.timeScale().fitContent();
}

function costBps() { // boş ya da geçersiz kutu 0 maliyet sayılmaz: paneldeki gibi 10
  const value = Number.parseFloat($('karma-maliyet').value);
  return Number.isFinite(value) && value >= 0 ? value : 10;
}

async function run() {
  if (state.running) return;
  if (!state.loaded) await showPortfolioTab();
  const rows = readRows();
  if (rows.length < 2) {
    setStatus('En az iki strateji ekle.', 'hata');
    return;
  }
  const weighted = rows.filter((row) => row.weight !== '').length;
  if (weighted && weighted !== rows.length) {
    setStatus('Payı ya her stratejiye yaz ya hiçbirine (boşsa eşit).', 'hata');
    return;
  }
  state.running = true;
  $('portfoy-test-et').disabled = true;
  setStatus('Karma testi çalışıyor… (ilk seferde listelerin verisi indirilir)', 'calisiyor');
  try {
    const sleeves = [];
    for (const row of rows) {
      const sleeve = { code: await codeFor(row.strategy) };
      if (row.target.startsWith(SYMBOL_TARGET)) sleeve.symbol = row.target.slice(SYMBOL_TARGET.length);
      else sleeve.universe = row.target;
      if (row.weight !== '') sleeve.weight = Number(row.weight);
      sleeves.push(sleeve);
    }
    const result = await postStrategyPortfolio({
      sleeves, cost_bps: costBps(), assumptions: getAssumptions(), risk: getRisk(),
    });
    state.result = result;
    renderSummary(result);
    renderTable(result);
    renderCorrelation(result);
    renderNotes(result);
    renderChart(result);
    setStatus(`${result.sleeves.length} strateji birlikte test edildi.`, 'tamam');
  } catch (problem) {
    setStatus(`Karma testi yapılamadı: ${problem.message}`, 'hata');
  } finally {
    state.running = false;
    $('portfoy-test-et').disabled = false;
  }
}

export function setupPortfolioTab({ getCode, getSymbol }) {
  Object.assign(state, { getCode, getSymbol });
  bindPageButton('karma', showPortfolioTab);
  $('karma-geri').addEventListener('click', () => showPage(null));
  $('portfoy-ekle').addEventListener('click', async () => {
    if (!state.loaded) await showPortfolioTab();
    const last = readRows().at(-1);
    addRow({ strategy: 'editor', target: last?.target });
    rememberRows();
  });
  $('portfoy-test-et').addEventListener('click', run);
}
