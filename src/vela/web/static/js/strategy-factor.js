// Faktör testleri (G-390, 11.12; ekran G-1993): bir listenin hisseleri finansal orana göre (F/K, PD/DD, ROE …) sıralanır.
// Bugünkü sıralama test değildir (POST /api/factor/current). Portföy testinde en iyi ve en kötü N hisse eşit ağırlıkla
// tutulur, dönem başında yeniden dengelenir (POST /api/strategy/factor); yanında listenin eşit ağırlıklısı ve endeks.
// Araştırma aracı: emir göndermez, pozisyon tutmaz.
// G-930 (22.12): üç sekme: Bugünkü sıralama | Puanlama | Portföy testi. Öğenin görüneceği sekmeler HTML'de
// `data-faktor-gorunum`da yazar; liste, oran, yön ve N iki kenardaki sekmede ortaktır.

import { fetchFactorRatios, fetchUniverses, postFactorCurrent, postStrategyFactor } from './api.js';
import { chanceNote } from './chance-note.js';
import { decimal, formatVolume, isMissing, isoDay, percent, tone, withPercent } from './format.js';
import { $, bigFigure, element, messageRow, setBoxStatus } from './dom.js';
import { ownText } from './event-parts.js';
import { colorKey, fillScoreLists, reasonItems, setupScoreTab, showMissing } from './factor-score.js';
import { bindPageButton, showPage } from './pages.js';
import { getAssumptions, assumptionsLabel } from './assumptions.js';
import { linesChart } from './equity-chart.js';
import { dayText, yearOf } from './news-days.js';
import { bindPanel, dot } from './panel-parts.js';

const SETTINGS_KEY = 'vela.faktor.ayarlar';
const TAB_KEY = 'vela.faktor.sekme';
const TABS = ['bugun', 'puan', 'portfoy'];
const LINES = [
  ['best', 'En iyi N', '--ozet-1', 2],
  ['worst', 'En kötü N', '--ozet-2', 1],
  ['all', 'Listenin eşit ağırlıklısı', '--ozet-diger', 1],
  ['index', 'Endeks', '--ozet-3', 1],
];
const EVERY = { ay: 'aylık', ceyrek: 'çeyreklik', yil: 'yıllık' };

const COMPANY_COLOR = 'var(--ozet-1)';
const BANK_COLOR = 'var(--ozet-4)';
const BAR_TOP = 0.85; // çubuğun ucu: oranların bu yüzdeliği (tek uç değer ötekileri ezmesin)

const state = { getCost: () => 10, openSymbol: () => {}, loaded: false, ratios: [], direction: 'dusuk', chart: null, waitingChart: null };

const setTestStatus = (text, kind) => setBoxStatus('faktor-durum', text, kind);
const setCurrentStatus = (text, kind) => setBoxStatus('faktor-guncel-durum', text, kind);

