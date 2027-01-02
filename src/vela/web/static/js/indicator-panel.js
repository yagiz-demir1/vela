// Grafikteki göstergeler (G-081) ve gösterge ayarları penceresi (G-104). G-110'da app.js'den ayrıldı.
// Göstergeler state.indicators'ta durur; seçim tarayıcıda saklanır (vela.gostergeler).
// G-1435…G-1438: yöne göre renk, gizleme, seviyeler, fiyat kaynağı, varsayılanım (hesapları indicator-style.js'de).
// 08.12: menü gruplu, en üstte "Kendin yap", altında arama kutusu; ek göstergeler (vela/indicators/extra.py).

import { createSeriesMarkers, HistogramSeries, LineSeries, LineType } from '../vendor/lightweight-charts.standalone.production.mjs';
import { formatPrice, formatVolume } from './format.js';
import { fetchIndicators, fetchIndicatorData } from './api.js';
import {
  alignToBars, indicatorLabel, paneLayout, defaultParams, validateParams, paramLabel, outputLabel, isHistogram,
  sourceSuffix, LINE_WIDTHS, STEP_INDICATORS, BREADTH_INDICATORS, dateInputValue, isDateParam, startParams, freeColor,
} from './indicators.js';
import {
  DOWN_COLOR, LINE_STYLES, MAX_PANELS, PRICE_SOURCES, bandFill, chartDef, cleanExtras, coloredPoints, colorModes, compactLook, eventMarkers, eventOutputs, fillPair,
  levelsOf, levelsText, lineLook, oncePerPeriod, parseLevels, readPreset, rowColors, UP_COLOR, usesOwnColor, withAlpha, writePreset, zoneBoxes, zoneFill, zonePairs,
} from './indicator-style.js';
import {
  directions, mayBeOpen, occupied, shadeLine, shadePoints, shortName, signalRule, toMarks, turns,
} from './indicator-signals.js';
import { signalLayer } from './signal-layer.js';
import { signalRuns, stripLayer, stripMargin } from './signal-strip.js';
import { buildIndicatorWindow } from './indicator-menu.js';
import { INDICATOR_PAIRS, pairParts } from './indicator-pairs.js';
import { SOURCE_TIMEFRAMES, isHigherTimeframe } from './timeframes.js';
import { t } from './i18n.js';
import { onBricks } from './renko.js';
import { state } from './state.js';
import { $, span, setStatus } from './dom.js';

let chart = null; // setupIndicatorPanel verir
let lastLines = false; // G-2180, G-2189: son değerden geçen yatay çizgi (Grafik ayarları); değer eksende hep yazar

export function showLastLines(shown) {
  lastLines = shown;
  for (const ind of state.indicators) {
    if (zonePairs(ind.name)) continue; // bölgenin kenar çizgisi yoktur
    for (const s of ind.series) s.applyOptions({ priceLineVisible: shown });
  }
  $('grafik').dataset.sonDegerCizgisi = String(shown);
}

// --- AL / SAT işaretleri (G-2341) ------------------------------------------------------------------------------
// Fiyat grafiğinde durur (alt panel göstergesininkiler de). Çok mum görünürken yalnız nokta kalır.

const TEXT_BARS = 320; // bundan çok mum görünürken AL / SAT yazısı gizlenir
const EVENT_TEXT_BARS = 120; // olay adları daha uzundur, yakınlaşınca yazar; üstüne gelince gösterge satırında da yazar
let priceSeries = null;
let layer = null;
let strip = null; // G-2348
let strips = { strips: [], open: -1 };
let shown = { marks: [], rows: [], withText: true };
let events = null; // G-2345: mum formasyonu gibi olayların noktaları
let withEventText = false;

/** İşaretlerin duracağı ana seri; grafik türü değişince yeniden verilir. */
export function setPriceSeries(series) {
  for (const old of [layer, strip]) if (old) priceSeries.detachPrimitive(old);
  events?.detach();
  events = null;
  priceSeries = series;
  layer = strip = null;
  if (!chart) return; // panel daha kurulmadı; kurulunca yeniden verilir
  layer = signalLayer(chart, series, () => shown, { up: UP_COLOR, down: DOWN_COLOR });
  series.attachPrimitive(layer);
  strip = stripLayer(chart, () => strips, { up: UP_COLOR, down: DOWN_COLOR, words: () => [t('AL'), t('SAT')] });
  series.attachPrimitive(strip);
  drawSignals();
}

/** Göstergeler gerçek kapanışla karşılaştırılır; Renko tuğlasının kapanışı yuvarlaktır (G-2354). */
const closesNow = () => state.bars.map((bar) => bar.realClose ?? bar.close);

function signalSides(ind) {
  return directions(ind.data, signalRule(ind.name), closesNow(), levelsOf(ind));
}

/** Mumların ekrandaki aralığı: Heikin-Ashi mumu gerçek mumdan uzun olabilir. */
function drawnBars() {
  const drawn = new Map(priceSeries.data().map((bar) => [bar.time, bar]));
  return state.bars.map((bar) => {
    const { low = bar.low, high = bar.high } = drawn.get(bar.time) ?? {};
    return { ...bar, low: Math.min(bar.low, low), high: Math.max(bar.high, high) };
  });
}

function drawSignals() {
  if (!layer) return;
  const seen = state.indicators.filter((ind) => !ind.hidden && ind.data);
  const active = seen.filter((ind) => ind.signals && signalRule(ind.name));
  const lastOpen = state.bars.length > 0 && mayBeOpen(state.bars.at(-1).time, state.timeframe);
  const marks = active.flatMap((ind) => toMarks(turns(signalSides(ind), signalRule(ind.name)), state.bars.length,
    { name: active.length > 1 ? shortName(ind.def) : '', lastOpen, words: [t('AL'), t('SAT')] }));
  marks.sort((a, b) => a.index - b.index);
  // Etiket yalnız mumdan değil, fiyat grafiğindeki gösterge çizgilerinden de uzak durur.
  const lines = seen.filter((ind) => ind.def.display !== 'panel');
  shown = { ...shown, marks, rows: marks.length ? occupied(drawnBars(), lines.map((ind) => [ind.data, ind.def.outputs])) : [] };
  layer.refresh();
  $('grafik').dataset.alSat = String(marks.length);
  drawStrips(seen.filter((ind) => ind.strip && signalRule(ind.name)), lastOpen);
  drawEvents();
}

function drawStrips(list, lastOpen) {
  const rows = list.map((ind) => ({ name: shortName(ind.def), runs: signalRuns(signalSides(ind), signalRule(ind.name)) }));
  const changed = rows.length !== strips.strips.length;
  strips = { strips: rows, open: lastOpen ? state.bars.length - 1 : -1 };
  if (changed) fitStrips();
  strip.refresh();
  $('grafik').dataset.serit = String(rows.length);
}

