// Sağ paneldeki listeler: hazır listeler (G-075) ve kendi listelerim (G-105). G-110'da app.js'den ayrıldı.

import { buildLists, displayCode, userLists, chooseList, listNameError, orderSymbols } from './lists.js';
import { fetchWatchlists, changeWatchlist, deleteWatchlist, fetchQuotes } from './api.js';
import { formatPrice, priceDecimals, quoteChangeText, quoteChangeValue, tone } from './format.js';
import { state } from './state.js';
import { sortableRows } from './sortable.js';
import { setupRowMenu, closeRowMenu } from './list-menu.js';
import { sparkline } from './market.js';
import { isPano } from './pano.js';
import { addTab, removeTab, setupListTabs, tabButtons } from './list-tabs.js';
import { $, element, span, setStatus, confirmFirst } from './dom.js';

let selectSymbol = () => {}; // setupListPanel verir: listede bir sembole tıklanınca çağrılır

// --- Listeler (G-075 hazır listeler, G-105 kendi listelerim) ---------------------------

const LIST_KEY = 'vela.secili_liste';
const SHORT_CODE_LENGTH = 6; // dar kod sütununa sığan en uzun kod (ör. USDTRY)

export function setList(key) {
  const changed = key !== state.list;
  state.list = key;
  try { localStorage.setItem(LIST_KEY, key); } catch { /* tarayıcı saklamaya izin vermiyorsa seçim sadece bu oturumda */ }
  if (changed) renderListChips();
}

function currentList() {
  return state.lists.find((l) => l.key === state.list);
}

/** Kullanıcı listelerini sunucudan yeniden okur; seçili liste silindiyse grafikteki sembole uygun listeye geçer. */
export async function reloadUserLists() {
  const apiLists = await fetchWatchlists().catch((error) => {
    setStatus(`Listeler okunamadı: ${error.message}`, true);
    return null;
  });
  if (apiLists) state.lists = [...buildLists(state.symbols), ...userLists(apiLists, state.symbols)];
  setList(chooseList(state.lists, state.list, state.symbol));
  renderListChips();
  renderSymbolList();
}

/** Kullanıcı listesini kaydeder; hata olursa mesaj verir. Her durumda liste sunucudaki hâliyle yeniden çizilir. */
async function storeUserList(name, change) {
  try {
    await changeWatchlist(name, change);
    return true;
  } catch (error) {
    setStatus(`Liste kaydedilemedi: ${error.message}`, true);
    return false;
  } finally {
    await reloadUserLists();
  }
}

async function createUserList() {
  const input = $('yeni-liste-adi');
  const error = listNameError(input.value, state.lists);
  if (error) {
    setStatus(error, true);
    return;
  }
  const name = input.value.trim();
  try {
    await changeWatchlist(name, { ekle: [] });
  } catch (failure) {
    setStatus(`Liste oluşturulamadı: ${failure.message}`, true);
    return;
  }
  $('yeni-liste-kutusu').hidden = true;
  input.value = '';
  setStatus('');
  state.list = `kullanici:${name}`;
  addTab(state.list);
  await reloadUserLists();
}

function setupUserLists() {
  const input = $('yeni-liste-adi');
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') createUserList();
    if (event.key === 'Escape') {
      $('yeni-liste-kutusu').hidden = true;
      input.value = '';
    }
  });
  $('listeye-ekle').addEventListener('click', () => {
    const list = currentList();
    if (!list?.user) return;
    const symbols = list.symbols.map((s) => s.symbol);
    if (symbols.includes(state.symbol)) {
      setStatus(`${displayCode(state.symbol)} zaten listede.`);
      return;
    }
    storeUserList(list.name, { ekle: [state.symbol] });
  });
  $('listeyi-sil').addEventListener('click', async () => {
    const list = currentList();
    if (!list?.user || !confirmFirst($('listeyi-sil'), 'Emin misin?')) return;
    try {
      await deleteWatchlist(list.name);
      removeTab(list.key);
    } catch (error) {
      setStatus(`Liste silinemedi: ${error.message}`, true);
    }
    await reloadUserLists();
  });
}

