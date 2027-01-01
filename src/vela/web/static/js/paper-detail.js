// G-1150 (23.12): açık takibin ayrıntısı. Kayıt anındaki sinyallerin sonucu, aynı kodun bugünkü veriyle aynı
// günlerdeki geçmiş testiyle yan yana gelir (`GET /api/paper/{id}`); uyuşmayan günler ve sanal işlemler altındadır.
// İstek fiyat okur ve stratejiyi çalıştırır: sadece satıra basılınca gider. Satırın altında açılır (row-summary.js).

import { fetchPaperDetail } from './api.js';
import { assumptionsLabel } from './assumptions.js';
import { card, element, messageRow } from './dom.js';
import { formatPrice, isMissing, isoDay, percent, tone } from './format.js';

const MAX_ROWS = 50; // tablo başına satır; fazlası sayıyla söylenir

/** Satırın altında açılan kutu; `onDays(gün sayısı)`: kayıt okununca (arka planda yeni gün yazılmış olabilir). */
export function paperDetail(id, onDays) {
  const node = element('div', 'takip-ayrinti');
  node.setAttribute('aria-live', 'polite');
  node.append(element('p', 'soluk-not', 'Geçmiş testle karşılaştırılıyor…'));
  fetchPaperDetail(id).then((detail) => {
    if (!node.isConnected) return; // bu arada kapandı
    node.replaceChildren(...detailParts(detail));
    onDays(detail.days);
  }).catch((error) => node.replaceChildren(element('p', 'uyari-kutusu', error.message)));
  return { node };
}

function untranslated(className, text) {
  const cell = element('td', className, text);
  cell.translate = false;
  return cell;
}

function returnCell(value) {
  return element('td', `sayi ${isMissing(value) ? '' : tone(value)}`, isMissing(value) ? '–' : percent(value, true));
}

const returnCard = (label, value) => card(label, isMissing(value) ? '–' : percent(value, true), isMissing(value) ? '' : tone(value));

/** Birden çok sembolde aynı gün her sembol için ayrı sayılır: uyuşmayan / karşılaştırılan. */
function mismatchCard(detail) {
  const compared = detail.symbols_detail.reduce((sum, item) => sum + (isMissing(item.mismatch_days) ? 0 : item.days), 0);
  const result = card('Uyuşmayan gün', compared ? `${detail.mismatch_days} / ${compared}` : '–', detail.mismatch_days ? 'eksi' : '');
  result.title = 'Uyuşmayan / karşılaştırılan; her sembolün her günü ayrı sayılır';
  return result;
}

function table(headers, rows, empty) {
  const head = element('tr');
  head.append(...headers.map((text) => element('th', '', text)));
  const thead = element('thead');
  thead.append(head);
  const tbody = element('tbody');
  tbody.append(...(rows.length ? rows.slice(0, MAX_ROWS) : [messageRow(empty, headers.length)]));
  const result = element('table', 'veri-tablosu');
  result.append(thead, tbody);
  const frame = element('div', 'tablo-cercevesi');
  frame.append(result);
  return frame;
}

function cells(...items) {
  const row = element('tr');
  row.append(...items);
  return row;
}

const position = (value, decimals = 2) => element('td', 'sayi', formatPrice(value, decimals));

/** Küçük fiyatlar (döviz, kripto) iki basamakta kaybolur: 1,0853 → 4, 0,00001234 → 8 basamak. */
export function tradePriceDecimals(price) {
  const size = Math.abs(price);
  if (size >= 10) return 2;
  return size >= 0.1 ? 4 : 8;
}

/** İki pozisyon iki basamakta aynı yazılıyorsa farkı gösterecek kadar basamak. */
export function positionDecimals(first, second) {
  let decimals = 2;
  if (first === second) return decimals; // G-1451: kapanış pozisyonu aynı, gün içi emir farklı
  while (decimals < 9 && first.toFixed(decimals) === second.toFixed(decimals)) decimals += 1;
  return decimals;
}

function mismatchRow(item) {
  const decimals = positionDecimals(item.paper, item.backtest);
  return cells(element('td', '', isoDay(item.date)), untranslated('', item.symbol), position(item.paper, decimals),
    position(item.backtest, decimals), ...(item.withFills ? [fillsCell(item.paper_fills), fillsCell(item.backtest_fills)] : []));
}

// G-1451: gün içi emirler (sunucudaki `engine/orders.py` nedenleri)
const FILL_NAMES = { limit: 'Limitli giriş', 'zarar kes': 'Zarar kes', 'kâr al': 'Kâr al', 'takip eden stop': 'Takip eden stop' };

const fillsCell = (names) => element('td', '', (names ?? []).map((name) => FILL_NAMES[name] ?? name).join(' · ') || '–');

function tradeRow(item) {
  const day = element('td', '', isoDay(item.date));
  if (item.late) {
    const late = element('span', 'soluk-not', '(geç)');
    late.title = 'Kapanıştan bir günden fazla sonra yazıldı (uygulama kapalıydı); o anda bu sinyalle işlem yapılamazdı.';
    day.append(' ', late);
  }
  return cells(day, untranslated('', item.symbol), position(item.from), position(item.to),
    element('td', 'sayi', formatPrice(item.price, tradePriceDecimals(item.price))),
    ...(item.withReason ? [element('td', '', FILL_NAMES[item.reason] ?? 'Kapanışta')] : []));
}

