// Ana ekran (G-075): sembol seçimi, zaman dilimi, mum grafiği, sol üstte mum bilgisi, sağda hazır listeler.
// G-081: Göstergeler menüsü ve grafikte göstergeler.
// G-090: Finansallar sekmesi.
// G-091: Finansal özet kartları ve dönem düğmeleri.
// G-092: Finansal tablolar (gelir, bilanço, nakit akışı).
// G-095: Strateji testi paneli (strategy.js); Finansallar sekmesinde gizlenir.
// G-096: Çizim araçları (drawings.js): trend ve yatay çizgi, sembol başına kayıt.
// G-099: Yapay zeka araştırması sayfası (research.js); dönüşte grafik sekmesi açılır (strateji paneli görünsün).
// G-101: Tarayıcı sayfası (scanner.js); sayfa geçişi pages.js'de.
// G-102: Finansallar grafikleri (financial-charts.js).
// G-106: Tarayıcının geri/ileri tuşları: sembol, sekme ve sayfa geçmişe yazılır; popstate ile geri uygulanır.
// G-110: konu modüllerine bölündü. Burada: grafik, mum bilgisi, veri yükleme, adres/geçmiş, üst çubuk, başlangıç.
//   state.js (ortak durum), dom.js (yardımcılar), indicator-panel.js, financials-view.js, list-panel.js.

import './i18n.js'; // G-160: dil seçimi; app.js'in gövdesi sözlük yüklendikten sonra çalışır (öncesinde yazılanı da çevirir)
import {
  createChart, HistogramSeries, LineSeries, CrosshairMode,
} from '../vendor/lightweight-charts.standalone.production.mjs';
import { setupChartSettings, readChartSettings, requestCurrency, seriesSpec, seriesData, withChartColors } from './chart-settings.js';
import { convertedDecimals, formatPrice, priceDecimals } from './format.js';
import { editorCode } from './bar-line.js';
import { TIMEFRAMES, timeframeByCode, isIntraday } from './timeframes.js';
import { setupSymbolWindow } from './symbol-window.js';
import { fetchCandles, fetchSymbols, fetchVersion } from './api.js';
import { state } from './state.js';
import { $, setStatus, setLoading } from './dom.js';
import { setupIndicatorPanel, renderIndicatorLegend, updateIndicators, redrawIndicators, clearIndicators, reloadIndicatorDefs, setPriceSeries, showLastLines } from './indicator-panel.js';
import { setupFinancialControls } from './financials-view.js';
import { loadSymbolTab, showSymbolTabs } from './symbol-tabs.js';
import { setupIndexPage } from './index-page.js';
import { setupListPanel, followSymbol, redrawList, reloadUserLists, renderSymbolList } from './list-panel.js';
import { setupStrategyPanel, loadSaved as loadSavedStrategies } from './strategy.js';
import { loadSavedList, loadTrackings } from './research-saved.js';
import { setupBarReplay } from './bar-replay.js';
import { setupSplitChart } from './split-chart.js';
import { setupLogScale } from './log-scale.js';
import { renderLegend } from './price-legend.js';
import { futureTimes } from './future-times.js';
import { candlesSoFar, chartBars } from './renko.js';
import { setupChartCompare } from './chart-compare.js';
import { setupDrawings } from './drawings.js';
import { startAccountSync } from './account.js';
import { setupChartMaximize } from './chart-maximize.js';
import { setupPanelHeight } from './panel-height.js';
import { setupPanelCollapse } from './panel-collapse.js';
import { setupPano, showPanoSymbol } from './pano.js';
import { setupEvents } from './events.js';
import { setupResearchPage } from './research.js';
import { setupScannerPage } from './scanner.js';
import { setupHistoryPage } from './history.js';
import { setupReportWindow } from './report-window.js';
import { setupAlarmsPage, reloadAlarms, followChartSymbol } from './alarms.js';
import { setupMarketPage } from './market.js';
import { setupHealthPage } from './health.js';
import { setupExplorerPage } from './explorer.js';
import { setupHeatmapPage } from './heatmap.js';
import { startPaperRecording } from './paper-background.js';
import { setupCrossTestPage } from './cross-test.js';
import { setupParamSearchPage } from './param-search.js';
import { setupParamProgress } from './param-progress.js';
import { setupCalendarPage } from './calendar.js';
import { setupCausalityPage } from './causality.js';
import { openWorldEvent, setupWorldEventsPage } from './world-events.js';
import { setupNewsPage } from './news.js';
import { setupNewsArchivePage } from './news-archive.js';
import { setupCustomIndicatorEditor, refreshEditor } from './custom-indicators.js';
import { setupSettings, setupWaitingUpdate, versionText } from './settings.js';
import { setupGuide } from './guide.js';
import { setupErrorReporting } from './error-report.js';
import { onPageChange, currentPage, showPage, bindWorkshopButton, bindGroupButton, bindPageButton, bindWorkspaceSwitch } from './pages.js';
import { reloadBaskets, setupBasketPage, symbolsArrived } from './basket.js';
import { historySymbolsArrived, setupBasketHistoryPage } from './basket-history.js';
import { holdingsArrived, holdingsSymbolsArrived, setupHoldingsPage } from './holdings.js';
import { rememberScreen, startScreen } from './start-screen.js';
import { chartTheme, themedChart } from './theme.js';
import { locale } from './i18n.js';