export function renderListChips() {
  const group = $('liste-secimi');
  if (!group) return;
  group.replaceChildren(...tabButtons());
  const add = document.createElement('button');
  add.type = 'button';
  add.id = 'yeni-liste';
  add.className = 'yeni-liste';
  add.textContent = isPano() ? '+' : '+ Yeni liste';
  add.title = 'Kendi izleme listeni oluştur';
  add.addEventListener('click', () => {
    $('yeni-liste-kutusu').hidden = false;
    $('yeni-liste-adi').focus();
  });
  group.append(add);
  const editable = Boolean(currentList()?.user);
  $('liste-araclari').hidden = !editable;
  if (!editable && $('listeyi-sil').dataset.onay) confirmFirst($('listeyi-sil')); // bekleyen silme onayı iptal
}

// --- Satırları sürükleyip sıralama (G-890) -------------------------------------------------------------

const ORDER_KEY = 'vela.listeSirasi'; // {liste anahtarı: [semboller]}

function savedOrders() {
  try {
    const orders = JSON.parse(localStorage.getItem(ORDER_KEY));
    return orders && typeof orders === 'object' ? orders : {};
  } catch { return {}; }
}

/** Ekrandaki satır sırasını seçili listenin sırası olarak saklar. */
function saveOrder() {
  const rows = [...document.querySelectorAll('#sembol-listesi li[data-sembol]')];
  const orders = { ...savedOrders(), [state.list]: rows.map((li) => li.dataset.sembol) };
  try { localStorage.setItem(ORDER_KEY, JSON.stringify(orders)); } catch { /* sıra sadece bu çizimde */ }
}

// --- Son / Günlük sütununa göre sıralama (G-891) ------------------------------------------------------

let columnSort = null; // {column: 'fiyat' | 'degisim', down: bool}; null: özgün (elle ya da varsayılan) sıra
let drawnList = null; // ekrandaki listenin anahtarı: başka listeye geçince sütun sıralaması sıfırlanır

/** Satırın sıralanan değeri; veri yoksa null (her iki yönde de sonda kalır). */
function sortValue(symbol) {
  const quote = quotes.get(symbol)?.quote;
  if (!quote || quote.close === null) return null;
  if (columnSort.column === 'fiyat') return quote.close;
  return quoteChangeValue(quote.close, quote.change, state.bySymbol.get(symbol)?.asset_class);
}

/** Listenin sembolleri ekranda görünecek sırayla. */
function orderedItems(list) {
  const items = orderSymbols(list?.symbols ?? [], savedOrders()[list?.key]);
  if (!columnSort) return items;
  const values = new Map(items.map((item) => [item, sortValue(item.symbol)]));
  return [...items].sort((a, b) => {
    const [x, y] = [values.get(a), values.get(b)];
    if (x === null || y === null) return (x === null) - (y === null);
    return columnSort.down ? y - x : x - y;
  });
}

/** Satırları yeniden kurmadan sıraya dizer; sıra zaten doğruysa dokunmaz (odak ve kaydırma bozulmaz). */
function arrangeRows() {
  const ul = $('sembol-listesi');
  const rows = new Map([...ul.querySelectorAll('li[data-sembol]')].map((li) => [li.dataset.sembol, li]));
  const wanted = orderedItems(currentList()).map((item) => rows.get(item.symbol)).filter(Boolean);
  if (wanted.some((li, index) => li !== ul.children[index])) ul.append(...wanted);
  for (const li of wanted) li.draggable = !columnSort; // sütuna göre sıralıyken elle sıralama kapalı
}

