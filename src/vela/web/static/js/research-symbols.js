// Strateji fikirleri: test edilecek semboller (G-570, 12.12 "strateji fikirleri hisseler içinde yapılabilsin").
// Evren kutusunda hazır listeler (endeksler, Emtia, izleme listeleri) ve "Kendi seçimim" vardır. Kendi seçiminde
// aramalı listeden tek tek hisse eklenir; seçim ve evren `vela.` anahtarlarıyla saklanır (kalici.js dosyaya yazar).
// G-805 (18.12): ayrı grupta "Endeksin kendisi": listenin hisseleri yerine endeksi tek sembol olarak test edilir.
// G-806 (18.12): "Varlık türüne göre" grubu: endeksler, emtialar, vadeliler sabit sepet olarak test edilir.
// G-830: aynı seçici Parametre arama sekmesinde de kullanılır (`createSymbolPicker(önek)`: kimlikler `<önek>-evren`…,
// saklama `vela.<önek>.evren` ve `vela.<önek>.semboller`).
// Hisse listesi seçiliyken bugünkü üyelerin geçmişe taşındığı (sonuç iyimser) yazılır; üyelik geçmişi olan listede
// (G-1032: S&P 500, DAX 40) hisselerin sadece endekste oldukları günlerde sayıldığı yazılır.
// G-827 (19.12 "hisseler, vadelilerin kendisini seçebilelim"): kendi seçimindeki sembol listesi varlık türüne
// göre gruplu (Hisseler, Vadeliler, Endeksler, Emtialar, Döviz, Diğer); `=F` ile biten her sembol vadelidir.

import { fetchAssetTypes, fetchSymbols, fetchUniverses } from './api.js';
import { $, element } from './dom.js';
import { isoDay } from './format.js';
import { searchable } from './select-search.js';

export const OWN_PICK = '__secim__';
const ON_INDEX = '__endeks__:'; // G-805: listenin endeksinin kendisi (ör. `__endeks__:NASDAQ100` → ^NDX)
const ASSET_TYPE = '__tur__:'; // G-806: varlık türü sepeti (ör. `__tur__:vadeliler`)
const STOCK_NOTE = 'Liste bugünkü üyelerdir; sonradan yükselip girenler (ör. NVDA) baştan sayılır, sonuç iyimser '
  + 'çıkar. Tarafsız: varlık türü ya da endeks.';
// G-1033: 2000 öncesi verisi olan endeksler (`vela.data.history`)
const EARLY_NOTES = {
  '^GDAXI': "Veri 1987'den başlar; Ekim 1993'e kadar sadece kapanış fiyatı var.",
  '^NDX': "Veri 1985'ten başlar; 2000'e kadar açılış fiyatı güvenilir değil.",
  '^GSPC': "Veri 1985'ten başlar; açılış fiyatı çoğu yıl bir önceki kapanıştır.",
  '^FTSE': "Veri 1985'ten başlar.",
  '^N225': "Veri 1985'ten başlar; 1988 başlarına kadar sadece kapanış fiyatı var.",
};
const PERFORMANCE_INDEXES = new Set(['^GDAXI', '^MDAXI', '^SDAXI', '^TECDAX', '^BVSP']); // temettü dahil hesaplanan endeksler
const ASSET_NOTES = {
  endeksler: 'Sepet sabit; endeksler eşit ağırlıklı, al-tut aynı sepet. Fiyat endeksleri: temettü yok, her biri '
    + 'kendi para biriminde.',
  emtialar: 'Sepet sabit; emtialar eşit ağırlıklı, al-tut aynı sepet. Fiyat en yakın vadelidir: vade geçiş farkı '
    + 'hesaba girmez.',
  vadeliler: 'Sepet sabit; vadeliler eşit ağırlıklı, al-tut aynı sepet. Fiyat en yakın vadelidir: vade geçiş farkı '
    + 've kaldıraç hesaba girmez.',
};
const MAX_PICKED = 50; // sunucudaki sınırla aynı

// G-827: kendi seçimindeki gruplar (sırasıyla) ve sembolün grubu.
const SYMBOL_GROUPS = [['hisse', 'Hisseler'], ['vadeli', 'Vadeliler'], ['endeks', 'Endeksler'], ['fon', 'Fonlar'], ['emtia', 'Emtialar'],
  ['doviz', 'Döviz'], ['kripto', 'Kripto'], ['diger', 'Diğer']];
function symbolGroup(item) {
  if (item.symbol.endsWith('=F')) return 'vadeli';
  return SYMBOL_GROUPS.some(([key]) => key === item.asset_class) ? item.asset_class : 'diger';
}

/** `<önek>-evren`, `-secim`, `-sembol`, `-sembol-ekle`, `-secilenler`, `-endeks-notu` öğelerini yöneten seçici.
 * `onChange`: evren ya da seçilen semboller değişince çağrılır (G-906: süre tahmini). */