const VISIBLE_BARS = 200;
// G-340: Grafik ayarları (para birimi, grafik türü, renkler); panel kurulunca onun güncel hâli okunur.
let chartSettings = readChartSettings();

// G-1961: açık bir açılır listede Esc yalnız o listeyi kapatır; tuş çevresindeki menüye gitmez (odak seçenektedir).
window.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && event.target.closest?.('select:open')) event.stopImmediatePropagation();
}, true);

// --- Grafik -----------------------------------------------------------------

const chartColors = () => withChartColors(chartTheme(), chartSettings); // tema + Grafik ayarlarındaki renkler
const chart = themedChart(createChart($('grafik'), {
  autoSize: true,
  layout: {
    ...chartColors().layout, // 10.12: renkler temadan (Ayarlar → Tema)
    fontFamily: 'Inter, system-ui, sans-serif',
    // Atıf sayfanın altındaki satırla veriliyor (lisans: atıf metni + tradingview.com bağlantısı); grafikte logo yok (06.12).
    attributionLogo: false,
  },
  grid: chartColors().grid,
  rightPriceScale: { ...chartTheme().rightPriceScale, scaleMargins: { top: 0.12, bottom: 0.22 } },
  timeScale: { ...chartTheme().timeScale, rightOffset: 6 },
  crosshair: { mode: CrosshairMode.Normal },
  localization: { locale: locale() },
}), chartColors);

let split = null; // G-2352: sağdaki ikinci grafik
let compared = null; // G-2343: karşılaştırılan semboller (start'ta kurulur)
const priceFormat = () => ({ type: 'custom', minMove: 10 ** -state.decimals,
  formatter: compared?.axisFormat() ?? ((price) => formatPrice(price, state.decimals)) });

// Ana fiyat serisi (G-340: türü Grafik ayarlarından: mum, çubuk, çizgi, alan, Heikin-Ashi).
// Her tür için bir seri bir kez kurulur; seçili olmayanlar boş kalır. Neden: seriyi kaldırmak, fare grafiğin
// üstündeyken kütüphanede hata verir (kaldırılan seri için bekleyen imleç olayı).
const mainSeries = new Map();
function seriesOf(kind) {
  if (!mainSeries.has(kind)) mainSeries.set(kind, chart.addSeries(kind, { priceFormat: priceFormat() }, 0));
  return mainSeries.get(kind);
}
function activeSeries() {
  const { kind, options } = seriesSpec(chartSettings);
  const series = seriesOf(kind);
  series.applyOptions({ ...options, visible: true, priceFormat: priceFormat() });
  return series;
}
let candleSeries = activeSeries();

const volumeSeries = chart.addSeries(HistogramSeries, {
  priceScaleId: 'hacim',
  priceFormat: { type: 'volume' },
  lastValueVisible: false,
  priceLineVisible: false,
});
// G-2347: boş seri; yalnız son mumdan sonraki tarihleri zaman eksenine ekler.
const futureSeries = chart.addSeries(LineSeries, { priceScaleId: 'gelecek', lastValueVisible: false, priceLineVisible: false });
chart.priceScale('hacim').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });

const drawings = setupDrawings({
  chart, series: candleSeries, container: $('grafik'), formatPrice: (price) => formatPrice(price, state.decimals),
});