/** Mumlar şeridin üstünde kalır; bölmenin boyu değişince boşluk yeniden hesaplanır. */
function fitStrips() {
  const bottom = stripMargin(strips.strips.length, chart.paneSize(0).height);
  chart.priceScale('right').applyOptions({ scaleMargins: { top: 0.12, bottom } });
}

/** G-2345: arada bir olan olaylar (formasyon, uyumsuzluk…) mumun yanında nokta olur. */
function drawEvents() {
  if (!priceSeries) return;
  const all = [];
  for (const ind of state.indicators) {
    if (!eventOutputs(ind.name) || ind.def.custom || ind.hidden || !ind.data) continue;
    const look = (col) => lineLook(ind.def, ind.style, col, ind.def.outputs.indexOf(col));
    const marks = eventMarkers(ind.data, ind.name, (col) => look(col).hidden, (col) => t(outputLabel(col, ind.name)), withEventText);
    ind.eventCount = marks.length; // satır yazısı her imleç hareketinde yeniden saymaz
    all.push(...marks);
  }
  all.sort((a, b) => a.time - b.time);
  if (!events && all.length) events = createSeriesMarkers(priceSeries, []);
  events?.setMarkers(all);
  $('grafik').dataset.olaylar = String(all.length);
}

function watchZoom() {
  chart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
    shown.withText = !range || range.to - range.from <= TEXT_BARS; // aralık değişince grafik zaten yeniden çizilir
    const near = !range || range.to - range.from <= EVENT_TEXT_BARS;
    if (near === withEventText) return;
    withEventText = near;
    drawEvents();
  });
}

// --- Göstergeler (G-081) ----------------------------------------------------

const LARGE = 1e6; // alt paneldeki büyük birikimli değerler (OBV, PVT, Klinger) hacim gibi kısa yazılır (G-1496)

function valueText(def, value) {
  return def?.display === 'panel' && Math.abs(value) >= LARGE ? formatVolume(value, 2) : formatPrice(value, state.decimals);
}

/** G-2183: alt bölmedeki göstergenin satırı kendi bölmesinin sol üstünde durur; ötekiler mum bilgisinin altında. */
function placeRows() {
  const list = $('gosterge-listesi');
  const box = list?.parentElement.getBoundingClientRect();
  if (!box?.width) return; // grafik gizli
  for (const ind of state.indicators) {
    const row = list.querySelector(`[data-id="${ind.id}"]`);
    // Serinin gerçek bölmesi: çizgisi olmayan (gizli, alınamayan) göstergenin bölmesi açılmaz, sonrakiler yukarı kayar.
    const pane = ind.def?.display === 'panel' ? ind.series[0]?.getPane().getHTMLElement() : null;
    row?.classList.toggle('bolmede', Boolean(pane));
    if (row) row.style.top = pane ? `${Math.round(pane.getBoundingClientRect().top - box.top) + 4}px` : '';
  }
}

// Bölme boyu değişince (pencere, ayırıcıyı sürükleme, bölme ekleme) satırlar yerini izler.
const paneObserver = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => {
  placeRows();
  if (strips.strips.length) fitStrips();
});
function watchPanes() {
  paneObserver?.disconnect();
  requestAnimationFrame(() => { // bölmenin öğesi çizimden sonra oluşur
    for (const pane of chart.panes()) {
      const host = pane.getHTMLElement();
      if (host) paneObserver?.observe(host); // ilk gözlem placeRows'u da çağırır
    }
  });
}

/** G-2184: tek çizgili yeni gösterge, fiyat bölmesindeki başka bir çizginin rengindeyse boş bir palet rengi alır. */
function distinctStyle(ind) {
  const only = ind.def.outputs?.length === 1 ? ind.def.outputs[0] : null;
  if (!only || ind.style || ind.def.display === 'panel') return;
  const own = lineLook(ind.def, null, only, 0);
  const used = state.indicators.filter((other) => other !== ind && other.def.display !== 'panel')
    .flatMap((other) => (other.def.outputs || []).map((col, i) => lineLook(other.def, other.style, col, i).color));
  const color = own.mode || !used.includes(own.color) ? null : freeColor(used);
  if (color) ind.style = { [only]: { color, lineWidth: own.lineWidth } };
}

export function renderIndicatorLegend(index) {
  const list = $('gosterge-listesi');
  if (!list) return;
  // Satırlar sadece gösterge listesi değişince kurulur; artı imleç hareketinde yalnızca değerler yazılır.
  // Neden: her harekette satırları baştan kurmak × düğmesini sürekli yeniler, tıklanamaz olur.
  const ids = state.indicators.map((ind) => ind.id).join(',');
  if (list.dataset.ids !== ids) {
    list.replaceChildren(...state.indicators.map((ind) => {
      const row = document.createElement('div');
      row.className = 'gosterge-satiri';
      row.dataset.id = ind.id;
      row.append(span('etiket', ''), span('degerler', ''));
      const eye = document.createElement('button');
      eye.type = 'button';
      eye.className = 'gosterge-ayar gosterge-goz';
      eye.dataset.goster = ind.name;
      eye.onclick = (e) => {
        e.stopPropagation();
        ind.hidden = !ind.hidden;
        saveIndicators();
        updateIndicators();
      };
      row.append(eye);
      const gear = document.createElement('button');
      gear.type = 'button';
      gear.className = 'gosterge-ayar';
      gear.dataset.ayar = ind.name;
      gear.textContent = '⚙';
      gear.title = 'Ayarlar';
      gear.onclick = (e) => {
        e.stopPropagation();
        openIndicatorSettings(ind);
      };
      row.append(gear);
      const del = document.createElement('button');
      del.className = 'gosterge-kaldir';
      del.dataset.kaldir = ind.name;
      del.textContent = '×';
      del.title = 'Kaldır';
      del.onclick = (e) => {
        e.stopPropagation();
        removeIndicator(ind.id);
      };
      row.append(del);
      return row;
    }));
    list.dataset.ids = ids;
  }
  for (const ind of state.indicators) {
    const row = list.querySelector(`[data-id="${ind.id}"]`);
    if (!row) continue;
    // Ad ayrı metin parçasıdır: adında parantez olan gösterge ("Emir bloğu (order block)") ayarlarıyla birlikte çevrilemezdi.
    const name = indicatorLabel(ind.def);
    row.querySelector('.etiket').replaceChildren(name, indicatorLabel(ind.def, ind.params).slice(name.length)
      + sourceSuffix(ind.source, state.timeframe, isHigherTimeframe));
    row.classList.toggle('gizli-gosterge', Boolean(ind.hidden));
    const eye = row.querySelector('.gosterge-goz');
    eye.textContent = ind.hidden ? '◌' : '◉';
    eye.title = ind.hidden ? 'Göster' : 'Gizle';
    // Her çıktının değeri kendi çizgi rengiyle yazılır (G-104); yöne göre renkte o mumun rengiyle (G-1435).
    const values = [];
    if (ind.def?.display !== 'isaret' && !ind.hidden && ind.data && index >= 0 && index < ind.data.length) {
      const bar = ind.data[index];
      (ind.def?.outputs || []).forEach((col, i) => {
        const look = lineLook(ind.def, ind.style, col, i);
        if (look.hidden) return;
        const v = bar[col];
        const value = span('', Number.isFinite(v) ? valueText(ind.def, v) : '–');
        value.style.color = ind.colors?.[col]?.[index] ?? look.color;
        if (values.length) values.push(document.createTextNode(' '));
        values.push(value);
      });
    }
    if (ind.def?.display === 'isaret' && !ind.hidden && ind.data) { // G-2345: o mumdaki olaylar, yoksa sayısı
      const isHidden = (col) => lineLook(ind.def, ind.style, col, ind.def.outputs.indexOf(col)).hidden;
      const marks = (rows) => eventMarkers(rows, ind.name, isHidden, (col) => t(outputLabel(col, ind.name)));
      const here = ind.data[index] ? marks([ind.data[index]]) : [];
      if (here.length) {
        values.push(...here.map((mark) => Object.assign(span('', `${mark.text} `), { style: `color: ${mark.color}` })));
      } else values.push(`${ind.eventCount ?? 0} işaret`);
    }
    if (ind.empty && !ind.hidden) values.splice(0, values.length, 'bu sembolde veri yok');
    row.querySelector('.degerler').replaceChildren(...values);
  }
}