function showColumnSort() {
  for (const button of document.querySelectorAll('.liste-baslik button[data-sirala]')) {
    button.querySelector('.sira-isareti')?.remove();
    const active = columnSort?.column === button.dataset.sirala;
    if (!active) { delete button.dataset.yon; continue; }
    button.dataset.yon = columnSort.down ? 'azalan' : 'artan';
    button.prepend(span('sira-isareti', columnSort.down ? '▼' : '▲'));
  }
}

function setupColumnSort() {
  for (const button of document.querySelectorAll('.liste-baslik button[data-sirala]')) {
    button.addEventListener('click', () => {
      const column = button.dataset.sirala;
      if (columnSort?.column !== column) columnSort = { column, down: true };
      else columnSort = columnSort.down ? { column, down: false } : null;
      showColumnSort();
      arrangeRows();
      $('sembol-listesi').scrollTop = 0;
    });
  }
}

function symbolButton(item) {
  const button = document.createElement('button');
  button.type = 'button';
  button.title = `${item.symbol} · ${item.name}`;
  button.setAttribute('aria-current', String(item.symbol === state.symbol));
  button.append(span('kod', displayCode(item.symbol)), span('ad', item.name), span('fiyat', ''), span('degisim', ''));
  if (isPano()) button.append(span('ay-cizgisi', '')); // G-1971: bir aylık küçük çizgi
  button.addEventListener('click', () => selectSymbol(item.symbol));
  return button;
}

/** G-1722: endeks listesinin başında, sıralamadan ve kaydırmadan etkilenmeyen endeks satırı. */
function renderIndexRow(head) {
  const box = $('endeks-satiri');
  box.hidden = !head;
  box.replaceChildren();
  if (!head) return;
  const li = document.createElement('li');
  li.dataset.endeks = head.symbol;
  li.append(symbolButton(head));
  box.append(li);
}

/**
 * G-1721: `symbol`, `before` satırının hemen üstüne girer (listede varsa oraya taşınır). Sütuna göre sıralıyken
 * eklenirse liste kendi sırasına döner.
 */
async function addAbove(list, symbol, before) {
  if (symbol === before) return;
  const order = orderedItems(list).map((item) => item.symbol).filter((s) => s !== symbol);
  order.splice(order.indexOf(before), 0, symbol);
  const orders = { ...savedOrders(), [list.key]: order };
  try { localStorage.setItem(ORDER_KEY, JSON.stringify(orders)); } catch { /* sıra saklanamaz: sembol sona eklenir */ }
  await storeUserList(list.name, { ekle: [symbol] });
}

/** Yerleşim değişti (G-1970): liste düğmeleri ve satırlar yeni görünümle çizilir. */
export function redrawList() {
  renderListChips();
  renderSymbolList();
}

export function renderSymbolList() {
  const ul = $('sembol-listesi');
  if (!ul) return;
  closeRowMenu();
  ul.replaceChildren();
  const list = currentList();
  if (drawnList !== state.list) {
    drawnList = state.list;
    columnSort = null;
    showColumnSort();
  }
  // G-892: "STOXX50E" gibi uzun kod varsa kod sütunu genişler (başlıkla birlikte); öbür listelerde ada yer kalır.
  const longCode = (list?.symbols ?? []).some((item) => displayCode(item.symbol).length > SHORT_CODE_LENGTH);
  ul.parentElement.classList.toggle('uzun-kodlu', longCode);
  ul.parentElement.classList.toggle('kendi-listem', Boolean(list?.user && list.symbols.length));
  if (list?.user && list.symbols.length === 0) {
    const empty = document.createElement('li');
    empty.className = 'liste-bos';
    empty.textContent = 'Liste boş. Grafikteki sembolü eklemek için "+ Grafikteki sembol"e bas.';
    ul.append(empty);
  }
  for (const item of orderedItems(list)) {
    const li = document.createElement('li');
    li.dataset.sembol = item.symbol;
    li.draggable = !columnSort; // G-890
    li.append(symbolButton(item));
    if (list.user) {
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'liste-cikar';
      remove.dataset.cikar = item.symbol;
      remove.textContent = '×';
      remove.title = 'Listeden çıkar';
      remove.addEventListener('click', () => {
        storeUserList(list.name, { cikar: [item.symbol] });
      });
      li.append(remove);
    }
    ul.append(li);
  }
  renderIndexRow(list?.head);
  shownSymbols = (list?.symbols ?? []).map((item) => item.symbol); // not önceki listeyi saymasın
  if (list?.head) shownSymbols.splice(QUOTE_CHUNK - 1, 0, list.head.symbol); // endeksin fiyatı ilk parçayla gelir
  fillQuotes();
  loadQuotes(shownSymbols);
}

