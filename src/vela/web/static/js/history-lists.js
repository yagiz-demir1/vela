// Sonuç geçmişinin sıralaması (G-1260) ve favori listeleri (G-1261). Saf işlevler: DOM'a ve saklamaya dokunmaz.
//
// Liste = { name, items: [kayıt anahtarı] }. Adı boş olan ilk liste hazır "Favoriler"dir: hep vardır, silinmez ve
// adlandırılmaz. Listeler yalnız anahtar tutar: kayıtların kendisi, sayısı ve deneme sayacı değişmez.
import { listNameError } from './lists.js';
import { sortScanResults } from './scan-sort.js';

export const FAVORITES = 'Favoriler';

/** Sütun → sıralama değeri. Başlıktaki `data-sirala` bu adlardan biridir. */
const VALUES = {
  tarih: (item) => Date.parse(item.created_at),
  tur: (item) => item.kind,
  strateji: (item) => item.strategy,
  hedef: (item) => item.target,
  donem: (item) => item.period,
  getiri: (item) => item.metrics.total_return,
  reel: (item) => item.metrics.real_total_return,
  altut: (item) => item.benchmark.total_return,
  sharpe: (item) => (item.metrics.trades === 0 ? null : item.metrics.sharpe), // işlemi kapanmamış kayıt sıralamada sonda (G-1498)
  'altut-sharpe': (item) => item.benchmark.sharpe,
  islem: (item) => item.metrics.trades,
};
const TEXT_COLUMNS = ['tur', 'strateji', 'hedef', 'donem'];

/** Aynı başlığa basınca: ilk yön, ters yön, özgün sıra (null). Yazı A→Z, sayı ve tarih büyükten başlar. */
export function nextSort(sort, key) {
  const first = !TEXT_COLUMNS.includes(key);
  if (sort?.key !== key) return { key, descending: first };
  return sort.descending === first ? { key, descending: !first } : null;
}

export function sortHistory(rows, sort) {
  return sort ? sortScanResults(rows, VALUES[sort.key], sort.descending) : rows;
}

/** Parametre araması tek satırdır ve en iyi ayarı değişebilir: aday numarasıyla değil oturumuyla tanınır. */
export const recordKey = (item) => (item.kind === 'parametre' ? `arama-${item.session_id}` : String(item.id));

/** G-1264: bu sonuçtan gönderilen testin kaynağı. Aramada ayar da yazılır: "en iyi" sonradan değişebilir. */
export const originOf = (item) => (item.kind === 'parametre' ? `${recordKey(item)}.${item.candidate_id}` : recordKey(item));
/** Kaynağın listedeki satırının anahtarı. */
export const originRow = (origin) => origin?.split('.')[0] ?? null;

export function readLists(text) {
  let saved = null;
  try { saved = JSON.parse(text); } catch { /* bozuk kayıt: boş başlanır */ }
  const lists = (Array.isArray(saved) ? saved : [])
    .filter((list) => typeof list?.name === 'string' && Array.isArray(list.items))
    .map(({ name, items }) => ({ name, items: [...new Set(items.filter((key) => typeof key === 'string'))] }));
  return [lists.find((list) => !list.name) ?? { name: '', items: [] }, ...lists.filter((list) => list.name)];
}

/** Yeni adın hatası (Türkçe) ya da null; hazır listenin adı da doludur. */
export function listError(name, lists) {
  return listNameError(name, lists.map((list) => ({ name: list.name || FAVORITES, user: true })));
}

const change = (lists, name, edit) => lists.map((list) => (list.name === name ? { ...list, ...edit(list) } : list));

export const addList = (lists, name) => (lists.some((list) => list.name === name) ? lists : [...lists, { name, items: [] }]);
export const renameList = (lists, name, next) => change(lists, name, () => ({ name: next }));
export const removeList = (lists, name) => lists.filter((list) => !name || list.name !== name);
/** Kaydı listeye koyar (`inside`) ya da çıkarır; ikinci kez uygulanınca sonuç değişmez. */
export const placeRecord = (lists, name, key, inside) => change(lists, name, ({ items }) => (
  { items: [...items.filter((item) => item !== key), ...(inside ? [key] : [])] }));
/** Silinen kayıt bütün listelerden çıkar. */
export const dropRecord = (lists, key) => lists.map((list) => ({ ...list, items: list.items.filter((item) => item !== key) }));
