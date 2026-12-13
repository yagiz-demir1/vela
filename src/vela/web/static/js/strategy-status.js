// Bugünkü durum sekmesi (G-130): seçilen strateji listedeki her sembolde son güne kadar çalıştırılır;
// şu an içeride mi (uzun / kısa) yoksa nakitte mi, ne zamandan beri, girişten bu yana ne oldu.
// Takip içindir: deneme sayılmaz, geçmişe yazılmaz (POST /api/strategy/status).

import { fetchSavedStrategies, fetchSavedStrategy, fetchUniverses, postStrategyStatus } from './api.js';
import { formatPrice, isoDay, percent, tone } from './format.js';
import { $, card, element, fillUniverses } from './dom.js';

const UNIVERSE_KEY = 'vela.durum.evren';
const DEFAULT_UNIVERSE = 'BIST30';
const EDITOR = '';
const STATES = { uzun: 'Uzun', kisa: 'Kısa', nakit: 'Nakit' };
const ORDER = { uzun: 0, kisa: 1, nakit: 2 };

const page = { getCode: () => '', onOpenSymbol: () => {}, universesLoaded: false, running: false };

function setMessage(text, state) {
  const box = $('bugun-mesaj');
  box.textContent = text;
  box.dataset.durum = state;
}

async function loadUniverses() {
  if (page.universesLoaded) return;
  const select = $('bugun-evren');
  const universes = await fetchUniverses();
  fillUniverses(select, universes, UNIVERSE_KEY, DEFAULT_UNIVERSE);
  page.universesLoaded = true;
}

/** Strateji seçenekleri her açılışta yenilenir (yeni kaydedilen strateji görünsün); seçim korunur. */
async function loadStrategies() {
  const select = $('bugun-strateji');
  const previous = select.value;
  const saved = await fetchSavedStrategies();
  select.replaceChildren(new Option('Editördeki kod', EDITOR),
    ...saved.map((strategy) => new Option(`Kayıtlı: ${strategy.name}`, strategy.file)));
  select.value = [...select.options].some((option) => option.value === previous) ? previous : EDITOR;
}

/** Sekme açılınca çağrılır. */
export async function showStatusTab() {
  try {
    await Promise.all([loadUniverses(), loadStrategies()]);
  } catch (error) {
    setMessage(`Listeler okunamadı: ${error.message}`, 'hata');
  }
}

function sortedRows(rows) {
  const rank = (row) => (row.status ? (row.status.changed_today ? -1 : ORDER[row.status.state]) : 9);
  return rows.map((row, index) => ({ row, index }))
    .sort((a, b) => rank(a.row) - rank(b.row) || a.index - b.index)
    .map(({ row }) => row);
}

function badge(status) {
  const text = STATES[status.state] + (status.changed_today ? ' · bugün' : '');
  return element('span', `durum-rozeti ${status.state}`, text);
}

function renderTable(rows) {
  const body = $('bugun-tablosu').querySelector('tbody');
  body.replaceChildren(...sortedRows(rows).map((row) => {
    const tr = element('tr');
    tr.dataset.sembol = row.symbol;
    tr.title = `${row.symbol} grafiğini aç`;
    tr.addEventListener('click', () => page.onOpenSymbol(row.symbol));
    tr.append(element('td', '', row.symbol), element('td', '', row.name));
    const s = row.status;
    if (!s) {
      const cell = element('td', 'sol');
      cell.colSpan = 6;
      cell.append(element('span', 'durum-rozeti hata', 'Hata'), document.createTextNode(` ${row.error ?? ''}`));
      tr.append(cell);
      return tr;
    }
    if (s.changed_today) tr.classList.add('bugun-degisti');
    tr.dataset.durum = s.state;
    const state = element('td');
    state.append(badge(s));
    tr.append(
      state,
      element('td', '', isoDay(s.since)),
      element('td', '', String(s.bars)),
      element('td', '', s.entry_price === null ? '–' : formatPrice(s.entry_price)),
      element('td', tone(s.change), percent(s.change, true)),
      element('td', '', isoDay(s.last_date)),
    );
    return tr;
  }));
}

function render(result) {
  const { summary } = result;
  $('bugun-baslik').textContent = `${result.name} · ${result.universe} · son veri ${isoDay(result.as_of)} · günlük kapanış`;
  const cards = [
    card('İçeride (uzun)', String(summary.uzun), summary.uzun ? 'yukari' : ''),
    card('Nakitte', String(summary.nakit)),
    card('Bugün değişen', String(summary.changed_today), summary.changed_today ? 'vurgu' : ''),
  ];
  if (summary.kisa) cards.splice(1, 0, card('Kısa', String(summary.kisa), 'asagi'));
  if (summary.errors) cards.push(card('Hata', String(summary.errors), 'asagi'));
  $('bugun-ozet').replaceChildren(...cards);
  $('bugun-notlar').replaceChildren(...(result.notes ?? []).map((text) => element('p', 'not', text)));
  renderTable(result.rows);
}

async function codeToRun() {
  const file = $('bugun-strateji').value;
  if (file === EDITOR) return page.getCode();
  return (await fetchSavedStrategy(file)).code;
}

async function run() {
  if (page.running) return;
  const universe = $('bugun-evren').value;
  if (!universe) {
    setMessage('Önce bir liste seç.', 'hata');
    return;
  }
  try { localStorage.setItem(UNIVERSE_KEY, universe); } catch { /* saklama kapalı */ }
  const button = $('bugun-goster');
  page.running = true;
  button.disabled = true;
  setMessage(`${universe} listesinde çalıştırılıyor…`, 'calisiyor');
  try {
    const result = await postStrategyStatus(await codeToRun(), universe);
    render(result);
    setMessage(`${result.rows.length} sembol; ${result.summary.uzun + result.summary.kisa} sembolde içeride.`, 'tamam');
  } catch (error) {
    setMessage(error.message, 'hata');
  } finally {
    page.running = false;
    button.disabled = false;
  }
}

export function setupStatusTab({ getCode, onOpenSymbol }) {
  page.getCode = getCode;
  page.onOpenSymbol = onOpenSymbol;
  $('bugun-goster').addEventListener('click', run);
}