// --- Son fiyat ve günlük değişim (G-114) --------------------------------------------------------------

const QUOTE_TTL_MS = 5 * 60 * 1000; // gecikmeli günlük veri: 5 dakikada bir yeniden sormak yeter
const QUOTE_CHUNK = 10; // ilk seferde veri indirilir; küçük parçalar halinde sorulur, gelen satırlar hemen dolar
const quotes = new Map(); // sembol → { quote, at }
const asking = new Set(); // cevabı beklenen semboller: liste yeniden çizilince aynı parça ikinci kez sorulmaz (G-440)
let quoteRun = 0; // her çizimde artar: eski listenin kalan parçaları sorulmaz
let shownSymbols = []; // ekrandaki listenin sembolleri (son çizim)

/** Ekrandaki satırlara eldeki fiyatları yazar (satırlar yeniden kurulmaz: kaydırma ve tıklama bozulmaz). */
function fillQuotes() {
  for (const li of document.querySelectorAll('#endeks-satiri li, #sembol-listesi li[data-sembol]')) {
    const entry = quotes.get(li.dataset.sembol ?? li.dataset.endeks);
    const price = li.querySelector('.fiyat');
    const change = li.querySelector('.degisim');
    if (!entry || !price || !change) continue;
    const { quote } = entry;
    if (quote.close === null) {
      price.textContent = '–';
      price.title = quote.error ?? '';
      change.textContent = '';
      continue;
    }
    const assetClass = state.bySymbol.get(quote.symbol)?.asset_class;
    const decimals = priceDecimals(assetClass);
    price.textContent = formatPrice(quote.close, decimals);
    price.title = quote.date ? `Son kapanış: ${quote.date}` : '';
    change.textContent = quoteChangeText(quote.close, quote.change, assetClass);
    change.className = `degisim ${tone(quote.change)}`.trim();
    if (quote.spark) li.querySelector('.ay-cizgisi')?.replaceChildren(sparkline(quote.spark, 78));
  }
  if (columnSort) arrangeRows(); // fiyatlar parça parça gelir
  showPriceNote();
}

/** G-910: fiyatı gelmeyen satır varsa listenin altında kaç tane olduğu, nedeni ve "Yeniden dene" düğmesi. */
function showPriceNote() {
  const box = $('fiyat-notu');
  const failed = shownSymbols.map((symbol) => quotes.get(symbol)?.quote).filter((quote) => quote && quote.close === null);
  box.hidden = !failed.length;
  box.replaceChildren();
  if (!failed.length) return;
  const reasons = new Set(failed.map((quote) => quote.reason ?? quote.error ?? ''));
  const text = reasons.size > 1
    ? `${failed.length} sembolün fiyatı alınamadı. Nedeni için "–" işaretinin üstüne gelin.`
    : `${failed.length} sembolün fiyatı alınamadı: ${[...reasons][0]}`;
  const button = element('button', 'dugme', 'Yeniden dene');
  button.type = 'button';
  button.addEventListener('click', () => {
    button.disabled = true;
    for (const quote of failed) quotes.get(quote.symbol).at = 0; // eskimiş sayılır: loadQuotes yeniden sorar
    loadQuotes(shownSymbols);
  });
  box.append(span('', text), button);
}