/** Takibin hesabı (G-2153); varsayımsız eski takipte piyasa maliyeti ve faizsiz nakit. */
function rulesLine({ assumptions, not_followed: missed }) {
  const rules = assumptions ?? { execution: 'close', currency: 'local', costs: 'market', shorts: 'market' };
  const parts = [assumptionsLabel(rules)];
  if (rules.costs === 'fixed') parts.push(`${rules.cost_bps} bps`);
  if (rules.cash !== 'rate') parts.push('nakit faizsiz');
  const line = element('p', 'soluk-not takip-varsayimi', parts.join(' · '));
  return missed.length ? [line, element('p', 'uyari-kutusu', 'Test başka işlem zamanı ya da para birimiyle yapılmıştı; takip kapanışta ve yerel parada hesaplanır.')] : [line];
}

function detailParts(detail) {
  if (!detail.days) return [element('p', 'soluk-not', 'Henüz kayıt yok. İlk gün, takip başladıktan sonraki ilk kapanışta yazılır.'), ...rulesLine(detail)];
  const parts = [];
  const cards = element('div', 'kartlar');
  cards.append(
    returnCard('Canlı kayıt', detail.paper_return_compared ?? detail.paper_return),
    returnCard('Geçmiş test, aynı günler', detail.backtest_return),
    returnCard('Al-tut', detail.bench_return),
    mismatchCard(detail),
  );
  parts.push(cards, ...rulesLine(detail));
  if (!isMissing(detail.bench_today) && !isMissing(detail.bench_return) && Math.abs(detail.bench_today - detail.bench_return) > 0.0005) {
    // G-1198: iki al-tut değeri ayrı ayrı gösterilirdi; kart listedekiyle aynı, fark burada açıklanır
    parts.push(element('p', 'soluk-not', `Al-tut kayıtlı kapanışlarla hesaplanır (listedekiyle aynı). Bugünkü veriyle ${percent(detail.bench_today, true)} çıkar: kaynak fiyatları sonradan düzeltmiş (temettü, bölünme ya da gün içi kaydedilmiş kapanış).`));
  }
  if (detail.mismatch_days) {
    parts.push(element('p', 'uyari-kutusu', 'Uyuşmayan gün: kayıtlı sinyal bugünkü hesaptan farklı. Kod geleceğe '
      + 'bakıyor ya da veri düzeltilmiş; geçmiş test sonucuna güvenme.'));
  } else if (!isMissing(detail.backtest_return)) {
    parts.push(element('p', 'soluk-not', 'Karşılaştırılan bütün günlerde canlı sinyal geçmiş testle aynı. Bu, testin '
      + 'geleceğe bakmadığını destekler; stratejinin kazandıracağını göstermez.'));
  }
  if (Object.keys(detail.errors).length) {
    parts.push(element('p', 'soluk-not', 'Karşılaştırılamayan semboller:'));
    for (const [symbol, message] of Object.entries(detail.errors)) {
      const line = element('p', 'soluk-not');
      const code = element('span', '', symbol);
      code.translate = false;
      line.append(code, ' ', element('span', '', message));
      parts.push(line);
    }
  }
  parts.push(table(['Sembol', 'Gün', 'Canlı kayıt', 'Geçmiş test', 'Al-tut', 'Uyuşmayan gün'],
    detail.symbols_detail.map((item) => cells(untranslated('', item.symbol), element('td', 'sayi', String(item.days)),
      returnCell(item.paper_return), returnCell(item.backtest_return), returnCell(item.bench_return),
      element('td', 'sayi', isMissing(item.mismatch_days) ? '–' : String(item.mismatch_days)))), ''));
  if (detail.mismatch_days) {
    parts.push(element('span', 'kucuk-baslik', 'Uyuşmayan günler'));
    const withFills = Boolean(detail.order_note);
    parts.push(table(['Tarih', 'Sembol', 'Canlı pozisyon', 'Testteki pozisyon', ...(withFills ? ['Canlı gün içi emir', 'Testteki gün içi emir'] : [])],
      detail.mismatches.map((item) => mismatchRow({ ...item, withFills })), ''));
  }
  parts.push(element('span', 'kucuk-baslik', 'Sanal işlemler'));
  const withReason = Boolean(detail.order_note); // emirli stratejide işlemin gün içinde mi kapanışta mı olduğu yazar
  if (withReason) parts.push(element('p', 'soluk-not', detail.order_note));
  parts.push(table(['Tarih', 'Sembol', 'Önceki pozisyon', 'Yeni pozisyon', 'Fiyat', ...(withReason ? ['İşlem nedeni'] : [])],
    detail.trades.map((item) => tradeRow({ ...item, withReason })),
    'Henüz işlem yok (pozisyon değişmedi).'));
  if (Math.max(detail.trades.length, detail.mismatch_days, detail.symbols_detail.length) > MAX_ROWS) {
    parts.push(element('p', 'soluk-not', `Tabloların her birinde ilk ${MAX_ROWS} satır gösterilir.`));
  }
  return parts;
}
