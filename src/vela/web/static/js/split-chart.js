// Ekranı ikiye böl (G-2352): sağda ikinci bir fiyat grafiği; kendi sembolü ve zaman dilimi olur, imleç birlikte gezer.
// Göstergeler, çizimler ve işaretler yalnız soldaki ana grafiktedir.

import { createChart, CrosshairMode, HistogramSeries } from '../vendor/lightweight-charts.standalone.production.mjs';
import { fetchCandles } from './api.js';
import { requestCurrency, seriesData, seriesSpec, withChartColors } from './chart-settings.js';
import { $, element, span } from './dom.js';
import { convertedDecimals, formatPrice, legendParts, priceDecimals } from './format.js';
import { locale } from './i18n.js';
import { displayCode } from './lists.js';
import { scaleMode } from './log-scale.js';
import { barAtTime, pastOnly } from './split-times.js';
import { state } from './state.js';
import { chartTheme, themedChart } from './theme.js';
import { isIntraday, TIMEFRAMES } from './timeframes.js';

const KEY = 'vela.ikinciGrafik';
const VISIBLE = 120;

function readSaved() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY)) ?? {};
    return { open: saved.open === true, symbol: typeof saved.symbol === 'string' ? saved.symbol : '',
      timeframe: TIMEFRAMES.some((tf) => tf.code === saved.timeframe) ? saved.timeframe : '1w' };
  } catch {
    return { open: false, symbol: '', timeframe: '1w' };
  }
}

/** `main`: ana grafik; `mainSeries()`: fiyat serisi; `settings()`: Grafik ayarları; `pickSymbol(fn)`: sembol penceresi;
 * `onMainTime(time)`: sağda gezen imleç ana grafikte bu muma geldi. */
