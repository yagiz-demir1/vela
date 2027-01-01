// Sağ panelin üstündeki liste düğmeleri (G-895): hangi listelerin üstte duracağını ve sırasını kullanıcı seçer; gerisi
// "⋯" (Daha fazla) menüsündedir. Açık liste üstte değilse adı "⋯" yerine görünür: hangi listede olunduğu hep bellidir.
import { tabLists } from './lists.js';
import { state } from './state.js';
import { $, element } from './dom.js';
import { sortableRows } from './sortable.js';

const TABS_KEY = 'vela.listeSekmeleri'; // [liste anahtarı]; kayıt yoksa varsayılan altı liste ve kendi listelerim

let openList = () => {}; // setupListTabs verir
let editing = false;

function savedTabs() {
  try {
    const keys = JSON.parse(localStorage.getItem(TABS_KEY));
    return Array.isArray(keys) ? keys : null;
  } catch { return null; }
}

function saveTabs(keys) {
  try { localStorage.setItem(TABS_KEY, JSON.stringify(keys)); } catch { /* seçim saklanamaz: varsayılan kalır */ }
}

/** Yeni oluşturulan liste üste eklenir (kayıtlı seçim yoksa kendi listelerim zaten üsttedir). */
export function addTab(key) {
  const keys = savedTabs();
  if (keys && !keys.includes(key)) saveTabs([...keys, key]);
}

/** Silinen listenin anahtarı kayıtlı seçimde kalmaz (G-1204). */
export function removeTab(key) {
  const keys = savedTabs();
  if (keys?.includes(key)) saveTabs(keys.filter((item) => item !== key));
}

function listButton(list) {
  const button = element('button', list.user ? 'kullanici-listesi' : '', list.label); // kendi listelerim ayrı görünür (08.12)
  button.type = 'button';
  button.dataset.liste = list.key;
  button.title = list.user ? 'Kendi listem' : 'Hazır liste';
  if (list.user) button.translate = false; // kullanıcının verdiği ad
  button.addEventListener('click', () => { closeMenu(); openList(list.key); });
  return button;
}

/** Üstteki düğmeler ve "⋯" düğmesi. */
export function tabButtons() {
  const { shown, hidden } = tabLists(state.lists, savedTabs());
  const buttons = shown.map((list) => {
    const button = listButton(list);
    button.setAttribute('aria-pressed', String(list.key === state.list));
    return button;
  });
  const active = hidden.find((list) => list.key === state.list);
  const more = element('button', active?.user ? 'daha-fazla kullanici-listesi' : 'daha-fazla', active ? active.label : '⋯');
  more.type = 'button';
  more.id = 'liste-daha-fazla';
  more.title = 'Diğer listeler ve düzenleme';
  if (active) more.setAttribute('aria-pressed', 'true');
  if (active?.user) more.translate = false;
  more.setAttribute('aria-haspopup', 'true');
  more.setAttribute('aria-expanded', String(isOpen()));
  more.addEventListener('click', () => { if (isOpen()) closeMenu(); else openMenu(); });
  return [...buttons, more];
}

const isOpen = () => $('liste-menusu').classList.contains('acik');

function openMenu() {
  editing = false;
  $('liste-menusu').classList.add('acik');
  $('liste-daha-fazla').setAttribute('aria-expanded', 'true');
  renderMenu();
}

function closeMenu() {
  $('liste-menusu').classList.remove('acik');
  $('liste-daha-fazla')?.setAttribute('aria-expanded', 'false');
}

function editRow(list, checked) {
  const row = element('label', 'liste-duzenle-satiri');
  row.dataset.liste = list.key;
  row.draggable = true;
  const box = element('input');
  box.type = 'checkbox';
  box.checked = checked;
  const name = element('span', '', list.label);
  if (list.user) name.translate = false;
  row.append(box, name);
  return row;
}

function renderMenu() {
  const { shown, hidden } = tabLists(state.lists, savedTabs());
  if (editing) {
    $('liste-menusu').replaceChildren(
      element('p', 'menu-bos', 'İşaretli listeler üstte durur. Sıra: sürükle ya da Alt+↑/↓.'),
      ...shown.map((list) => editRow(list, true)), ...hidden.map((list) => editRow(list, false)),
    );
    return;
  }
  const edit = element('button', 'menu-ozel', 'Listeleri düzenle');
  edit.type = 'button';
  edit.id = 'listeleri-duzenle';
  edit.addEventListener('click', () => {
    editing = true;
    renderMenu();
    $('liste-menusu').querySelector('input')?.focus();
  });
  $('liste-menusu').replaceChildren(...hidden.map(listButton), edit);
}

/** `open(key)`: liste seçilince; `redraw()`: üstteki düğmeler değişince. */
export function setupListTabs({ open, redraw }) {
  openList = open;
  const menu = $('liste-menusu');
  const store = () => {
    saveTabs([...menu.querySelectorAll('label[data-liste]')].filter((row) => row.querySelector('input').checked)
      .map((row) => row.dataset.liste));
    redraw();
  };
  menu.addEventListener('change', store);
  sortableRows(menu, { selector: 'label[data-liste]', onSort: store });
  document.addEventListener('click', (event) => {
    // Menü tıklamada yeniden çizilebilir: tıklanan öğe artık sayfada değilse dışarı tıklama sayılmaz.
    if (isOpen() && event.target.isConnected && !event.target.closest('#liste-menusu, #liste-daha-fazla')) closeMenu();
  });
  window.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeMenu(); });
}
