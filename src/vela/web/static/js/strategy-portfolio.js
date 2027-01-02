// Strateji karması, Strateji atölyesinin sayfası (07.12, istek; 10.12'ye kadar adı "Portföy"; G-1430: grafikten taşındı): birden çok strateji aynı hesapta, ortak sermayeyle test edilir
// (POST /api/strategy/portfolio). Her satır bir strateji: kod (editör, hazır ya da kayıtlı), nerede çalışacağı
// (bir liste ya da grafikteki sembol) ve isteğe bağlı sermaye payı. Sonuç: hesabın özeti, her stratejinin tek başına
// sonucu, stratejilerin günlük getiri korelasyonu (birbirine çok benzeyenler) ve sermaye eğrileri. G-1854: stratejiler üstte
// yan yana, altında büyük rakamlar, eğri ve üç sekme (Stratejiler, Benzerlik, Notlar).

import {
  fetchSavedStrategies, fetchSavedStrategy, fetchStrategyTemplates, fetchUniverses, postStrategyPortfolio,
} from './api.js';
import { chanceNote } from './chance-note.js';
import { decimal, isMissing, isoDay, percent, tone } from './format.js';
import { $, bigFigure, element, isDataWarning, statRow, setBoxStatus, resultNote } from './dom.js';
import { getAssumptions, assumptionsLabel } from './assumptions.js';
import { getRisk, riskLabel, ordersRow } from './risk.js';
import { barsLabel } from './bar-line.js';
import { profitFactorText } from './trade-measures.js';
import { linesBox } from './report-charts.js';
import { locale } from './i18n.js';
import { bindPageButton } from './pages.js';

const ROWS_KEY = 'vela.portfoy.kollar';
const MAX_SLEEVES = 8;
// Stratejinin rengi: üstteki satırında, eğride, tabloda ve benzerlikte aynı.
const SLEEVE_COLORS = ['--suren', '--enflasyon', '--secim', '--yukari', '--asagi', '--ozet-5', '--ozet-2', '--ozet-6'];
const SYMBOL_TARGET = 'sembol:';

