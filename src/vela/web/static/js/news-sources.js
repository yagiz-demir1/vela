// Başlıklar → Kaynaklar (G-1990): programın okuduğu haber kaynaklarının durumu, son okumaları ve son taramalar
// (news_sources_api.py). Sorunlu kaynak grubunun üstündedir.

import { fetchNewsSources } from './api.js';
import { formatMoment } from './clock.js';
import { dayKey } from './calendar.js';
import { $, bigFigure, element, messageRow, setBoxStatus, svgNode, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { dot } from './news-archive-panel.js';
import { dayText, numberText } from './news-days.js';

const HOUR = 3600000;
const COLUMNS = 6;
const STATES = {
  tamam: ['çalışıyor', 'var(--yukari)'], hata: ['okunamıyor', 'var(--asagi)'], aksak: ['aksıyor', 'var(--uyari-yazi)'],
  sessiz: ['sessiz', 'var(--uyari-yazi)'], tasma: ['taşıyor', 'var(--uyari-yazi)'], yok: ['henüz okunmadı', 'var(--kenar-koyu)'],
};
const GROUPS = [
  ['basliklar', 'Başlıklar', 'Bu sayfadaki liste: resmî kurumlar ve şirket bildirimleri.'],
  ['arsiv', 'Haber arşivi', 'Basın kaynakları: sınıflanıp Haber arşivi sayfasına gider.'],
];
const view = { data: null, only: false, request: 0 };

const troubled = (source) => !['tamam', 'yok'].includes(source.status);

/** Geçen süre: "son 1 saat", "5 saat önce", "3 gün önce"; bilinmeyen an "–". */
export function agoText(value, now = Date.now()) {
  const hours = (now - Date.parse(value)) / HOUR;
  if (Number.isNaN(hours)) return '–';
  if (hours < 1) return 'son 1 saat';
  return hours < 48 ? `${Math.floor(hours)} saat önce` : `${Math.floor(hours / 24)} gün önce`;
}

function detailText({ status, since, detail }) {
  const [bad, total] = detail.split('/');
  if (total && status === 'aksak') return `${bad}/${total} okuma hatalı`;
  if (total && status === 'tasma') return `${bad}/${total} okumada liste tümüyle yenilendi`;
  if (!since) return '';
  const days = Math.floor((Date.now() - Date.parse(since)) / (24 * HOUR));
  return status === 'sessiz' ? `${days} gündür yeni başlık yok` : `${formatMoment(new Date(since), { dateStyle: 'short' })} tarihinden beri`;
}

function sourceRow(source) {
  const [name, color] = STATES[source.status] ?? STATES.yok;
  const tr = element('tr');
  tr.dataset.durum = source.status;
  tr.dataset.kod = source.code;
  const mark = element('td');
  mark.append(dot(color));
  const title = element('td', 'olay', source.title);
  title.title = source.title;
  const state = element('td', 'kaynak-durumu');
  state.append(element('span', troubled(source) ? 'sorunlu' : '', name));
  const detail = detailText(source);
  if (detail) state.append(' ', element('small', '', detail));
  const reads = element('td', 'okumalar');
  if (source.reads) {
    const strip = element('span', 'okuma-seridi');
    strip.append(...[...source.reads].map((read) => element('i', read === '0' ? 'hatali' : '')));
    strip.title = `Son ${source.reads.length} okuma`;
    reads.append(strip);
  }
  const read = new Date(source.last_ok || NaN);
  tr.append(mark, title, state, reads, element('td', 'sag', agoText(source.fresh)),
    ownText('td', 'sag', Number.isNaN(read.getTime()) ? '–' : formatMoment(read, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })));
  return tr;
}

function groupRows([group, name, tip]) {
  const sources = view.data.sources.filter((source) => source.group === group && (!view.only || troubled(source)))
    .sort((a, b) => troubled(b) - troubled(a));
  if (!sources.length) return [];
  const cell = element('th', '', name);
  cell.colSpan = COLUMNS;
  cell.append(ownText('small', '', numberText(sources.length)), tipMark(tip));
  const tr = element('tr', 'arsiv-gun-basligi');
  tr.append(cell);
  return [tr, ...sources.map(sourceRow)];
}

