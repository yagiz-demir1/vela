// G-640 (Yağız, 12.12): grafiği büyütme. Sol araç çubuğundaki düğme üst çubuğu, alt menü çubuklarını,
// strateji panelini ve sembol listesini gizler; grafik pencereyi doldurur (araç çubuğu kalır).
// Aynı düğme ya da Esc geri döner. Esc'ye basıldığında açık menü/panel, seçili çizim aracı ya da seçili çizim
// varsa Esc önce onları kapatır (onların kendi işleyicileri); büyütme ancak sonraki Esc'de kapanır.
// Seçim saklanmaz: program her açılışta normal görünümle gelir.
import { $ } from './dom.js';

const BUSY = [
  '[aria-expanded="true"]',
  '[role="dialog"]:not([hidden])',
  'dialog[open]',
  '#cizim-araclari [data-arac]:not([data-arac="imlec"])[aria-pressed="true"]',
  '#cizim-stili:not([hidden])',
].join(', ');

function somethingOpen() {
  return [...document.querySelectorAll(BUSY)].some((el) => el.getClientRects().length > 0);
}

function isTyping(target) {
  return Boolean(target?.closest?.('input, textarea, select, [contenteditable="true"]'));
}

export function setupChartMaximize() {
  const button = $('grafik-buyut');
  if (!button) return;
  const set = (on) => {
    document.body.classList.toggle('grafik-buyuk', on);
    button.setAttribute('aria-pressed', String(on));
  };
  button.addEventListener('click', () => set(!document.body.classList.contains('grafik-buyuk')));
  // Diğer Esc işleyicilerinden önce (yakalama evresi) bakılır: o an açık bir şey varsa bu Esc onundur.
  let escapeBusy = false;
  window.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') escapeBusy = somethingOpen() || isTyping(event.target);
  }, true);
  window.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || escapeBusy || event.defaultPrevented) return;
    if (document.body.classList.contains('grafik-buyuk')) set(false);
  });
}
