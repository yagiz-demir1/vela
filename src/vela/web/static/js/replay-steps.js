// Mum mum tekrar oynatmanın hesabı (G-2351); ekran kısmı bar-replay.js'te.

export const SPEEDS = [1, 2, 5, 10]; // saniyede mum
const MARGIN = 5; // son görünen mum ile ekranın kenarı arasında kalan mum sayısı

/** Görünecek mum sayısı: en az 2, en çok hepsi. */
export const clampCount = (count, total) => Math.min(total, Math.max(2, count));

export const nextSpeed = (speed) => SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length];

/** Son görünen mum (`last`) ekrandaysa null; değilse aynı genişlikte yeni görünür aralık. */
export function keepInView({ from, to }, last) {
  const shift = last > to - MARGIN ? last + MARGIN - to : last < from + MARGIN ? last - MARGIN - from : 0;
  return shift === 0 ? null : { from: from + shift, to: to + shift };
}
