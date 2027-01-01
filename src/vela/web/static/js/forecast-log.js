// Nedensellik'te her cevabın türü (açıklama, ilişki, tahmin) ve tahmin kaydı (G-2149). Kayıt sunucudadır (`causal/forecasts.py`).

import { fetchForecasts, scoreForecasts } from './api.js';
import { points, rangeText } from './causality-parts.js';
import { $, element, span, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { isoDay } from './format.js';
import { t } from './i18n.js';
import { amount, NAMES } from './series.js';

const KINDS = {
  explanation: ['Açıklama', 'Geçmiş hareketin olası nedeni. Gelecek için bir şey söylemez.'],
  relation: ['İlişki', 'Geçmişte birlikte oynama. Neden olduğunu kanıtlamaz, gelecek için bir şey söylemez.'],
  forecast: ['Tahmin · Doğrulanmadı', 'İleriye bakar: kaydedilir, süresi dolunca puanlanır. İsabet, 12 ayrı haftadan en az 30 sonuç birikince yazılır. Yönü şans da yarı yarıya tutturur.'],
};
const LISTED = 10;

/** Cevabın türü; `track`: bu tür tahminlerin bugüne kadarki isabeti. */
export function kindBadge(kind, track) {
  const [name, tip] = KINDS[kind];
  const box = span(`nedensel-turu ${kind}`);
  box.append(span('', kind === 'forecast' && track?.enough ? `Tahmin · ${track.judged} sonucun ${track.hits} tanesi tuttu` : name), tipMark(tip));
  return box;
}

let names; // {symbol: sembol → ad, link: (veri, sembol) → ad}
let scoredOn = '';

// G-2277: uzun sürelerin hepsi 4 hafta içinde aranır; hangi sürenin kalanı olduğu da yazılır
const REST = { '1m': 'Son 1 ayın kalanı, 4 haftada', '3m': 'Son 3 ayın kalanı, 4 haftada', '6m': 'Son 6 ayın kalanı, 4 haftada' };

const about = {
  linked: ({ about: { link, span: length, weeks }, symbol }) => [names.link(link, symbol), REST[length] ?? `${weeks} hafta`],
  ask: ({ about: { cause, target, weeks } }) => [`${t(NAMES[cause])} → ${t(NAMES[target] ?? (target === 'stock_rel' ? 'Hisse, borsadan farkı' : 'Hisse'))}`, `${weeks} hafta`],
  similar: ({ about: { days } }) => ['Benzer geçmiş günler', `${days} gün`],
};

function stateOf({ state, score, due }) {
  if (score) {
    if (score.hit === null) return [score.inside ? 'Aralıkta' : 'Aralık dışı', ''];
    return [score.hit ? 'Tuttu' : 'Tutmadı', ''];
  }
  return ['Doğrulanmadı', state === 'condition' ? 'Neden bekleniyor' : state === 'late' ? 'Sonucu okunamadı' : rangeText('full', due, due)];
}

function forecastRow(one) {
  const row = element('tr');
  const what = element('td');
  const [subject, length] = about[one.source](one);
  if (one.symbol) what.append(ownText('b', '', names.symbol(one.symbol)), ...(one.sector ? [' · ', span('', 'Sektörü')] : []), element('br'));
  what.append(span('', subject), ' · ', span('', length));
  const size = (value) => (one.unit === 'bp' ? amount('tcmb', value) : points(value));
  const [name, note] = stateOf(one);
  const state = element('td');
  state.append(element('b', '', name));
  if (note) state.append(element('br'), span('nedensel-soluk', note));
  row.append(ownText('td', '', isoDay(one.base)), what, ownText('td', '', size(one.expected)), ownText('td', '', one.score ? size(one.score.actual) : '—'), state);
  return row;
}

function table(rows) {
  const node = element('table');
  const [top, body, head] = [element('thead'), element('tbody'), element('tr')];
  head.append(...['Tarih', 'Tahmin', 'Beklenen', 'Gerçekleşen', 'Durum'].map((text) => element('th', '', text)));
  top.append(head);
  body.append(...rows.map(forecastRow));
  node.append(top, body);
  return node;
}

function draw({ rows, damaged }) {
  const box = $('nedensel-tahminler');
  box.hidden = !rows.length && !damaged;
  if (box.hidden) return;
  const title = element('h2', '', 'Tahmin kaydı');
  title.append(tipMark('Her tahmin burada durur, sonradan değişmez. Sonuç, yazılırken bilinen son kapanıştan başlar; bir veriye bağlıysa borsanın etkisi çıkarılır.'));
  const nodes = [title];
  if (damaged) nodes.push(element('p', 'nedensel-soluk', `Kayıtta ${damaged} yer sonradan değişmiş ya da eksik; bozuk satırlar sayılmadı.`));
  if (rows.length) nodes.push(table(rows.slice(0, LISTED)));
  if (rows.length > LISTED) {
    const more = element('details');
    more.append(element('summary', '', 'Öncekileri listele'), table(rows.slice(LISTED)));
    nodes.push(more);
  }
  box.replaceChildren(...nodes);
}

/** Kaydı çizer; günde bir kez süresi dolan tahminleri puanlatır. Kayıt okunamazsa bölüm gizli kalır, ölçüm durur. */
export async function showForecasts() {
  try {
    draw(await fetchForecasts());
    const today = new Date().toDateString();
    if (scoredOn === today) return;
    scoredOn = today;
    if ((await scoreForecasts()).scored) draw(await fetchForecasts());
  } catch {
    $('nedensel-tahminler').hidden = true; // eski liste güncel sanılmasın
    scoredOn = '';
  }
}

export const setupForecasts = (found) => { names = found; };
