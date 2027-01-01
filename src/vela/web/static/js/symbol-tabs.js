// Üstteki sembol sekmeleri: Grafik ve Finansallar; endekste ikincisinin yerinde "Bileşenler" durur (G-1620).

import { $ } from './dom.js';
import { loadFinancials } from './financials-view.js';
import { loadIndexPage } from './index-page.js';
import { state } from './state.js';

const isIndex = () => state.bySymbol.get(state.symbol)?.asset_class === 'endeks';

/** İkinci sekmenin içeriğini seçili sembol için yükler. */
export function loadSymbolTab() {
  if (isIndex()) loadIndexPage(); else loadFinancials();
}

/** Sekmeleri ve seçili sekmenin alanını gösterir; grafik görünürse true. */
export function showSymbolTabs() {
  const chart = state.tab === 'grafik';
  const index = isIndex();
  $('sekme-finansallar').textContent = index ? 'Bileşenler' : 'Finansallar';
  for (const [id, selected] of [['sekme-grafik', chart], ['sekme-finansallar', !chart]]) {
    $(id).classList.toggle('secili', selected);
    $(id).setAttribute('aria-current', selected ? 'page' : 'false');
  }
  document.querySelector('.grafik-alani').hidden = !chart;
  $('finansallar').hidden = chart || index;
  $('endeks-sayfasi').hidden = chart || !index;
  $('alt-panel').hidden = !chart;
  return chart;
}
