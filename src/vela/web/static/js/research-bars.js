// Atölye testinin mum boyu (G-1712): 1, 2, 4 saat, günlük, haftalık. Saatlik mum yalnız kriptoda vardır (öteki
// piyasalarda geliştirme döneminin saatlik verisi yok). Saatlik seçiliyken kripto olmayan sembole geçilirse test
// günlüğe döner; seçim saklı kalır, kripto yeniden seçilince geri gelir.

import { $ } from './dom.js';
import { onlyCrypto, onUniverseChange } from './research-symbols.js';

const KEY = 'vela.arastirma.mum';
const DAILY = '1d';
const HOURLY = ['1h', '2h', '4h'];
const LOCKED = 'Saatlik mum yalnız kriptoda var: önce kripto sembol seç.';
export const BAR_NAMES = { '1h': '1 saat', '2h': '2 saat', '4h': '4 saat', '1d': 'Günlük', '1w': 'Haftalık' };

let wanted = DAILY;
let borrowed = false; // gönderilen sonuç yerleştirildi: saklanan seçim değişmez
const buttons = () => [...$('arastirma-mum').querySelectorAll('button[data-mum]')];

/** Testin çalışacağı mum boyu. */
export const chosenBar = () => (HOURLY.includes(wanted) && !onlyCrypto() ? DAILY : wanted);

function show() {
  const now = chosenBar();
  const locked = !onlyCrypto();
  for (const button of buttons()) {
    const { mum } = button.dataset;
    button.setAttribute('aria-pressed', String(mum === now));
    button.disabled = locked && HOURLY.includes(mum);
    button.title = button.disabled ? LOCKED : '';
  }
}

function choose(bar) {
  wanted = bar;
  if (!borrowed) {
    try { localStorage.setItem(KEY, bar); } catch { /* seçim bu oturumda geçerli */ }
  }
  show();
}

/** Gönderilen sonuç günlük mumla ölçülmüştür: seçimi geçici olarak günlüğe alır; dönen işlev eski seçimi geri koyar. */
export function borrowDaily() {
  const before = wanted;
  borrowed = true;
  choose(DAILY);
  return () => {
    borrowed = false;
    wanted = before;
    show();
  };
}

export function setupBars() {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved in BAR_NAMES) wanted = saved;
  } catch { /* varsayılan: günlük */ }
  for (const button of buttons()) button.addEventListener('click', () => choose(button.dataset.mum));
  onUniverseChange(show);
  show();
}
