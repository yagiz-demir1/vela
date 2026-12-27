// Sonuç geçmişindeki favori listeleri (G-1261): üstteki liste düğmeleri ve satırdaki yıldızın menüsü.
// Listeler bu bilgisayarda saklanır; deneme kayıtları gibi hesapla eşitlenmez (kayıt numaraları bilgisayara özeldir).
import { $, element, confirmFirst, setBoxStatus } from './dom.js';
import { FAVORITES, addList, dropRecord, listError, placeRecord, readLists, recordKey, removeList, renameList } from './history-lists.js';

const KEY = 'vela.gecmis.listeler';

let lists = readLists(null);
let active = null; // açık listenin adı ('' = Favoriler); null: bütün kayıtlar
let renaming = false;
let menuKey = null; // menüsü açık olan kaydın anahtarı
let changed = () => {}; // setupFavorites verir

export const activeList = () => lists.find((list) => list.name === active) ?? null;

/** Açık listeyi kapatır (bütün kayıtlar); çağıran sayfa kendisi yeniler. */
export function showEverything() {
  active = null;
}

/** Listeleri ayar dosyasından yeniden okur: sayfa açıkken yapay zeka bağlantısı da kayıt ekleyebilir (G-1554).
 * Dosya okunamazsa tarayıcıdaki listeler kalır. */
export async function refreshLists() {
  try { await window.velaAyarlariTazele?.([KEY]); } catch { /* sunucuya ulaşılamadı: tarayıcıdaki listeler */ }
  try { lists = readLists(localStorage.getItem(KEY)); } catch { /* saklama kapalı: bu oturumdaki listeler */ }
  if (!activeList()) active = null; // açık liste başka yerde silinmiş
}

/** `edit(listeler)` ekranda hemen görünür, dosyadaki son hâle uygulanıp saklanır: sayfadaki eski hâl saklansaydı arada
 * eklenenler silinirdi. */
let unsaved = 0; // dosyadaki son hâl beklenirken henüz saklanmamış değişiklik
async function store(edit) {
  lists = edit(lists);
  unsaved += 1;
  changed();
  await refreshLists();
  lists = edit(lists);
  try { localStorage.setItem(KEY, JSON.stringify(lists)); } catch { /* saklama kapalı: listeler bu oturumda geçerli */ }
  unsaved -= 1;
  changed();
}
// Sayfa o beklemede kapanırsa son tıklama kaybolmaz. `capture`: kalici.js'in gönderiminden önce çalışır.
window.addEventListener('pagehide', () => {
  if (unsaved) try { localStorage.setItem(KEY, JSON.stringify(lists)); } catch { /* saklama kapalı */ }
}, { capture: true });

/** Kullanıcının verdiği ad çevrilmez; hazır "Favoriler" çevrilir. */
function nameSpan(list) {
  const name = element('span', '', list.name || FAVORITES);
  if (list.name) name.translate = false;
  return name;
}

function chip(list, count) {
  const button = element('button', 'secenek');
  button.type = 'button';
  button.dataset.liste = list ? list.name : 'hepsi';
  button.setAttribute('aria-pressed', String((list ? list.name : null) === active));
  button.append(list ? nameSpan(list) : element('span', '', 'Hepsi'), element('span', 'sayi', String(count)));
  button.addEventListener('click', () => {
    active = list ? list.name : null;
    closeNameBox();
    changed();
  });
  return button;
}

/** Üstteki düğmeler; sayılar artık var olmayan kayıtları içermez. */
export function renderFavoriteBar(rows, allCount) {
  const keys = new Set(rows.map(recordKey));
  $('gecmis-listeleri').replaceChildren(chip(null, allCount),
    ...lists.map((list) => chip(list, list.items.filter((key) => keys.has(key)).length)));
  const custom = Boolean(active);
  $('gecmis-liste-adlandir').hidden = !custom;
  $('gecmis-liste-sil').hidden = !custom;
  if ($('gecmis-liste-sil').dataset.onay) confirmFirst($('gecmis-liste-sil')); // bekleyen onay başka listeye geçmesin
}

function closeNameBox() {
  $('gecmis-liste-adi').hidden = true;
}

function openNameBox(rename) {
  renaming = rename;
  const input = $('gecmis-liste-adi');
  input.value = rename ? active : '';
  input.hidden = false;
  input.focus();
  input.select();
}