/** Aynı gösterge iki kez eklenmesin: ad, parametreler, kaynak zaman dilimi (08.12) ve fiyat kaynağı (G-1437) birlikte. */
// Kaynak grafikten büyük değilse etkisizdir (sunucu grafiğin kendi mumlarını kullanır): karşılaştırmada boş sayılır.
function sameIndicator(ind, name, params, source, priceSource) {
  const effective = (s) => (isHigherTimeframe(s, state.timeframe) ? s : '');
  return ind.name === name && JSON.stringify(ind.params) === JSON.stringify(params)
    && effective(ind.source) === effective(source) && (ind.priceSource || '') === (priceSource || '');
}

// Gizlenenler de sayılır: yeniden gösterilince sınır aşılmasın.
const panelIndicatorCount = () => state.indicators.filter((ind) => ind.def?.display === 'panel').length;

/** Göstergeyi kurar ve seçime katar (çizmez). Aynısı zaten varsa null döner. */
function placeIndicator(def, params) {
  const preset = params ? null : readPreset(def.name); // G-1438: kendi varsayılanı
  const currentParams = params || validateParams(def, preset?.params).params
    || startParams(def, state.bars.at(-1)?.time);
  const extras = cleanExtras(def, preset);
  if (state.indicators.some((i) => sameIndicator(i, def.name, currentParams, extras.source, extras.priceSource))) return null;
  const ind = {
    id: Math.random().toString(36).slice(2), name: def.name, params: currentParams, ...extras, def, data: null, series: [],
  };
  distinctStyle(ind);
  state.indicators.push(ind);
  return ind;
}

export async function addIndicator(name, params = null) {
  const def = state.indicatorDefs.get(name);
  if (!def) return;
  const full = def.display === 'panel' && panelIndicatorCount() >= MAX_PANELS;
  const ind = placeIndicator(def, params);
  if (!ind) return;
  if (full) {
    state.indicators.pop();
    setStatus(`En fazla ${MAX_PANELS} panel bölmesi eklenebilir.`, true);
    return;
  }
  saveIndicators();
  await updateIndicators();
  // G-1501: günü seçilen gösterge eklenince takvim hemen açılır.
  if (!params && !readPreset(name) && Object.values(def.params || {}).some(isDateParam)) openIndicatorSettings(ind);
}

/** G-2356: hazır ikiliyi ekler; grafikte olanı bir daha eklemez, gizliyse gösterir. İkisi birden sığmıyorsa hiçbirini eklemez. */
async function addPair(title, items) {
  const { missing, hidden } = pairParts(items, state.indicators);
  if (!missing.length && !hidden.length) {
    setStatus(`${title} zaten grafikte.`);
    return;
  }
  const panels = missing.filter(([name]) => state.indicatorDefs.get(name).display === 'panel').length;
  if (panels && panelIndicatorCount() + panels > MAX_PANELS) {
    setStatus(`${title} için ${panels} alt bölme gerekiyor; en fazla ${MAX_PANELS} olabilir.`, true);
    return;
  }
  for (const ind of hidden) ind.hidden = false;
  for (const [name, fixed] of missing) {
    const def = state.indicatorDefs.get(name);
    placeIndicator(def, fixed ? { ...defaultParams(def), ...fixed } : null);
  }
  saveIndicators();
  await updateIndicators();
}

function removeIndicator(id) {
  const ind = state.indicators.find((i) => i.id === id);
  if (!ind) return;
  ind.series.forEach((s) => { try { chart.removeSeries(s); } catch (e) {} });
  state.indicators = state.indicators.filter((i) => i.id !== id);
  saveIndicators();
  updateIndicators();
}

// G-982: grafiğe eklenmiş ama kodu bu bilgisayarda olmayan (onay bekleyen) kendi göstergeleri. Seçim bilgisayarlar arasında
// eşitlendiği için kayıttan düşmezler; kod eklenince çizilirler.
let absent = [];

// Parametreler dışındaki ayarlar; sadece seçilmiş olanlar yazılır.
const extrasOf = (i) => ({
  ...(i.style ? { style: i.style } : {}), ...(i.source ? { source: i.source } : {}),
  ...(i.priceSource ? { priceSource: i.priceSource } : {}), ...(i.levels ? { levels: i.levels } : {}),
  ...(i.fill === false ? { fill: false } : {}),
  ...(i.signals ? { signals: true } : {}), ...(i.shade ? { shade: true } : {}),
  ...(i.strip ? { strip: true } : {}),
});

const selectionOf = (i) => ({
  name: i.name, params: i.params, ...(i.hidden ? { hidden: true } : {}), ...extrasOf(i),
});

function saveIndicators() {
  const data = state.indicators.map(selectionOf);
  localStorage.setItem('vela.gostergeler', JSON.stringify([...data, ...absent]));
}