export function createSymbolPicker(prefix, onChange = () => {}) {
  const node = (name) => $(`${prefix}-${name}`);
  const universeKey = `vela.${prefix}.evren`;
  const pickedKey = `vela.${prefix}.semboller`; // JSON dizi
  const state = { picked: [], names: new Map(), crypto: new Set(), loaded: false, borrowed: false }; // borrowed: gönderilen sonucun seçimi

  function save() {
    if (state.borrowed) return; // G-1263: kullanıcının saklanan seçimi değişmez
    try {
      localStorage.setItem(universeKey, node('evren').value);
      localStorage.setItem(pickedKey, JSON.stringify(state.picked));
    } catch { /* saklama kapalı: seçim bu oturumda geçerli */ }
  }

  function restorePicked() {
    try {
      const saved = JSON.parse(localStorage.getItem(pickedKey) ?? '[]');
      if (Array.isArray(saved)) state.picked = saved.filter((s) => typeof s === 'string').slice(0, MAX_PICKED);
    } catch { /* bozuk kayıt: boş başlar */ }
  }

  function renderPicked() {
    onChange();
    const box = node('secilenler');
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
    const symbol = node('sembol').value;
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
    const groups = new Map(SYMBOL_GROUPS.map(([key, label]) => {
      const group = element('optgroup');
      group.label = label;
      return [key, group];
    }));
    for (const item of symbols) {
      state.names.set(item.symbol, item.name);
      if (item.asset_class === 'kripto') state.crypto.add(item.symbol);
      const option = element('option', '', `${item.symbol} · ${item.name}`);
      option.value = item.symbol;
      groups.get(symbolGroup(item)).append(option);
    }
    node('sembol').replaceChildren(...[...groups.values()].filter((group) => group.children.length));
    renderPicked();
  }

  function showPicker() {
    onChange();
    const select = node('evren');
    const own = select.value === OWN_PICK;
    node('secim').hidden = !own;
    if (own) loadSymbolOptions();
    const note = node('endeks-notu');
    const option = select.selectedOptions[0];
    let text = '';
    let detail = '';
    if (select.value.startsWith(ON_INDEX)) {
      text = `Fikirler sadece ${option.dataset.endeks} üzerinde test edilir (tek sembol); al-tut da `
        + `endeksi alıp tutmaktır. ${PERFORMANCE_INDEXES.has(option.dataset.endeks)
          ? 'Endeks getiri endeksidir: temettüler dahil.' : 'Endeks fiyat endeksidir: temettüler dahil değil.'}`;
    } else if (select.value.startsWith(ASSET_TYPE)) {
      text = ASSET_NOTES[select.value.slice(ASSET_TYPE.length)] ?? '';
    } else if (option?.dataset.gecmis) {
      text = 'Her hisse sadece endekste olduğu günlerde sayılır.'; // G-1645: ayrıntı üzerine gelince
      detail = `Üyelik geçmişi ${isoDay(option.dataset.gecmis)} gününden beri. `
        + 'Fiyatı bulunamayan eski üyeler eksiktir; sonuç bu yüzden biraz iyimser kalabilir.';
      if (option.dataset.tahmin) { // G-995: BIST'in eski üyelikleri resmî liste değil
        detail = `Üyelik geçmişi ${isoDay(option.dataset.gecmis)} gününden beri; ${isoDay(option.dataset.tahmin)} öncesi tahmin. `
          + 'Fiyatı bulunamayan eski üyeler eksiktir; sonuç bu yüzden biraz iyimser kalabilir.';
      }
    } else if (option?.dataset.hisse === '1') {
      text = STOCK_NOTE;
    }
    note.hidden = !text;
    note.title = detail;
    note.classList.toggle('ayrintili', Boolean(detail));
    const early = select.value.startsWith(ON_INDEX) ? EARLY_NOTES[option.dataset.endeks] : null;
    note.replaceChildren(text, ...(early ? [' ', element('span', '', early)] : []));
  }

  /** Evren kutusunu doldurur (bir kez) ve kayıtlı seçimi geri yükler. */
  async function load() {
    const select = node('evren');
    if (select.options.length > 0) return;
    const [universes, types] = await Promise.all([fetchUniverses().catch(() => []), fetchAssetTypes().catch(() => [])]);
    const own = element('option', '', 'Kendi seçimim (hisse, vadeli, endeks, emtia…)');
    own.value = OWN_PICK;
    select.append(own);
    const byType = element('optgroup');
    byType.label = 'Varlık türüne göre (sabit sepet, eşit ağırlıklı)';
    byType.dataset.grup = 'tur';
    for (const type of types) {
      const option = element('option', '', `${type.name} (${type.count})`);
      option.value = ASSET_TYPE + type.key;
      option.dataset.sayi = String(type.count);
      byType.append(option);
    }
    const lists = element('optgroup');
    lists.label = 'Listenin hisseleri (eşit ağırlıklı)';
    lists.dataset.grup = 'liste';
    const indexes = element('optgroup');
    indexes.label = 'Endeksin kendisi (tek sembol)';
    indexes.dataset.grup = 'endeks';
    for (const universe of universes) {
      const option = element('option', '', `${universe.name} (${universe.count})`);
      option.value = universe.name;
      option.dataset.sayi = String(universe.tested ?? universe.count); // G-1032: eski üyeler de teste girer
      if (universe.stocks) option.dataset.hisse = '1';
      if (universe.crypto) option.dataset.kripto = '1';
      if (universe.history_since) option.dataset.gecmis = universe.history_since;
      if (universe.history_estimated_until) option.dataset.tahmin = universe.history_estimated_until;
      lists.append(option);
      if (universe.index) {
        const whole = element('option', '', `${universe.index_name} (${universe.index})`);
        whole.value = ON_INDEX + universe.name;
        whole.dataset.endeks = universe.index;
        whole.dataset.sayi = '1';
        indexes.append(whole);
      }
    }
    if (byType.children.length) select.append(byType);
    select.append(lists);
    if (indexes.children.length) select.append(indexes);
    let saved = null;
    try { saved = localStorage.getItem(universeKey); } catch { /* saklama kapalı */ }
    if (saved && [...select.options].some((o) => o.value === saved)) select.value = saved;
    else if (universes.some((u) => u.name === 'BIST30')) select.value = 'BIST30';
    showPicker();
  }

  /** Başlatma isteğinin evren alanları: `{universe}`, `{universe, on_index: true}`, `{universe: '', asset_type}` ya da
   * `{universe: '', symbols}`. */
  function request() {
    const universe = node('evren').value;
    if (universe === OWN_PICK) return { universe: '', symbols: [...state.picked] };
    if (universe.startsWith(ASSET_TYPE)) return { universe: '', asset_type: universe.slice(ASSET_TYPE.length) };
    if (universe.startsWith(ON_INDEX)) return { universe: universe.slice(ON_INDEX.length), on_index: true };
    return { universe };
  }

  /** Sayfadaki seçim, başka sayfanın `choose` işlevine verilecek biçimde (G-1642). */
  function chosen() {
    const universe = node('evren').value;
    return universe === OWN_PICK ? { universe: '', symbols: [...state.picked] } : { universe, symbols: [] };
  }

  /** G-1263: gönderilen sonucun sembollerini seçer (saklanan seçime dokunmaz). Dönen işlev önceki seçimi geri koyar;
   * semboller burada seçilemiyorsa (listesi yok, 50'den çok) `false`. */
  function choose({ universe, symbols }) {
    const select = node('evren');
    const before = { value: select.value, picked: state.picked };
    const options = [...select.options];
    const option = options.find((o) => o.value === universe)
      ?? (symbols.length === 1 && options.find((o) => o.dataset.endeks === symbols[0]));
    if (option) select.value = option.value;
    else if (symbols.length && symbols.length <= MAX_PICKED) {
      select.value = OWN_PICK;
      state.picked = [...symbols];
    } else return false;
    state.borrowed = true;
    showPicker();
    renderPicked();
    return () => {
      state.borrowed = false;
      select.value = before.value;
      state.picked = before.picked;
      showPicker();
      renderPicked();
    };
  }

  /** Seçilen sembollerin hepsi kripto mu (G-1712: saatlik mum)? */
  function onlyCrypto() {
    const select = node('evren');
    if (select.value !== OWN_PICK) return select.selectedOptions[0]?.dataset.kripto === '1';
    return state.picked.length > 0 && state.picked.every((symbol) => state.crypto.has(symbol));
  }

  /** Test edilecek sembol sayısı (G-906: süre tahmini). */
  function count() {
    const select = node('evren');
    return select.value === OWN_PICK ? state.picked.length : Number(select.selectedOptions[0]?.dataset.sayi ?? 0);
  }

  function setup() {
    restorePicked();
    searchable(node('sembol'));
    node('evren').addEventListener('change', () => {
      save();
      showPicker();
    });
    node('sembol-ekle').addEventListener('click', addSelected);
    node('sembol').addEventListener('dblclick', addSelected);
    node('sembol-ara')?.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') addSelected(); // ara, Enter: ilk eşleşen eklenir
    });
  }

  return { load, request, count, setup, choose, chosen, onlyCrypto };
}

// Strateji fikirleri sayfasının seçicisi (G-570).
let universeChanged = () => {};
const research = createSymbolPicker('arastirma', () => universeChanged());
export const onUniverseChange = (listener) => { universeChanged = listener; };
export const { onlyCrypto } = research;
export const loadUniverses = research.load;
export const universeRequest = research.request;
export const setupSymbolPicker = research.setup;
export const chooseUniverse = research.choose;
export const chosenUniverse = research.chosen;
