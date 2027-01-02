// Sermaye eğrisi grafiği: rapor, satır özeti (G-1262), Strateji karması (G-1854) ve Portföy testi (G-1993) aynısını çizer.
import { createChart, LineSeries, PriceScaleMode } from '../vendor/lightweight-charts.standalone.production.mjs';
import { decimal } from './format.js';
import { locale } from './i18n.js';
import { chartTheme, cssVar, fitCurve, themedChart } from './theme.js';

/** Sermaye eğrileri: `lines` = [{points, color: tema değişkeni, width}]; sonuncusu en üstte. `log`: uzun
 * dönemde oranlar karşılaştırılsın. `format`: eksendeki yazı. Dönen grafik kaldırılırken `remove()` çağrılır. */
export function linesChart(container, lines, { log = false, format = (value) => decimal(value) } = {}) {
  const drawn = [];
  const theme = () => { // 10.12: renkler temadan; tema değişince çizgiler de yeniden boyanır (12.12)
    const base = chartTheme();
    drawn.forEach((series, i) => series.applyOptions({ color: cssVar(lines[i].color) }));
    return { layout: { ...base.layout, textColor: cssVar('--soluk') }, grid: { horzLines: base.grid.horzLines } };
  };
  const chart = themedChart(createChart(container, {
    autoSize: true,
    layout: { ...theme().layout, attributionLogo: false },
    grid: { vertLines: { visible: false }, horzLines: theme().grid.horzLines },
    rightPriceScale: { borderVisible: false, mode: log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal },
    timeScale: { borderVisible: false },
    localization: { locale: locale(), priceFormatter: format },
    handleScroll: false,
    handleScale: false,
  }), theme);
  for (const { points, color, width = 1 } of lines) {
    const series = chart.addSeries(LineSeries, { priceLineVisible: false, lastValueVisible: false, color: cssVar(color), lineWidth: width });
    series.setData(points);
    drawn.push(series);
  }
  fitCurve(chart);
  return chart;
}