/** Verisi hazır göstergenin serilerini ve seviyelerini kurar; noktaları ve dolguyu fillIndicator koyar. */
function drawIndicator(ind) {
  ind.drawn = new Map();
  ind.layers = [];
  if (ind.def.display === 'isaret') return; // işaretleri drawSignals koyar
  const zones = zonePairs(ind.name);
  ind.def.outputs.forEach((col, i) => {
    const look = lineLook(ind.def, ind.style, col, i);
    if (look.hidden) return;
    const isHist = isHistogram(col);
    const dots = look.lineStyle === 'daire';
    const steps = !isHist && (isHigherTimeframe(ind.source, state.timeframe) || STEP_INDICATORS.has(ind.name));
    // Alt panel kendi bölmesini açar, öteki çizgileri aynı bölmeye girer. Önceden hesaplanmış sıra kullanılmaz: önceki gösterge
    // çizilmediyse kütüphane sırayı kaydırır ve bir göstergenin çizgileri iki bölmeye dağılırdı (G-2183).
    const paneIndex = ind.def.display !== 'panel' ? 0 : ind.series[0]?.getPane().paneIndex() ?? chart.panes().length;
    const s = chart.addSeries(isHist ? HistogramSeries : LineSeries, {
      color: look.color, lineWidth: look.lineWidth, // ayar penceresinden ya da varsayılan (G-104)
      ...(isHist ? {} : {
        lineStyle: dots ? 0 : Number(look.lineStyle), lineVisible: !dots, pointMarkersVisible: dots,
        ...(dots ? { pointMarkersRadius: look.lineWidth } : {}),
      }),
      // Haftalık/aylık değer dönem boyunca sabit: basamaklı çizgi (08.12).
      ...(steps ? { lineType: LineType.WithSteps } : {}),
      priceFormat: { type: 'custom', formatter: (p) => valueText(ind.def, p) },
      priceLineVisible: lastLines,
      // G-2346: bölgenin sınırı çizgi değildir; uzaktaki bölge mumları ezmesin diye ölçeğe de katılmaz.
      ...(zones ? { lineVisible: false, pointMarkersVisible: false, lastValueVisible: false, priceLineVisible: false,
        crosshairMarkerVisible: false, autoscaleInfoProvider: () => null } : {}),
    }, paneIndex);
    ind.series.push(s);
    ind.drawn.set(col, { series: s, look, single: isHist || dots || steps });
  });
  const first = ind.series[0];
  if (!first) return;
  for (const level of levelsOf(ind)) {
    first.createPriceLine({ price: level, color: '#787b86', lineWidth: 1, lineStyle: 2, axisLabelVisible: true });
  }
  fillIndicator(ind);
}

/** Kurulu serilere `ind.data` noktalarını, dolguyu ve bölgeleri koyar; tekrar oynatmada her mumda çalışır (G-2351). */
function fillIndicator(ind) {
  const first = ind.series[0];
  if (!first) return;
  const closes = closesNow();
  const levels = levelsOf(ind);
  const { drawn } = ind;
  for (const [col, { series, look, single }] of drawn) {
    series.setData(coloredPoints(ind.data, col, look, closes, levels, single));
    if (look.mode) ind.colors[col] = rowColors(ind.data, col, look, closes, levels);
  }
  ind.layers.forEach(([host, fill]) => host.detachPrimitive(fill));
  ind.layers = [];
  const attach = (host, fill) => {
    host.attachPrimitive(fill);
    ind.layers.push([host, fill]);
  };

  const pair = ind.fill === false ? null : fillPair(ind.name);
  if (pair) {
    const [top, bottom] = pair;
    const colorOf = (col) => lineLook(ind.def, ind.style, col, ind.def.outputs.indexOf(col)).color;
    const middle = ind.def.outputs.find((col) => col === 'mid' || col === 'orta');
    const points = ind.data.filter((row) => Number.isFinite(row[top]) && Number.isFinite(row[bottom]))
      .map((row) => ({ time: row.time, top: row[top], bottom: row[bottom] }));
    const host = drawn.get(top)?.series ?? first;
    attach(host, bandFill(chart, host, points, withAlpha(colorOf(middle ?? top), 0.1),
      withAlpha(colorOf(middle ?? bottom), 0.1)));
  }
  for (const [top, bottom] of zonePairs(ind.name) ?? []) {
    const edge = drawn.get(top);
    if (edge && drawn.get(bottom)) attach(edge.series, zoneFill(chart, edge.series, zoneBoxes(ind.data, top, bottom), edge.look.color));
  }
  const line = ind.shade ? shadeLine(ind.def) : null;
  if (line) { // G-2342
    const host = drawn.get(line)?.series ?? first;
    attach(host, bandFill(chart, host, shadePoints(ind.data, line, closes, signalSides(ind)),
      withAlpha(UP_COLOR, 0.16), withAlpha(DOWN_COLOR, 0.16)));
  }
}

/** G-2351: tekrar oynatmada göstergenin yalnız görünen mumlara kadar olan kısmı. */
const upToNow = (ind) => (state.allBars ? ind.full.slice(0, state.bars.length) : ind.full);

/** G-2351: mumlar kısaldı ya da uzadı; değerler yeniden istenmez. */
export function redrawIndicators() {
  for (const ind of state.indicators) {
    if (!ind.data) continue;
    ind.data = upToNow(ind);
    fillIndicator(ind);
  }
  drawSignals();
  renderIndicatorLegend(state.bars.length - 1);
}

let updateRun = 0; // yeni bir çizim başlayınca eskisi, beklediği cevap gelse de çizmez (ör. veri inerken gizlenen gösterge)

/** Eski mumların göstergelerini grafikten kaldırır; verileri yeni mumlarla yeniden istenir (G-1490). */
export function clearIndicators() {
  updateRun += 1; // süren çizim eski mumlara aittir
  for (const ind of state.indicators) {
    ind.series.forEach((s) => { try { chart.removeSeries(s); } catch (e) {} });
    ind.series = [];
    ind.data = null;
  }
  drawSignals(); // eski sembolün işaretleri yeni mumlarda durmasın
}

export async function updateIndicators() {
  const run = ++updateRun;
  const { totalPanes } = paneLayout(state.indicators);
  const grafik = $('grafik');
  if (grafik) grafik.dataset.bolmeSayisi = totalPanes.toString();

  for (const ind of state.indicators) {
    ind.series.forEach((s) => { try { chart.removeSeries(s); } catch (e) {} });
    ind.series = [];
    ind.colors = {};
    if (ind.hidden) continue; // G-1436

    try {
      if (!ind.data) { // sembol, zaman dilimi ya da para birimi değişince clearIndicators boşaltır
        const result = await fetchIndicatorData(ind.name, state.symbol, state.timeframe, ind.params, ind.source,
          state.currency, ind.priceSource);
        if (run !== updateRun) return;
        // Kendi göstergelerinde (06.12) çıktı adları ancak kod çalışınca bilinir: cevaptan alınır.
        if (Array.isArray(result.outputs)) ind.def.outputs = result.outputs;
        if (result.note) setStatus(`${ind.def.title}: ${result.note}`); // G-1500: geçmiş üyeler bilinmiyor
        ind.full = alignToBars(result.series, state.candles.map((bar) => bar.time));
        // Haftalık ya da aylık olayın değeri bütün döneme yazılır: olay dönemin ilk mumunda bir kez görünür.
        // Renko'da önce tuğlalara dağıtılır: dönemin ilk mumu tuğla çıkarmamış olabilir.
        const isEvent = ind.def.display === 'isaret';
        const oncePer = isEvent && isHigherTimeframe(ind.source, state.timeframe);
        if (state.brick) ind.full = onBricks(ind.full, state.allBars ?? state.bars, isEvent && !oncePer);
        if (oncePer) ind.full = oncePerPeriod(ind.full, ind.source);
        // Ör. dövizde işlem hacmi yoktur: hacim göstergesinin bölmesi boş kalır, nedeni yazılır (G-1496).
        ind.empty = !ind.full.some((row) => ind.def.outputs.some((col) => Number.isFinite(row[col])));
      }

      ind.data = upToNow(ind); // gizliyken tekrar oynatma ilerlemiş olabilir
      drawIndicator(ind);
    } catch (error) {
      if (run !== updateRun) return;
      console.error(`Gösterge hatası (${ind.name}):`, error);
      setStatus(ind.def.custom || BREADTH_INDICATORS.has(ind.name) ? `${ind.def.title}: ${error.message}` : `${ind.def.title} verisi alınamadı.`, true);
    }
    renderIndicatorLegend(state.bars.length - 1);
  }
  drawSignals();
  // Çok panelde fiyat grafiği ezilmesin: 6 panelde bile yüksekliğin ~%40'ı onundur (G-1436).
  chart.panes()[0]?.setStretchFactor(Math.max(2, 0.7 * (totalPanes - 1)));
  renderIndicatorLegend(state.bars.length - 1); // gösterge kalmadıysa da liste boşalsın
  watchPanes();
}

