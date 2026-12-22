// Sağ paneldeki listeler: hazır listeler (G-075) ve kendi listelerim (G-105). G-110'da app.js'den ayrıldı.

import { buildLists, displayCode, userLists, chooseList, listNameError, orderSymbols } from './lists.js';
import { fetchWatchlists, saveWatchlist, deleteWatchlist, fetchQuotes } from './api.js';
import { formatPrice, priceDecimals, quoteChangeText, tone } from './format.js';
import { state } from './state.js';
import { $, span, setStatus, confirmFirst } from './dom.js';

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
async function reloadUserLists() {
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
async function storeUserList(name, symbols) {
  try {
    await saveWatchlist(name, symbols);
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
    await saveWatchlist(name, []);
  } catch (failure) {
    setStatus(`Liste oluşturulamadı: ${failure.message}`, true);
    return;
  }
  $('yeni-liste-kutusu').hidden = true;
  input.value = '';
  setStatus('');
  state.list = `kullanici:${name}`;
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
    storeUserList(list.name, [...symbols, state.symbol]);
  });
  $('listeyi-sil').addEventListener('click', async () => {
    const list = currentList();
    if (!list?.user || !confirmFirst($('listeyi-sil'), 'Emin misin?')) return;
    try {
      await deleteWatchlist(list.name);
    } catch (error) {
      setStatus(`Liste silinemedi: ${error.message}`, true);
    }
    await reloadUserLists();
  });
}

export function renderListChips() {
  const group = $('liste-secimi');
  if (!group) return;
  group.replaceChildren();
  for (const list of state.lists) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = list.label;
    if (list.user) button.className = 'kullanici-listesi'; // kendi listelerim hazır endekslerden ayrı görünür (08.12)
    button.title = list.user ? 'Kendi listem' : 'Hazır liste';
    button.setAttribute('aria-pressed', String(list.key === state.list));
    button.addEventListener('click', () => {
      setList(list.key);
      renderListChips();
      renderSymbolList();
    });
    group.append(button);
  }
  const add = document.createElement('button');
  add.type = 'button';
  add.id = 'yeni-liste';
  add.className = 'yeni-liste';
  add.textContent = '+ Yeni liste';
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

let dragged = null; // sürüklenen satır

function clearDropMarks() {
  for (const li of document.querySelectorAll('#sembol-listesi .birak-ust, #sembol-listesi .birak-alt')) {
    li.classList.remove('birak-ust', 'birak-alt');
  }
}

function setupRowSorting() {
  const ul = $('sembol-listesi');
  const target = (event) => (dragged?.isConnected ? event.target.closest('li[data-sembol]') : null);
  const inLowerHalf = (event, li) => {
    const box = li.getBoundingClientRect();
    return event.clientY > box.top + box.height / 2;
  };
  ul.addEventListener('dragstart', (event) => {
    dragged = event.target.closest?.('li[data-sembol]') ?? null;
    if (!dragged) return;
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('application/x-vela-sembol', dragged.dataset.sembol); // metin kutusuna yapışmaz
    dragged.classList.add('suruklenen');
  });
  ul.addEventListener('dragover', (event) => {
    const li = target(event);
    if (!li) return;
    event.preventDefault(); // bırakmaya izin ver
    clearDropMarks();
    if (li !== dragged) li.classList.add(inLowerHalf(event, li) ? 'birak-alt' : 'birak-ust');
  });
  ul.addEventListener('drop', (event) => {
    const li = target(event);
    if (!li) return;
    event.preventDefault();
    if (li === dragged) return;
    if (inLowerHalf(event, li)) li.after(dragged); else li.before(dragged);
    saveOrder();
  });
  ul.addEventListener('dragend', () => {
    clearDropMarks();
    dragged?.classList.remove('suruklenen');
    dragged = null;
  });
  // Klavye: Alt+↑ / Alt+↓ odaktaki satırı bir sıra taşır.
  ul.addEventListener('keydown', (event) => {
    if (!event.altKey || !['ArrowUp', 'ArrowDown'].includes(event.key)) return;
    const li = event.target.closest('li[data-sembol]');
    if (!li) return;
    event.preventDefault();
    const focused = event.target;
    const other = event.key === 'ArrowUp' ? li.previousElementSibling : li.nextElementSibling;
    if (!other?.dataset.sembol) return;
    if (event.key === 'ArrowUp') other.before(li); else other.after(li);
    focused.focus(); // satır taşınınca odak kaybolur
    saveOrder();
  });
}

export function renderSymbolList() {
  const ul = $('sembol-listesi');
  if (!ul) return;
  ul.replaceChildren();
  const list = currentList();
  // G-892: "STOXX50E" gibi uzun kod varsa kod sütunu genişler (başlıkla birlikte); öbür listelerde ada yer kalır.
  const longCode = (list?.symbols ?? []).some((item) => displayCode(item.symbol).length > SHORT_CODE_LENGTH);
  ul.parentElement.classList.toggle('uzun-kodlu', longCode);
  if (list?.user && list.symbols.length === 0) {
    const empty = document.createElement('li');
    empty.className = 'liste-bos';
    empty.textContent = 'Liste boş. Grafikteki sembolü eklemek için "+ Grafikteki sembol"e bas.';
    ul.append(empty);
  }
  for (const item of orderSymbols(list?.symbols ?? [], savedOrders()[list?.key])) {
    const li = document.createElement('li');
    li.dataset.sembol = item.symbol;
    li.draggable = true; // G-890
    const button = document.createElement('button');
    button.type = 'button';
    button.title = `${item.symbol} · ${item.name}`;
    button.setAttribute('aria-current', String(item.symbol === state.symbol));
    button.append(span('kod', displayCode(item.symbol)), span('ad', item.name), span('fiyat', ''), span('degisim', ''));
    button.addEventListener('click', () => selectSymbol(item.symbol));
    li.append(button);
    if (list.user) {
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'liste-cikar';
      remove.dataset.cikar = item.symbol;
      remove.textContent = '×';
      remove.title = 'Listeden çıkar';
      remove.addEventListener('click', () => {
        storeUserList(list.name, list.symbols.map((s) => s.symbol).filter((s) => s !== item.symbol));
      });
      li.append(remove);
    }
    ul.append(li);
  }
  fillQuotes();
  loadQuotes((list?.symbols ?? []).map((item) => item.symbol));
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
  for (const li of document.querySelectorAll('#sembol-listesi li[data-sembol]')) {
    const entry = quotes.get(li.dataset.sembol);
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
  }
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
    && (!quotes.has(symbol) || now - quotes.get(symbol).at > QUOTE_TTL_MS));
  for (let start = 0; start < missing.length; start += QUOTE_CHUNK) {
    if (run !== quoteRun) return;
    const chunk = missing.slice(start, start + QUOTE_CHUNK);
    for (const symbol of chunk) asking.add(symbol);
    let failed = false;
    try {
      const rows = await fetchQuotes(chunk);
      for (const quote of rows) quotes.set(quote.symbol, { quote, at: Date.now() });
    } catch { failed = true; /* fiyat gelmezse satır boş kalır; sonraki çizimde yeniden denenir */ }
    for (const symbol of chunk) asking.delete(symbol);
    fillQuotes(); // önceki çizimin sorduğu parça da gelince ekrandaki satırlar dolar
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
  setupRowSorting();
  renderListChips();
  renderSymbolList();
}