// G-981: başka bilgisayardan gelenler. Liste ve çizim hemen görünür; ayarları modüller açılışta okuduğu için sayfa
// yenilenmeli, buna kullanıcı karar verir (yarım kalan işi kaybolmasın).
function showArrived(items) {
  if (items.some(([kind]) => kind === 'liste')) reloadUserLists();
  if (items.some(([kind]) => kind === 'sepet')) reloadBaskets();
  if (items.some(([kind]) => kind === 'alim' || kind === 'sepet')) holdingsArrived();
  if (items.some(([kind]) => kind === 'alarm')) reloadAlarms();
  const codes = items.filter(([kind]) => kind === 'gosterge').map(([, key]) => key);
  if (codes.length) {
    reloadIndicatorDefs({ synced: true });
    refreshEditor(codes);
  }
  if (items.some(([kind]) => kind === 'strateji')) {
    loadSavedStrategies();
    if ($('arastirma').offsetParent) { // kapalı sayfa açılırken kendisi okur
      loadSavedList();
      loadTrackings(); // G-1150: değişen ya da silinen stratejinin takibinde uyarı görünsün
    }
  }
  items.filter(([kind]) => kind === 'cizim').forEach(([, key]) => drawings.reload(key));
  const settings = items.filter(([kind]) => kind === 'ayar').map(([, key]) => key);
  if (settings.length) {
    window.velaAyarlariTazele?.(settings).catch(() => {});
    $('esitleme-bildirimi').hidden = false;
  }
}
$('esitleme-yenile').addEventListener('click', () => window.location.reload());
$('esitleme-kapat').addEventListener('click', () => { $('esitleme-bildirimi').hidden = true; });

// 07.12: temettü, bölünme ve bilanço işaretleri (events.js).
const corporateEvents = setupEvents({ chart, host: document.querySelector('.grafik-alani'), toggle: $('olay-isaretleri'),
  worldToggle: $('dunya-olaylari'), openWorldEvent, // G-1603: Olaylar listesinin işaretleri (varsayılan kapalı)
  onWorldMissing: () => setStatus('Dünya olayları alınamadı.', true) });

function showBarAt(time) {
  const index = time !== undefined ? state.indexByTime.get(time) : undefined;
  const bar = index !== undefined ? state.bars[index] : state.bars.at(-1);
  renderLegend(bar);
  renderIndicatorLegend(index !== undefined ? index : state.bars.length - 1);
  compared?.point(index ?? -1);
}
chart.subscribeCrosshairMove((param) => showBarAt(param.time));

// --- Grafik ayarları (G-340) ------------------------------------------------------

const laterTimes = () => futureTimes(state.candles.map((bar) => bar.time), state.timeframe); // G-2347
const futurePoints = () => (state.brick ? [] : laterTimes().map((time) => ({ time }))); // G-2354: Renko'da sağ taraf zaman değildir
const axisTimes = () => [...(state.allBars ?? state.bars).map((bar) => bar.time), ...laterTimes()];

function volumeData() {
  const { up, down } = chartSettings;
  const tint = (hex) => `${hex}59`; // %35 görünür
  return state.bars.map((bar, i) => ({
    time: bar.time,
    value: bar.volume,
    color: tint(bar.close >= (i > 0 ? state.bars[i - 1].close : bar.open) ? up : down),
  }));
}

/** Grafik türü ya da mum rengi değişti: ana seri yeniden kurulur, çizimler yeni seriye taşınır. */
function rebuildMainSeries() {
  const old = candleSeries;
  candleSeries = activeSeries();
  if (old !== candleSeries) {
    drawings.attachTo(candleSeries);
    setPriceSeries(candleSeries);
    old.setData([]);
    old.applyOptions({ visible: false });
  }
  candleSeries.setData(seriesData(chartSettings, state.bars));
  volumeSeries.setData(volumeData());
}

// G-2351: mum mum tekrar oynatma.
const replay = setupBarReplay({
  chart,
  room: () => drawings.roomBars(),
  setTimes: (times) => futureSeries.setData([...times.map((time) => ({ time })), ...futurePoints()]),
  onBars() {
    state.indexByTime = new Map(state.bars.map((bar, i) => [bar.time, i]));
    candleSeries.setData(seriesData(chartSettings, state.bars));
    volumeSeries.setData(volumeData());
    drawings.setBars(drawingKey(), state.bars, axisTimes(), candlesSoFar(state));
    corporateEvents.show(state.bars);
    compared?.barsChanged();
    redrawIndicators();
    renderLegend(state.bars.at(-1));
    showPanoSymbol(candlesSoFar(state));
    split?.draw();
  },
});
volumeSeries.attachPrimitive(replay.layer);