const state = {
  getCode: () => '', getSymbol: () => '',
  loaded: false, running: false, templates: [], saved: [], universes: [], chart: null,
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

/** Stratejinin renkli noktası. */
function colorDot(index) {
  const dot = element('span', 'tur-noktasi');
  dot.style.setProperty('--renk', `var(${SLEEVE_COLORS[index % SLEEVE_COLORS.length]})`);
  return dot;
}

function paintRows() {
  [...$('portfoy-kollar').children].forEach((line, i) => line.querySelector('.tur-noktasi').replaceWith(colorDot(i)));
  $('portfoy-ekle').hidden = $('portfoy-kollar').children.length >= MAX_SLEEVES;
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
  const remove = element('button', 'secenek portfoy-sil', '×');
  remove.type = 'button';
  remove.title = 'Bu stratejiyi çıkar';
  remove.setAttribute('aria-label', 'Bu stratejiyi çıkar');
  remove.addEventListener('click', () => {
    line.remove();
    paintRows();
    rememberRows();
  });
  line.append(colorDot(0), strategySelect(row.strategy ?? 'editor'), remove, targetSelect(row.target), weight, element('span', 'portfoy-yuzde', '%'));
  line.addEventListener('change', rememberRows);
  box.append(line);
  paintRows();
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
  const about = `${result.sleeves.length} strateji · Geliştirme dönemi ${isoDay(result.start)} – `
    + `${isoDay(result.end)} · ${['market', 'liquidity'].includes(result.assumptions?.costs) ? '' : `${result.cost_bps} bps · `}`
    + `${assumptionsLabel(result.assumptions)} · ${barsLabel(result.sleeves.map((sleeve) => sleeve.timeframe))}` + (result.risk ? ` · ${riskLabel(result.risk.settings)}` : '');
  const hold = (key, signed = false) => `al-tut ${signed ? percent(benchmark[key], true) : decimal(benchmark[key])}`;
  const real = isMissing(portfolio.real_total_return) ? []
    : [`reel ${percent(portfolio.real_total_return, true)}, al-tut ${percent(benchmark.real_total_return, true)}`];
  $('portfoy-ozet').replaceChildren(
    bigFigure('Karma getirisi', percent(portfolio.total_return, true), [hold('total_return', true), ...real], [element('span', '', about)], 'div', resultWarnings(result)),
    bigFigure('Sharpe', decimal(portfolio.sharpe), [`stratejilerin ortalaması ${decimal(diversification.average_sharpe)}`], togetherNote(result)),
    bigFigure('En büyük düşüş', percent(portfolio.max_drawdown, true), [`en kötü strateji ${percent(diversification.worst_drawdown, true)}`]),
    bigFigure('Sortino', decimal(portfolio.sortino), [hold('sortino')]), // G-1460
    bigFigure('Kâr faktörü', profitFactorText(portfolio.profit_factor, portfolio.hit_rate), [`${portfolio.trades.toLocaleString(locale())} işlem`]),
  );
  if (result.orders) $('portfoy-ozet').append(ordersRow(result.orders)); // G-1450: emirli stratejilerin toplamı
  $('portfoy-uyari').replaceChildren(...(result.lookahead
    ? [element('p', 'uyari-kutusu ciddi', 'Uyarı: en az bir strateji gelecekteki veriye bakıyor; sonuçlar geçersizdir.')] : []),
  ...result.similar.filter((item) => item.level === 'yuksek').map((pair) => element('p', 'uyari-kutusu',
    `Çok benzer: ${result.sleeves[pair.a].name} ve ${result.sleeves[pair.b].name} `
      + `(korelasyon ${decimal(pair.correlation)}). Aynı günlerde birlikte kazanıp kaybediyorlar.`)));
}

/** Birleştirmenin işe yarayıp yaramadığı: karmanın Sharpe'ı stratejilerin ortalamasını geçiyor mu? */
function togetherNote({ portfolio, diversification }) {
  if (isMissing(diversification.average_sharpe) || isMissing(portfolio.sharpe)) return [];
  return [element('span', '', portfolio.sharpe > diversification.average_sharpe
    ? 'Birlikte daha iyi: farklı günlerde kazanıp kaybetmeleri riski dağıtıyor.' : 'Birlikte belirgin bir kazanç yok.')];
}

/** Sonucu şişiren ya da eksik bırakan şeyler: getirinin yanında ⚠ olur, "Notlar"da kutuda yazar (hayatta kalma: G-360). */
function resultWarnings(result) {
  const errors = Object.entries(result.errors ?? {});
  const failed = Object.keys(result.failed ?? {});
  return [...(errors.length ? [`Hata veren semboller: ${errors.map(([key, text]) => `${key} (${text})`).join('; ')}`] : []),
    ...(failed.length ? [`Verisi yüklenemeyen: ${failed.join(', ')}`] : []),
    ...(result.survivorship ? [result.survivorship] : []), ...result.notes.filter((text) => isDataWarning(text) && text !== result.survivorship)];
}

function renderNotes(result) {
  const warnings = resultWarnings(result);
  const notes = warnings.map((text) => element('p', 'uyari-kutusu', text));
  for (const text of result.notes) if (!warnings.includes(text)) notes.push(resultNote(text));
  const chance = chanceNote(result.chance, result.lookahead); // G-960
  if (chance) notes.push(element('p', chance.warning ? 'uyari-kutusu' : 'not', chance.text));
  notes.push(element('p', 'not', `Korelasyon nedensellik değildir. Final dönemi (${isoDay(result.cutoff)} ve sonrası) `
    + `kullanılmadı. Ekrandan yapılan geliştirme denemesi: ${result.trials ?? '?'}.`));
  $('portfoy-notlar').replaceChildren(...notes);
  tabOf('notlar').querySelector('.sayi').textContent = String(notes.length);
}

const tabOf = (name) => $('portfoy-sekmeleri').querySelector(`[data-bolum="${name}"]`);

function showTab(name) {
  for (const button of $('portfoy-sekmeleri').querySelectorAll('[data-bolum]')) button.setAttribute('aria-pressed', String(button.dataset.bolum === name));
  for (const area of $('portfoy-sonuclar').querySelectorAll('[data-icerik]')) area.hidden = area.dataset.icerik !== name;
}

function renderTable(result) {
  tabOf('tablo').querySelector('.sayi').textContent = String(result.sleeves.length);
  const rows = result.sleeves.map((sleeve, index) => {
    const tr = element('tr');
    const name = element('td', 'sol');
    name.append(colorDot(index), document.createTextNode(sleeve.name));
    name.title = sleeve.name; // dar pencerede kısalır
    const metrics = sleeve.metrics;
    tr.append(
      name,
      element('td', 'sol', sleeve.symbols > 1 ? `${sleeve.target} (${sleeve.symbols})` : sleeve.target),
      element('td', '', percent(sleeve.weight)),
      element('td', tone(metrics.total_return), percent(metrics.total_return, true)),
      element('td', 'soluk', percent(sleeve.benchmark.total_return, true)),
      element('td', '', decimal(metrics.sharpe)),
      element('td', '', decimal(metrics.sortino)),
      element('td', '', profitFactorText(metrics.profit_factor, metrics.hit_rate)),
      element('td', '', percent(metrics.max_drawdown, true)),
      element('td', '', metrics.trades.toLocaleString(locale())),
    );
    return tr;
  });
  const total = element('tr', 'portfoy-toplam');
  total.append(
    element('td', 'sol', 'Hepsi birlikte'), element('td', 'sol', 'aynı hesap'), element('td', '', percent(1)),
    element('td', tone(result.portfolio.total_return), percent(result.portfolio.total_return, true)),
    element('td', 'soluk', percent(result.benchmark.total_return, true)),
    element('td', '', decimal(result.portfolio.sharpe)),
    element('td', '', decimal(result.portfolio.sortino)),
    element('td', '', profitFactorText(result.portfolio.profit_factor, result.portfolio.hit_rate)),
    element('td', '', percent(result.portfolio.max_drawdown, true)),
    element('td', '', result.portfolio.trades.toLocaleString(locale())),
  );
  $('portfoy-tablosu').tBodies[0].replaceChildren(...rows, total);
}

/** G-2317: Sepet sayfası da kullanır. Yüksek pozitif (birlikte hareket) kırmızımsı, negatif (birbirini dengeleyen) yeşilimsi. */
export function paintCorrelation(cell, value) {
  if (isMissing(value)) return;
  const strength = Math.round(Math.min(1, Math.abs(value)) * 70);
  cell.style.background = `color-mix(in srgb, var(${value >= 0 ? '--asagi' : '--yukari'}) ${strength}%, var(--kontrol))`;
}

function renderCorrelation(result) {
  const { names, matrix } = result.correlation;
  const head = element('tr');
  head.append(element('th'), ...names.map((name, index) => {
    const cell = element('th');
    cell.title = name;
    cell.append(colorDot(index));
    return cell;
  }));
  const thead = element('thead');
  thead.append(head);
  const tbody = element('tbody');
  names.forEach((name, i) => {
    const tr = element('tr');
    const label = element('th', 'sol');
    label.translate = false;
    label.append(colorDot(i), document.createTextNode(name));
    tr.append(label);
    matrix[i].forEach((value, j) => {
      const cell = element('td', 'portfoy-korelasyon-hucre', i === j ? '–' : decimal(value));
      if (i !== j) {
        paintCorrelation(cell, value);
        cell.title = isMissing(value) ? 'Hesaplanamadı (strateji hiç işlem yapmadı ya da ortak gün az)'
          : `${names[i]} – ${names[j]}: ${decimal(value)}`;
      }
      tr.append(cell);
    });
    tbody.append(tr);
  });
  $('portfoy-korelasyon').replaceChildren(thead, tbody);
}

function renderChart({ curves, sleeves }) {
  state.chart?.remove();
  const box = linesBox([
    { name: 'Al-tut', points: curves.benchmark, color: '--soluk' },
    ...curves.sleeves.map((points, i) => ({ name: sleeves[i].name, data: true, points, color: SLEEVE_COLORS[i % SLEEVE_COLORS.length] })),
    { name: 'Karma', points: curves.portfolio, color: '--parlak', width: 2 },
  ], { ends: true });
  $('portfoy-grafigi').replaceChildren(box.node);
  state.chart = box.draw();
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
    $('portfoy-sonuclar').hidden = false;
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
  $('portfoy-ekle').addEventListener('click', async () => {
    if (!state.loaded) await showPortfolioTab();
    const last = readRows().at(-1);
    addRow({ strategy: 'editor', target: last?.target });
    rememberRows();
  });
  $('portfoy-test-et').addEventListener('click', run);
  $('portfoy-sekmeleri').addEventListener('click', ({ target }) => {
    const name = target.closest('[data-bolum]')?.dataset.bolum;
    if (name) showTab(name);
  });
}
