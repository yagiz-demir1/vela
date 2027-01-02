// Mum bilgisi (sol üst): sembolün adı, imlecin gösterdiği mumun fiyatları ve hacmi.

import { $, element, span } from './dom.js';
import { formatPrice, legendParts } from './format.js';
import { state } from './state.js';
import { timeframeByCode } from './timeframes.js';

export function renderLegend(bar) {
  const box = $('mum-bilgisi');
  if (!box) return;
  box.replaceChildren();
  box.toggleAttribute('data-son', bar === state.bars.at(-1)); // Pano'da değişim yalnız başka bir mumda yazar
  const info = state.bySymbol.get(state.symbol);
  const timeframe = timeframeByCode(state.timeframe);
  // G-340: başka para biriminde gösteriliyorsa başlıkta yazar (ör. "· USD").
  const title = [state.symbol, info?.name, timeframe?.label, info?.exchange, state.currency,
    state.brick && `Renko ${formatPrice(state.brick, state.decimals)}`].filter(Boolean).join(' · ');
  const first = document.createElement('div');
  first.append(span('baslik', title));
  if (bar) {
    const index = state.indexByTime.get(bar.time);
    const prevClose = index > 0 ? state.bars[index - 1].close : undefined;
    const parts = legendParts(bar, prevClose, state.decimals);
    const tone = parts.up ? 'yukari' : 'asagi';
    for (const [label, value] of [['A', parts.open], ['Y', parts.high], ['D', parts.low], ['K', parts.close]]) {
      first.append(span('etiket', label), span(tone, value));
    }
    first.append(span(`${tone} degisim`, ` ${parts.change}`));
    const second = document.createElement('div');
    second.append(span('ikinci', `Hacim ${parts.volume}`));
    if (state.warning) second.append(span('uyari', state.warning));
    box.append(first, second);
    if (state.rollNote) box.append(element('div', 'uyari vadeli-uyarisi', state.rollNote)); // G-1520
  } else {
    box.append(first);
  }
}