export function setupSplitChart({ main, mainSeries, settings, pickSymbol, onMainTime }) {
  const button = $('ekrani-bol');
  const host = $('ikinci-grafik');
  const canvas = $('ikinci-grafik-alani');
  const choice = readSaved(); // symbol '': ana grafikteki sembol
  let chart = null;
  let series = null;
  let volume = null;
  let all = []; // gelen bütün mumlar
  let bars = []; // görünenler
  let loaded = ''; // gelen mumların kimliği
  let request = 0;
  let message = '';
  let moving = false;

  const symbol = () => (state.bySymbol.has(choice.symbol) ? choice.symbol : state.symbol);
  const info = () => state.bySymbol.get(symbol());
  const currency = () => requestCurrency(settings(), info());
  const decimals = () => convertedDecimals(priceDecimals(info()?.asset_class), currency(), all.at(-1)?.close);
  /** Tekrar oynatma: ana grafiğin son görünen ve ilk gizli mumu; oynatma yoksa ya da sona geldiyse null. */
  const cut = () => {
    if (!state.allBars?.[state.bars.length]) return null;
    const last = state.bars.at(-1).source ?? state.bars.at(-1).time; // Renko: bir mumun birkaç tuğlası olabilir
    return { last, next: state.candles.find((bar) => bar.time > last)?.time ?? Infinity, timeframe: state.timeframe };
  };

  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(choice)); } catch { /* bu oturumda geçerli */ }
  }

  function legend(bar = bars.at(-1)) {
    const head = $('ikinci-grafik-basligi');
    const pick = element('button', 'baslik', [displayCode(symbol()), info()?.name].filter(Boolean).join(' · '));
    pick.type = 'button';
    pick.title = 'Başka bir sembol seç';
    pick.addEventListener('click', () => pickSymbol((picked) => {
      choice.symbol = picked === state.symbol ? '' : picked;
      save();
      update();
    }));
    const row = element('div', 'ikinci-satir');
    row.append(pick);
    if (choice.symbol && choice.symbol !== state.symbol) {
      const same = element('button', 'gosterge-kaldir', '×');
      same.type = 'button';
      same.title = 'Ana grafikteki sembole dön';
      same.setAttribute('aria-label', same.title);
      same.addEventListener('click', () => { choice.symbol = ''; save(); update(); });
      row.append(same);
    }
    for (const tf of TIMEFRAMES) {
      const item = element('button', 'ikinci-dilim', tf.label);
      item.type = 'button';
      item.title = tf.title;
      item.dataset.dilim = tf.code;
      item.setAttribute('aria-pressed', String(tf.code === choice.timeframe));
      item.addEventListener('click', () => { choice.timeframe = tf.code; save(); update(); });
      row.append(item);
    }
    const values = element('div', 'mum-bilgisi');
    if (message) values.append(span('uyari', message));
    else if (bar) {
      const parts = legendParts(bar, bars[bars.indexOf(bar) - 1]?.close, decimals());
      const tone = parts.up ? 'yukari' : 'asagi';
      for (const [label, value] of [['A', parts.open], ['Y', parts.high], ['D', parts.low], ['K', parts.close]]) {
        values.append(span('etiket', label), span(tone, value));
      }
      values.append(span(`${tone} degisim`, ` ${parts.change}`));
    }
    head.replaceChildren(row, values);
  }

  function create() {
    const colors = () => withChartColors(chartTheme(), settings());
    chart = themedChart(createChart(canvas, {
      autoSize: true,
      layout: { ...colors().layout, fontFamily: 'Inter, system-ui, sans-serif', attributionLogo: false },
      grid: colors().grid,
      rightPriceScale: { ...colors().rightPriceScale, scaleMargins: { top: 0.16, bottom: 0.22 } },
      timeScale: { ...colors().timeScale, rightOffset: 4 },
      crosshair: { mode: CrosshairMode.Normal },
      localization: { locale: locale() },
    }), colors);
    volume = chart.addSeries(HistogramSeries, { priceScaleId: 'hacim', priceFormat: { type: 'volume' },
      lastValueVisible: false, priceLineVisible: false });
    chart.priceScale('hacim').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    buildSeries();
    chart.subscribeCrosshairMove((param) => {
      legend(bars.find((bar) => bar.time === param.time));
      if (fromMouse(param)) follow(param, series, bars, main, mainSeries(), state.bars);
    });
  }

  function buildSeries() {
    if (series) chart.removeSeries(series);
    const { kind, options } = seriesSpec(settings());
    series = chart.addSeries(kind, options);
    series.priceScale().applyOptions({ mode: scaleMode() });
  }

  // Fare grafikten çıkınca olayda `sourceEvent` olmaz ama nokta da yoktur; `moving`: olayı biz ürettik.
  const fromMouse = (param) => !moving && Boolean(param.sourceEvent || !param.point);

  /** Bir grafikte gezen imleci ötekinin aynı anına koyar; sembol aynıysa fiyatı da aynıdır. */
  function follow(param, from, fromBars, target, targetSeries, targetBars) {
    const inside = param.time !== undefined && param.time <= (fromBars.at(-1)?.time ?? 0); // gelecek tarihlerde mum yok
    const bar = !inside ? null : barAtTime(targetBars, ...(target === main
      ? [state.timeframe, param.time, choice.timeframe] : [choice.timeframe, param.time, state.timeframe]));
    // Koddan taşınan imleç olay üretmez: bilgi satırları elle yenilenir.
    if (target === main) onMainTime(bar?.time);
    else legend(bar ?? undefined);
    if (!bar) {
      moving = true;
      target.clearCrosshairPosition();
      moving = false;
      return;
    }
    const same = symbol() === state.symbol && !param.paneIndex && param.point;
    const price = same ? from.coordinateToPrice(param.point.y) : null;
    target.setCrosshairPosition(price ?? bar.close, bar.time, targetSeries);
  }

  function draw() {
    if (!chart) return;
    bars = pastOnly(all, choice.timeframe, cut());
    const { up, down } = settings();
    series.applyOptions({ priceFormat: { type: 'custom', minMove: 10 ** -decimals(), formatter: (price) => formatPrice(price, decimals()) } });
    series.setData(seriesData(settings(), bars));
    volume.setData(bars.map((bar, i) => ({ time: bar.time, value: bar.volume,
      color: `${bar.close >= (i > 0 ? bars[i - 1].close : bar.open) ? up : down}59` })));
    host.dataset.mum = String(bars.length);
    legend();
  }

  /** Mumlar gerekiyorsa istenir; sembol, zaman dilimi ve para birimi aynıysa yalnız çizilir. */
  async function update() {
    host.hidden = !choice.open;
    host.parentElement.classList.toggle('bolunmus', choice.open);
    button.setAttribute('aria-pressed', String(choice.open));
    if (!choice.open) return;
    if (!chart) create();
    const wanted = [symbol(), choice.timeframe, currency()].join('/');
    if (wanted === loaded) {
      draw();
      return;
    }
    const run = ++request;
    loaded = wanted;
    message = '';
    all = [];
    draw();
    try {
      const { candles } = await fetchCandles(symbol(), choice.timeframe, currency());
      if (run !== request) return;
      all = candles ?? [];
      if (!all.length) message = 'Bu sembol için veri yok.';
    } catch (error) {
      if (run !== request) return;
      loaded = ''; // sonraki çizimde yeniden istensin
      message = error.message;
    }
    chart.applyOptions({ timeScale: { timeVisible: isIntraday(choice.timeframe) } });
    chart.priceScale('right').applyOptions({ autoScale: true });
    draw();
    chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, bars.length - VISIBLE), to: bars.length + 4 });
    host.dataset.hazir = wanted;
  }

  button.addEventListener('click', () => {
    choice.open = !choice.open;
    save();
    update();
  });
  main.subscribeCrosshairMove((param) => {
    if (chart && choice.open && fromMouse(param)) follow(param, mainSeries(), state.bars, chart, series, bars);
  });

  return {
    update,
    /** Tekrar oynatma: ana grafiğin son mumu değişti. */
    draw: () => { if (choice.open) draw(); },
    settingsChanged() {
      if (!chart) return;
      chart.applyOptions(withChartColors(chartTheme(), settings()));
      buildSeries();
      update();
    },
    scaleChanged: () => series?.priceScale().applyOptions({ mode: scaleMode() }),
  };
}
