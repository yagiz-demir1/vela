// Raporun ortak bölümleri (G-770, G-1822): fikir (modelin kodun ilk satırına yazdığı yorum) ve parametreler, strateji /
// al-tut / fark ölçüleri (final dönem açıldıysa onun da sütunları), en büyük düşüş ve sembol kırılımı. Hesaplar sunucuda
// (`research/evaluate.py` → `details`); bu modül sadece gösterir. Bölümleri `report-content.js` dizer.

import { percent, decimal, isoDay, tone } from './format.js';
import { element } from './dom.js';
import { BEST_TRADES_LABEL } from './best-trades.js';
import { PROFIT_FACTOR_HINT, SORTINO_HINT, profitFactorText } from './trade-measures.js';
import { localCode } from './code-notes.js';
import { ordersRow } from './risk.js';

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

/** Sembol kırılımı; `limit`: önce bu kadar satır. */
export function symbolsSection(details, layered, limit) {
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
