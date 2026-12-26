// Veri sağlığı sayfası (G-136, 08.12): bir listedeki sembollerin verisinde sessiz hatalar.
// Denetim sunucuda (vela.data.health); sayfa sadece listeyi seçtirir ve sonucu tabloya yazar.

import { fetchDataHealth, fetchUniverses } from './api.js';
import { isoDay } from './format.js';
import { $, element, setBoxStats, setBoxStatus, statBox } from './dom.js';
import { bindPageButton, showPage } from './pages.js';

const LABELS = { tamam: 'Tamam', bilgi: 'Bilgi', uyari: 'Uyarı', hata: 'Hata' };
const KEY = 'vela.saglik.liste';
let openSymbol = () => {};
let lastRows = [];
let request = 0;

function setStatus(text, kind) {
  setBoxStatus('saglik-durum', text, kind);
}

let listsPromise = null;

/** Listeler bir kez yüklenir; sayfa hızlı açılıp kapanınca seçenekler iki kez eklenmesin. */
function loadLists() {
  listsPromise ??= fillLists().then((count) => { if (!count) listsPromise = null; });
  return listsPromise;
}

async function fillLists() {
  const select = $('saglik-liste');
  const lists = await fetchUniverses().catch(() => []);
  select.replaceChildren(...lists.map((list) => {
    const option = element('option', '', `${list.name} (${list.count})`);
    option.value = list.name;
    return option;
  }));
  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch { /* saklama kapalı */ }
  if (saved && lists.some((list) => list.name === saved)) select.value = saved;
  else if (lists.some((list) => list.name === 'BIST30')) select.value = 'BIST30';
  return lists.length;
}

/** Sunucu satırlarından görünür olanlar: "Sadece sorunlu" işaretliyse "tamam" satırları gizlenir. */
export function visibleRows(rows, onlyProblems) {
  return onlyProblems ? rows.filter((row) => row.level !== 'tamam') : rows;
}

function render() {
  const body = $('saglik-tablosu').tBodies[0];
  const rows = visibleRows(lastRows, $('saglik-sorunlu').checked);
  if (!rows.length) {
    const cell = element('td', 'soluk-not', lastRows.length ? 'Sorun bulunmadı.' : 'Listeyi seçip "Denetle"ye bas.');
    cell.colSpan = 5;
    const row = element('tr');
    row.append(cell);
    body.replaceChildren(row);
    return;
  }
  body.replaceChildren(...rows.map((item) => {
    const row = element('tr');
    row.dataset.sembol = item.symbol;
    row.dataset.seviye = item.level;
    row.title = `${item.symbol} grafiğini aç`;
    row.addEventListener('click', () => {
      showPage(null);
      openSymbol(item.symbol);
    });
    const level = element('td');
    level.append(element('span', `saglik-seviye ${item.level}`, LABELS[item.level] ?? item.level));
    const issues = element('td', 'saglik-sorunlar');
    for (const issue of item.issues) {
      const line = element('div', `saglik-sorun ${issue.level}`, issue.text);
      line.dataset.tur = issue.kind;
      issues.append(line);
    }
    row.append(element('td', '', item.symbol), element('td', 'ad', item.name ?? ''),
               element('td', '', isoDay(item.last_date) || '–'), level, issues);
    return row;
  }));
}

async function check() {
  const current = ++request;
  const universe = $('saglik-liste').value;
  if (!universe) return;
  try { localStorage.setItem(KEY, universe); } catch { /* saklama kapalı */ }
  const refresh = $('saglik-guncelle').checked;
  setStatus(refresh ? `${universe} güncelleniyor ve denetleniyor… (eksik veriler indirilir, biraz sürebilir)`
    : `${universe} denetleniyor…`, 'calisiyor');
  try {
    const data = await fetchDataHealth(universe, refresh);
    if (current !== request) return;
    lastRows = data.rows;
    render();
    const { tamam, bilgi, uyari, hata } = data.summary;
    setBoxStats('saglik-durum', [data.universe, statBox('Sembol', data.rows.length), statBox('Hata', hata, 'hata'),
      statBox('Uyarı', uyari, 'uyari'), statBox('Bilgi', bilgi), statBox('Tamam', tamam, 'tamam')],
      hata ? 'hata' : uyari ? 'uyari' : 'tamam');
  } catch (error) {
    if (current !== request) return;
    setStatus(error.message, 'hata');
  }
}

export function setupHealthPage({ onOpenSymbol } = {}) {
  openSymbol = onOpenSymbol ?? (() => {});
  $('saglik-denetle').addEventListener('click', check);
  $('saglik-sorunlu').addEventListener('change', render);
  // Açılınca liste yüklenir ve depodaki veri hemen denetlenir (indirme yok; hızlı).
  bindPageButton('veri-sagligi', async () => {
    await loadLists();
    if (!lastRows.length) check();
  });
}
