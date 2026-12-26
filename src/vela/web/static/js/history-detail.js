// G-1262: Sonuç geçmişinde bir satırın ayrıntısı, sekmeden çıkmadan: sınavlar, sermaye eğrisi, ölçüler ve bu sonuçtan
// yapılan testler. G-1263: aynı strateji buradan Geriye dönük test, Parametre arama ve Çapraz teste gönderilir.
import { fetchHistoryItem, fetchResearch, fetchResearchCandidate } from './api.js';
import { HOURLY_BARS, withBar } from './bar-line.js';
import { candidateLabel, sendToCrossTest } from './cross-test.js';
import { element } from './dom.js';
import { equityChart } from './equity-chart.js';
import { decimal, isoDay, percent, tone } from './format.js';
import { examSummary, exams } from './history-exams.js';
import { originOf, originRow, recordKey } from './history-lists.js';
import { renderAverage, renderParamMap } from './param-map.js';
import { sendToParamSearch } from './param-search.js';
import { openResearchCandidate, sendToBacktest } from './research.js';
import { WORST_BEST_LABEL, profitFactorText, worstBestText } from './trade-measures.js';
import { metricsSection, reportSections, section, table } from './research-report.js';
import { runsSection } from './search-runs.js';

const MARKS = { gecti: ['✓', 'Geçti'], kaldi: ['✗', 'Kaldı'], orta: ['!', 'Sınırda'], yok: ['–', 'Ölçülmedi'] };
const isWorkshop = (item) => item.kind === 'atolye' || item.kind === 'parametre';
export const childrenOf = (item, rows) => rows.filter((row) => originRow(row.origin) === recordKey(item));

// --- Okuma ------------------------------------------------------------------------

async function workshopSource(item) {
  const data = await fetchResearch(item.session_id);
  const found = data.candidates.find((candidate) => candidate.id === item.candidate_id);
  if (!found) throw new Error('Bu denemenin kaydı bulunamadı.');
  const full = found.result?.partial ? await fetchResearchCandidate(found.id) : found;
  const candidate = { ...found, result: full.result };
  const { session } = data;
  return {
    candidate, data, code: candidate.code, label: candidateLabel(candidate),
    assumptions: session.assumptions, cost: session.cost_bps, start: session.start_date ?? '',
    symbols: session.universe, universe: session.universe_name, seen: [...session.universe, ...(session.former ?? [])],
  };
}

async function ownSource(item) {
  const record = await fetchHistoryItem(item.id);
  const single = item.kind === 'tek' || item.kind === 'tarama';
  const final = item.period === 'final'; // o dönem gönderilen testte açılmaz: başlangıcı da taşınmaz
  return {
    record, code: record.code_used, label: item.strategy, assumptions: item.assumptions, risk: item.assumptions?.risk,
    cost: item.cost_bps, symbols: single ? [item.target] : [], universe: item.target, seen: record.seen_symbols,
    start: final ? '' : item.start,
    period: `O sonucun dönemi ${isoDay(item.start)} – ${isoDay(item.end)}. Bitiş günü taşınmaz: gönderilen test geliştirme döneminin sonuna kadar sürer.`,
  };
}

const readSource = (item) => (isWorkshop(item) ? workshopSource(item) : ownSource(item));

async function examView(item, source, rows) {
  const children = childrenOf(item, rows);
  const search = children.find((row) => row.kind === 'parametre'); // en yeni önce
  const map = source.data?.param_map ?? (search ? (await fetchResearch(search.session_id).catch(() => null))?.param_map : null);
  // Aramanın başka ayarından yapılan çapraz test bu satırdaki ayarın sınavı değildir.
  const crosses = [...(item.cross ? [item] : []), ...children.filter((row) => row.cross && row.origin === originOf(item))];
  const shared = { metrics: item.metrics, benchmark: item.benchmark, neighbour: map ?? null, crosses, period: item.period,
    params: source.candidate?.result.params ?? item.params, benchmarkLabel: item.assumptions?.benchmark_label };
  if (source.candidate) {
    const { result, decision, chance_p: chance, smoothed, final } = source.candidate;
    return { ...shared, workshop: true, metrics: result.metrics, benchmark: result.benchmark, lookahead: result.lookahead,
      smoothed, decision, chance, trials: source.data.trials, windows: result.windows, cost: result.cost,
      withoutBest: result.without_best, final };
  }
  const { detail, deflated_sharpe: deflated, n_trials: trials } = source.record;
  return { ...shared, workshop: false, lookahead: detail?.lookahead, deflated, trials, withoutBest: detail?.without_best };
}

