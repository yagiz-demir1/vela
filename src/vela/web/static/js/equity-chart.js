// Sermaye eğrisi grafiği: strateji (temanın en belirgin rengi) ve al-tut (gri). Atölye raporu ve Sonuç geçmişinin
// satır ayrıntısı (G-1262) aynısını çizer.
import { createChart, LineSeries } from '../vendor/lightweight-charts.standalone.production.mjs';
import { decimal } from './format.js';
import { locale } from './i18n.js';
import { chartTheme, cssVar, themedChart } from './theme.js';

/** `curves`: `{equity, benchmark_equity}`. Dönen grafik kaldırılırken `remove()` çağrılır. */
export function equityChart(container, curves) {
  let strategy = null;
  const theme = () => { // 10.12: renkler temadan; tema değişince strateji çizgisi de yeniden boyanır (12.12)
    const base = chartTheme();
    strategy?.applyOptions({ color: cssVar('--parlak') });
    return { layout: { ...base.layout, textColor: cssVar('--soluk') }, grid: { horzLines: base.grid.horzLines } };
  };
  const chart = themedChart(createChart(container, {
    autoSize: true,
    layout: { ...theme().layout, attributionLogo: false },
    grid: { vertLines: { visible: false }, horzLines: theme().grid.horzLines },
    rightPriceScale: { borderVisible: false },
    timeScale: { borderVisible: false },
    localization: { locale: locale(), priceFormatter: (value) => decimal(value) },
    handleScroll: false,
    handleScale: false,
  }), theme);
  const line = { priceLineVisible: false, lastValueVisible: false };
  chart.addSeries(LineSeries, { ...line, color: '#8f8f8f', lineWidth: 1 }).setData(curves.benchmark_equity);
  strategy = chart.addSeries(LineSeries, { ...line, color: cssVar('--parlak'), lineWidth: 2 });
  strategy.setData(curves.equity);
  chart.timeScale().fitContent();
  return chart;
}
