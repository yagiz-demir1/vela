// Nedensellik'in bölümleri (G-1616): Etkiler ve "Ne kadarı fiyatlandı". Her bölüm kaldığı yerde durur. Sert hareketler, Soru sor, Sebepler
// birlikte ve Zincir çalışır ama düğmeleri index.html'de gizlidir (G-1945).

import { $ } from './dom.js';

let current = null;
export const currentSection = () => current;

export const openSection = (id) => $('nedensel-sekmeler').querySelector(`[data-bolum="${id}"]`).click();

/** `opened`: bölüm kimliği → açılınca çalışacak işlev; `changed`: bölüm her değiştiğinde çalışır. */
export function setupSections(opened, changed) {
  const scroller = $('nedensel-kaydirma');
  const buttons = [...$('nedensel-sekmeler').children];
  const places = new Map();
  current = buttons[0].dataset.bolum;
  $('nedensel-sekmeler').addEventListener('click', (event) => {
    const next = event.target.closest('[data-bolum]')?.dataset.bolum;
    if (!next || next === current) return;
    places.set(current, scroller.scrollTop);
    current = next;
    changed();
    buttons.forEach((button) => {
      const chosen = button.dataset.bolum === next;
      button.setAttribute('aria-pressed', String(chosen));
      $(button.dataset.bolum).hidden = !chosen;
    });
    scroller.scrollTop = places.get(next) ?? 0;
    opened[next]?.();
  });
}
