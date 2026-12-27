// G-770 (13.12): Strateji fikirleri sayfasında seçili adayın ayrıntılı raporu ve raporu büyütme.
// Rapor: fikir (modelin kodun ilk satırına yazdığı yorum), parametreler, strateji / al-tut / fark ölçüleri (final
// dönem açıldıysa onun da sütunları), en büyük düşüşün tarihleri, yıllara göre getiri, kayan pencere yılları ve sembol
// kırılımı. Hesaplar sunucuda (`research/evaluate.py` → `details`); bu modül sadece gösterir. G-770'ten önce test
// edilen adaylarda `details` yoktur: o bölümler yerine kısa not yazılır.

import { beats, percent, decimal, isoDay, tied, tone } from './format.js';
import { $, element } from './dom.js';
import { BEST_TRADES_LABEL, bestTradesNote } from './best-trades.js';
import { layerReport } from './layer-report.js';
import { PROFIT_FACTOR_HINT, SORTINO_HINT, profitFactorText } from './trade-measures.js';
import { localCode } from './code-notes.js';
import { ordersRow } from './risk.js';

const BIG_CLASS = 'rapor-buyuk';
const DIRECTIONS = { uzun: 'Uzun', kisa: 'Kısa' };

// --- Yardımcılar -------------------------------------------------------------------

function cell(tag, text, className = '') {
  return element(tag, className, text);
}

export function table(headers, rows, className = '') {
  const node = element('table', `veri-tablosu rapor-tablosu ${className}`.trim());
  const head = element('thead');
  const headRow = element('tr');
  headRow.append(...headers.map((text) => cell('th', text)));
  head.append(headRow);
  const body = element('tbody');
  body.append(...rows);
  node.append(head, body);
  const frame = element('div', 'rapor-tablo-cercevesi');
  frame.append(node);
  return frame;
}

export function section(title, ...content) {
  const node = element('section', 'rapor-bolumu');
  node.append(element('h4', 'rapor-basligi', title), ...content);
  return node;
}

/** Yüzde hücresi: işaretli ve renkli (artı yeşil, eksi kırmızı). */
function signedCell(value) {
  return cell('td', percent(value, true), tone(value));
}

/** Modelin kodun ilk satırına yazdığı tek satırlık yorum (fikrin düz anlatımı); yoksa boş. Keşif satırı (G-771),
 * `#!` ve kodlama satırı atlanır; ilk kod satırından sonraki yorumlar fikir sayılmaz. */