function setupIndicatorMenu() {
  const menu = $('gosterge-menusu');
  const btn = $('gostergeler');
  if (!menu || !btn) return;

  const close = () => { menu.style.display = 'none'; };
  const open = () => {
    menu.style.setProperty('--gm-ust', `${Math.round(btn.getBoundingClientRect().bottom) + 4}px`);
    menu.style.display = 'block';
    const search = $('gosterge-ara');
    if (search) {
      search.value = '';
      filterIndicatorMenu('');
      search.focus();
    }
  };
  btn.onclick = (e) => {
    e.stopPropagation();
    if (menu.style.display === 'block') close(); else open();
  };

  renderIndicatorMenu();

  window.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });
  document.addEventListener('click', (e) => {
    if (!e.target.closest('#gosterge-menusu') && !e.target.closest('#gostergeler')) close();
  });
}

let openCustomEditor = null; // custom-indicators.js verir (06.12)

/** Menüdeki "Kendin yap" düğmesinin açacağı editör. */
export function setCustomEditorOpener(open) {
  openCustomEditor = open;
}

// 08.12: menü gruplu; "Kendin yap" en üstte, altında arama kutusu. Yeni gösterge buraya da eklenir.
// 11.12 (G-200): ikinci paket gruplara dağıtıldı; pivot için "Destek ve direnç" grubu. G-230: üçüncü paket.
export const INDICATOR_GROUPS = [
  ['Hareketli ortalamalar', ['sma', 'ema', 'wma', 'hma', 'dema', 'tema', 'vwma', 'kama', 'alma', 'zlema', 'mcginley',
    't3', 'mavilim', 'smma', 'alligator', 'zarf', 'ema_serit', // G-600: topluluk göstergeleri
    'vidya', 'mama']], // G-1691
  ['Trend', ['supertrend', 'psar', 'adx', 'aroon', 'ichimoku', 'chandelier', 'linreg', 'vortex', 'chop', 'ott', 'hott', 'lott',
    'atr_stop', 'trend_sablonu', 'r_kare', 'chande_kroll', 'heikin_ashi', 'halftrend',
    'super_smoother', 'alphatrend', 'pmax', 'tott', 'sott', 'trend_magic', 'ssl', 'range_filter', 'gauss_kanali', 'coral']], // G-1581, G-2349
  ['Momentum', ['rsi', 'stoch_rsi', 'macd', 'stochastic', 'williams_r', 'cci', 'roc', 'momentum', 'awesome', 'zscore',
    'ppo', 'trix', 'ultimate', 'coppock', 'fisher', 'elder', 'crsi', 'goreli_guc', 'sektor_rsi_fark', 'sektor_getiri_fark', // G-630
    'rvi', 'macd_dema', 'stc', 'tsi', 'kst', 'cmo', 'wavetrend', 'verimlilik',
    'clenow', 'momentum_12_1', 'qqe', 'laguerre_rsi', 'dpo', 'bop', 'sharpe_kayan', 'mevsimsellik',
    'rsi_uyumsuzluk', 'macd_uyumsuzluk', 'kdj', 'elder_impulse', 'ortalama_uzaklik', 'takvim',
    'ters_fisher_rsi', 'rmi', 'waddah']], // G-1690, G-1691, G-2349
  // G-1580: mumların birbirine göre yeri
  ['Fiyat yapısı', ['ibs', 'piyasa_yapisi', 'deger_boslugu', 'td_sayim', 'ayi_mum',
    'emir_blogu', 'likidite_avi', 'bosluk', 'dar_mum', 'seri']], // G-1690
  // G-1500, G-1502: tek sembolün fiyatında olmayan bilgi
  ['Piyasanın geneli', ['genislik', 'yukselen_dusen', 'mcclellan', 'yeni_zirve_dip', 'endeks_beta', 'endeks_korelasyon',
    'vix', 'getiri_egrisi', 'vix_vade', 'move_endeksi', 'kredi_istahi', 'bakir_altin', 'dolar_endeksi']], // G-1692
  ['Hacim', ['obv', 'mfi', 'cmf', 'vwap', 'vwap_gun', 'vwap_zirve_dip', 'ad', 'chaikin_osc', 'force', 'goreli_hacim', 'eom', 'pvt', 'klinger',
    'pvo', 'hacim_orani', 'nvi', 'pvi', 'vwap_bant', 'islem_tutari']],
  ['Oynaklık ve kanallar', ['bollinger', 'keltner', 'donchian', 'atr', 'stddev', 'bollinger_b', 'bollinger_width',
    'squeeze', 'hv', 'ulcer', 'atr_yuzde', 'yang_zhang', 'mass', 'dusus', 'wvf', 'oynaklik_yuzdelik']],
  ['Destek ve direnç', ['pivot', 'fraktal', 'onceki_donem', 'hacim_seviyeleri', 'fibonacci', 'camarilla', 'cpr']],
  ['Topluluk göstergeleri', ['most', 'boga_mum', 'ekosistem', 'endeks_fark', 'trend_cizgisi', 'trend_kirilimi', // G-601
    'oto_trend', 'oto_trend_kirilimi', 'pozitif_uyumsuzluk', // 12.12 (G-602)
    'puan_sistemi', 'oscp', 'stoch_yavas', 'smi', 'pmo']], // G-603
  // 11.12: dış seriler (o gün bilinen değer; enflasyon yayın gününden itibaren)
  ['Faiz ve enflasyon', ['faiz_try', 'faiz_usd', 'faiz_eur', 'enflasyon_tr', 'enflasyon_us', 'enflasyon_de',
    'enflasyon_uk', 'reel_try', 'reel_usd', 'reel_eur']],
  // G-1473: günlük resmî seriler (günün değeri ertesi mumda)
  ['Tahvil getirisi ve petrol', ['getiri_usd_2', 'getiri_usd_10', 'getiri_usd_30', 'getiri_eur_2', 'getiri_eur_10',
    'getiri_eur_30', 'getiri_de_2', 'getiri_de_10', 'getiri_de_30',
    'getiri_jp_2', 'getiri_jp_10', 'getiri_jp_30', 'petrol_wti', 'petrol_brent']],
  // G-285: finansal oranlar (her güne o gün açıklanmış dönemlerden; hisselerde)
  ['Finansal oranlar', ['fk', 'pddd', 'fd_favok', 'net_marj', 'favok_marj', 'roe', 'borc_ozk', 'satis_buyume',
    'kar_buyume', 'roa', 'brut_marj', 'brut_varlik', 'fcf_verim', 'peg', 'cari_oran', 'piotroski', 'altman_z']],
  // G-352: makro seriler (yayın gününden itibaren; büyüme çeyreklik GSYH'nin yıllık değişimi, güven 100 = ortalama)
  ['Makro', ['issizlik_tr', 'issizlik_us', 'issizlik_de', 'issizlik_uk', 'buyume_tr', 'buyume_us', 'buyume_de',
    'buyume_uk', 'is_guveni_tr', 'is_guveni_us', 'is_guveni_de', 'is_guveni_uk', 'tuketici_guveni_tr',
    'tuketici_guveni_us', 'tuketici_guveni_de', 'tuketici_guveni_uk']],
];
// Arama: harf büyüklüğü ve Türkçe harfler fark etmez ("süper" → supertrend, "Hareketli" → hareketli).
const FOLD = { ç: 'c', ğ: 'g', ı: 'i', i̇: 'i', ö: 'o', ş: 's', ü: 'u', â: 'a', î: 'i', û: 'u' };
export function foldText(text) {
  return String(text ?? '').toLocaleLowerCase('tr').replace(/[çğıöşüâîû]/g, (ch) => FOLD[ch] ?? ch);
}