function drawFigures() {
  const { sources, runs } = view.data;
  const known = sources.filter((source) => source.status !== 'yok');
  const last = runs.at(-1);
  const figures = [bigFigure('Çalışan kaynak', `${known.filter((source) => !troubled(source)).length} / ${known.length}`, [])];
  if (last) {
    const time = new Date(last.time);
    figures.push(bigFigure('Son tarama', formatMoment(time, { hour: '2-digit', minute: '2-digit' }), [ownText('small', '', formatMoment(time, { day: 'numeric', month: 'long' }))]),
      bigFigure('Taranan başlık', numberText(last.scanned), [], ['Son 48 saatin başlıkları her taramada yeniden okunur.']),
      bigFigure('Yeni başlık', numberText(last.new), []));
  }
  $('kaynak-rakamlari').replaceChildren(...figures);
}

function drawRuns() {
  const svg = $('kaynak-taramalari');
  const runs = view.data?.runs ?? [];
  svg.toggleAttribute('hidden', runs.length < 2);
  const width = svg.clientWidth;
  if (runs.length < 2 || !width) return; // gizli sayfada eni yok
  const [left, top, height] = [44, 10, 72];
  const shown = runs.slice(-Math.max(12, Math.floor(width / 20)));
  const max = Math.max(1, ...shown.map((run) => run.new));
  const slot = (width - left) / shown.length;
  const label = (x, y, anchor, text) => {
    const node = svgNode('text', { x, y, 'text-anchor': anchor });
    node.textContent = text;
    return node;
  };
  const nodes = [svgNode('line', { class: 'arsiv-izgara', x1: left, x2: width, y1: top, y2: top }), label(left - 8, top + 4, 'end', numberText(max))];
  let [day, end] = ['', -Infinity];
  shown.forEach((run, i) => {
    const x = left + i * slot;
    const bar = Math.max(1, (run.new / max) * height);
    const time = new Date(run.time);
    const box = svgNode('g');
    const tip = svgNode('title');
    tip.textContent = `${formatMoment(time, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })} · ${numberText(run.scanned)} · +${numberText(run.new)}`;
    box.append(tip, svgNode('rect', { x, y: top, width: slot, height, fill: 'transparent' }),
      svgNode('rect', { x: x + slot * 0.18, y: top + height - bar, width: slot * 0.64, height: bar, rx: 1.5, fill: 'var(--ozet-1)' }));
    nodes.push(box);
    const today = dayKey(time);
    if (today !== day && x - end > 64 && x < width - 48) {
      nodes.push(label(x, top + height + 18, 'start', dayText(today, { day: 'numeric', month: 'short' })));
      end = x;
    }
    day = today;
  });
  svg.replaceChildren(...nodes);
}

function draw() {
  const { data, only } = view;
  const problems = data.sources.filter(troubled).length;
  $('basliklar-kaynak-sayisi').textContent = numberText(data.sources.length);
  $('kaynak-sorunlari').hidden = !problems && !only;
  $('kaynak-sorunlari').setAttribute('aria-pressed', String(only));
  $('kaynak-sorunlari').replaceChildren(dot('var(--uyari-yazi)'), element('span', '', `${problems} sorun`));
  drawFigures();
  drawRuns();
  const rows = GROUPS.flatMap(groupRows);
  $('kaynak-tablosu').tBodies[0].replaceChildren(...(rows.length ? rows : [messageRow('Sorunlu kaynak yok.', COLUMNS)]));
}

export async function loadSources() {
  const mine = ++view.request;
  try {
    const data = await fetchNewsSources();
    if (mine !== view.request) return;
    view.data = data;
    draw();
  } catch (error) {
    if (mine === view.request) setBoxStatus('basliklar-durum', `Kaynaklar okunamadı: ${error.message}`, 'hata');
  }
}

export function setupSources() {
  $('kaynak-sorunlari').addEventListener('click', () => { view.only = !view.only; draw(); });
  new ResizeObserver(drawRuns).observe($('kaynak-rakamlari'));
}