function onChartSettings(settings, what) {
  const [was, old] = [state.brick > 0, chartSettings];
  chartSettings = settings;
  showLastLines(settings.lastLines);
  if (what === 'currency' || was !== (settings.type === 'renko') || (was && old.brick !== settings.brick)) {
    rebuildMainSeries(); // "Varsayılana dön" türü ve renkleri de değiştirir
    chart.applyOptions(chartColors());
    loadChart();
  } else if (what === 'type') {
    rebuildMainSeries();
    chart.applyOptions(chartColors());
  } else {
    chart.applyOptions(chartColors());
  }
  split?.settingsChanged();
}

// --- Veri yükleme -------------------------------------------------------------

async function loadChart() {
  const request = ++state.request;
  replay.stop(false);
  const info = state.bySymbol.get(state.symbol);
  state.decimals = priceDecimals(info?.asset_class);
  state.currency = requestCurrency(chartSettings, info); // G-340: '' = sembolün kendi parası
  candleSeries.applyOptions({ priceFormat: priceFormat() });
  chart.applyOptions({ timeScale: { timeVisible: isIntraday(state.timeframe) } });
  state.barsReady = false;
  followChartSymbol(); // G-1194: açık alarm formu yeni sembole geçer
  setLoading();
  renderLegend(undefined);
  showPanoSymbol([]);
  try {
    const data = await fetchCandles(state.symbol, state.timeframe, state.currency);
    if (request !== state.request) return;
    [state.warning, state.rollNote] = [data.warning, data.roll_note];
    state.candles = data.candles || [];
    Object.assign(state, chartBars(state.candles, chartSettings, state.timeframe)); // bars, brick
    state.barsReady = true;
    state.decimals = convertedDecimals(state.decimals, state.currency, state.candles.at(-1)?.close);
    candleSeries.applyOptions({ priceFormat: priceFormat() });
    followChartSymbol(); // seviye: yeni sembolün son kapanışı
    state.indexByTime = new Map(state.bars.map((bar, i) => [bar.time, i]));
    chart.priceScale('right').applyOptions({ autoScale: true }); // G-2182: elle kaydırılan eksen yeni fiyatları ekran dışında bırakmasın
    compared?.clear();
    futureSeries.setData([]);
    clearIndicators(); // mumlardan önce: eski noktalar zaman ekseninde kalırsa görünen aralık kayar (G-1490)
    candleSeries.setData(seriesData(chartSettings, state.bars));
    drawings.setBars(drawingKey(), state.bars, axisTimes(), candlesSoFar(state));
    corporateEvents.load(state.symbol, state.bars);
    volumeSeries.setData(volumeData());
    futureSeries.setData(futurePoints());
    const count = state.bars.length;
    if (count > VISIBLE_BARS) {
      chart.timeScale().setVisibleLogicalRange({ from: count - VISIBLE_BARS, to: count + 5 });
    } else if (count > 0) {
      chart.timeScale().setVisibleLogicalRange({ from: 0, to: count + 5 }); // fitContent gelecek tarihleri de sığdırırdı
    }
    requestAnimationFrame(() => drawings.makeRoom()); // G-2340: son mumun sağındaki hacim profiline yer; yeni aralık bir sonraki karede geçerli
    setStatus(count ? '' : state.candles.length ? 'Renko tuğlası oluşturacak hareket yok.' : 'Bu sembol için veri yok.');
    renderLegend(state.bars.at(-1));
    showPanoSymbol(state.candles);
    compared?.load();
    split?.update();
    await updateIndicators();
  } catch (error) {
    if (request !== state.request) return;
    state.warning = null;
    clearIndicators();
    compared?.clear();
    candleSeries.setData([]);
    futureSeries.setData([]);
    volumeSeries.setData([]);
    [state.bars, state.candles] = [[], []];
    drawings.setBars(drawingKey(), [], [], []);
    corporateEvents.load(state.symbol, []);
    state.indexByTime = new Map();
    split?.update();
    setStatus(error.message, true, loadChart);
  }
}

/** G-340: çizimler para birimine göre ayrı saklanır (USD grafikteki çizgi TL fiyatında anlamsız olur). */
function drawingKey() {
  return state.currency ? `${state.symbol}@${state.currency}` : state.symbol;
}

