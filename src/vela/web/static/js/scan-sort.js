// Tarama sonuçlarını sütuna göre sıralama (G-1173). Saf işlev: DOM'a dokunmaz.

/** Sonuç tablosunun sütun sırasıyla alan adları. */
export const SCAN_COLUMNS = ['symbol', 'name', 'date', 'close', 'degisim', 'rsi14', 'sma200_uzaklik', 'puan'];

const missing = (value) => value === null || value === undefined || (typeof value === 'number' && !Number.isFinite(value));

/** `key` alanına (ya da satırdan değer okuyan işleve) göre sıralı yeni dizi; boş değerler iki yönde de sonda kalır, eşitler geliş sırasını korur. */
export function sortScanResults(results, key, descending = false) {
  const sign = descending ? -1 : 1;
  const read = typeof key === 'function' ? key : (row) => row[key];
  return results.map((row, index) => ({ row, index })).sort((a, b) => {
    const [x, y] = [read(a.row), read(b.row)];
    if (missing(x) || missing(y)) return (missing(x) ? 1 : 0) - (missing(y) ? 1 : 0) || a.index - b.index;
    const order = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), 'tr');
    return sign * order || a.index - b.index;
  }).map((item) => item.row);
}
