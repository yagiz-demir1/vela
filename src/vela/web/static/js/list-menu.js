// Kendi listemdeki satıra sağ tık (G-1720, G-1721): "Üstüne sembol ekle" ve "Sembolü sil". Hazır listelerde
// tarayıcının kendi menüsü açılır. Ekleme kutusu tıklanan satırın hemen üstünde durur (list-panel.js ekler).

import { element } from './dom.js';
import { attachSuggestions } from './symbol-suggest.js';

let menu = null;

export function closeRowMenu() {
  menu?.remove();
  menu = null;
}

function openMenu(x, y, actions) {
  closeRowMenu();
  menu = element('div', 'menu acik satir-menusu');
  menu.setAttribute('role', 'menu');
  menu.append(...actions.map(([text, run]) => {
    const button = element('button', '', text);
    button.type = 'button';
    button.setAttribute('role', 'menuitem');
    button.addEventListener('click', () => { closeRowMenu(); run(); });
    return button;
  }));
  document.body.append(menu);
  // Pencerenin dışına taşmaz.
  menu.style.left = `${Math.max(4, Math.min(x, window.innerWidth - menu.offsetWidth - 4))}px`;
  menu.style.top = `${Math.max(4, Math.min(y, window.innerHeight - menu.offsetHeight - 4))}px`;
  menu.querySelector('button').focus();
}

function openAddBox(row, candidates, onPick) {
  row.parentElement.querySelector('.liste-ekle')?.remove();
  const item = element('li', 'liste-ekle');
  const input = element('input', 'kucuk-kontrol');
  input.id = 'liste-ekle-kutusu';
  input.type = 'text';
  input.maxLength = 40;
  input.autocomplete = 'off';
  input.spellcheck = false;
  input.placeholder = 'Sembol ara';
  input.setAttribute('role', 'combobox');
  input.setAttribute('aria-label', 'Eklenecek sembol');
  input.setAttribute('aria-expanded', 'false');
  input.setAttribute('aria-controls', 'liste-ekle-onerileri');
  const list = element('span', 'sembol-onerileri');
  list.id = 'liste-ekle-onerileri';
  list.setAttribute('role', 'listbox');
  list.hidden = true;
  item.append(input, list);
  row.before(item);
  const close = () => { if (item.isConnected) item.remove(); };
  attachSuggestions(input, list, candidates, (symbol) => { close(); onPick(symbol); });
  // Ok tuşuyla seçilmemişse Enter ilk öneriyi ekler (seçiliyse attachSuggestions ekler).
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') list.firstElementChild?.click();
    if (event.key === 'Escape') { event.stopPropagation(); close(); }
  });
  input.addEventListener('blur', () => queueMicrotask(close)); // çizim sırasında kaldırmak hata verir
  input.focus();
}

/**
 * `list()`: açık kendi listem (hazır listede null); `symbols()`: eklenebilecek semboller;
 * `remove(liste, sembol)`, `addAbove(liste, yeni, satır)`; `beforeAdd()`: kutu açılmadan.
 */
export function setupRowMenu(container, { list, symbols, remove, addAbove, beforeAdd }) {
  container.addEventListener('contextmenu', (event) => {
    const row = event.target.closest('li[data-sembol]');
    const own = list();
    if (!row || !own) return;
    event.preventDefault();
    const symbol = row.dataset.sembol;
    openMenu(event.clientX, event.clientY, [
      ['Üstüne sembol ekle', () => {
        beforeAdd();
        openAddBox(row, symbols, (added) => addAbove(own, added, symbol));
      }],
      ['Sembolü sil', () => remove(own, symbol)],
    ]);
  });
  document.addEventListener('pointerdown', (event) => { if (!event.target.closest?.('.satir-menusu')) closeRowMenu(); });
  window.addEventListener('keydown', (event) => {
    if (!menu) return;
    if (event.key === 'Escape') { event.preventDefault(); closeRowMenu(); }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const other = document.activeElement === menu.firstElementChild ? menu.lastElementChild : menu.firstElementChild;
      other.focus();
    }
  });
  window.addEventListener('resize', closeRowMenu);
  window.addEventListener('blur', closeRowMenu);
  container.addEventListener('scroll', closeRowMenu);
}
