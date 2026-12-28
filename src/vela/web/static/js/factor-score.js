// Puanlama (G-931, 22.12; ekran G-1993): Faktör testleri sayfasının orta sekmesi. Listenin bugünkü hisseleri 69
// üzerinden puanlanır (ucuzluk, kalite, teknik 23'er; hesap sunucuda, engine/score.py). Sütun başlığı sıralar, satıra
// basınca hissenin ölçüleri açılır. Test değildir, deneme sayılmaz.

import { postFactorScore } from './api.js';
import { decimal, isMissing, percent } from './format.js';
import { $, element, setBoxStatus } from './dom.js';
import { ownText } from './event-parts.js';
import { locale } from './i18n.js';
import { dayText, yearOf } from './news-days.js';
import { bindPanel, dot, pickPanel } from './panel-parts.js';
import { sortableTable } from './sort-table.js';

const LIST_KEY = 'vela.puan.liste';
const MAX_SCORE = 69;
const PARTS = [['ucuzluk', 'Ucuzluk', 'var(--ozet-1)'], ['kalite', 'Kalite', 'var(--ozet-3)'], ['teknik', 'Teknik', 'var(--ozet-4)']];
const PART_SCORE = MAX_SCORE / PARTS.length;
const POINTS = ['toplam', 'temel', 'ucuzluk', 'kalite', 'teknik'];
const COLUMNS = [null, 'symbol', 'sector', null, ...POINTS];
const PERCENT = new Set(['net_marj', 'brut_varlik', 'momentum']);
const pointFormat = new Intl.NumberFormat(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });

let last = null; // son cevap: sıralama değişince yeniden çizilir
let opened = null; // ölçüleri açık olan hisse
let sorting = null;

const setStatus = (text, kind) => setBoxStatus('puan-durum', text, kind);

/** Hisse listelerini doldurur (faktör testiyle aynı listeler); son seçilen liste hatırlanır. */
export function fillScoreLists(lists) {
  $('puan-liste').replaceChildren(...lists.map((item) => new Option(`${item.name} (${item.count})`, item.name)));
  let saved = null;
  try { saved = localStorage.getItem(LIST_KEY); } catch { /* saklama kapalı */ }
  if (lists.some((item) => item.name === saved)) $('puan-liste').value = saved;
}

/** Hisse → neden sözlüğü, nedenine göre gruplu liste satırları (G-1498). */
export function reasonItems(missing) {
  const reasons = new Map();
  for (const [symbol, reason] of Object.entries(missing)) reasons.set(reason, [...(reasons.get(reason) ?? []), symbol]);
  return [...reasons].map(([reason, symbols]) => {
    const item = element('li');
    item.append(element('span', '', reason), ' ', ownText('span', 'eksik-hisseler', symbols.join(', ')));
    return item;
  });
}

/** Dışarıda kalan hisseler: sayıları düğmede, nedenleri `section` sayfasının kayan satırında. */
export function showMissing(section, button, list, label, missing) {
  const items = reasonItems(missing);
  $(button).hidden = !items.length;
  $(button).firstElementChild.textContent = label;
  $(list).replaceChildren(...items);
  pickPanel(section, '');
}

function comparison(share) {
  if (share === 1) return 'Sektör';
  return share === 0 ? 'Liste' : 'Karışık';
}

function measure(key, title, value) {
  const box = element('div');
  box.dataset.olcu = key;
  box.append(element('b', '', value), element('small', '', title));
  return box;
}

function measuresRow(row) {
  const list = element('div', 'puan-olculeri');
  list.append(...row.measures.map((item) => measure(item.key, item.title,
    PERCENT.has(item.key) && !isMissing(item.value) ? percent(item.value / 100) : decimal(item.value))));
  const compared = measure('karsilastirma', 'Karşılaştırma', comparison(row.sektor_ici));
  compared.title = 'Ölçüler sektör içinde mi, bütün listede mi sıralandı';
  list.append(compared);
  const cell = element('td', 'acilan');
  cell.colSpan = COLUMNS.length;
  cell.append(list);
  const tr = element('tr');
  tr.append(cell);
  return tr;
}

