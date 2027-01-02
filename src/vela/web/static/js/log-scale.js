// Logaritmik fiyat ölçeği düğmesi; seçim saklanır (G-2187).

import { PriceScaleMode } from '../vendor/lightweight-charts.standalone.production.mjs';
import { $ } from './dom.js';
import { state } from './state.js';

const KEY = 'vela.logOlcek';

export const scaleMode = () => (state.logScale ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal);

/** `onChange()`: ölçek değişti. */
export function setupLogScale(chart, onChange) {
  const button = $('log-olcek');
  if (!button) return;
  const show = () => {
    button.setAttribute('aria-pressed', String(state.logScale));
    chart.priceScale('right').applyOptions({ mode: scaleMode() });
    onChange();
  };
  try { state.logScale = localStorage.getItem(KEY) === '1'; } catch { /* saklama kapalı */ }
  if (state.logScale) show();
  button.addEventListener('click', () => {
    state.logScale = !state.logScale;
    try { localStorage.setItem(KEY, state.logScale ? '1' : '0'); } catch { /* bu oturumda geçerli */ }
    show();
  });
}
