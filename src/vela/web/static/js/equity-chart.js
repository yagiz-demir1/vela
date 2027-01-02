// Sermaye eğrisi grafiği: rapor, satır özeti (G-1262), Strateji karması (G-1854) ve Portföy testi (G-1993) aynısını çizer.
import { AreaSeries, createChart, LineSeries, LineStyle, PriceScaleMode } from '../vendor/lightweight-charts.standalone.production.mjs';
import { bandView } from './band-series.js';
import { decimal } from './format.js';
import { locale } from './i18n.js';
import { chartTheme, cssVar, fitCurve, themedChart } from './theme.js';

/** Sermaye eğrileri: `lines` = [{points, color: tema değişkeni, width}]; sonuncusu en üstte. `log`: uzun
 * dönemde oranlar karşılaştırılsın. `format`: eksendeki yazı. `clear`: kutunun zemini görünür (G-2327). Çizgide `area`: altı dolu; `dashed`: kesik; `band` (saydamlık, onaltılık): {low, high} noktalarının arası dolu. Dönen grafik kaldırılırken `remove()` çağrılır. */
export function linesChart(container, lines, { log = false, format = (value) => decimal(value), clear = false } = {}) {
  const drawn = [];
  const paint = ({ color, area, band }) => {
    const chosen = cssVar(color);
    if (band) return { color: `${chosen}${band}` };
    return area ? { lineColor: chosen, topColor: `${chosen}55`, bottomColor: `${chosen}08` } : { color: chosen };
  };
  const theme = () => { // 10.12: renkler temadan; tema değişince çizgiler de yeniden boyanır (12.12)
    const base = chartTheme();
    drawn.forEach((series, i) => series.applyOptions(paint(lines[i])));
    const background = clear ? { type: 'solid', color: 'transparent' } : base.layout.background;
    return { layout: { ...base.layout, background, textColor: cssVar('--soluk') }, grid: { horzLines: base.grid.horzLines } };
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
  for (const line of lines) {
    const shared = { priceLineVisible: false, lastValueVisible: false, ...paint(line) };
    const series = line.band ? chart.addCustomSeries(bandView(), shared)
      : chart.addSeries(line.area ? AreaSeries : LineSeries, { ...shared, lineWidth: line.width ?? 1, lineStyle: line.dashed ? LineStyle.Dashed : LineStyle.Solid });
    series.setData(line.points);
    drawn.push(series);
  }
  fitCurve(chart);
  return chart;
}