// --- Gösterim ---------------------------------------------------------------------

function button(text, action, onClick, title = '') {
  const node = element('button', 'dugme', text);
  node.type = 'button';
  node.dataset.islem = action;
  node.title = title;
  node.addEventListener('click', onClick);
  return node;
}

function examSection(view) {
  const list = exams(view);
  const { passed, failed, missing } = examSummary(list);
  const rows = list.map(({ name, status, text }) => {
    const row = element('tr');
    row.dataset.sinav = status;
    const [mark, word] = MARKS[status];
    const result = element('td', `sinav-${status}`);
    result.append(element('span', 'isaret', mark), ' ', element('span', '', word));
    row.append(element('th', '', name), result, element('td', 'sinav-nedeni', text));
    return row;
  });
  const summary = element('p', 'sinav-ozeti', `${passed} sınavı geçti, ${failed} sınavdan kaldı, ${missing} sınav ölçülmedi.`);
  return section('Neyi geçti, neyi geçemedi', summary, table(['Sınav', 'Sonuç', 'Gerekçe'], rows, 'sinav-tablosu'));
}

/** Grafik kutusu ekrana girince çizilir (`draw`): gizli kutunun genişliği yoktur. */
function chartSection(curves, versus) {
  if (!curves) return [section('Sermaye eğrisi', element('p', 'soluk-not', 'Bu kayıt eğriler saklanmadan önce yapıldı: eğriyi görmek için testi yeniden yap.')), null];
  const box = element('div', 'aday-grafigi');
  const node = section('Sermaye eğrisi', element('p', 'soluk-not', versus ? `Kalın çizgi strateji, gri çizgi karşılaştırma: ${versus}` : 'Kalın çizgi strateji, gri çizgi al-tut.'), box);
  return [node, () => equityChart(box, curves)];
}

function symbolSection(rows) {
  const body = rows.map((item) => {
    const row = element('tr');
    const name = element('th', '', item.symbol);
    name.translate = false;
    row.append(name, element('td', tone(item.total_return), percent(item.total_return, true)),
      element('td', tone(item.bench_total_return), percent(item.bench_total_return, true)),
      element('td', item.beat ? 'yukari' : '', decimal(item.sharpe)), element('td', '', decimal(item.bench_sharpe)),
      element('td', '', decimal(item.sortino)), element('td', '', profitFactorText(item.profit_factor, item.hit_rate)),
      element('td', '', worstBestText(item)), // G-1460; eski kayıtta "–"
      element('td', '', String(item.trades)));
    return row;
  });
  return section('Sembollere göre', table(['Sembol', 'Strateji', 'Al-tut', 'Sharpe', 'Al-tut Sharpe', 'Sortino', 'Kâr faktörü',
    WORST_BEST_LABEL, 'İşlem'], body, 'rapor-semboller'));
}

function childSection(item, rows, { describe, open }) {
  const children = childrenOf(item, rows);
  if (!children.length) {
    return section('Bu sonuçtan yapılan testler', element('p', 'soluk-not', 'Henüz yok. Yukarıdaki düğmelerle gönderdiğin testler burada listelenir.'));
  }
  const list = element('ul', 'gecmis-bagli');
  list.append(...children.map((child) => {
    const line = element('li');
    line.append(button('Aç', 'bagli-ac', () => open(recordKey(child))), ...describe(child));
    return line;
  }));
  return section('Bu sonuçtan yapılan testler', list);
}

function originLine(item, rows, { describe, open }) {
  if (!item.origin) return [];
  const line = element('p', 'gecmis-kaynak', 'Şu sonuçtan gönderildi: ');
  const parent = rows.find((row) => recordKey(row) === originRow(item.origin));
  if (parent) line.append(...describe(parent), button('Aç', 'kaynak-ac', () => open(originRow(item.origin))));
  else line.append(element('span', '', 'silinmiş kayıt'));
  return [line];
}

