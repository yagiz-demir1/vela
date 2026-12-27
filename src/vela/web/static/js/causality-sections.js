// Nedensellik'in bölümleri (G-1616): Etkiler, Soru sor. Her bölüm kaldığı yerde durur.

import { $ } from './dom.js';

/** `opened`: bölüm kimliği → açılınca çalışacak işlev. */
export function setupSections(opened) {
  const scroller = $('nedensel-kaydirma');
  const buttons = [...$('nedensel-sekmeler').children];
  const places = new Map();
  let current = buttons[0].dataset.bolum;
  $('nedensel-sekmeler').addEventListener('click', (event) => {
    const next = event.target.closest('[data-bolum]')?.dataset.bolum;
    if (!next || next === current) return;
    places.set(current, scroller.scrollTop);
    current = next;
    buttons.forEach((button) => {
      const chosen = button.dataset.bolum === next;
      button.setAttribute('aria-pressed', String(chosen));
      $(button.dataset.bolum).hidden = !chosen;
    });
    scroller.scrollTop = places.get(next) ?? 0;
    opened[next]?.();
  });
}