export function ideaText(code) {
  for (const raw of (code ?? '').split('\n')) {
    const line = raw.trim();
    if (!line || line.startsWith('#!') || line.startsWith('# -*-') || line.startsWith('# Keşif listesi:')
      || line.startsWith('# Keşifteki eski üyeler:')) continue;
    return line.startsWith('#') ? line.replace(/^#+\s*/, '') : '';
  }
  return '';
}

// --- Bölümler ----------------------------------------------------------------------

export function ideaSection(candidate) {
  const result = candidate.result;
  const parts = [];
  const idea = ideaText(localCode(candidate.code));
  if (idea) {
    const text = element('p', 'rapor-fikir', idea);
    text.translate = false; // modelin yazdığı metin
    parts.push(text);
  }
  const facts = element('dl', 'rapor-bilgileri');
  const add = (label, value, translate = true) => {
    const dd = element('dd', '', value);
    dd.translate = translate;
    facts.append(element('dt', '', label), dd);
  };
  if (result?.direction && !result.layers) add('Yön', DIRECTIONS[result.direction] ?? result.direction);
  const params = Object.entries(result?.params ?? {});
  add('Parametreler', params.length ? params.map(([key, value]) => `${key} = ${value}`).join(', ') : '–', false);
  if (result?.first_date) add('Geliştirme dönemi', `${isoDay(result.first_date)} – ${isoDay(result.last_date)}`);
  if (candidate.final) add('Final dönem', `${isoDay(candidate.final.first_date)} – ${isoDay(candidate.final.last_date)}`);
  parts.push(facts);
  return section('Fikir ve kurallar', ...parts);
}

const METRIC_ROWS = [
  ['Toplam getiri', 'total_return', 'yuzde'],
  ['Yıllık getiri', 'annual_return', 'yuzde'],
  ['Yıllık oynaklık', 'annual_volatility', 'oynaklik'], // işaretsiz; farkı renklenmez (düşük oynaklık iyi ya da kötü değil)
  ['Sharpe', 'sharpe', 'sayi'],
  ['Sortino', 'sortino', 'sayi', SORTINO_HINT], // önceden test edilen adaylarda yok
  ['En büyük düşüş', 'max_drawdown', 'yuzde'],
  ['Reel getiri', 'real_total_return', 'yuzde'],
];

function metricText(value, kind) {
  if (kind === 'oynaklik') return percent(value);
  return kind === 'yuzde' ? percent(value, true) : decimal(value);
}

function differenceCell(value, kind) {
  if (kind === 'oynaklik') return cell('td', percent(value, true));
  return kind === 'yuzde' ? signedCell(value) : cell('td', decimal(value, true), tone(value));
}

/** Strateji, al-tut ve fark satırları; final dönem açıldıysa onun strateji ve al-tut sütunları da. */
function compareRows({ result, final }) {
  const rows = [];
  for (const [label, key, kind, hint] of METRIC_ROWS) {
    const ours = result.metrics[key];
    const theirs = result.benchmark[key];
    if (ours === undefined && theirs === undefined) continue; // eski hesapta reel getiri yok
    const row = element('tr');
    if (hint) row.title = hint;
    const difference = ours === null || theirs === null || ours === undefined || theirs === undefined
      ? null : ours - theirs;
    row.append(cell('th', label), cell('td', metricText(ours, kind)), cell('td', metricText(theirs, kind)),
      differenceCell(difference, kind));
    if (final) row.append(cell('td', metricText(final.metrics[key], kind)), cell('td', metricText(final.benchmark[key], kind)));
    rows.push(row);
  }
  return rows;
}

/** Yalnız stratejinin ölçüleri: [ad, değer, final dönemin değeri, ipucu]. */
function singleMeasures({ result, final }) {
  const details = result.details;
  const extra = [
    ['İşlem sayısı', String(result.metrics.trades), final ? String(final.metrics.trades) : null],
    ['Kazanan işlem oranı', percent(details?.win_rate ?? result.metrics.hit_rate), final ? percent(final.details?.win_rate) : null],
    ['Ortalama pozisyon süresi (gün)', decimal(details?.avg_hold_days), final ? decimal(final.details?.avg_hold_days) : null],
    ['Piyasada kalma', percent(details?.exposure), final ? percent(final.details?.exposure) : null],
  ];
  if (result.metrics.profit_factor !== undefined) { // G-1420; önceden test edilen adaylarda yok
    const rate = details?.win_rate ?? result.metrics.hit_rate;
    extra.push(['Kâr faktörü', profitFactorText(result.metrics.profit_factor, rate),
      final ? profitFactorText(final.metrics.profit_factor, final.details?.win_rate) : null, PROFIT_FACTOR_HINT]);
  }
  if (result.without_best) { // G-1012; önceden test edilen adaylarda yok
    extra.push([BEST_TRADES_LABEL, percent(result.without_best.total_return, true),
      final ? percent(final.without_best?.total_return, true) : null]);
  }
  return extra.filter(([, value]) => result.windows || value !== '–'); // Sonuç geçmişi (G-1262): bu ölçüler o kayıtta yok
}

const metricHeaders = (final, benchmarkName) => ['Ölçü', 'Strateji', benchmarkName, 'Fark', ...(final ? ['Final: strateji', 'Final: al-tut'] : [])];

/** Tablonun altı: gün içi emirler (G-1411) ve en iyi işlemlerin payı (G-1012). */
function measureNotes({ result }) {
  const best = bestTradesNote(result.without_best, result.metrics.total_return, result.benchmark.total_return);
  return [...(result.orders ? [ordersRow(result.orders)] : []),
    ...(best ? [element('p', best.warning ? 'uyari-kutusu' : 'soluk-not', best.text)] : [])];
}

function metricsSection(candidate) {
  const { final } = candidate;
  const rows = compareRows(candidate);
  for (const [label, value, finalValue, hint] of singleMeasures(candidate)) {
    const row = element('tr');
    if (hint) row.title = hint;
    row.append(cell('th', label), cell('td', value), cell('td', '–'), cell('td', ''));
    if (final) row.append(cell('td', finalValue), cell('td', '–'));
    rows.push(row);
  }
  return section('Özet ölçüler', table(metricHeaders(final, 'Al-tut'), rows, 'rapor-olculer'), ...measureNotes(candidate));
}

/** Rapor penceresindeki iki sütun (G-1822): solda al-tut'la karşılaştırma, sağda yalnız stratejinin ölçüleri. */
export function measureColumns(candidate, benchmarkName = 'Al-tut') {
  const { final } = candidate;
  const singles = singleMeasures(candidate).map(([label, value, finalValue, hint]) => {
    const row = element('tr');
    if (hint) row.title = hint;
    row.append(cell('th', label), cell('td', value), ...(final ? [cell('td', finalValue)] : []));
    return row;
  });
  const columns = element('div', 'rapor-olcu-sutunlari');
  columns.append(table(metricHeaders(final, benchmarkName), compareRows(candidate), 'rapor-olculer'),
    table(['Ölçü', 'Strateji', ...(final ? ['Final: strateji'] : [])], singles, 'rapor-olculer'));
  return section('Ölçüler', columns, ...(candidate.result.orders ? [ordersRow(candidate.result.orders)] : []));
}

export function drawdownSection(details) {
  const episode = details.drawdown;
  if (!episode) return section('En büyük düşüş', element('p', 'soluk-not', 'Bu dönemde sermaye hiç düşmedi.'));
  const facts = element('dl', 'rapor-bilgileri');
  const add = (label, value) => facts.append(element('dt', '', label), element('dd', '', value));
  add('Düşüş', percent(episode.depth, true));
  add('Tepe', isoDay(episode.peak));
  add('Dip', isoDay(episode.trough));
  add('Tepeden dibe', `${episode.days} işlem günü`);
  add('Toparlanma', episode.recovered ? isoDay(episode.recovered) : 'Dönem sonuna kadar toparlanmadı');
  return section('En büyük düşüş', facts);
}

function yearlySection(details) {
  const rows = details.yearly.map((year) => {
    const row = element('tr');
    const difference = year.strategy === null || year.benchmark === null ? null : year.strategy - year.benchmark;
    row.append(cell('th', String(year.year)), signedCell(year.strategy), signedCell(year.benchmark), signedCell(difference));
    return row;
  });
  const beaten = details.yearly.filter((y) => beats(y.strategy, y.benchmark)).length;
  const summary = element('p', 'soluk-not', `Al-tut'tan iyi yıl: ${beaten} / ${details.yearly.length}`);
  return section('Yıllara göre getiri', table(['Yıl', 'Strateji', 'Al-tut', 'Fark'], rows, 'rapor-yillar'), summary);
}

/** Eşit yıl ne kazanç ne kayıptır (G-1366). */
function betterCell(window) {
  if (tied(window.strategy, window.benchmark)) return cell('td', '=', 'soluk-not');
  return cell('td', window.beat ? '✓' : '✗', window.beat ? 'yukari' : 'asagi');
}

function windowsSection(result) {
  if (!result.windows.length) {
    return section('Kayan pencere (3 yıl eğitim, 1 yıl test)',
      element('p', 'soluk-not', 'Geliştirme dönemi kısa: en az 4 yıl veri gerekir.'));
  }
  const rows = result.windows.map((window) => {
    const row = element('tr');
    row.append(cell('th', `${isoDay(window.start)} – ${isoDay(window.end)}`), signedCell(window.strategy),
      signedCell(window.benchmark), betterCell(window));
    return row;
  });
  return section('Kayan pencere (3 yıl eğitim, 1 yıl test)',
    table(['Test yılı', 'Strateji', 'Al-tut', 'Daha iyi'], rows, 'rapor-pencereler'));
}

/** Tablonun ilk `limit` satırı ve altında gerisini açan düğme; satırlar azsa düğme yok. `text(kalan)`: düğmenin yazısı. */
export function foldedTable(headers, rows, className, limit, text) {
  const frame = table(headers, rows.slice(0, limit), className);
  if (rows.length <= limit) return [frame];
  const more = element('button', 'dugme', text(rows.length - limit));
  more.type = 'button';
  more.dataset.islem = 'gerisi';
  more.addEventListener('click', () => {
    frame.querySelector('tbody').append(...rows.slice(limit));
    more.remove();
  });
  return [frame, more];
}

export const moreSymbols = (left) => `${left} sembol daha`;

/** Sembol kırılımı; `limit`: önce bu kadar satır (rapor penceresi). */
export function symbolsSection(details, layered, limit = Infinity) {
  const gap = (item) => (item.strategy ?? 0) - (item.buy_hold ?? 0);
  const sorted = [...details.symbols].sort((a, b) => gap(b) - gap(a)); // al-tut'u en çok geçen üstte
  const rows = sorted.map((item) => {
    const row = element('tr');
    const name = cell('th', item.symbol);
    name.translate = false;
    const difference = item.strategy === null || item.buy_hold === null ? null : item.strategy - item.buy_hold;
    row.append(name, signedCell(item.strategy), signedCell(item.buy_hold), signedCell(difference),
      cell('td', String(item.trades)), cell('td', percent(item.win_rate)), cell('td', percent(item.exposure)));
    return row;
  });
  const beaten = details.symbols.filter((s) => s.strategy !== null && s.buy_hold !== null && s.strategy > s.buy_hold).length;
  const note = element('p', 'soluk-not', (layered ? 'Her sembol kendi hesabında; işlem maliyeti ve nakit faizi dahil. '
    : details.symbols_cash ? 'Her sembol tek başına; işlem maliyeti hariç, nakit faizi dahil. '
      : 'Her sembol tek başına; işlem maliyeti ve nakit faizi hariç. ')
    + `Al-tut'tan iyi sembol: ${beaten} / ${details.symbols.length}`);
  return section('Sembollere göre',
    ...foldedTable(['Sembol', 'Strateji', 'Al-tut', 'Fark', 'İşlem', 'İsabet', 'Piyasada'], rows, 'rapor-semboller', limit, moreSymbols), note);
}

/** Seçili adayın rapor bölümleri (hatalı adayda boş liste). `id`: rapor kutusunun kimliği. */
export function reportSections(candidate, id = 'aday-raporu') {
  const result = candidate.result;
  if (!result) return [];
  const parts = [ideaSection(candidate), metricsSection(candidate)];
  if (result.layers) parts.push(section('Katmanlar', ...layerReport(result.layers))); // G-1222
  const details = result.details;
  if (details) parts.push(drawdownSection(details), yearlySection(details));
  parts.push(windowsSection(result));
  if (details) parts.push(symbolsSection(details, Boolean(result.layers)));
  else parts.push(element('p', 'soluk-not', 'Bu aday raporun ayrıntılı sürümünden önce test edildi: yıllar, sembol '
    + 'kırılımı ve düşüş tarihleri için fikri yeniden test et.'));
  const wrapper = element('div', 'rapor-bolumleri');
  wrapper.id = id;
  wrapper.append(...parts);
  return [wrapper];
}

// --- Büyütme -----------------------------------------------------------------------

export const reportIsBig = () => $('arastirma').classList.contains(BIG_CLASS);

function updateButton(button) {
  const big = reportIsBig();
  button.textContent = big ? '⤡ Küçült' : '⤢ Büyüt';
  button.title = big ? 'Raporu yan panele geri al (Esc)' : 'Raporu bütün sayfada aç';
  button.setAttribute('aria-pressed', String(big));
}

export function setReportBig(big, onChange) {
  $('arastirma').classList.toggle(BIG_CLASS, big);
  const button = $('rapor-buyut');
  if (button) updateButton(button);
  onChange?.();
}

/** Rapor başlığındaki büyüt / küçült düğmesi. `onChange`: grafik yeniden boyutlansın diye. */
export function maximizeButton(onChange) {
  const button = element('button', 'dugme');
  button.type = 'button';
  button.id = 'rapor-buyut';
  updateButton(button);
  button.addEventListener('click', () => setReportBig(!reportIsBig(), onChange));
  return button;
}

/** Esc büyük raporu küçültür (sayfa açıkken ve başka bir pencere/menü açık değilken). */
export function setupReportKeys(onChange) {
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || event.defaultPrevented || !reportIsBig()) return;
    if (document.body.dataset.sayfa !== 'arastirma' || document.querySelector('dialog[open]')) return;
    // görünür açık menü/açılır pencere varsa Esc onundur (gizli üst kısımdaki "Ayarlar" sayılmaz)
    if ([...document.querySelectorAll('[aria-expanded="true"]')].some((node) => node.offsetParent !== null)) return;
    if (event.target instanceof Element && event.target.closest('input, textarea, select')) return; // yazarken Esc
    setReportBig(false, onChange);
  });
}