/**
 * Fiyatı olmayan ya da eskimiş sembolleri sorar; her parça gelince satırlar dolar. Hata listeyi bozmaz.
 * Parçalar sırayla sorulur (aynı anda tek istek): tarayıcı bir sunucuya en çok 6 bağlantı açar; fiyat istekleri
 * bunları doldurursa grafiğin kendi isteği bekler. Liste değişirse eski listenin kalan parçaları sorulmaz.
 */
async function loadQuotes(symbols, retry = true) {
  const run = ++quoteRun;
  shownSymbols = symbols;
  const now = Date.now();
  const missing = symbols.filter((symbol) => !asking.has(symbol)
    && (!quotes.has(symbol) || now - quotes.get(symbol).at > QUOTE_TTL_MS
      || (isPano() && quotes.get(symbol).quote.close !== null && !quotes.get(symbol).quote.spark)));
  for (let start = 0; start < missing.length; start += QUOTE_CHUNK) {
    if (run !== quoteRun) return;
    const chunk = missing.slice(start, start + QUOTE_CHUNK);
    for (const symbol of chunk) asking.add(symbol);
    let failed = false;
    const lines = isPano();
    try {
      const rows = await fetchQuotes(chunk, lines);
      for (const quote of rows) quotes.set(quote.symbol, { quote, at: Date.now() });
    } catch (error) {
      failed = true;
      for (const symbol of chunk) { // elde eski fiyat varsa o kalır; `at: 0`: sonraki çizimde yeniden sorulur
        if (quotes.get(symbol)?.quote.close == null) quotes.set(symbol, { quote: { symbol, close: null, change: null, error: error.message }, at: 0 });
      }
    }
    for (const symbol of chunk) asking.delete(symbol);
    fillQuotes(); // önceki çizimin sorduğu parça da gelince ekrandaki satırlar dolar
    if (isPano() && !lines) { loadQuotes(shownSymbols, retry); return; } // beklerken Pano'ya geçildi: çizgiler de sorulur
    // Yeni çizim bu parçayı "soruluyor" diye atlamıştı: cevap gelmediyse ekrandaki liste için bir kez daha sorulur.
    if (failed && retry && run !== quoteRun) { loadQuotes(shownSymbols, false); return; }
  }
}

/** Sembol değişince açık liste: içeriyorsa ya da kullanıcı listesiyse aynı kalır, değilse sembolün hazır listesi. */
export function followSymbol(symbol) {
  setList(chooseList(state.lists, state.list, symbol));
}

/** Listeleri (hazır + kullanıcının) yükler, saklı seçimi geri getirir, düğmeleri bağlar ve paneli çizer. */
export async function setupListPanel({ onSelect }) {
  selectSymbol = onSelect;
  const apiLists = await fetchWatchlists().catch(() => []);
  state.lists = [...buildLists(state.symbols), ...userLists(apiLists, state.symbols)];
  try {
    const saved = localStorage.getItem(LIST_KEY);
    if (saved && state.lists.some((l) => l.key === saved)) state.list = saved;
  } catch { /* saklama kapalı: varsayılan liste */ }
  setupUserLists();
  sortableRows($('sembol-listesi'), { selector: 'li[data-sembol]', onSort: saveOrder, enabled: () => !columnSort });
  setupListTabs({
    open: (key) => {
      setList(key);
      renderListChips();
      renderSymbolList();
    },
    redraw: renderListChips,
  });
  setupColumnSort();
  setupRowMenu($('sembol-listesi'), {
    list: () => (currentList()?.user ? currentList() : null),
    symbols: () => state.symbols,
    remove: (list, symbol) => storeUserList(list.name, { cikar: [symbol] }),
    addAbove,
    beforeAdd: () => { // ekleme kutusu satırın üstünde durur: satırlar kendi sırasında olmalı
      if (!columnSort) return;
      columnSort = null;
      showColumnSort();
      arrangeRows();
    },
  });
  renderListChips();
  renderSymbolList();
}
