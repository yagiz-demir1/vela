// Sağ paneldeki hazır sembol listeleri ve sembol arama (G-075).
// G-105: kullanıcının kendi listeleri (sunucuda `/api/watchlists`, G-083) ve hangi listenin seçili kalacağı.

// Endeks vadelileri (ES=F, NQ=F…). Emtia vadelileri (GC=F…) asset_class 'emtia' olduğu için buraya girmez.
const isIndexFuture = (s) => s.asset_class === 'endeks' && s.symbol.endsWith('=F');

export const LISTS = [
  { key: 'BIST30', label: 'BIST 30', index: 'XU030.IS', match: (s) => s.indices.includes('BIST30') },
  { key: 'BIST100', label: 'BIST 100', index: 'XU100.IS', match: (s) => s.indices.includes('BIST100') },
  { key: 'DAX40', label: 'DAX 40', index: '^GDAXI', match: (s) => s.indices.includes('DAX40') },
  { key: 'MDAX', label: 'MDAX', index: '^MDAXI', match: (s) => s.indices.includes('MDAX') },
  { key: 'NASDAQ100', label: 'NASDAQ 100', index: '^NDX', match: (s) => s.indices.includes('NASDAQ100') },
  { key: 'SP100', label: 'S&P 100', match: (s) => s.indices.includes('SP100') },
  { key: 'SP500', label: 'S&P 500', index: '^GSPC', match: (s) => s.indices.includes('SP500') }, // G-361 (11.12)
  { key: 'FTSE100', label: 'FTSE 100', index: '^FTSE', match: (s) => s.indices.includes('FTSE100') },
  { key: 'N225', label: 'Nikkei 225', index: '^N225', match: (s) => s.indices.includes('N225') },
  { key: 'emtia', label: 'Emtia', match: (s) => s.asset_class === 'emtia' },
  { key: 'doviz', label: 'Döviz', match: (s) => s.asset_class === 'doviz' },
  { key: 'endeks', label: 'Endeksler', match: (s) => s.asset_class === 'endeks' && !isIndexFuture(s) },
  { key: 'vadeli', label: 'Vadeli', match: isIndexFuture }, // G-893
  { key: 'tahvil', label: 'Tahvil', match: (s) => s.asset_class === 'tahvil' },
  { key: 'fon', label: 'Fonlar', match: (s) => s.asset_class === 'fon' }, // G-1570
  { key: 'avrofon', label: 'Avro fonları', match: (s) => s.asset_class === 'fon' && s.currency === 'EUR' }, // G-2313
  { key: 'kripto', label: 'Kripto', match: (s) => s.asset_class === 'kripto' }, // G-1471
];

export const DEFAULT_LIST = 'BIST30';

// G-895 (20.12): seçim yapmamış kullanıcıda üstte duran listeler.
export const DEFAULT_TABS = ['NASDAQ100', 'SP500', 'DAX40', 'FTSE100', 'emtia', 'tahvil'];

/**
 * Üstte duran (`shown`, kayıtlı sırayla) ve "Daha fazla" menüsündeki (`hidden`) listeler. `saved`: liste anahtarları;
 * null ise varsayılanlar ve kullanıcının kendi listeleri. Artık olmayan listenin anahtarı atlanır.
 */
export function tabLists(lists, saved) {
  const keys = saved ?? [...DEFAULT_TABS, ...lists.filter((list) => list.user).map((list) => list.key)];
  const shown = keys.map((key) => lists.find((list) => list.key === key)).filter(Boolean);
  return { shown, hidden: lists.filter((list) => !shown.includes(list)) };
}

/**
 * Sembol listesinden hazır listeler: [{key, label, symbols, head?}], LISTS sırasıyla. `head` (G-1722): endeksin kendisi;
 * yalnız ekranda listenin başında durur, üyelere (`symbols`) girmez. Veride yoksa (ör. S&P 100) alan boştur.
 */
export function buildLists(symbols) {
  return LISTS.map((list) => ({
    key: list.key,
    label: list.label,
    symbols: symbols.filter(list.match),
    head: list.index && symbols.find((s) => s.symbol === list.index),
  }));
}

const USER_PREFIX = 'kullanici:';
const MAX_NAME = 40;