const isHourly = (item) => HOURLY_BARS.includes(item.assumptions?.timeframe);

function sendButtons(item, source, setNote) {
  const sent = {
    origin: originOf(item), label: source.label, code: source.code && withBar(source.code, item.assumptions?.timeframe), assumptions: source.assumptions, risk: source.risk,
    cost: source.cost, start: source.start, symbols: source.symbols, universe: source.universe, period: source.period,
  };
  const cross = button('Çapraz teste gönder', 'gonder-capraz', () => {
    if (!sendToCrossTest({ ...sent, discovery: source.seen, discoveryName: item.target })) {
      setNote('Çapraz test şu an çalışıyor: bitince yeniden gönder.');
    }
  }, 'Aynı strateji başka listelerin sembollerinde de çalışıyor mu?');
  const buttons = [
    button('Geriye dönük teste gönder', 'gonder-test', () => sendToBacktest(sent), 'Aynı kod, semboller ve varsayımlarla atölyede yeniden test et'),
    button('Parametre aramaya gönder', 'gonder-parametre', () => sendToParamSearch(sent), 'Komşu ayarlar da çalışıyor mu?'),
    cross,
  ];
  for (const node of buttons) node.disabled = !source.code;
  if (isHourly(item)) cross.disabled = true; // G-1774
  return buttons;
}

/** Satırın ayrıntısını okur ve kurar. `rows`: bütün kayıtlar; `tools.describe(kayıt)`: kaydın kısa adı (öğeler);
 * `tools.open(anahtar)`: başka kaydın ayrıntısını açar. Dönen: `{node, draw}`; `draw()` grafiği çizip döndürür. */
export async function historyDetail(item, rows, tools) {
  const source = await readSource(item);
  const view = await examView(item, source, rows);
  const node = element('div', 'gecmis-ayrinti');
  const note = element('p', 'soluk-not', source.code ? '' : 'Bu kayıtta kod saklanmamış: başka teste gönderilemez.');
  if (source.code && isHourly(item)) note.textContent = 'Çapraz test saatlik mumla çalışmaz.';
  note.setAttribute('role', 'status');
  const actions = element('div', 'detay-dugmeleri');
  actions.append(...sendButtons(item, source, (text) => { note.textContent = text; }));
  if (source.candidate) {
    actions.append(button('Raporu atölyede aç', 'atolyede-ac', () => openResearchCandidate(item.session_id, item.candidate_id),
      'Kaydet, final dönemi ve öteki adaylar orada'));
  }
  const { candidate, record, data } = source;
  const [chart, draw] = chartSection(candidate ? candidate.result.curves : record.detail?.curves, item.assumptions?.benchmark_label);
  const parts = [examSection(view), chart];
  if (candidate) {
    const average = element('div', 'param-harita');
    const map = element('div', 'param-harita');
    renderAverage(average, data.param_average);
    renderParamMap(map, data.param_map);
    parts.push(...[average, map].filter((box) => !box.hidden), ...reportSections(candidate, 'gecmis-raporu'));
  } else {
    parts.push(metricsSection({ result: { metrics: item.metrics, benchmark: item.benchmark, without_best: record.detail?.without_best } },
      item.assumptions?.benchmark_label ? 'Karşılaştırma' : 'Al-tut'));
    if (record.detail?.rows) parts.push(symbolSection(record.detail.rows));
  }
  const notes = (candidate ? [...(candidate.result.missing ?? []), ...(candidate.result.notes ?? [])] : record.detail?.notes) ?? [];
  if (notes.length) {
    const list = element('ul', 'soluk-not');
    list.append(...notes.map((text) => element('li', '', text)));
    parts.push(section('Notlar', list));
  }
  parts.push(childSection(item, rows, tools));
  const grid = element('div', 'gecmis-ayrinti-bolumleri');
  grid.append(...parts);
  const runs = item.kind !== 'parametre' ? [] : [runsSection(data.candidates, { makeTable: table, makeSection: section,
    open: (id) => openResearchCandidate(item.session_id, id) })]; // G-1595
  node.append(...originLine(item, rows, tools), actions, note, ...runs, grid);
  return { node, draw };
}
