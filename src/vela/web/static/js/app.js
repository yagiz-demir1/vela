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
  createChart, HistogramSeries, CrosshairMode, PriceScaleMode,
} from '../vendor/lightweight-charts.standalone.production.mjs';
import { setupChartSettings, readChartSettings, requestCurrency, seriesSpec, seriesData, withChartColors } from './chart-settings.js';
import { formatPrice, legendParts, priceDecimals } from './format.js';
import { TIMEFRAMES, timeframeByCode, isIntraday } from './timeframes.js';
import { resolveSymbol } from './lists.js';
import { fetchCandles, fetchSymbols, fetchVersion } from './api.js';
import { state } from './state.js';
import { $, element, span, setStatus, setLoading } from './dom.js';
import { setupIndicatorPanel, renderIndicatorLegend, updateIndicators, clearIndicators, reloadIndicatorDefs } from './indicator-panel.js';
import { setupFinancialControls, loadFinancials } from './financials-view.js';
import { setupListPanel, followSymbol, reloadUserLists, renderSymbolList } from './list-panel.js';
import { setupStrategyPanel, loadSaved as loadSavedStrategies } from './strategy.js';
import { loadSavedList, loadTrackings } from './research-saved.js';
import { setupDrawings } from './drawings.js';
import { startAccountSync } from './account.js';
import { setupChartMaximize } from './chart-maximize.js';
import { setupPanelHeight } from './panel-height.js';
import { setupEvents } from './events.js';
import { MARKS_MISSING } from './sign-in.js';
import { setupRegimes } from './regime.js';
import { setupResearchPage } from './research.js';
import { setupScannerPage } from './scanner.js';
import { setupHistoryPage } from './history.js';
import { setupAlarmsPage, reloadAlarms, followChartSymbol } from './alarms.js';
import { setupMarketPage } from './market.js';
import { setupHealthPage } from './health.js';
import { setupExplorerPage } from './explorer.js';
import { setupHeatmapPage } from './heatmap.js';
import { startPaperRecording } from './paper-background.js';
import { setupCrossTestPage } from './cross-test.js';
import { setupParamSearchPage } from './param-search.js';
import { setupParamProgress } from './param-progress.js';
import { setupCausalPage } from './causal.js';
import { setupCalendarPage } from './calendar.js';
import { setupNewsPage } from './news.js';
import { setupNewsArchivePage } from './news-archive.js';
import { setupCustomIndicatorEditor, refreshEditor } from './custom-indicators.js';
import { setupSettings, setupWaitingUpdate, versionText } from './settings.js';
import { setupGuide } from './guide.js';
import { setupErrorReporting } from './error-report.js';
import { onPageChange, currentPage, showPage, bindWorkshopButton, bindGroupButton } from './pages.js';
import { rememberScreen, startScreen } from './start-screen.js';
import { chartTheme, themedChart } from './theme.js';
import { locale } from './i18n.js';

const VISIBLE_BARS = 200;
// G-340: Grafik ayarları (para birimi, grafik türü, renkler); panel kurulunca onun güncel hâli okunur.
let chartSettings = readChartSettings();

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

const priceFormat = () => ({ type: 'custom', minMove: 10 ** -state.decimals, formatter: (price) => formatPrice(price, state.decimals) });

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
chart.priceScale('hacim').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });

const drawings = setupDrawings({
  chart, series: candleSeries, container: $('grafik'), formatPrice: (price) => formatPrice(price, state.decimals),
});