// --- Adres çubuğu ------------------------------------------------------------

function readHash() {
  // Adres: #SEMBOL/<zaman dilimi> ya da #SEMBOL/finansallar (G-090).
  let address = '';
  try {
    address = decodeURIComponent(location.hash.slice(1));
  } catch { /* G-106: elle yazılan bozuk adres (ör. "#%zz") hata vermesin; ekrandaki sembol ve zaman dilimi kalır */ }
  const [symbol, view] = address.split('/');
  if (symbol && state.bySymbol.has(symbol)) state.symbol = symbol;
  if (view === 'finansallar') {
    state.tab = 'finansallar';
  } else {
    state.tab = 'grafik';
    const tf = timeframeByCode(view);
    if (tf?.ready) state.timeframe = tf.code;
  }
}

// G-106: geçmiş kaydı = adres (sembol + sekme ya da zaman dilimi) + history.state.sayfa (açık sayfa; adreste görünmez).
let applyingHistory = false; // geri/ileri uygulanırken adres yazılmaz: yazılırsa gezilen kaydın üstüne yazar ya da yeni kayıt açar
let pushedInThisTask = false; // aynı kullanıcı hareketinde en çok bir yeni kayıt

/** Adresi ve geçmiş kaydını günceller. mode 'push': yeni kayıt (geri tuşu buraya döner); 'replace': kayıt yerinde değişir. */
function writeHash(mode = 'replace') {
  if (applyingHistory) return;
  const view = state.tab === 'finansallar' ? 'finansallar' : state.timeframe;
  const url = `#${encodeURIComponent(state.symbol)}/${view}`;
  const entry = { sayfa: currentPage() };
  // Aynı sembole ya da sekmeye yeniden basmak yeni kayıt açmaz; yoksa geri tuşu aynı ekranda kalır.
  const changed = url !== location.hash || entry.sayfa !== (history.state?.sayfa ?? null);
  if (mode === 'push' && changed && !pushedInThisTask) {
    history.pushState(entry, '', url);
    // Tarayıcı sonucuna tıklamak hem sayfayı kapatır hem sembolü değiştirir: iki ayrı kayıt olursa geri tuşu
    // önce hiç görülmemiş bir ara ekrana (eski sembolün grafiği) gider. İkinci yazma ilk kaydı günceller.
    pushedInThisTask = true;
    queueMicrotask(() => { pushedInThisTask = false; });
  } else {
    history.replaceState(entry, '', url);
  }
  rememberScreen(); // G-922
}

/** Geri/ileri tuşu ya da elle değişen adres: geçmiş kaydındaki sayfa ve adresteki sembol, sekme, zaman dilimi uygulanır. */
function applyHistory() {
  const before = { page: currentPage(), symbol: state.symbol, tab: state.tab, timeframe: state.timeframe };
  applyingHistory = true;
  try {
    showPage(history.state?.sayfa ?? null); // elle yazılan adresin kaydında sayfa yoktur: grafik açılır
    readHash();
  } finally {
    applyingHistory = false;
  }
  const symbolChanged = state.symbol !== before.symbol;
  const timeframeChanged = state.timeframe !== before.timeframe;
  const tabChanged = state.tab !== before.tab;
  // Geri/ileride hem popstate hem hashchange gelir; ikincisinde değişen bir şey yoktur, ekran yeniden kurulmaz.
  if (symbolChanged || timeframeChanged || tabChanged || currentPage() !== before.page) {
    renderTabs();
    renderTimeframes();
    followSymbol(state.symbol);
    renderSymbolList();
    if (symbolChanged || timeframeChanged) loadChart();
    if (state.tab === 'finansallar' && (symbolChanged || tabChanged)) loadSymbolTab();
  }
  writeHash(); // elle yazılan adres geçersizse (bilinmeyen sembol ya da zaman dilimi) ekrandakiyle düzeltilir
}

// --- Kontroller ---------------------------------------------------------------

function selectSymbol(symbol) {
  if (!state.bySymbol.has(symbol)) return;
  state.symbol = symbol;
  const searchInput = $('sembol-ara');
  if (searchInput) searchInput.value = '';
  followSymbol(symbol);
  writeHash('push'); // G-106: geri tuşu önceki sembole döner
  renderSymbolList();
  loadChart();
  renderTabs(); // G-1620: endekste sekme "Bileşenler"
  if (state.tab === 'finansallar') loadSymbolTab();
}