function saveName() {
  const name = $('gecmis-liste-adi').value.trim();
  if (renaming && name === active) {
    closeNameBox();
    return;
  }
  const error = listError(name, renaming ? lists.filter((list) => list.name !== active) : lists); // kendi adının büyük harfi
  if (error) {
    setBoxStatus('gecmis-durum', error, 'hata');
    return;
  }
  const old = renaming ? active : null;
  closeNameBox();
  store((now) => {
    active = name;
    return old === null ? addList(now, name) : renameList(now, old, name);
  });
}

export function starButton(item) {
  const key = recordKey(item);
  const inside = lists.some((list) => list.items.includes(key));
  const button = element('button', 'yildiz', inside ? '★' : '☆');
  button.type = 'button';
  button.dataset.islem = 'favori';
  button.dataset.anahtar = key;
  button.title = 'Favori listelerine ekle ya da çıkar';
  button.setAttribute('aria-pressed', String(inside));
  button.setAttribute('aria-haspopup', 'true');
  button.addEventListener('click', (event) => {
    event.stopPropagation(); // satırın ayrıntısı açılmasın
    if (menuKey === key) closeMenu();
    else openMenu(key, button);
  });
  return button;
}

export function forgetRecord(item) {
  return store((now) => dropRecord(now, recordKey(item)));
}

function renderMenu() {
  const rows = lists.map((list) => {
    const label = element('label');
    const box = element('input');
    box.type = 'checkbox';
    box.checked = list.items.includes(menuKey);
    box.addEventListener('change', () => { const key = menuKey; const inside = box.checked; store((now) => placeRecord(now, list.name, key, inside)); });
    label.append(box, nameSpan(list));
    return label;
  });
  const input = element('input');
  input.type = 'text';
  input.maxLength = 40;
  input.placeholder = 'Yeni liste adı, Enter ile ekle';
  input.setAttribute('aria-label', 'Yeni listenin adı');
  const note = element('p', 'uyari');
  note.setAttribute('role', 'alert');
  input.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter') return;
    const name = input.value.trim();
    const error = listError(name, lists);
    note.textContent = error ?? '';
    if (error) return;
    const key = menuKey;
    store((now) => placeRecord(addList(now, name), name, key, true));
    renderMenu();
    $('gecmis-liste-menusu').querySelector('input[type=text]').focus();
  });
  $('gecmis-liste-menusu').replaceChildren(...rows, input, note);
}

function openMenu(key, anchor) {
  menuKey = key;
  renderMenu();
  const menu = $('gecmis-liste-menusu');
  menu.hidden = false;
  const place = anchor.getBoundingClientRect();
  const below = place.bottom + 4;
  const fits = below + menu.offsetHeight <= window.innerHeight;
  menu.style.top = `${fits ? below : Math.max(4, place.top - 4 - menu.offsetHeight)}px`;
  menu.style.left = `${Math.max(4, Math.min(place.left, window.innerWidth - menu.offsetWidth - 4))}px`;
  menu.querySelector('input').focus();
}

function closeMenu() {
  menuKey = null;
  $('gecmis-liste-menusu').hidden = true;
}

/** `onChange()`: liste seçimi ya da içeriği değişince. */
export function setupFavorites(onChange) {
  changed = onChange;
  try { lists = readLists(localStorage.getItem(KEY)); } catch { /* saklama kapalı: boş listeler */ }
  $('gecmis-liste-yeni').addEventListener('click', () => openNameBox(false));
  $('gecmis-liste-adlandir').addEventListener('click', () => openNameBox(true));
  $('gecmis-liste-adi').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') saveName();
    if (event.key === 'Escape') closeNameBox();
  });
  $('gecmis-liste-sil').addEventListener('click', () => {
    if (!confirmFirst($('gecmis-liste-sil'), 'Emin misin?')) return;
    const name = active;
    active = null;
    closeNameBox();
    store((now) => removeList(now, name));
  });
  const outside = (target) => menuKey !== null && !target.closest('#gecmis-liste-menusu, .yildiz');
  document.addEventListener('click', (event) => {
    if (!outside(event.target)) return;
    closeMenu();
    if (!event.target.closest('#gecmis-tablosu tbody')) return;
    event.preventDefault(); // menüyü kapatan tıklama alttaki satırın raporunu açmasın, kaydı seçmesin
    event.stopPropagation();
  }, true);
  document.addEventListener('scroll', (event) => {
    if (menuKey !== null && event.target !== $('gecmis-liste-menusu')) closeMenu();
  }, true);
  window.addEventListener('popstate', closeMenu);
  window.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || menuKey === null) return;
    const key = menuKey;
    closeMenu();
    [...document.querySelectorAll('#gecmis-tablosu .yildiz')].find((button) => button.dataset.anahtar === key)?.focus();
  });
}
