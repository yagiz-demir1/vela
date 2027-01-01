// Olaylar → olay türü tablosu (G-1608): bir türün bütün örnekleri, olaydan 1 gün, 1 hafta ve 1 ay sonrası.
// Sayılar `/api/world-events/types/{tür}`den gelir. Sonraki değişimdir, neden söylemez: "etkiledi" ya da "neden oldu" yazılmaz.

import { change, jumpButton, marketName, ownText } from './event-parts.js';
import { element, span, tipMark } from './dom.js';
import { isoDay } from './format.js';
import { languageChoice, locale, t } from './i18n.js';

const SPANS = [['d1', '1 gün'], ['d5', '1 hafta'], ['d20', '1 ay']];
const UNCOUNTED = { 'd1 d5 d20': 'hesaba katılmadı', 'd5 d20': '1 hafta ve 1 ay hesaba katılmadı', d20: '1 ay hesaba katılmadı' };

const tableName = (symbol) => (symbol === 'own' ? 'Kendi endeksi' : marketName(symbol));

/** 0,0002 → "<%0,1": olasılık hiçbir zaman sıfır değildir. */
export function chanceText(chance) {
  const text = (value) => value.toLocaleString(locale(), { style: 'percent', maximumFractionDigits: value < 0.1 ? 1 : 0 });
  return chance < 0.001 ? `<${text(0.001)}` : text(chance);
}

function luckText({ tests, found, expected }) {
  return `Bütün türlerde ${tests} hesap var; %5'in altında ${found} tane, yalnız şansla beklenen ${expected.toLocaleString(locale())}.`;
}

/** Tablonun üstündeki cümleler: önce sonuç; düşük olasılık çıktıysa yanında yalnız şansla kaç tane beklendiği. */
export function verdict(summary, luck) {
  const count = Math.max(...SPANS.map(([key]) => summary[key].n));
  if (!count) return ['Bu piyasada sayılabilen örnek yok.'];
  const measured = SPANS.filter(([key]) => summary[key].chance !== null);
  if (!measured.length) return [`${count} örnek var: genel bir sonuç için az.`];
  const low = measured.filter(([key]) => summary[key].chance < luck.limit).map(([, name]) => t(name));
  if (!low.length) return [`${count} örnek: sonrasındaki hareket şanstan ayırt edilmiyor.`];
  return [`${count} örnek: şans olasılığı şu sürede düşük: ${low.join(', ')}.`, luckText(luck)];
}

/** Örneğin tarihinin yanına yazılanlar: ölçülen başka piyasa ve özetin saymadığı süreler. */
export function exampleNotes(row, market) {
  if (row.d1 === null) return ['fiyat yok'];
  const skipped = SPANS.map(([key]) => key).filter((key) => row[key] !== null && !row.counted.includes(key)).join(' ');
  return [row.symbol === market ? null : marketName(row.symbol), skipped && (UNCOUNTED[skipped] ?? 'hesaba katılmadı')].filter(Boolean);
}

function cells(values) {
  return values.map((value) => {
    const cell = element('td');
    cell.append(value);
    return cell;
  });
}

function summaryRow(name, summary, show, tip) {
  const row = element('tr', 'olaylar-ozet');
  const heading = element('td', '', name);
  if (tip) heading.append(tipMark(tip));
  row.append(heading, ...cells(SPANS.map(([key]) => show(summary[key]))));
  return row;
}

function exampleRow(row, record, market) {
  const node = element('tr', 'olaylar-ornek');
  const name = element('td');
  const detail = element('small');
  detail.append(ownText('span', '', isoDay(row.date)), ...exampleNotes(row, market).flatMap((note) => [' · ', span('', note)]));
  name.append(jumpButton(record, record.title[languageChoice()]), detail);
  const moves = cells(SPANS.map(([key]) => change(row[key])));
  moves.forEach((cell, i) => cell.classList.toggle('sayilmaz', row[SPANS[i][0]] !== null && !row.counted.includes(SPANS[i][0])));
  node.append(name, ...moves);
  return node;
}

function table({ symbol, rows, summary }, luck, byId) {
  const node = element('table', 'olaylar-tur-tablosu');
  const head = element('thead');
  const names = element('tr');
  names.append(element('th'), ...SPANS.map(([, name]) => element('th', '', name)));
  head.append(names);
  const top = element('tbody');
  top.append(
    summaryRow('Ortadaki değer', summary, ({ median }) => change(median)),
    summaryRow('Yükselen', summary, ({ up, n }) => (n ? `${up}/${n}` : '–')),
    summaryRow('Şans olasılığı', summary, ({ n, chance }) => {
      if (chance !== null) return ownText('span', '', chanceText(chance));
      return n ? span('olaylar-soluk', 'örnek az') : '–';
    }, `Rastgele günlerde de ortadaki değer bu kadar uç çıkar mıydı? ${luckText(luck)}`),
  );
  const examples = element('tbody');
  examples.append(...rows.map((row) => exampleRow(row, byId(row.id), symbol)));
  node.append(head, top, examples);
  return node;
}

function marketPicker(markets, chosen) {
  const group = element('div', 'olaylar-piyasalar');
  group.setAttribute('role', 'group');
  group.setAttribute('aria-label', 'Piyasa');
  group.append(...markets.map(({ symbol }) => {
    const button = element('button', '', tableName(symbol));
    button.type = 'button';
    button.dataset.piyasa = symbol;
    button.setAttribute('aria-pressed', String(symbol === chosen));
    return button;
  }));
  return group;
}

/** Tür ekranının başlık altı: sonuç cümlesi, piyasa seçimi ve tablo. `symbol` bu türde yoksa ilk piyasa açılır; `ask` açılan
 *  piyasanın soru düğmesini ve yazısını verir. */
export function typeTable({ markets, luck, until }, symbol, byId, ask) {
  if (!markets.length) return [element('p', 'olaylar-metin', 'Fiyatlar alınamadı')];
  const market = markets.find((one) => one.symbol === symbol) ?? markets[0];
  const text = element('p', 'olaylar-metin');
  text.append(...verdict(market.summary, luck).flatMap((sentence) => [span('', sentence), ' ']));
  const card = element('div', 'olaylar-kutu olaylar-piyasa');
  const heading = element('h2');
  heading.append(span('', `Sonrasında ${tableName(market.symbol)}`), tipMark(until
    ? `Olaydan önceki son kapanışa göre değişim; nedeni kanıtlamaz. ${isoDay(until)} ve sonrası soluk yazılır, hesaba katılmaz: o dönem son sınama için ayrıldı.`
    : 'Olaydan önceki son kapanışa göre değişim; nedeni kanıtlamaz.'));
  card.append(heading, table(market, luck, byId));
  const picker = marketPicker(markets, market.symbol);
  const [button, note] = ask(market.symbol);
  const row = element('div', 'olaylar-secim');
  row.append(picker, button);
  return [text, row, note, card];
}
