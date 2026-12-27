// Geriye dönük testin sonuç bölümü (G-1851): Adaylar, Kayıtlı, Takipte; düğmelerin yanında satır sayısı.
import { $ } from './dom.js';

const buttons = () => [...$('arastirma-sekmeleri').querySelectorAll('button[data-bolum]')];

export function showTab(name) {
  for (const button of buttons()) {
    const { bolum } = button.dataset;
    button.setAttribute('aria-pressed', String(bolum === name));
    $(`bolum-${bolum}`).hidden = bolum !== name;
  }
}

export function showCount(name, count) {
  $('arastirma-sekmeleri').querySelector(`[data-bolum="${name}"] .sayi`).textContent = String(count);
}

export function setupTabs() {
  for (const button of buttons()) button.addEventListener('click', () => showTab(button.dataset.bolum));
}
