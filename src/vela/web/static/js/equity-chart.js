// Sermaye eğrisi grafiği: rapor, satır özeti (G-1262) ve Strateji karması (G-1854) aynısını çizer.
import { createChart, LineSeries } from '../vendor/lightweight-charts.standalone.production.mjs';
import { decimal } from './format.js';
import { locale } from './i18n.js';
import { chartTheme, cssVar, fitCurve, themedChart } from './theme.js';

/** Faktör testinin boş eğri grafiği (G-1533): sayılar öteki eğrilerdeki gibi seçili dilde. */
export function panelCurveChart(container) {
  const theme = () => {
    const base = chartTheme({ background: '--panel' });
    return { ...base, layout: { ...base.layout, attributionLogo: false } };
  };
  return themedChart(createChart(container, {
    ...theme(),
    autoSize: true,
    localization: { locale: locale(), priceFormatter: (value) => decimal(value) },
  }), theme);
}

/** Sermaye eğrileri: `lines` = [{points, color: tema değişkeni, width}]; sonuncusu en üstte. Dönen grafik kaldırılırken
 * `remove()` çağrılır. */
export function linesChart(container, lines) {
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
    rightPriceScale: { borderVisible: false },
    timeScale: { borderVisible: false },
    localization: { locale: locale(), priceFormatter: (value) => decimal(value) },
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
