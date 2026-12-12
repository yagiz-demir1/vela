// Strateji fikirleri: test edilecek semboller (G-570, Yağız 12.12 "strateji fikirleri hisseler içinde yapılabilsin").
// Evren kutusunda hazır listeler (endeksler, Emtia, izleme listeleri) ve "Kendi seçimim" vardır. Kendi seçiminde
// aramalı listeden tek tek hisse eklenir; seçim ve evren `vela.` anahtarlarıyla saklanır (kalici.js dosyaya yazar).

import { fetchSymbols, fetchUniverses } from './api.js';
import { $, element } from './dom.js';
import { searchable } from './select-search.js';

export const OWN_PICK = '__secim__';
const UNIVERSE_KEY = 'vela.arastirma.evren';
const PICKED_KEY = 'vela.arastirma.semboller'; // JSON dizi
const MAX_PICKED = 50; // sunucudaki sınırla aynı

const state = { picked: [], names: new Map(), loaded: false };

function save() {
  try {
    localStorage.setItem(UNIVERSE_KEY, $('arastirma-evren').value);
    localStorage.setItem(PICKED_KEY, JSON.stringify(state.picked));
  } catch { /* saklama kapalı: seçim bu oturumda geçerli */ }
}

function restorePicked() {
  try {
    const saved = JSON.parse(localStorage.getItem(PICKED_KEY) ?? '[]');
    if (Array.isArray(saved)) state.picked = saved.filter((s) => typeof s === 'string').slice(0, MAX_PICKED);
  } catch { /* bozuk kayıt: boş başlar */ }
}

function renderPicked() {
  const box = $('arastirma-secilenler');
  if (!state.picked.length) {
    box.replaceChildren(element('span', 'soluk-not', 'Henüz sembol yok: listeden seçip Ekle\'ye bas.'));
    return;
  }
  box.replaceChildren(...state.picked.map((symbol) => {
    const chip = element('span', 'secilen-sembol', symbol);
    chip.dataset.sembol = symbol;
    if (state.names.has(symbol)) chip.title = state.names.get(symbol);
    const remove = element('button', '', '×');
    remove.type = 'button';
    remove.title = 'Seçimden çıkar';
    remove.setAttribute('aria-label', `${symbol} çıkar`);
    remove.addEventListener('click', () => {
      state.picked = state.picked.filter((s) => s !== symbol);
      save();
      renderPicked();
    });
    chip.append(remove);
    return chip;
  }));
}

function addSelected() {
  const symbol = $('arastirma-sembol').value;
  if (!symbol || state.picked.includes(symbol) || state.picked.length >= MAX_PICKED) return;
  state.picked.push(symbol);
  save();
  renderPicked();
}

async function loadSymbolOptions() {
  if (state.loaded) return;
  state.loaded = true;
  const symbols = await fetchSymbols().catch(() => []);
  if (!symbols.length) state.loaded = false; // alınamadı: liste yeniden seçilince tekrar denenir
  const stocks = element('optgroup');
  stocks.label = 'Hisseler';
  const others = element('optgroup');
  others.label = 'Endeks, emtia ve diğerleri';
  for (const item of symbols) {
    state.names.set(item.symbol, item.name);
    const option = element('option', '', `${item.symbol} · ${item.name}`);
    option.value = item.symbol;
    (item.asset_class === 'hisse' ? stocks : others).append(option);
  }
  const select = $('arastirma-sembol');
  select.replaceChildren(stocks, others);
  renderPicked();
}

function showPicker() {
  const own = $('arastirma-evren').value === OWN_PICK;
  $('arastirma-secim').hidden = !own;
  if (own) loadSymbolOptions();
}

/** Evren kutusunu doldurur (bir kez) ve kayıtlı seçimi geri yükler. */
export async function loadUniverses() {
  const select = $('arastirma-evren');
  if (select.options.length > 0) return;
  const universes = await fetchUniverses().catch(() => []);
  const own = element('option', '', 'Kendi seçimim (tek ya da birkaç hisse)');
  own.value = OWN_PICK;
  select.append(own);
  for (const universe of universes) {
    const option = element('option', '', `${universe.name} (${universe.count})`);
    option.value = universe.name;
    select.append(option);
  }
  let saved = null;
  try { saved = localStorage.getItem(UNIVERSE_KEY); } catch { /* saklama kapalı */ }
  if (saved && [...select.options].some((o) => o.value === saved)) select.value = saved;
  else if (universes.some((u) => u.name === 'BIST30')) select.value = 'BIST30';
  showPicker();
}

/** Başlatma isteğinin evren alanları: `{universe}` ya da `{universe: '', symbols}`. */
export function universeRequest() {
  const universe = $('arastirma-evren').value;
  return universe === OWN_PICK ? { universe: '', symbols: [...state.picked] } : { universe };
}

export function setupSymbolPicker() {
  restorePicked();
  searchable($('arastirma-sembol'));
  $('arastirma-evren').addEventListener('change', () => {
    save();
    showPicker();
  });
  $('arastirma-sembol-ekle').addEventListener('click', addSelected);
  $('arastirma-sembol').addEventListener('dblclick', addSelected);
  $('arastirma-sembol-ara')?.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') addSelected(); // ara, Enter: ilk eşleşen eklenir
  });
}