const PAIRS_TITLE = 'Hazır ikililer'; // G-2356
let refreshIndicatorWindow = () => {};

/** Menüyü süzer: eşleşen gösterge düğmeleri kalır, boş kalan grup başlığı gizlenir. Döner: görünen ilk düğme. */
function filterIndicatorMenu(query) {
  const menu = $('gosterge-menusu');
  const needle = foldText(query).trim();
  let first = null;
  for (const button of menu.querySelectorAll('button[data-gosterge], button[data-ikili]')) {
    const show = needle === '' || button.dataset.arama.includes(needle);
    button.hidden = !show;
    if (show && !first) first = button;
  }
  refreshIndicatorWindow();
  const empty = menu.querySelector('.menu-bos');
  if (empty) empty.hidden = first !== null;
  return first;
}

function renderIndicatorMenu() {
  const menu = $('gosterge-menusu');
  const item = (text, onClick, className = '') => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = className;
    b.textContent = text;
    b.title = text; // dar sütunda "…" ile kısalan ad
    b.onclick = () => {
      menu.style.display = 'none';
      onClick();
    };
    return b;
  };
  const entry = (def, groupTitle, prefix = '') => {
    const b = item(`${prefix}${def.title}`, () => addIndicator(def.name));
    b.dataset.gosterge = def.name;
    // Arama başlık, kod adı, çıktı adları ve grup adında ("hacim" → OBV, MFI, CMF, VWMA) geçer.
    b.dataset.arama = foldText(`${def.title} ${def.name} ${(def.outputs || []).join(' ')} ${groupTitle}`);
    return b;
  };
  const write = item('✎ Kendin yap…', () => openCustomEditor?.(), 'menu-ozel');
  write.id = 'gosterge-yaz';
  write.title = 'Kendi göstergeni Python ile yaz';

  const search = document.createElement('input');
  search.type = 'search';
  search.id = 'gosterge-ara';
  search.className = 'menu-arama';
  search.placeholder = 'Gösterge ara…';
  search.autocomplete = 'off';
  search.setAttribute('aria-label', 'Gösterge ara');
  search.addEventListener('input', () => filterIndicatorMenu(search.value));
  search.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      const first = filterIndicatorMenu(search.value);
      if (first) first.click();
    } else if (e.key === 'Escape') {
      menu.style.display = 'none';
      $('gostergeler')?.focus();
    }
    e.stopPropagation(); // harfler grafiğin kısayollarına gitmesin
  });

  const defs = Array.from(state.indicatorDefs.values());
  const byName = new Map(defs.filter((def) => !def.custom).map((def) => [def.name, def]));
  const sections = [];
  const custom = defs.filter((def) => def.custom);
  if (custom.length) sections.push({ title: 'Kendi göstergelerim', buttons: custom.map((def) => entry(def, 'kendi', '★ ')) });
  const placed = new Set();
  for (const [title, names] of INDICATOR_GROUPS) {
    const buttons = names.filter((name) => byName.has(name)).map((name) => { placed.add(name); return entry(byName.get(name), title); });
    if (buttons.length) sections.push({ title, buttons });
  }
  const rest = defs.filter((def) => !def.custom && !placed.has(def.name)).map((def) => entry(def, 'Diğer'));
  if (rest.length) sections.push({ title: 'Diğer', buttons: rest });

  const pairs = INDICATOR_PAIRS.filter(([, , items]) => items.every(([name]) => byName.has(name)));
  if (pairs.length) {
    sections.push({
      title: PAIRS_TITLE,
      buttons: pairs.map(([title, purpose, items]) => {
        const b = item(title, () => addPair(title, items));
        b.dataset.ikili = title;
        b.title = purpose;
        b.dataset.arama = foldText([title, purpose, PAIRS_TITLE, ...items.map(([name]) => byName.get(name).title)].join(' '));
        return b;
      }),
    });
  }

  const empty = document.createElement('div');
  empty.className = 'menu-bos';
  empty.textContent = 'Gösterge bulunamadı.';
  empty.hidden = true;

  refreshIndicatorWindow = buildIndicatorWindow(menu, { search, write, sections, empty });
  refreshIndicatorWindow();
}

/** Gösterge tanımlarını yeniden okur (kendi göstergesi kaydedilince ya da silinince, 06.12).
 * `synced`: değişiklik hesaptan geldi; kodu kalkan gösterge grafikten iner ama seçimde kalır (onay bekliyor olabilir). */
