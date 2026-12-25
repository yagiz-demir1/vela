// Parametre aramanın denenecek değer aralığı (saf hesap; param-search.js kullanır).

/** Başlangıçtan bitişe (dahil) değer sayısı; geçersizse 0. */
export function valueCount(start, stop, step) {
  if (![start, stop, step].every(Number.isFinite) || step <= 0 || start > stop) return 0;
  return Math.floor((stop - start) / step + 1e-9) + 1;
}

/** Varsayılan aralık: koddaki değer ortada, iki yanında ikişer adım (adım değerin dörtte biri): koddaki değer de denenir
 * (G-1498). Tam sayılar tam sayı kalır, pozitif değer sıfırın altına inmez. Sıfırda tek değer (0…0). */
export function defaultRange(value) {
  const quarter = Math.abs(value) / 4;
  const step = Number.isInteger(value) ? Math.max(1, Math.round(quarter)) : Number(quarter.toPrecision(2));
  if (value === 0) return { start: 0, stop: 0, step };
  const down = value > 0 ? Math.min(2, Math.ceil(value / step) - 1) : 2; // başlangıç sıfırdan büyük kalır
  return { start: Number((value - down * step).toPrecision(10)), stop: Number((value + 2 * step).toPrecision(10)), step };
}
