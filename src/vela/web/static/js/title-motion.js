// Başlığın listeden dosyaya büyüyüp geri küçülmesi (Olaylar ve Nedensellik).

export const EASE = 'cubic-bezier(.22,.8,.2,1)';

export const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
export const fontSize = (node) => parseFloat(getComputedStyle(node).fontSize);

/** `to` kutusunu `from` kutusunun yerinde ve boyunda gösteren dönüşüm (yazının yüksekliği ölçüdür). */
export function placeOver(from, to, scale) {
  return `translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${scale})`;
}
