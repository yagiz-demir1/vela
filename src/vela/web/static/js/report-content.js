// Rapor penceresinin içi (G-1822): üstte ad, düğmeler ve altı rakam; altında bütün bölümler alt alta, tek sayfada.
// Sekme yok. Kayıtta bulunmayan bölüm hiç yazılmaz (eski kayıtlarda aylar, beş düşüş ve işlem listesi saklanmamıştır).
import { localCode } from './code-notes.js';
import { element, tipMark } from './dom.js';
import { beats, decimal, isMissing, isoDay, percent, tone } from './format.js';
import { examSummary, exams } from './history-exams.js';
import { originRow, recordKey } from './history-lists.js';
import { layerReport } from './layer-report.js';
import { paramsText, renderParamMap, renderSearchFigures } from './param-map.js';
import { curveBox, monthTable, pairBars } from './report-charts.js';
import { childrenOf, isWorkshop } from './report-source.js';
import { drawdownSection, foldedTable, ideaSection, measureColumns, moreSymbols, section, symbolsSection, table } from './research-report.js';
import { changingParams, runsSection } from './search-runs.js';
import { WORST_BEST_LABEL, profitFactorText, worstBestText } from './trade-measures.js';

const FIRST_SYMBOLS = 10;
const FIRST_TRADES = 20;
const MARKS = { gecti: ['✓', 'Geçti'], kaldi: ['✗', 'Kaldı'], orta: ['!', 'Sınırda'], yok: ['–', 'Ölçülmedi'] };

export function button(text, action, onClick, title = '') {
  const node = element('button', 'dugme', text);
  node.type = 'button';
  node.dataset.islem = action;
  if (title) node.title = title;
  node.addEventListener('click', () => onClick(node));
  return node;
}

const years = (item) => [item.start, item.end].map((day) => day?.slice(0, 4));

/** Altı rakam: satırın özetinde ve pencerede aynı sırayla; büyürken biri ötekinin yerine uçar. */
export function figures(item) {
  const { metrics, benchmark } = item;
  const [from, to] = years(item);
  const versus = item.assumptions?.benchmark_label ? 'karşılaştırma' : 'al-tut';
  const box = element('div', 'rapor-rakamlari');
  const list = [
    ['getiri', percent(metrics.total_return, true), 'Getiri', tone(metrics.total_return)],
    ['altut', percent(benchmark.total_return, true), item.assumptions?.benchmark_label ?? 'Al-tut'],
    ['sharpe', decimal(metrics.sharpe), `Sharpe, ${versus} ${decimal(benchmark.sharpe)}`],
    ['dusus', percent(metrics.max_drawdown, true), 'En büyük düşüş'],
    ['islem', String(metrics.trades ?? '–'), 'İşlem'],
    ...(from && to ? [['donem', from === to ? from : `${from}–${to}`, item.period === 'final' ? 'Final dönemi' : 'Geliştirme dönemi']] : []),
  ];
  box.append(...list.map(([key, value, name, className = '']) => {
    const figure = element('div');
    const number = element('b', className, value);
    number.dataset.uc = key;
    const label = element('span', '', name);
    label.dataset.sonra = ''; // pencere büyürken rakam yerine varınca belirir
    figure.append(number, label);
    return figure;
  }));
  return box;
}

// --- Bölümler ---------------------------------------------------------------------

/** Başlığın yanına "?"; uzun açıklama yazı olarak durmaz. */
function explained(node, text) {
  if (text) node.querySelector('.rapor-basligi').append(tipMark(text));
  return node;
}

const wide = (node) => { node.classList.add('genis'); return node; };

function examSection(view) {
  const found = exams(view);
  const { passed, failed, missing } = examSummary(found);
  const list = element('ul', 'rapor-sinavlari');
  list.append(...found.map(({ name, status, text }) => {
    const row = element('li', `sinav-${status}`);
    row.dataset.sinav = status;
    const [sign, word] = MARKS[status];
    const mark = element('span', 'isaret', sign);
    mark.setAttribute('role', 'img');
    mark.setAttribute('aria-label', word);
    row.append(mark, element('span', 'sinav-adi', name), tipMark(text));
    return row;
  }));
  return section('Sınavlar', element('p', 'soluk-not', `${passed} sınavı geçti, ${failed} sınavdan kaldı, ${missing} sınav ölçülmedi.`), list);
}

function barSection(title, rows, benchmarkName, summary, tip = '') {
  return explained(section(title, element('p', 'soluk-not', summary), pairBars(rows, benchmarkName)), tip);
}

function yearSection(yearly, name) {
  const better = yearly.filter((row) => beats(row.strategy, row.benchmark)).length;
  return barSection('Yıllar', yearly.map((row) => ({ ...row, name: String(row.year) })), name,
    name === 'Al-tut' ? `Al-tut'tan iyi yıl: ${better} / ${yearly.length}` : `Karşılaştırmadan iyi yıl: ${better} / ${yearly.length}`);
}