function scoreRows(row, index) {
  const tr = element('tr');
  tr.dataset.sembol = row.symbol;
  tr.tabIndex = 0;
  const open = opened === row.symbol;
  tr.setAttribute('aria-expanded', String(open));
  const bar = element('span', 'yigma-cubuk');
  bar.append(...PARTS.map(([key,, color]) => {
    const part = element('i');
    part.style.setProperty('--renk', color);
    part.style.setProperty('--pay', `${(row[key] / MAX_SCORE) * 100}%`);
    return part;
  }));
  const barCell = element('td', 'cubuk-hucresi');
  barCell.append(bar);
  tr.append(ownText('td', 'sira-no', String(index + 1)), ownText('td', 'sembol-hucresi', row.symbol),
    element('td', 'ad-hucresi', row.sector ?? '–'), barCell,
    ...POINTS.map((key) => {
      const cell = ownText('td', key === 'toplam' ? 'sag sembol-hucresi' : 'sag', pointFormat.format(row[key]));
      cell.dataset.puan = key;
      return cell;
    }));
  const toggle = () => {
    opened = open ? null : row.symbol;
    render();
    $('puan-tablosu').querySelector(`[data-sembol="${CSS.escape(row.symbol)}"]`).focus({ preventScroll: true });
  };
  tr.addEventListener('click', toggle);
  tr.addEventListener('keydown', (event) => { if (event.key === 'Enter') toggle(); });
  return open ? [tr, measuresRow(row)] : [tr];
}

function render() {
  const known = [...last.rows].sort((a, b) => b.toplam - a.toplam || a.symbol.localeCompare(b.symbol));
  $('puan-tablosu').tBodies[0].replaceChildren(...sorting.sort(known).flatMap(scoreRows));
}

function renderAround() {
  $('puan-gunu').textContent = `${dayText(last.day, { day: 'numeric', month: 'long', ...yearOf(last.day) })}${last.closed ? ' kapanışı' : ', kapanış kesinleşmedi'}`;
  const missing = Object.keys(last.missing).length;
  showMissing('faktor-puan', 'puan-eksik', 'puan-eksikler', `${missing} hisse puanlanmadı`, last.missing);
  $('puan-notlar').replaceChildren(...last.notes.map((text) => element('span', '', text)));
  $('puan-sonuc').hidden = false;
}

async function run() {
  const universe = $('puan-liste').value;
  if (!universe) {
    setStatus('Bir liste seç.', 'hata');
    return;
  }
  try { localStorage.setItem(LIST_KEY, universe); } catch { /* saklama kapalı */ }
  $('puan-hesapla').disabled = true;
  setStatus('Puanlar hesaplanıyor… (ilk seferde hisselerin verisi indirilir)', 'calisiyor');
  try {
    last = await postFactorScore({ universe });
    opened = null;
    sorting.reset();
    render();
    renderAround();
    setStatus('', 'tamam');
  } catch (problem) {
    setStatus(`Puanlama yapılamadı: ${problem.message}`, 'hata');
  } finally {
    $('puan-hesapla').disabled = false;
  }
}

/** Renk açıklaması: `items` [ad, renk, sayı]. */
export function colorKey(items) {
  return items.map(([name, color, count = '']) => {
    const item = element('span');
    item.append(dot(color), element('span', '', name), ownText('small', '', String(count)));
    return item;
  });
}

export function setupScoreTab() {
  sorting = sortableTable($('puan-tablosu'), COLUMNS, { ascending: [1, 2], onChange: render });
  $('puan-renkleri').replaceChildren(...colorKey(PARTS.map(([, name, color]) => [name, color, PART_SCORE])));
  bindPanel('faktor-puan');
  $('puan-hesapla').addEventListener('click', run);
}