function openTab(name) {
  document.querySelectorAll('#faktor-sekmeleri [data-faktor-sekme]').forEach((button) => {
    button.setAttribute('aria-pressed', String(button.dataset.faktorSekme === name));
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
    direction: state.direction,
    n: Number($('faktor-n').value),
    every: $('faktor-siklik').value,
    start: $('faktor-baslangic').value || null,  // G-841: boşsa verinin başı
    end: $('faktor-bitis').value || null,  // boşsa final döneminden önceki son gün
  };
}

function setDirection(value) {
  state.direction = value;
  for (const button of $('faktor-yon').children) button.setAttribute('aria-pressed', String(button.dataset.yon === value));
}

function drawDates() {
  const { start, end } = readForm();
  $('faktor-tarih-ozeti').textContent = start || end ? `${start ? isoDay(start) : '…'} – ${end ? isoDay(end) : '…'}` : 'bütün veri';
}

// Oran değişince yön oranın varsayılanına döner (F/K düşük iyi, ROE yüksek iyi).
function defaultDirection() {
  const ratio = state.ratios.find((item) => item.key === $('faktor-oran').value);
  if (ratio) setDirection(ratio.lower_better ? 'dusuk' : 'yuksek');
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
  if (saved.direction) setDirection(saved.direction);
  if (saved.n) $('faktor-n').value = saved.n;
  if (saved.every) $('faktor-siklik').value = saved.every;
  hideTestOnlyRatios(storedTab());
  if (saved.start) $('faktor-baslangic').value = saved.start;
  if (saved.end) $('faktor-bitis').value = saved.end;
  drawDates();
  setCurrentStatus('Liste ve oran seçip "Sırala"ya bas.');
  setTestStatus('Liste ve oran seçip "Test et"e bas.');
}

// --- Sonuç ---------------------------------------------------------------------

const portfolioName = (key, label, result) => (key === 'index' ? `${label} (${result[key].symbol})` : label.replace('N', String(result.n)));

function measure(label, value, kind = '') {
  const item = element('span');
  item.append(element('span', '', label), ' ', element('b', kind, value));
  return item;
}

function renderSummary(result) {
  const direction = result.direction === 'dusuk' ? 'düşük olan iyi' : 'yüksek olan iyi';
  $('faktor-baslik').textContent = `${result.title} · ${direction} · ${result.universe} · N=${result.n} · `
    + `${EVERY[result.every]} · Geliştirme dönemi ${isoDay(result.start)} – ${isoDay(result.end)} · `
    + `${['market', 'liquidity'].includes(result.assumptions?.costs) ? '' : `${result.cost_bps} bps · `}`
    + assumptionsLabel(result.assumptions);
  $('faktor-rakamlari').replaceChildren(...LINES.filter(([key]) => result[key]).map(([key, label, color]) => {
    const yearly = result[key].metrics.annual_return;
    const figure = bigFigure(portfolioName(key, label, result), percent(yearly, true), ['yıllık']);
    figure.querySelector('.rakam-adi').prepend(dot(`var(${color})`));
    figure.querySelector('strong').className = tone(yearly);
    return figure;
  }));
  const { periods } = result;
  $('faktor-ozet').replaceChildren(
    measure('En iyi N kazandı', `${periods.best_wins} / ${periods.count} dönem`),
    measure('Şans olasılığı', isMissing(periods.chance) ? '–' : percent(periods.chance)),
    measure('Listeye yıllık fark', periods.edge ? percent(periods.edge.annual, true) : 'en az 5 yıl gerekir', tone(periods.edge?.annual)),
    measure('Test edilen', `${isoDay(result.start)} – ${isoDay(result.end)}`), // seçilen bitiş final sınırında kesilmiş olabilir (G-2112)
  );
}

function renderTable(result) {
  const rows = LINES.filter(([key]) => result[key]).map(([key, label, color]) => {
    const { metrics, turnover } = result[key];
    const name = element('td', 'sembol-hucresi portfoy-adi');
    name.append(dot(`var(${color})`), element('span', '', portfolioName(key, label, result)));
    const tr = element('tr');
    tr.append(
      name,
      element('td', `sag ${tone(metrics.total_return)}`, percent(metrics.total_return, true)),
      element('td', `sag ${tone(metrics.annual_return)}`, percent(metrics.annual_return, true)),
      element('td', 'sag deger', decimal(metrics.sharpe)),
      element('td', 'sag', decimal(metrics.sortino)),
      element('td', 'sag asagi', percent(metrics.max_drawdown, true)),
      element('td', 'sag', key === 'index' ? '–' : percent(turnover)),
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
    element('b', '', `Son dengeleme (${isoDay(latest.day)})`),
    element('p', '', `En iyi: ${latest.best.map(format).join(', ')}`),
    element('p', '', `En kötü: ${latest.worst.map(format).join(', ')}`),
  );
}

function renderNotes(result) {
  const notes = [];
  const warnings = result.survivorship ? [result.survivorship] : [];
  const { periods } = result;
  if (!isMissing(periods.chance)) {
    notes.push(periods.chance < 0.05
      ? `En iyi ${result.n}, ${periods.count} dönemin ${periods.best_wins}'inde eşit ağırlıklı listeyi geçti; `
        + `yazı-turayla bu kadar uç sonuç olasılığı ${percent(periods.chance)}.`
      : `En iyi ${result.n}, ${periods.count} dönemin ${periods.best_wins}'inde eşit ağırlıklı listeyi geçti; `
        + `şansla ayırt edilemiyor (olasılık ${percent(periods.chance)}).`);
  }
  if (periods.edge) {
    const { annual, low, high } = periods.edge;
    const range = `${percent(low, true)} … ${percent(high, true)}`;
    notes.push(low <= 0 && high >= 0
      ? `Listenin eşit ağırlıklısına yıllık fark ${percent(annual, true)}; %95 aralık ${range}. Aralık sıfırı içeriyor: fark şans olabilir.`
      : `Listenin eşit ağırlıklısına yıllık fark ${percent(annual, true)}; %95 aralık ${range}. Aralık sıfırı içermiyor.`);
  } else notes.push('Listeye yıllık fark ve şans aralığı 5 yıldan kısa testte hesaplanmaz.');
  const errors = result.errors ?? {};
  const failures = element('ul', 'eksik-nedenleri');
  failures.append(...reasonItems(errors));
  if (failures.children.length) warnings.push(`${Object.keys(errors).length} hisse ölçülemedi`);
  const failed = Object.keys(result.failed ?? {});
  if (failed.length) notes.push(`Verisi yüklenemeyen: ${failed.join(', ')}`);
  const chance = chanceNote(result.chance); // G-960: bütün denemelerle; özetteki olasılık yalnız bu testin dönemleridir
  if (chance) notes.push(chance.text);
  notes.push(...result.notes);
  notes.push(`Final dönemi (${isoDay(result.cutoff)} ve sonrası) kullanılmadı. `
    + `Ekrandan yapılan geliştirme denemesi: ${result.trials ?? '?'}.`);
  $('faktor-uyarilar').replaceChildren(...warnings.map((text) => element('p', '', text)));
  $('faktor-notlar').replaceChildren(...notes.map((text) => element('p', '', text)), failures);
}

function renderChart(result) {
  const container = $('faktor-grafigi');
  // Test sürerken başka sekmeye geçildiyse grafik 0 genişlikte çizilip döneme sığmazdı: sekme açılınca çizilir.
  const hidden = container.closest('[data-faktor-gorunum]').hidden;
  state.waitingChart = hidden ? result : null;
  if (hidden) return;
  if (state.chart) state.chart.remove();
  state.chart = linesChart(container, LINES.filter(([key]) => result[key]).reverse()
    .map(([key,, color, width]) => ({ points: result[key].curve, color, width })), { log: true });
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
    $('faktor-sonuc').hidden = false;
    renderChart(result);
    setTestStatus('', 'tamam');
  } catch (problem) {
    setTestStatus(`Faktör testi yapılamadı: ${problem.message}`, 'hata');
  } finally {
    $('faktor-test-et').disabled = false;
  }
}

// --- Bugünkü sıralama (G-850, 19.12: "güncel olana göre sonuç, geriye dönük olmasın") -----------------

// G-871 (19.12): oranın hesaplandığı kalemler (ör. PD/DD → piyasa değeri ve defter değeri) sütunlarda; tutarlar kısa
// yazılır (12,4 Mr), büyüme yüzde olarak.
const inputText = (input) => {
  if (isMissing(input?.value)) return '–';
  return input.key === 'kar_buyume' ? percent(input.value / 100) : formatVolume(input.value);
};

function currentRow(row, result, inputs, top) {
  const tr = element('tr');
  tr.dataset.sembol = row.symbol;
  tr.title = `${row.symbol} grafiğini aç`;
  const bar = element('span', 'yigma-cubuk');
  const fill = element('i');
  fill.style.setProperty('--renk', row.group ? BANK_COLOR : COMPANY_COLOR);
  fill.style.setProperty('--pay', `${Math.max(0, Math.min(100, (row.value / top) * 100))}%`);
  bar.append(fill);
  const barCell = element('td', 'cubuk-hucresi');
  barCell.append(bar);
  tr.append(
    ownText('td', 'sira-no', String(row.rank)), ownText('td', 'sembol-hucresi', row.symbol), ownText('td', 'ad-hucresi', row.name),
    element('td', 'sag sembol-hucresi', result.unit === '%' ? withPercent(decimal(row.value)) : decimal(row.value)), barCell,
    element('td', 'sag', decimal(row.close)),
    ...inputs.map(([key]) => {
      const cell = element('td', 'sag', inputText(row.inputs.find((input) => input.key === key)));
      cell.dataset.girdi = key;
      return cell;
    }),
    element('td', 'sag', row.period ? dayText(row.period, { month: 'short', year: 'numeric' }) : '–'),
  );
  tr.addEventListener('click', () => {
    showPage(null);
    state.openSymbol(row.symbol);
  });
  return tr;
}

function currentHead(result, inputs) {
  const last = element('th', 'sag', 'Bilanço');
  last.title = 'Oranın dayandığı son açıklanmış bilanço döneminin sonu';
  return [element('th'), element('th', '', 'Hisse'), element('th', '', 'Ad'), element('th', 'sag', result.title), element('th'),
    element('th', 'sag', 'Son fiyat'), ...inputs.map(([, title]) => element('th', 'sag', title)), last];
}

function renderCurrent(result) {
  const { rows } = result;
  const missing = Object.keys(result.missing ?? {}).length;
  const day = `${dayText(result.day, { day: 'numeric', month: 'long', ...yearOf(result.day) })}${result.closed ? ' kapanışı' : ', kapanış kesinleşmedi'}`;
  $('faktor-guncel-ozet').replaceChildren(ownText('strong', '', String(rows.length)),
    ...[`/ ${rows.length + missing}`, result.universe, day].map((text) => element('span', '', text)));
  const inputs = [...new Map(rows.flatMap((row) => row.inputs).map((input) => [input.key, input.title]))];
  const known = rows.map((row) => row.value).sort((a, b) => a - b);
  const top = Math.max(known[Math.floor(known.length * BAR_TOP)] ?? 0, Number.EPSILON);
  const table = $('faktor-guncel-tablosu');
  const head = currentHead(result, inputs);
  table.tHead.rows[0].replaceChildren(...head);
  table.tBodies[0].replaceChildren(...(rows.length ? rows.map((row) => currentRow(row, result, inputs, top))
    : [messageRow('Bu oran listedeki hiçbir hissede bugün yok.', head.length)]));
  // İlk N seçilenlerdir: altlarına ince çizgi, ötekiler soluk
  const others = [...table.tBodies[0].rows].slice(result.n);
  others.forEach((row) => row.classList.add('secilmeyen'));
  showMissing('faktor-bugun', 'faktor-guncel-eksik', 'faktor-guncel-eksikler', `${missing} hisse sıralanmadı`, result.missing ?? {});
  $('faktor-guncel-renkler').replaceChildren(...(rows.some((row) => row.group)
    ? colorKey([['Şirket', COMPANY_COLOR], ['Banka', BANK_COLOR]]) : []));
  $('faktor-guncel-notlar').replaceChildren(...result.notes.map((text) => element('span', '', text)));
  $('faktor-guncel').hidden = false;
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
    setCurrentStatus('', 'tamam');
  } catch (problem) {
    setCurrentStatus(`Sıralama yapılamadı: ${problem.message}`, 'hata');
  } finally {
    $('faktor-guncel-et').disabled = false;
  }
}

// Maliyet ve varsayımlar hâlâ strateji panelinin "Test ayarları"ndan okunur (geçmiş testi için).
export function setupFactorTab({ getCost, onOpenSymbol }) {
  bindPageButton('faktor', showFactorTab);
  document.querySelectorAll('#faktor-sekmeleri [data-faktor-sekme]').forEach((button) => {
    button.addEventListener('click', () => openTab(button.dataset.faktorSekme));
  });
  openTab(storedTab());
  setupScoreTab();
  $('faktor-guncel-et').addEventListener('click', runCurrent);
  state.getCost = getCost;
  state.openSymbol = onOpenSymbol;
  ['faktor-ayar', 'faktor-bugun', 'faktor-portfoy'].forEach(bindPanel);
  for (const button of $('faktor-yon').children) button.addEventListener('click', () => setDirection(button.dataset.yon));
  for (const id of ['faktor-baslangic', 'faktor-bitis']) $(id).addEventListener('change', drawDates);
  $('faktor-oran').addEventListener('change', defaultDirection);
  $('faktor-test-et').addEventListener('click', run);
}