function windowSection(windows) {
  if (!windows.length) return section('Kayan pencere', element('p', 'soluk-not', 'Geliştirme dönemi kısa: en az 4 yıl veri gerekir.'));
  const rows = windows.map((row) => ({ ...row, name: (row.start.slice(5) > '07' ? row.end : row.start).slice(0, 4) }));
  return barSection('Kayan pencere', rows, 'Al-tut', `Al-tut'tan iyi pencere: ${windows.filter((row) => row.beat).length} / ${windows.length}`,
    'Her çubuk bir test yılıdır; önceki 3 yıl eğitim sayılır.');
}

function drawdownTable(rows) {
  if (!rows.length) return section('En büyük düşüşler', element('p', 'soluk-not', 'Bu dönemde sermaye hiç düşmedi.'));
  return section('En büyük düşüşler', table(['Düşüş', 'Tepe', 'Dip', 'Toparlanma'], rows.map((item) => {
    const row = element('tr');
    row.append(element('th', 'asagi', percent(item.depth, true)), element('td', '', isoDay(item.peak)), element('td', '', isoDay(item.trough)),
      element('td', '', item.recovered ? isoDay(item.recovered) : 'Sürüyor'));
    return row;
  }), 'rapor-dususler'));
}

function tradeSection({ total, net, rows }) {
  const many = new Set(rows.map(([symbol]) => symbol)).size > 1;
  const body = rows.map(([symbol, start, end, days, gain, worst]) => {
    const row = element('tr');
    const name = element('td', 'sol', symbol);
    name.translate = false;
    row.append(...(many ? [name] : []), element('td', 'sol', isoDay(start)), element('td', '', end ? isoDay(end) : 'Açık'),
      element('td', '', String(days)), element('td', '', percent(worst, true)), element('td', tone(gain), percent(gain, true)));
    return row;
  });
  const node = section(`İşlemler (${total})`, ...foldedTable([...(many ? ['Sembol'] : []), 'Giriş', 'Çıkış', 'İşlem günü', 'İçindeyken en kötü', 'Getiri'], body,
    'rapor-islemleri', FIRST_TRADES, (left) => `${left} işlem daha`));
  const cost = net ? 'Getiri işlem maliyeti dahildir.' : 'Getiri işlem maliyeti hariçtir.';
  return explained(node, rows.length < total ? `${cost} En yeni ${rows.length} işlem saklanır.` : cost);
}

/** Toplu ve çapraz testin sembol satırları. */
function batchSymbols(rows) {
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
  return section('Sembollere göre', ...foldedTable(['Sembol', 'Strateji', 'Al-tut', 'Sharpe', 'Al-tut Sharpe', 'Sortino', 'Kâr faktörü',
    WORST_BEST_LABEL, 'İşlem'], body, 'rapor-semboller', FIRST_SYMBOLS, moreSymbols));
}

function workshopSymbols(result) {
  const node = symbolsSection(result.details, Boolean(result.layers), FIRST_SYMBOLS);
  const note = node.querySelector(':scope > p');
  note.remove();
  return explained(node, note.textContent);
}

/** Aramanın öteki ayarları: ortalama, sağlamlık haritası ve bütün denemeler; hücreye ya da "Raporu aç"a basınca rapor o ayara geçer. */
function searchSections({ data }, switchTo) {
  const figures = wide(element('div', 'buyuk-rakamlar'));
  const map = element('div', 'param-harita');
  renderSearchFigures(figures, data.param_average, data.param_map);
  renderParamMap(map, data.param_map);
  const names = changingParams(data.candidates); // hücrede yalnız aramanın değiştirdiği sayılar yazar
  const byParams = new Map(data.candidates.map((run) => [paramsText(Object.fromEntries(names.map((name) => [name, run.code_params?.[name]]))), run.id]));
  map.addEventListener('click', ({ target }) => {
    const id = byParams.get(target.closest('td[data-params]')?.dataset.params);
    if (id !== undefined) switchTo(id);
  });
  return [...[figures, map].filter((box) => !box.hidden),
    wide(runsSection(data.candidates, { makeTable: table, makeSection: section, open: switchTo }))]; // G-1595
}

function noteSection(notes) {
  const list = element('ul', 'rapor-notlari');
  list.append(...notes.map((text) => element('li', '', text)));
  return section('Notlar', list);
}

/** Ölçü tablosuna sığmayanlar: riske göre fark, enflasyon ve öteki nakit hesabı (G-123). */
function measureRemarks({ result, edge }) {
  const { alt, real } = result;
  const lines = [];
  if (!isMissing(edge)) lines.push(`Aynı piyasa riskindeki al-tut'a göre yılda ${percent(edge, true)}`);
  if (real) {
    lines.push(`Reel getiri ${percent(result.metrics.real_total_return, true)} `
      + `(al-tut ${percent(result.benchmark.real_total_return, true)}; dönem enflasyonu ${percent(real.inflation, true)}, ${real.title})`);
  }
  if (alt) {
    lines.push(`${alt.cash === 'rate' ? 'Faizli' : 'Faizsiz'} hesapla: getiri ${percent(alt.metrics.total_return, true)} `
      + `(asıl hesapta ${percent(result.metrics.total_return, true)}), Sharpe ${decimal(alt.metrics.sharpe)} `
      + `(asıl ${decimal(result.metrics.sharpe)}); karar asıl hesapla verilir`);
  }
  return lines;
}