export async function reloadIndicatorDefs({ synced = false } = {}) {
  const list = await fetchIndicators().catch(() => null);
  if (!Array.isArray(list)) return;
  state.indicatorDefs = new Map(list.map((d) => [d.name, chartDef(d)]));
  for (const ind of [...state.indicators]) {
    if (!ind.def?.custom) continue;
    const def = state.indicatorDefs.get(ind.name);
    if (def) {
      ind.def = def;
      ind.params = validateParams(def, ind.params).params || defaultParams(def);
      ind.data = null; // kod değişmiş olabilir
    } else if (synced) {
      ind.series.forEach((s) => { try { chart.removeSeries(s); } catch (e) {} });
      state.indicators = state.indicators.filter((other) => other !== ind);
      absent.push(selectionOf(ind));
    } else {
      removeIndicator(ind.id); // silindi
    }
  }
  addSaved(absent.splice(0));
  renderIndicatorMenu();
  document.dispatchEvent(new Event('vela:gosterge-listesi')); // rule-form.js: koşul listeleri yenilenir (G-1641)
  await updateIndicators();
}

// --- Gösterge ayarları penceresi (G-104) ---------------------------------------

let settingsTarget = null;

function settingsRow(labelText, ...controls) {
  const row = document.createElement('label');
  row.className = 'ayar-satiri';
  row.append(span('', labelText), ...controls);
  return row;
}

/** 08.12 çoklu zaman dilimi: göstergenin hesaplandığı mumlar (grafikle aynı, haftalık, aylık). */
function sourceRow(def, source) {
  if (def.custom) return []; // kendi göstergelerinde henüz yok
  const select = document.createElement('select');
  select.id = 'gosterge-ayar-kaynak';
  select.append(...SOURCE_TIMEFRAMES.map((item) => new Option(item.label, item.code)));
  select.value = source || '';
  select.title = 'Haftalık/aylık değer, hafta (ay) bittikten sonraki ilk günden itibaren gösterilir. '
    + 'Grafik o zaman diliminden büyük ya da eşitse grafiğin kendi mumları kullanılır.';
  return [settingsRow('Zaman dilimi', select)];
}

const select = (options, value, data = {}) => {
  const box = document.createElement('select');
  box.append(...options.map(([code, label]) => new Option(label, code)));
  box.value = value;
  Object.assign(box.dataset, data);
  return box;
};

const colorInput = (value, data, label) => {
  const input = document.createElement('input');
  input.type = 'color';
  input.value = value;
  Object.assign(input.dataset, data);
  input.setAttribute('aria-label', label);
  return input;
};

/** G-1437: kapanışa bakan göstergelerde fiyat kaynağı. */
function priceSourceRow(def, priceSource) {
  if (!def.price_source) return [];
  const box = select(PRICE_SOURCES, priceSource || '');
  box.id = 'gosterge-ayar-fiyat';
  return [settingsRow('Fiyat kaynağı', box)];
}

/** Bir çizginin görünüm satırları: göster, renk, kalınlık, çizgi türü; altında renk kuralı ve iki rengi (G-1435). */
function lookRows(def, style, col, i) {
  const look = lineLook(def, style, col, i);
  const name = outputLabel(col, def.name);
  const isHist = isHistogram(col);
  const isEvent = def.display === 'isaret'; // yalnız göster / gizle
  const row = document.createElement('div');
  row.className = 'gorunum-satiri';
  const title = document.createElement('label');
  const shown = document.createElement('input');
  shown.type = 'checkbox';
  shown.checked = !look.hidden;
  shown.dataset.gorunur = col;
  title.append(shown, span('', name));
  const own = colorInput(look.color, { renk: col }, `${name} rengi`);
  row.append(title);
  if (isEvent) return [row];
  row.append(own);
  if (!isHist) {
    const width = select(LINE_WIDTHS.map((w) => [String(w), `${String(w).replace('.', ',')} px`]), String(look.lineWidth),
      { kalinlik: col });
    width.setAttribute('aria-label', `${name} kalınlığı`);
    const line = select(LINE_STYLES, look.lineStyle, { cizgi: col });
    line.setAttribute('aria-label', `${name} çizgi türü`);
    row.append(width, line);
  }
  const rule = document.createElement('div');
  rule.className = 'gorunum-satiri renk-kurali';
  const mode = select(colorModes(def, col, (other) => outputLabel(other, def.name)), look.mode, { kural: col });
  mode.setAttribute('aria-label', `${name} renk kuralı`);
  const up = colorInput(look.up, { yukari: col }, `${name} yükseliş rengi`);
  const down = colorInput(look.down, { asagi: col }, `${name} düşüş rengi`);
  const sync = () => {
    up.hidden = down.hidden = mode.value === '';
    own.style.visibility = usesOwnColor(mode.value) ? '' : 'hidden'; // yeri kalır, satır kaymaz
  };
  mode.addEventListener('change', sync);
  sync();
  rule.append(span('', 'Renk kuralı'), mode, up, down);
  return [row, rule];
}

/** Formdaki görünüm seçimleri: `{çıktı: stil}`. */
function readLooks(def, form) {
  const value = (key, col) => form.querySelector(`[data-${key}="${CSS.escape(col)}"]`)?.value;
  return Object.fromEntries(def.outputs.map((col, i) => [col, compactLook(def, {
    color: value('renk', col), lineWidth: Number(value('kalinlik', col) ?? 0) || undefined, lineStyle: value('cizgi', col),
    mode: value('kural', col), up: value('yukari', col), down: value('asagi', col),
    hidden: !form.querySelector(`[data-gorunur="${CSS.escape(col)}"]`).checked,
  }, col, i)]));
}

/** Seviyeler ve bant dolgusu (sadece ilgili göstergede). */
function extraRows(def, extras) {
  const rows = [];
  if (def.display === 'panel') {
    const levels = document.createElement('input');
    levels.type = 'text';
    levels.id = 'gosterge-ayar-seviyeler';
    levels.value = levelsText(extras.levels ?? def.levels);
    levels.title = 'Yatay çizgiler; sayıları noktalı virgülle ayır. Boş bırakırsan çizilmez.';
    rows.push(settingsRow('Seviyeler', levels));
  }
  if (fillPair(def.name)) {
    const fill = document.createElement('input');
    fill.type = 'checkbox';
    fill.id = 'gosterge-ayar-dolgu';
    fill.checked = extras.fill !== false;
    rows.push(settingsRow('Çizgilerin arasını boya', fill));
  }
  const check = (id, label, checked, hint) => {
    const box = document.createElement('input');
    box.type = 'checkbox';
    box.id = id;
    box.checked = checked;
    const row = settingsRow(label, box);
    row.title = hint;
    rows.push(row);
  };
  if (shadeLine(def)) check('gosterge-ayar-alan', 'Fiyatla arasını boya', extras.shade === true, 'Yön yukarıyken yeşil, aşağıyken kırmızı');
  if (signalRule(def.name)) {
    check('gosterge-ayar-alsat', 'AL / SAT işaretleri', extras.signals === true,
      'Yön döndüğü mumun kapanışında çıkar, sonra yeri değişmez. Kapanmamış mumun işareti soluktur.');
    check('gosterge-ayar-serit', 'AL / SAT şeridi', extras.strip === true,
      'Hacmin üstünde tek satır: yön AL iken yeşil, SAT iken kırmızı. Mumların üstünde işaret olmaz.');
  }
  return rows;
}

