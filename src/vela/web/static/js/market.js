// Piyasa özeti sayfası (06.12): endeksler, döviz, emtia, tahvil getirileri (07.12) ve politika faizleri tek ekranda.
// Hesaplar sunucuda (vela.data.market_summary, G-134). Her grup ayrı istenir: biri gecikirse ötekiler beklemez.

import { fetchMarketGroup, fetchMarketRates } from './api.js';
import { changeText, decimal, tone, isoDay, formatPrice, withPercent, rateText } from './format.js';
import { $, element, setBoxStatus } from './dom.js';
import { bindPageButton, showPage } from './pages.js';

const GROUPS = ['endeksler', 'doviz', 'emtia', 'tahvil'];
const PERIODS = [['1g', '1g'], ['1h', '1h'], ['1a', '1a'], ['3a', '3a'], ['ybb', 'YBB'], ['1y', '1y']];
const SVG = 'http://www.w3.org/2000/svg';
const UP = '#26a69a';
const DOWN = '#ef5350';
let openSymbol = () => {};
let request = 0;

function setStatus(text, kind) {
  setBoxStatus('piyasa-durum', text, kind);
}

/** Küçük çizgi grafik: değerler kutuya sığdırılır; son değer ilkten büyükse yeşil, küçükse kırmızı. */
export function sparkPoints(values, width = 110, height = 26, pad = 2) {
  if (!Array.isArray(values) || values.length < 2) return '';
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const step = (width - 2 * pad) / (values.length - 1);
  return values.map((value, i) => {
    const x = pad + i * step;
    const y = pad + (height - 2 * pad) * (1 - (value - min) / span);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');
}

function sparkline(values) {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('class', 'kivilcim');
  svg.setAttribute('viewBox', '0 0 110 26');
  svg.setAttribute('aria-hidden', 'true');
  const points = sparkPoints(values);
  if (points) {
    const line = document.createElementNS(SVG, 'polyline');
    line.setAttribute('points', points);
    line.setAttribute('stroke', values.at(-1) >= values[0] ? UP : DOWN);
    svg.append(line);
  }
  return svg;
}

function groupTable(group) {
  const table = element('table', 'veri-tablosu aday-tablosu piyasa-tablosu');
  table.dataset.grup = group.group;
  const head = element('tr');
  for (const title of [group.title, 'Ad', 'Son', ...PERIODS.map(([, label]) => label), 'Son 90 gün', 'Tarih']) {
    head.append(element('th', title === 'Son 90 gün' ? 'sola' : '', title));
  }
  const thead = element('thead');
  thead.append(head);
  const body = element('tbody');
  for (const item of group.rows) {
    const row = element('tr');
    row.append(element('td', '', item.symbol), element('td', 'ad', item.name ?? ''));
    if (item.error) {
      const cell = element('td', 'soluk-not', item.error);
      cell.colSpan = PERIODS.length + 3;
      row.append(cell);
    } else {
      row.dataset.sembol = item.symbol;
      row.title = `${item.symbol} grafiğini aç`;
      row.addEventListener('click', () => {
        showPage(null);
        openSymbol(item.symbol);
      });
      // Tahvil getirisi (unit "puan"): son değer yüzde, değişimler puan.
      const last = item.unit === 'puan' ? withPercent(decimal(item.last)) : formatPrice(item.last, item.last < 10 ? 4 : 2);
      row.append(element('td', '', last));
      for (const [key] of PERIODS) row.append(element('td', tone(item[key]), changeText(item[key], item.unit)));
      const spark = element('td');
      spark.append(sparkline(item.spark));
      row.append(spark, element('td', 'ad', isoDay(item.last_date)));
    }
    body.append(row);
  }
  table.append(thead, body);
  const frame = element('div', 'tablo-cercevesi');
  frame.append(table);
  return frame;
}

function rateCard(item) {
  const card = element('div', 'faiz-karti');
  card.dataset.para = item.currency;
  card.append(element('div', 'ad', `Politika faizi · ${item.title}`));
  if (item.rate === null || item.rate === undefined) {
    card.append(element('div', 'ayrinti', item.error ?? 'Veri yok.'));
    return card;
  }
  card.append(element('div', 'oran', withPercent(rateText(item.rate))));
  let detail = `${isoDay(item.since)} tarihinden beri`;
  if (item.change) detail += ` · önceki ${withPercent(rateText(item.previous))} (${decimal(item.change, true)} puan)`;
  card.append(element('div', 'ayrinti', detail));
  return card;
}

async function load() {
  const current = ++request;
  const box = $('piyasa-gruplari');
  setStatus('Yükleniyor… (ilk açılışta veriler indirilir, biraz sürebilir)', 'calisiyor');
  fetchMarketRates()
    .then((rates) => { if (current === request) $('piyasa-faizler').replaceChildren(...rates.map(rateCard)); })
    .catch(() => {});
  const slots = new Map(GROUPS.map((group) => [group, element('div')]));
  box.replaceChildren(...slots.values());
  let failed = 0;
  await Promise.all(GROUPS.map(async (group) => {
    try {
      const data = await fetchMarketGroup(group);
      if (current !== request) return;
      slots.get(group).replaceWith(groupTable(data));
      failed += data.rows.filter((row) => row.error).length;
    } catch (error) {
      if (current !== request) return;
      failed += 1;
      slots.get(group).replaceWith(element('p', 'soluk-not', `${group}: ${error.message}`));
    }
  }));
  if (current !== request) return;
  setStatus(failed ? `${failed} satırın verisi alınamadı.` : '', failed ? 'hata' : 'tamam');
}

export function setupMarketPage({ onOpenSymbol } = {}) {
  openSymbol = onOpenSymbol ?? (() => {});
  $('piyasa-geri').addEventListener('click', () => showPage(null));
  $('piyasa-yenile').addEventListener('click', load);
  bindPageButton('piyasa', load);
}