function childSection(children, { describe, open }) {
  const list = element('ul', 'gecmis-bagli');
  list.append(...children.map((child) => {
    const line = element('li');
    line.append(button('Aç', 'bagli-ac', () => open(recordKey(child))), ...describe(child));
    return line;
  }));
  return section('Bu sonuçtan yapılan testler', list);
}

function codeSection(code) {
  const text = element('pre', 'aday-kodu', localCode(code));
  text.translate = false; // kodun kendisi çevrilmez; hazır yorum satırları sayfanın dilinde (G-1359)
  return section('Kod', text);
}

/** `{nodes, draw}`: sırayla bütün bölümler; `draw()` eğriyi çizer (kutu ekrandayken). */
export function reportBody(item, source, view, rows, { describe, open, switchTo }) {
  const { candidate, record } = source;
  const result = candidate?.result;
  const parts = [];
  if (candidate && !result) {
    parts.push(wide(element('p', 'uyari-kutusu', `Hata: ${candidate.error}`)));
    if (source.data.candidates.length > 1) parts.push(...searchSections(source, switchTo));
    if (source.code) parts.push(wide(codeSection(source.code)));
    return { nodes: parts, draw: null };
  }
  const saved = result?.details ?? record?.detail ?? {};
  const versus = item.assumptions?.benchmark_label ?? 'Al-tut';
  const curve = curveBox(result ? result.curves : saved.curves, versus);
  const first = section('Sermaye eğrisi', curve.node);
  first.classList.add('rapor-egrisi');
  for (const text of first.querySelectorAll('.rapor-basligi, .egri-aciklamasi')) text.dataset.sonra = ''; // eğri yerine varınca
  parts.push(first, examSection(view));
  parts.push(wide(measureColumns(candidate ?? { result: { metrics: item.metrics, benchmark: item.benchmark, without_best: saved.without_best } }, versus)));
  if (result?.layers) parts.push(wide(section('Katmanlar', ...layerReport(result.layers)))); // G-1222
  if (saved.yearly?.length) parts.push(yearSection(saved.yearly, versus));
  if (result) parts.push(windowSection(result.windows));
  let falls = null;
  if (saved.drawdowns) falls = drawdownTable(saved.drawdowns);
  else if (result?.details) falls = drawdownSection(result.details); // eski kayıt: yalnız en büyüğü
  const beside = parts.filter((part) => !part.classList.contains('genis')).length % 2;
  if (falls) parts.push(beside ? falls : wide(falls)); // yanı boş kalacaksa tam genişlik
  if (saved.monthly?.length) parts.push(wide(section('Aylara göre getiri', monthTable(saved.monthly, saved.yearly))));
  if (saved.trade_list?.rows.length) parts.push(wide(tradeSection(saved.trade_list)));
  if (result?.details) parts.push(wide(workshopSymbols(result)));
  else if (saved.rows) parts.push(wide(batchSymbols(saved.rows)));
  if (candidate && item.kind === 'parametre') parts.push(...searchSections(source, switchTo));
  if (candidate) parts.push(wide(ideaSection(candidate)));
  if (source.code) parts.push(wide(codeSection(source.code)));
  const notes = (result ? [...(result.missing ?? []), ...measureRemarks(candidate), ...(result.notes ?? [])] : saved.notes) ?? [];
  if (notes.length) parts.push(wide(noteSection(notes)));
  const children = childrenOf(item, rows);
  if (children.length) parts.push(wide(childSection(children, { describe, open })));
  return { nodes: parts, draw: curve.draw };
}

/** "Şu sonuçtan gönderildi: …" satırı; kaynak silinmişse öyle yazar. */
export function originLine(item, rows, { describe, open }) {
  if (!item.origin) return [];
  const line = element('p', 'gecmis-kaynak', 'Şu sonuçtan gönderildi: ');
  const parent = rows.find((row) => recordKey(row) === originRow(item.origin));
  if (parent) line.append(...describe(parent), button('Kaynağı aç', 'kaynak-ac', () => open(originRow(item.origin))));
  else line.append(element('span', '', 'silinmiş kayıt'));
  return [line];
}

/** Adın yanındaki satır: hedef ve ayarlar. */
export function subtitle(item, source) {
  const params = Object.entries((isWorkshop(item) ? source.candidate.code_params : item.params) ?? {});
  return [item.target, params.map(([name, value]) => `${name} = ${value}`).join(', ')].filter(Boolean).join(' · ');
}