function renderTimeframes() {
  const group = $('zaman-dilimleri');
  if (!group) return;
  group.replaceChildren();
  for (const tf of TIMEFRAMES) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = tf.label;
    button.title = tf.title;
    button.disabled = !tf.ready;
    button.setAttribute('aria-pressed', String(tf.code === state.timeframe));
    button.addEventListener('click', () => {
      state.timeframe = tf.code;
      writeHash(); // G-106: zaman dilimi geçmişe eklenmez (kayıt yerinde değişir); yoksa geri tuşu her denemede bir adım ister
      renderTimeframes();
      loadChart();
    });
    group.append(button);
  }
}

function renderTabs() {
  // Grafik gizliyken boyutu 0 olur; görünür olunca yeniden boyutlandır.
  if (showSymbolTabs()) chart.resize($('grafik').clientWidth, $('grafik').clientHeight);
}

function setupTabs() {
  const handle = (event, tab) => {
    event.preventDefault();
    state.tab = tab;
    writeHash('push'); // G-106: geri tuşu önceki sekmeye döner
    renderTabs();
    if (tab === 'finansallar') loadSymbolTab();
  };
  $('sekme-grafik').onclick = (event) => handle(event, 'grafik');
  $('sekme-finansallar').onclick = (event) => handle(event, 'finansallar');
  $('sayfa-anasayfa').onclick = (e) => { showPage(null); if (state.tab !== 'grafik') handle(e, 'grafik'); }; // G-1650
}

// --- Başlangıç ----------------------------------------------------------------