function fillIndicatorSettings(def, params, extras = {}) {
  const paramBox = $('gosterge-ayar-parametreler');
  const specs = Object.entries(def.params || {});
  const paramTitle = document.createElement('legend');
  paramTitle.textContent = 'Parametreler';
  paramBox.replaceChildren(paramTitle, ...sourceRow(def, extras.source), ...priceSourceRow(def, extras.priceSource), ...specs.map(([key, spec]) => {
    const input = document.createElement('input');
    input.dataset.param = key;
    if (isDateParam(spec)) {
      input.type = 'date';
      input.value = dateInputValue(params?.[key]);
      return settingsRow('Başlangıç günü', input);
    }
    input.type = 'number';
    if (spec.min !== undefined) input.min = String(spec.min);
    if (spec.max !== undefined) input.max = String(spec.max);
    input.step = spec.step !== undefined ? String(spec.step) : 'any';
    input.value = String(params?.[key] ?? spec.default);
    return settingsRow(paramLabel(key, def.name), input);
  }));
  paramBox.hidden = paramBox.children.length === 1;

  const styleTitle = document.createElement('legend');
  styleTitle.textContent = 'Görünüm';
  $('gosterge-ayar-stil').replaceChildren(styleTitle, ...def.outputs.flatMap((col, i) => lookRows(def, extras.style, col, i)),
    ...extraRows(def, extras));
  $('gosterge-ayar-hata').textContent = '';
}

function openIndicatorSettings(ind) {
  settingsTarget = ind;
  $('gosterge-ayar-baslik').textContent = ind.def.title || ind.name;
  fillIndicatorSettings(ind.def, ind.params, ind);
  $('gosterge-ayar-kaydet').checked = readPreset(ind.name) !== null;
  $('gosterge-ayarlari').showModal();
  $('gosterge-ayarlari').querySelector('input')?.focus();
}

async function applyIndicatorSettings() {
  const ind = settingsTarget;
  const form = $('gosterge-ayar-formu');
  if (!ind || !state.indicators.includes(ind)) {
    $('gosterge-ayarlari').close();
    return;
  }
  const values = Object.fromEntries([...form.querySelectorAll('[data-param]')].map((i) => [i.dataset.param, i.value]));
  const { params, errors } = validateParams(ind.def, values);
  if (errors.length) {
    $('gosterge-ayar-hata').textContent = errors.join(' ');
    return;
  }
  const key = JSON.stringify(params);
  const source = $('gosterge-ayar-kaynak')?.value || '';
  const priceSource = $('gosterge-ayar-fiyat')?.value || '';
  const levels = parseLevels($('gosterge-ayar-seviyeler')?.value);
  if (levels === null) {
    $('gosterge-ayar-hata').textContent = 'Seviyeler sayı olmalı; en çok 8 seviyeyi noktalı virgülle ayır.';
    return;
  }
  if (state.indicators.some((other) => other !== ind && sameIndicator(other, ind.name, params, source, priceSource))) {
    $('gosterge-ayar-hata').textContent = 'Bu ayarlarla aynı gösterge zaten var.';
    return;
  }
  // Parametre, zaman dilimi ya da fiyat kaynağı değişti: veri yeniden alınır.
  if (JSON.stringify(ind.params) !== key || (ind.source || '') !== source || (ind.priceSource || '') !== priceSource) {
    ind.data = null;
  }
  ind.params = params;
  ind.source = source || undefined;
  ind.priceSource = priceSource || undefined;
  // Gizli açılan kendi göstergesinin çizgileri henüz bilinmez (kod çalışmadı): kayıtlı görünümü korunur.
  ind.style = { ...ind.style, ...readLooks(ind.def, form) };
  const ownLevels = ind.def.display === 'panel' && levelsText(levels) !== levelsText(parseLevels(levelsText(ind.def.levels)));
  ind.levels = ownLevels ? levels : undefined;
  ind.fill = $('gosterge-ayar-dolgu')?.checked === false ? false : undefined;
  ind.shade = $('gosterge-ayar-alan')?.checked || undefined;
  ind.signals = $('gosterge-ayar-alsat')?.checked || undefined;
  ind.strip = $('gosterge-ayar-serit')?.checked || undefined;
  // G-1438: işaretliyse bu gösterge bundan sonra bu ayarlarla eklenir; işaret kalkarsa fabrika ayarına dönülür.
  writePreset(ind.name, $('gosterge-ayar-kaydet').checked ? { params, ...extrasOf(ind) } : null);
  $('gosterge-ayarlari').close();
  saveIndicators();
  await updateIndicators();
}

function setupIndicatorSettings() {
  $('gosterge-ayar-formu').addEventListener('submit', (event) => {
    event.preventDefault();
    applyIndicatorSettings();
  });
  $('gosterge-ayar-iptal').addEventListener('click', () => $('gosterge-ayarlari').close());
  $('gosterge-ayar-varsayilan').addEventListener('click', () => {
    if (settingsTarget) fillIndicatorSettings(settingsTarget.def, defaultParams(settingsTarget.def));
  });
  $('gosterge-ayarlari').addEventListener('close', () => { settingsTarget = null; });
}

// --- Başlangıç ------------------------------------------------------------------

/** Kayıtlı seçimi grafiğe ekler; en çok MAX_PANELS alt panel. */
function addSaved(items) {
  let panelCount = panelIndicatorCount();
  for (const item of items) {
    const def = state.indicatorDefs.get(item?.name);
    if (!def) {
      if (String(item?.name).startsWith('ozel:')) absent.push(item);
      continue;
    }
    if (def.display === 'panel') {
      if (panelCount >= MAX_PANELS) {
        if (def.custom) absent.push(item);
        continue;
      }
      panelCount++;
    }
    // Kayıtlı parametre geçersizse (ör. eski sürümden) varsayılana dönülür.
    const params = validateParams(def, item.params || {}).params || defaultParams(def);
    const ind = {
      id: Math.random().toString(36).slice(2), name: item.name,
      params, ...cleanExtras(def, item), hidden: item.hidden === true, def, data: null, series: [],
    };
    distinctStyle(ind);
    state.indicators.push(ind);
  }
}

function restoreIndicators() {
  try {
    const saved = JSON.parse(localStorage.getItem('vela.gostergeler') ?? 'null');
    if (Array.isArray(saved)) addSaved(saved);
  } catch (e) {}
}

/** Gösterge tanımlarını yükler, menüyü ve ayar penceresini kurar, tarayıcıda saklı seçimi geri getirir. */
export async function setupIndicatorPanel(mainChart) {
  chart = mainChart;
  watchZoom();
  const indicatorList = await fetchIndicators().catch(() => []);
  const indicatorArr = Array.isArray(indicatorList) ? indicatorList : [];
  state.indicatorDefs = new Map(indicatorArr.map((d) => [d.name, chartDef(d)]));
  setupIndicatorMenu();
  setupIndicatorSettings();
  restoreIndicators();
}
