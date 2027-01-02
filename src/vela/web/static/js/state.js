// Ana ekranın ortak durumu (G-110): seçili sembol, zaman dilimi, sekme, mumlar, listeler ve göstergeler.
// Konu modülleri (list-panel.js, indicator-panel.js, financials-view.js) ve app.js aynı nesneyi okur ve yazar.
// Neden tek nesne: ekranın parçaları aynı seçime bakar (ör. sembol değişince liste, grafik ve finansallar birlikte değişir).

import { DEFAULT_LIST } from './lists.js';
import { DEFAULT_TIMEFRAME } from './timeframes.js';

export const DEFAULT_SYMBOL = 'THYAO.IS';

export const state = {
  symbols: [],
  bySymbol: new Map(),
  lists: [],
  list: DEFAULT_LIST,
  symbol: DEFAULT_SYMBOL,
  timeframe: DEFAULT_TIMEFRAME,
  tab: 'grafik', // 'grafik' ya da 'finansallar' (G-090)
  financialPeriod: 'annual', // 'annual' ya da 'quarterly' (G-091)
  financialFull: false, // G-287: "Tüm geçmiş" (varsayılan son 5 yıl / 8 çeyrek)
  financialTable: 'gelir', // 'gelir', 'bilanco' ya da 'nakit' (G-092)
  financialUsd: true, // G-1886: tutarlar dolarla (açıklandığı günün kuru) ya da şirketin kendi parasıyla
  financialData: null, // son gelen finansal veri: tablo değişince yeniden istenmez (G-092)
  candles: [], // gelen gerçek mumlar
  brick: 0, // G-2354: Renko tuğla boyu; 0 = Renko değil, `bars` mumların kendisi
  bars: [],
  allBars: null, // G-2351: tekrar oynatırken bütün mumlar; o sırada `bars` seçilen güne kadardır
  barsReady: false, // G-2258: mumlar seçili sembolün ve paranın mı (yenileri yüklenirken eskileri durur)
  indexByTime: new Map(),
  decimals: 2,
  logScale: false,
  currency: '', // G-340: grafiğin gösterildiği para birimi ('' = sembolün kendi parası)
  warning: null,
  request: 0,
  indicatorDefs: new Map(),
  indicators: [], // { id, name, params, style, def, data: null, series: [], symbol, timeframe }
};
