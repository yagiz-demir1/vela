// Mum mum tekrar oynatmanın hesabı (G-2351); ekran kısmı bar-replay.js'te.

export const SPEEDS = [1, 2, 5, 10]; // saniyede mum
const MARGIN = 5; // son görünen mum ile ekranın kenarı arasında kalan mum sayısı

/** Görünecek mum sayısı: en az 2, en çok hepsi. */
export const clampCount = (count, total) => Math.min(total, Math.max(2, count));

export const nextSpeed = (speed) => SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length];

/** Son görünen mum (`last`) ekrandaysa null; değilse aynı genişlikte yeni görünür aralık. `room`: sağında kalacak mum sayısı. */
export function keepInView({ from, to }, last, room = 0) {
  const margin = Math.min(MARGIN, (to - from) / 4); // çok yakınlaşınca son mum yine ekranda kalır
  const right = Math.max(margin, Math.min(room, (to - from) / 2));
  const shift = last > to - right ? last + right - to : last < from + margin ? last - margin - from : 0;
  return shift === 0 ? null : { from: from + shift, to: to + shift };
}
