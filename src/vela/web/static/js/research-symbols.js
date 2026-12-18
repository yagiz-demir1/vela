// Strateji fikirleri: test edilecek semboller (G-570, Yağız 12.12 "strateji fikirleri hisseler içinde yapılabilsin").
// Evren kutusunda hazır listeler (endeksler, Emtia, izleme listeleri) ve "Kendi seçimim" vardır. Kendi seçiminde
// aramalı listeden tek tek hisse eklenir; seçim ve evren `vela.` anahtarlarıyla saklanır (kalici.js dosyaya yazar).
// G-805 (Yağız 18.12): ayrı grupta "Endeksin kendisi": listenin hisseleri yerine endeksi tek sembol olarak test edilir.

import { fetchSymbols, fetchUniverses } from './api.js';
import { $, element } from './dom.js';
import { searchable } from './select-search.js';

export const OWN_PICK = '__secim__';
const ON_INDEX = '__endeks__:'; // G-805: listenin endeksinin kendisi (ör. `__endeks__:NASDAQ100` → ^NDX)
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
  const select = $('arastirma-evren');
  const own = select.value === OWN_PICK;
  $('arastirma-secim').hidden = !own;
  if (own) loadSymbolOptions();
  const note = $('arastirma-endeks-notu');
  const option = select.selectedOptions[0];
  note.hidden = !select.value.startsWith(ON_INDEX);
  if (!note.hidden) {
    note.textContent = `Fikirler sadece ${option.dataset.endeks} üzerinde test edilir (tek sembol); al-tut da `
      + 'endeksi alıp tutmaktır. Endeks fiyat endeksidir: temettüler dahil değil.';
  }
}

/** Evren kutusunu doldurur (bir kez) ve kayıtlı seçimi geri yükler. */
export async function loadUniverses() {
  const select = $('arastirma-evren');
  if (select.options.length > 0) return;
  const universes = await fetchUniverses().catch(() => []);
  const own = element('option', '', 'Kendi seçimim (tek ya da birkaç hisse)');
  own.value = OWN_PICK;
  select.append(own);
  const lists = element('optgroup');
  lists.label = 'Listenin hisseleri (eşit ağırlıklı)';
  lists.dataset.grup = 'liste';
  const indexes = element('optgroup');
  indexes.label = 'Endeksin kendisi (tek sembol)';
  indexes.dataset.grup = 'endeks';
  for (const universe of universes) {
    const option = element('option', '', `${universe.name} (${universe.count})`);
    option.value = universe.name;
    lists.append(option);
    if (universe.index) {
      const whole = element('option', '', `${universe.index_name} (${universe.index})`);
      whole.value = ON_INDEX + universe.name;
      whole.dataset.endeks = universe.index;
      indexes.append(whole);
    }
  }
  select.append(lists);
  if (indexes.children.length) select.append(indexes);
  let saved = null;
  try { saved = localStorage.getItem(UNIVERSE_KEY); } catch { /* saklama kapalı */ }
  if (saved && [...select.options].some((o) => o.value === saved)) select.value = saved;
  else if (universes.some((u) => u.name === 'BIST30')) select.value = 'BIST30';
  showPicker();
}

/** Başlatma isteğinin evren alanları: `{universe}`, `{universe, on_index: true}` ya da `{universe: '', symbols}`. */
export function universeRequest() {
  const universe = $('arastirma-evren').value;
  if (universe === OWN_PICK) return { universe: '', symbols: [...state.picked] };
  if (universe.startsWith(ON_INDEX)) return { universe: universe.slice(ON_INDEX.length), on_index: true };
  return { universe };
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