// G-981: başka bilgisayardan gelenler. Liste ve çizim hemen görünür; ayarları modüller açılışta okuduğu için sayfa
// yenilenmeli, buna kullanıcı karar verir (yarım kalan işi kaybolmasın).
function showArrived(items) {
  if (items.some(([kind]) => kind === 'liste')) reloadUserLists();
  if (items.some(([kind]) => kind === 'alarm')) reloadAlarms();
  const codes = items.filter(([kind]) => kind === 'gosterge').map(([, key]) => key);
  if (codes.length) {
    reloadIndicatorDefs({ synced: true });
    refreshEditor(codes);
  }
  if (items.some(([kind]) => kind === 'strateji')) {
    loadSavedStrategies();
    if ($('kayitli-fikirler').offsetParent) { // kapalı sayfa açılırken kendisi okur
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

// G-914: önemli olaylar neden yok; `null` gelince sadece bu uyarı silinir, sonradan yazılan başka durum kalır.
let marksWarning = null;
function showMarksMissing(why) {
  if (why) {
    setStatus(MARKS_MISSING[why] ?? why, true, null, true);
    marksWarning = $('durum').dataset.sira;
  } else if (marksWarning !== null) {
    if ($('durum').dataset.sira === marksWarning) setStatus('');
    marksWarning = null;
  }
}
// 07.12: temettü, bölünme ve bilanço işaretleri (events.js).
const corporateEvents = setupEvents({ chart, host: document.querySelector('.grafik-alani'), toggle: $('olay-isaretleri'),
  archiveToggle: $('arsiv-isaretleri'), onArchiveMissing: showMarksMissing }); // 18.12: önemli olay işaretleri (varsayılan kapalı); H işaretleri 19.12'de kalktı
// 07.12: piyasa rejimi bölgeleri (regime.js): yükseliş, düşüş, yatay.
const regimes = setupRegimes({ chart, host: document.querySelector('.grafik-alani'), toggle: $('rejim-bolgeleri') });

chart.subscribeCrosshairMove((param) => {
  const index = param.time !== undefined ? state.indexByTime.get(param.time) : undefined;
  const bar = index !== undefined ? state.bars[index] : state.bars.at(-1);
  renderLegend(bar);
  renderIndicatorLegend(index !== undefined ? index : state.bars.length - 1);
});

// --- Mum bilgisi (sol üst) ----------------------------------------------------

function renderLegend(bar) {
  const box = $('mum-bilgisi');
  if (!box) return;
  box.replaceChildren();
  const info = state.bySymbol.get(state.symbol);
  const timeframe = timeframeByCode(state.timeframe);
  // G-340: başka para biriminde gösteriliyorsa başlıkta yazar (ör. "· USD").
  const title = [state.symbol, info?.name, timeframe?.label, info?.exchange, state.currency].filter(Boolean).join(' · ');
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

// --- Grafik ayarları (G-340) ------------------------------------------------------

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
    old.setData([]);
    old.applyOptions({ visible: false });
  }
  candleSeries.setData(seriesData(chartSettings, state.bars));
  volumeSeries.setData(volumeData());
}

function onChartSettings(settings, what) {
  chartSettings = settings;
  if (what === 'currency') {
    rebuildMainSeries(); // "Varsayılana dön" türü ve renkleri de değiştirir
    chart.applyOptions(chartColors());
    loadChart();
  } else if (what === 'type') {
    rebuildMainSeries();
    chart.applyOptions(chartColors());
  } else {
    chart.applyOptions(chartColors());
  }
}

// --- Veri yükleme -------------------------------------------------------------

async function loadChart() {
  const request = ++state.request;
  const info = state.bySymbol.get(state.symbol);
  state.decimals = priceDecimals(info?.asset_class);
  state.currency = requestCurrency(chartSettings, info); // G-340: '' = sembolün kendi parası
  candleSeries.applyOptions({ priceFormat: priceFormat() });
  chart.applyOptions({ timeScale: { timeVisible: isIntraday(state.timeframe) } });
  followChartSymbol(); // G-1194: açık alarm formu yeni sembole geçer
  setLoading();
  renderLegend(undefined);
  try {
    const data = await fetchCandles(state.symbol, state.timeframe, state.currency);
    if (request !== state.request) return;
    [state.warning, state.rollNote] = [data.warning, data.roll_note];
    state.bars = data.candles || [];
    if (state.currency) { // G-340: çevrilen fiyat küçük olabilir (ör. 2 TL'lik hisse ≈ 0,05 $): daha çok ondalık
      const last = Math.abs(state.bars.at(-1)?.close ?? 100);
      state.decimals = Math.max(state.decimals, last >= 100 ? 2 : last >= 1 ? 3 : last >= 0.01 ? 4 : 6);
      candleSeries.applyOptions({ priceFormat: priceFormat() });
    }
    followChartSymbol(); // seviye: yeni sembolün son kapanışı
    state.indexByTime = new Map(state.bars.map((bar, i) => [bar.time, i]));
    clearIndicators(); // mumlardan önce: eski noktalar zaman ekseninde kalırsa görünen aralık kayar (G-1490)
    candleSeries.setData(seriesData(chartSettings, state.bars));
    drawings.setBars(drawingKey(), state.bars);
    corporateEvents.load(state.symbol, state.bars);
    regimes.load(state.symbol, state.bars);
    volumeSeries.setData(volumeData());
    const count = state.bars.length;
    if (count > VISIBLE_BARS) {
      chart.timeScale().setVisibleLogicalRange({ from: count - VISIBLE_BARS, to: count + 5 });
    } else if (count > 0) {
      chart.timeScale().fitContent();
    }
    setStatus(count ? '' : 'Bu sembol için veri yok.');
    renderLegend(state.bars.at(-1));
    await updateIndicators();
  } catch (error) {
    if (request !== state.request) return;
    state.warning = null;
    clearIndicators();
    candleSeries.setData([]);
    volumeSeries.setData([]);
    state.bars = [];
    drawings.setBars(drawingKey(), []);
    corporateEvents.load(state.symbol, []);
    regimes.load(state.symbol, []);
    state.indexByTime = new Map();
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
    if (state.tab === 'finansallar' && (symbolChanged || tabChanged)) loadFinancials();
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
  if (state.tab === 'finansallar') loadFinancials();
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
  const grafikSekme = $('sekme-grafik');
  const finansalSekme = $('sekme-finansallar');
  const grafikAlani = document.querySelector('.grafik-alani');
  const finansalAlani = $('finansallar');
  if (!grafikSekme || !finansalSekme || !grafikAlani || !finansalAlani) return;

  const isGrafik = state.tab === 'grafik';
  grafikSekme.classList.toggle('secili', isGrafik);
  grafikSekme.setAttribute('aria-current', isGrafik ? 'page' : 'false');
  finansalSekme.classList.toggle('secili', !isGrafik);
  finansalSekme.setAttribute('aria-current', isGrafik ? 'false' : 'page');

  grafikAlani.hidden = !isGrafik;
  finansalAlani.hidden = isGrafik;
  const altPanel = $('alt-panel');
  if (altPanel) altPanel.hidden = !isGrafik;
  // Grafik gizliyken boyutu 0 olur; görünür olunca yeniden boyutlandır.
  if (isGrafik) chart.resize(grafikAlani.clientWidth, grafikAlani.clientHeight);
}

function setupSearch() {
  const options = $('sembol-secenekleri');
  if (!options) return;
  options.replaceChildren(...state.symbols.map((s) => {
    const option = document.createElement('option');
    option.value = s.symbol; option.label = s.name;
    return option;
  }));
  const input = $('sembol-ara');
  if (!input) return;
  const submit = () => {
    const symbol = resolveSymbol(state.symbols, input.value);
    if (symbol) {
      input.blur(); // öneri kutusu grafiğin üstünde açık kalmasın (G-1496)
      selectSymbol(symbol);
    } else if (input.value.trim()) setStatus(`Sembol bulunamadı: ${input.value.trim()}`, true);
  };
  input.addEventListener('keydown', (event) => { if (event.key === 'Enter') submit(); });
  input.addEventListener('change', submit);
}

function setupLogScale() {
  const button = $('log-olcek');
  if (!button) return;
  button.addEventListener('click', () => {
    state.logScale = !state.logScale;
    button.setAttribute('aria-pressed', String(state.logScale));
    chart.priceScale('right').applyOptions({ mode: state.logScale ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal });
  });
}

function setupTabs() {
  const handle = (event, tab) => {
    event.preventDefault();
    state.tab = tab;
    writeHash('push'); // G-106: geri tuşu önceki sekmeye döner
    renderTabs();
    if (tab === 'finansallar') loadFinancials();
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
  setupLogScale();
  setupChartMaximize(); // G-640: grafiği büyüt
  setupPanelHeight(); // G-896
  chartSettings = setupChartSettings({ onChange: onChartSettings }).get(); // G-340: Grafik ayarları paneli
  setupTabs();
  setupFinancialControls();
  setupStrategyPanel({ getSymbol: () => state.symbol, onOpenSymbol: selectSymbol }); // G-108: toplu test satırı grafiği açar
  setupResearchPage();
  setupScannerPage({ onOpenSymbol: selectSymbol });
  setupHistoryPage(); // G-117
  bindWorkshopButton(); // 06.12: Strateji atölyesi başlığı
  bindGroupButton('haberler'); // 07.12: Haberler başlığı (ekonomik takvim)
  bindGroupButton('piyasa'); // 08.12: Piyasa bakışı başlığı (genel bakış, ısı haritası, sektör gezgini, veri sağlığı)
  bindGroupButton('tarama'); // G-930: Tarama sistemleri başlığı (tarayıcı, faktör testleri)
  setupAlarmsPage(); // 06.12: alarmlar
  setupMarketPage({ onOpenSymbol: selectSymbol }); // 06.12: piyasa özeti
  setupHealthPage({ onOpenSymbol: selectSymbol }); // G-136: veri sağlığı
  setupExplorerPage({ onOpenSymbol: selectSymbol }); // G-380: sektör gezgini
  setupHeatmapPage({ onOpenSymbol: selectSymbol }); // G-1110: ısı haritası
  startPaperRecording(); // G-540: ileri test sekmesi kalktı; açık kağıt işlem takipleri arka planda kaydedilmeye devam eder
  setupCrossTestPage({ getEditorCode: () => document.getElementById('strateji-kodu')?.value ?? '', onOpenSymbol: selectSymbol }); // G-540
  setupParamSearchPage({ getEditorCode: () => document.getElementById('strateji-kodu')?.value ?? '' }); // G-830
  setupParamProgress(); // G-906: süren arama başka sayfalarda da görünür
  setupCausalPage(); // G-146: Strateji atölyesi → Nedensellik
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
    setupSearch();
    await setupListPanel({ onSelect: selectSymbol });
    await setupIndicatorPanel(chart);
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
  if (state.tab === 'finansallar') loadFinancials();
}

start();

// Kurulu sürüm (06.12): ekranın altında.
fetchVersion().then((info) => { $('surum').textContent = versionText(info) + ' · '; })
  .catch(() => { $('surum').textContent = ''; });
setupWaitingUpdate();