/**
 * API'deki kullanıcı listeleri (`builtin: false`) → [{key: 'kullanici:<ad>', label, name, user: true, symbols}].
 * `symbols` sembol nesneleridir; sembol listesinde olmayan (ör. kaldırılmış) sembol atlanır.
 */
export function userLists(apiLists, symbols) {
  const bySymbol = new Map(symbols.map((s) => [s.symbol, s]));
  return (apiLists || []).filter((list) => list.builtin === false).map((list) => ({
    key: USER_PREFIX + list.name,
    label: list.name,
    name: list.name,
    user: true,
    symbols: list.symbols.map((symbol) => bySymbol.get(symbol)).filter(Boolean),
  }));
}

/**
 * Sembol seçilince hangi liste açık kalır: seçili liste sembolü içeriyorsa ya da kullanıcı listesiyse o;
 * değilse sembolü içeren ilk hazır liste; o da yoksa seçili liste (o da yoksa varsayılan).
 */
export function chooseList(lists, currentKey, symbol) {
  const current = lists.find((list) => list.key === currentKey);
  if (current && (current.user || current.head?.symbol === symbol || current.symbols.some((s) => s.symbol === symbol))) return currentKey;
  const owner = lists.find((list) => !list.user && list.symbols.some((s) => s.symbol === symbol));
  if (owner) return owner.key;
  return current ? currentKey : DEFAULT_LIST;
}

/** G-890: sembolleri kayıtlı sıraya dizer. Kayıtta olmayan (sonradan eklenen) sona gider, listeden kalkan atlanır. */
export function orderSymbols(symbols, saved) {
  if (!Array.isArray(saved)) return symbols;
  const place = new Map(saved.map((symbol, index) => [symbol, index]));
  const rank = (item) => place.get(item.symbol) ?? Infinity;
  return [...symbols].sort((a, b) => (rank(a) === rank(b) ? 0 : rank(a) - rank(b)));
}

/** Yeni liste adının hatası (Türkçe) ya da geçerliyse null. */
export function listNameError(name, lists) {
  const clean = (name ?? '').trim();
  if (!clean) return 'Listenin adı boş olamaz.';
  if (clean.length > MAX_NAME) return `Listenin adı en fazla ${MAX_NAME} karakter olabilir.`;
  if (clean.includes('/')) return 'Listenin adında "/" olamaz.';
  if (lists.some((list) => list.user && normalize(list.name) === normalize(clean))) return `Bu adla bir liste var: ${clean}`;
  return null;
}

/**
 * Listede gösterilen kısa kod: "THYAO.IS" → "THYAO", "7203.T" → "7203", "USDTRY=X" → "USDTRY",
 * "^NDX" → "NDX", "DX-Y.NYB" → "DXY" (G-892), "ES=F" → "ES" (G-893; emtia "GC=F" aynen kalır). Sadece görünen yazı: her yerde gerçek sembol kullanılır.
 */
export function displayCode(symbol) {
  if (symbol === 'DX-Y.NYB') return 'DXY';
  return symbol.replace(/^\^/, '').replace(/\.(IS|DE|L|T|NYB)$/, '').replace(/=X$/, '')
    .replace(/^(ES|NQ|YM|RTY)=F$/, '$1');
}

/**
 * Arama kutusuna yazılanı sembole çevirir; bulunamazsa null.
 * Sıra: tam kod, kısa kod ("thyao"), adın tamamı ("apple"). Büyük-küçük harf fark etmez.
 */
export function resolveSymbol(symbols, text) {
  const query = normalize(text ?? '');
  if (!query) return null;
  const found = symbols.find((s) => normalize(s.symbol) === query)
    ?? symbols.find((s) => normalize(displayCode(s.symbol)) === query)
    ?? symbols.find((s) => normalize(s.name) === query);
  return found ? found.symbol : null;
}

/**
 * Karşılaştırma için büyük harf. Türkçede "i" büyüyünce "İ", "ı" büyüyünce "I" olur; kodlar ASCII
 * olduğu için ikisi de "I" sayılır ("intc" → INTC, "isctr" → ISCTR). Aynı kural iki tarafa uygulanır.
 */
function normalize(value) {
  return value.trim().toLocaleUpperCase('tr-TR').replace(/İ/g, 'I');
}