async function start() {
  const addressGiven = location.hash.length > 1; // G-922: açılış sürerken basılan düğme de adres yazar; ilk hâli geçerli
  setupErrorReporting(); // G-185: yakalanmamış hatalar bu bilgisayardaki hata kaydına
  renderTimeframes();
  setupLogScale(chart, () => { compared?.scaleChanged(); split?.scaleChanged(); });
  setupChartMaximize(); // G-640: grafiği büyüt
  setupPanelHeight(); // G-896
  setupPanelCollapse(); // G-1670
  const openChart = (symbol) => { // sembolün grafiği açılır, sekme Finansallar ya da Bileşenler olsa da
    state.tab = 'grafik';
    selectSymbol(symbol);
  };
  setupPano({ onOpenSymbol: openChart, redrawList }); // G-1970: ikinci ana ekran yerleşimi
  chartSettings = setupChartSettings({ onChange: onChartSettings }).get(); // G-340: Grafik ayarları paneli
  showLastLines(chartSettings.lastLines);
  setupTabs();
  setupFinancialControls();
  setupIndexPage({ onOpenSymbol: openChart }); // G-1620: bileşene basınca grafiği açılır
  setupStrategyPanel({ getSymbol: () => state.symbol, onOpenSymbol: selectSymbol }); // G-108: toplu test satırı grafiği açar
  setupResearchPage();
  setupScannerPage({ onOpenSymbol: selectSymbol });
  setupHistoryPage(); // G-117
  bindWorkshopButton(); // 06.12: Strateji atölyesi başlığı
  bindGroupButton('haberler'); // 07.12: Haberler başlığı (ekonomik takvim)
  bindGroupButton('piyasa'); // 08.12: Piyasa bakışı başlığı (genel bakış, ısı haritası, sektör gezgini, veri sağlığı)
  bindWorkspaceSwitch(); // G-2311: Strateji | Uzun Vade
  setupBasketPage({ getSymbols: () => state.bySymbol }); // G-2312: Uzun Vade → Sepet
  setupHoldingsPage({ getSymbols: () => state.bySymbol }); // G-2323: Uzun Vade → Takip
  setupBasketHistoryPage({ getSymbols: () => state.bySymbol }); // G-2318: Uzun Vade → Geçmiş
  bindGroupButton('tarama'); // G-930: Tarama ve Analiz başlığı (tarayıcı, faktör testleri, analiz)
  for (const name of ['teknik-analiz', 'temel-analiz']) bindPageButton(name); // G-2280: "Yakında"
  setupAlarmsPage(); // 06.12: alarmlar
  setupMarketPage({ onOpenSymbol: selectSymbol }); // 06.12: piyasa özeti
  setupHealthPage({ onOpenSymbol: selectSymbol }); // G-136: veri sağlığı
  setupExplorerPage({ onOpenSymbol: selectSymbol }); // G-380: sektör gezgini
  setupHeatmapPage({ onOpenSymbol: selectSymbol }); // G-1110: ısı haritası
  startPaperRecording(); // G-540: ileri test sekmesi kalktı; açık kağıt işlem takipleri arka planda kaydedilmeye devam eder
  setupCrossTestPage({ getEditorCode: editorCode, onOpenSymbol: selectSymbol }); // G-540
  setupParamSearchPage({ getEditorCode: editorCode }); // G-830
  setupReportWindow(); // G-1821: sayfa değişince açık rapor kapanır
  setupParamProgress(); // G-906: süren arama başka sayfalarda da görünür
  setupCausalityPage(); // G-1791: Strateji atölyesi → Nedensellik
  setupWorldEventsPage(); // G-1601: Haberler → Olaylar
  setupCalendarPage(); // 07.12: ekonomik takvim
  setupNewsPage({ getSymbol: () => state.symbol }); // 11.12: Haberler → Başlıklar
  setupNewsArchivePage(); // G-784: Haberler → Haber arşivi
  onPageChange((now) => {
    if (applyingHistory) return; // G-106: geri/ileride sekmeyi geçmiş kaydı belirler; yeni kayıt da açılmaz
    if (now === null && state.tab !== 'grafik') { // grafiğe dönüşte grafik sekmesi (strateji paneli görünür)
      state.tab = 'grafik';
      renderTabs();
    }
    writeHash('push'); // G-106: sayfa açmak ve kapatmak geçmişe yazılır (geri tuşu önceki sayfaya döner)
  });
  setLoading(); 

  try {
    const symbols = await fetchSymbols().catch(() => []);
    state.symbols = symbols || [];
    state.bySymbol = new Map(state.symbols.map((s) => [s.symbol, s]));
    symbolsArrived();
    historySymbolsArrived();
    holdingsSymbolsArrived();
    setupSymbolWindow(() => state.symbols, selectSymbol); // G-1840: bölümlü sembol penceresi
    compared = setupChartCompare({ chart, settings: () => chartSettings,
      onAxis: () => candleSeries.applyOptions({ priceFormat: priceFormat() }) }); // G-2343
    split = setupSplitChart({ main: chart, mainSeries: () => candleSeries, settings: () => chartSettings,
      pickSymbol: (use) => compared.pickSymbol(use), onMainTime: showBarAt });
    await setupListPanel({ onSelect: selectSymbol });
    await setupIndicatorPanel(chart);
    setPriceSeries(candleSeries); // AL / SAT işaretleri mumların üstünde durur (G-2341)
    setupCustomIndicatorEditor(); // 06.12: kendi göstergesi
    setupSettings(); // 10.12: Ayarlar düğmesi
    startAccountSync({ onArrived: showArrived }); // G-981
    setupGuide(); // G-201: ilk açılış rehberi
  } catch (error) {
    console.error('Start error', error);
    setStatus('Başlatma hatası: ' + error.message, true, null, true);
  }

  const opening = startScreen(addressGiven); // G-922: adres boşsa son kalınan ya da seçilen sabit ekran
  if (opening) {
    state.timeframe = opening.timeframe; // Finansallar adresinde zaman dilimi yazmaz
    const view = opening.tab === 'finansallar' ? 'finansallar' : opening.timeframe;
    history.replaceState({ sayfa: currentPage() ?? opening.page }, '', `#${encodeURIComponent(opening.symbol)}/${view}`);
  }
  readHash();
  // Sayfa yenilenince açık sayfa (araştırma, tarayıcı, geçmiş) geri gelir: tarayıcı history.state'i yenilemede saklar.
  showPage(history.state?.sayfa ?? null);
  renderTabs();
  renderTimeframes();
  followSymbol(state.symbol);
  renderSymbolList();

  writeHash();
  // G-106: semboller ve ilk adres hazır olduktan sonra dinlenir. popstate: geri/ileri; hashchange: elle değişen adres.
  window.addEventListener('popstate', applyHistory);
  window.addEventListener('hashchange', applyHistory);
  await loadChart();
  if (state.tab === 'finansallar') loadSymbolTab();
}

start();

// Kurulu sürüm (06.12): ekranın altında.
fetchVersion().then((info) => { $('surum').textContent = versionText(info) + ' · '; })
  .catch(() => { $('surum').textContent = ''; });
setupWaitingUpdate();
