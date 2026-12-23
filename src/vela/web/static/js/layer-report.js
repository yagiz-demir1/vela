// G-1222: katmanlı stratejinin (spot, vadeli, opsiyon) raporu: katman başına tek satır. Tek testin Sonuç sekmesi ve
// Strateji atölyesinin aday raporu aynı tabloyu kullanır. Hesap sunucuda (`engine/layers.py`, `research/layered.py`).

import { percent, decimal, isoDay, tone } from './format.js';
import { element } from './dom.js';

const HEADERS = [
  ['Katman', ''],
  ['Katkı (yıl)', 'Katmanın portföy getirisine yılda ortalama katkısı, maliyeti düşülmüş (yılların basit ortalaması)'],
  ['Maliyet (yıl)', 'İşlem maliyeti, vade geçişi ve opsiyonda alış satış farkı; sermayenin yüzdesi'],
  ['İşlem', 'Opsiyonda her vade ayrı işlemdir'],
  ['Kazanan', 'Kazandıran işlemlerin payı'],
];

/** Satırın adı: "Vadeli açığa satış, en çok 0,5 kat" gibi. */
function layerName(row) {
  if (row.kind === 'faiz') return 'Boştaki paranın faizi';
  if (row.kind === 'spot') return 'Spot';
  if (row.kind === 'vadeli') {
    const side = row.long && row.short ? 'Vadeli alış ve satış' : row.short ? 'Vadeli açığa satış' : 'Vadeli alış';
    return `${side}, en çok ${decimal(row.max_target)} kat`;
  }
  const what = `${row.short ? 'Satılan' : 'Alınan'} ${row.call ? 'alım' : 'satım'} opsiyonu`;
  return `${what}, kullanım ${percent(row.strike)}, ${Math.round(row.term)} gün`;
}

function layerRow(row) {
  const tr = element('tr');
  tr.append(element('th', '', layerName(row)), element('td', tone(row.contribution), percent(row.contribution, true)),
    element('td', '', row.cost === undefined ? '–' : percent(row.cost)),
    element('td', '', row.trades === undefined ? '–' : String(Math.round(row.trades))),
    element('td', '', row.kind === 'faiz' ? '–' : percent(row.win_rate)));
  return tr;
}

/** Opsiyonun primi ve geri geleni, vadelinin geçişi: tablonun altındaki cümleler (her biri ayrı çevrilir). */
function layerFacts(layers) {
  const facts = [];
  for (const row of layers.rows.filter(({ kind }) => kind === 'opsiyon')) {
    const kind = row.call ? 'Alım' : 'Satım';
    facts.push(row.short
      ? `${kind} opsiyonu satışı: yılda sermayenin ${percent(-row.premium)} kadarı prim alındı, ${percent(-row.payoff)} kadarı geri ödendi.`
      : `${kind} opsiyonu: yılda sermayenin ${percent(row.premium)} kadarı prim ödendi, ${percent(row.payoff)} kadarı geri geldi.`);
  }
  const futures = layers.rows.filter(({ kind }) => kind === 'vadeli');
  if (futures.length) {
    facts.push(`Vade geçişi: ${Math.round(futures.reduce((sum, row) => sum + row.rolls, 0))}.`,
      `En yüksek kaldıraç: ${decimal(layers.peak_leverage)} kat.`);
  }
  if (layers.symbols > 1) facts.push(`Değerler ${layers.symbols} sembolün ortalamasıdır.`);
  return facts;
}

/** Tablo, cümleler ve varsa teminat çağrısı uyarısı; katman yoksa boş liste. */
export function layerReport(layers) {
  if (!layers) return [];
  const table = element('table', 'veri-tablosu rapor-tablosu katman-tablosu');
  const head = element('tr');
  head.append(...HEADERS.map(([label, hint]) => {
    const th = element('th', '', label);
    if (hint) th.title = hint;
    return th;
  }));
  const thead = element('thead');
  thead.append(head);
  const body = element('tbody');
  body.append(...layers.rows.map(layerRow));
  table.append(thead, body);
  const frame = element('div', 'rapor-tablo-cercevesi');
  frame.append(table);
  const parts = [frame, ...layerFacts(layers).map((text) => element('p', 'soluk-not', text))];
  if (layers.margin_calls) {
    const days = layers.first_calls.map((call) => (layers.symbols > 1 ? `${call.symbol} ${isoDay(call.date)}` : isoDay(call.date)));
    parts.push(element('p', 'uyari-kutusu', `Teminat çağrısı: ${layers.margin_calls} kez pozisyon küçültüldü (ilkleri: ${days.join(', ')}).`));
  }
  return parts;
}
