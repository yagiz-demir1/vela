// Sembol kutusunun altında seçenekler (G-1635): kodun ya da şirket adının bir parçası yazılınca eşleşen şirketler
// listelenir; tam kodu (borsa eki dahil) bilmek gerekmez. Hiç eşleşme yoksa yazım hatasına yakın olanlar çıkar.

import { element } from './dom.js';
import { fold } from './select-search.js';

const LIMIT = 8;

/** İki yazı arasındaki düzeltme sayısı (ekle, sil, değiştir, yan yana iki harfi çevir). */
function distance(a, b) {
  let before = [];
  let previous = [...Array(b.length + 1).keys()];
  for (let i = 1; i <= a.length; i += 1) {
    const row = [i];
    for (let j = 1; j <= b.length; j += 1) {
      row[j] = Math.min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j], before[j - 2] + 1);
    }
    [before, previous] = [previous, row];
  }
  return previous[b.length];
}

/** 0: kod böyle başlıyor, 1: ad böyle başlıyor, 2: addaki bir sözcük, 3: içinde geçiyor; eşleşmiyorsa null. */
function rank(item, query, words) {
  const code = fold(item.symbol);
  const name = fold(item.name);
  if (code.startsWith(query)) return 0;
  if (name.startsWith(query)) return 1;
  if (words.every((word) => name.split(/\s+/).some((part) => part.startsWith(word)))) return 2;
  return words.every((word) => `${code} ${name}`.includes(word)) ? 3 : null;
}

/** Yazım hatası: koda ya da addaki bir sözcüğün başına en çok 1 (7 harften uzunsa 2) düzeltme uzaklığında mı. */
function near(item, query) {
  const allowed = query.length >= 7 ? 2 : 1;
  return [item.symbol.split('.')[0], ...item.name.split(/\s+/)].some((part) => {
    const text = fold(part);
    return [-1, 0, 1].some((extra) => distance(query, text.slice(0, query.length + extra)) <= allowed);
  });
}

/** Yazıya uyan şirketler, en iyisi önce; eşitlikte liste sırası korunur. */
export function suggestSymbols(items, text) {
  const query = fold(text).trim();
  if (!query) return [];
  const words = query.split(/\s+/);
  const found = items.map((item) => ({ item, at: rank(item, query, words) })).filter((entry) => entry.at !== null)
    .sort((a, b) => a.at - b.at).map((entry) => entry.item);
  if (!found.length && query.length >= 4) return items.filter((item) => near(item, query)).slice(0, LIMIT);
  return found.slice(0, LIMIT);
}

/** `input`un altına seçenek listesi bağlar. `candidates()`: önerilebilecek semboller; `onPick(sembol)`: seçim. */
export function attachSuggestions(input, list, candidates, onPick) {
  let active = -1;
  const close = () => {
    list.hidden = true;
    list.replaceChildren();
    active = -1;
    input.setAttribute('aria-expanded', 'false');
  };
  const show = () => {
    const found = suggestSymbols(candidates(), input.value);
    if (!found.length) { close(); return false; }
    list.replaceChildren(...found.map((item) => {
      const button = element('button', '');
      button.type = 'button';
      button.tabIndex = -1;
      button.setAttribute('role', 'option');
      button.dataset.sembol = item.symbol;
      button.title = item.name;
      button.append(element('span', 'oneri-ad', item.name), element('span', 'sembol', item.symbol));
      button.addEventListener('click', () => { close(); onPick(item.symbol); });
      return button;
    }));
    list.hidden = false;
    active = -1;
    input.setAttribute('aria-expanded', 'true');
    return true;
  };
  const move = (step) => {
    const buttons = [...list.children];
    active = (active + step + buttons.length) % buttons.length;
    if (active < 0) active = buttons.length - 1;
    buttons.forEach((button, index) => button.setAttribute('aria-selected', String(index === active)));
  };
  input.addEventListener('input', show);
  input.addEventListener('focus', show);
  input.addEventListener('blur', close);
  list.addEventListener('mousedown', (event) => event.preventDefault()); // tıklarken kutu odağı bırakmasın
  input.addEventListener('keydown', (event) => {
    if (list.hidden) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      move(event.key === 'ArrowDown' ? 1 : -1);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      close();
    } else if (event.key === 'Enter' && active >= 0) {
      event.stopImmediatePropagation(); // seçili seçenek eklenir; yarım yazı ayrıca işlenmez
      list.children[active].click();
    }
  });
  return { show, close };
}
