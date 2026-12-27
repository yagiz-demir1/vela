// Olaylar sayfasının iki ekranının (olay ve tür tablosu) ortak parçaları.

import { element, span } from './dom.js';
import { percent, tone } from './format.js';

const MARKETS = {
  '^GSPC': 'S&P 500', '^GDAXI': 'DAX', '^N225': 'Nikkei 225', 'BZ=F': 'Brent petrol', 'CL=F': 'WTI petrol', 'GC=F': 'Altın',
  '^FTSE': 'FTSE 100', '^FCHI': 'CAC 40', '^BSESN': 'Sensex', '000001.SS': 'Şangay Bileşik', '^VIX': 'VIX',
};

export const marketName = (symbol) => MARKETS[symbol] ?? symbol;

/** Kaydın kendi metni (seçili dilde); sözlükten geçmez. */
export function ownText(tag, className, text) {
  const node = element(tag, className, text);
  node.translate = false;
  return node;
}

export function change(value) {
  const node = span(`olaylar-oran ${tone(value)}`.trim(), percent(value, true));
  node.translate = false;
  return node;
}

/** Başka bir kaydı açan düğme. */
export function jumpButton(record, text, direction) {
  const button = ownText('button', '', text);
  button.type = 'button';
  button.dataset.git = record.id;
  if (direction) button.dataset.yon = direction;
  return button;
}
