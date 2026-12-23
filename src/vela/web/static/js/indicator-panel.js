// Grafikteki göstergeler (G-081) ve gösterge ayarları penceresi (G-104). G-110'da app.js'den ayrıldı.
// Göstergeler state.indicators'ta durur; seçim tarayıcıda saklanır (vela.gostergeler).
// 08.12 (Yağız): menü gruplu, en üstte "Kendin yap", altında arama kutusu; ek göstergeler (vela/indicators/extra.py).

import { HistogramSeries, LineSeries, LineType } from '../vendor/lightweight-charts.standalone.production.mjs';
import { formatPrice } from './format.js';
import { fetchIndicators, fetchIndicatorData } from './api.js';
import {
  alignToBars, indicatorLabel, paneLayout, defaultParams, validateParams, outputStyle, paramLabel, outputLabel,
  sourceSuffix, LINE_WIDTHS, STEP_INDICATORS,
} from './indicators.js';
import { SOURCE_TIMEFRAMES, isHigherTimeframe } from './timeframes.js';
import { state } from './state.js';
import { $, span, setStatus } from './dom.js';

let chart = null; // setupIndicatorPanel verir

// --- Göstergeler (G-081) ----------------------------------------------------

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
    row.querySelector('.etiket').textContent = indicatorLabel(ind.def, ind.params)
      + sourceSuffix(ind.source, state.timeframe, isHigherTimeframe);
    // Her çıktının değeri kendi çizgi rengiyle yazılır (G-104).
    const values = [];
    if (ind.data && index >= 0 && index < ind.data.length) {
      const bar = ind.data[index];
      (ind.def?.outputs || []).forEach((col, i) => {
        const v = bar[col];
        const value = span('', Number.isFinite(v) ? formatPrice(v, state.decimals) : '–');
        value.style.color = outputStyle(ind.def, ind.style, col, i).color;
        if (values.length) values.push(document.createTextNode(' '));
        values.push(value);
      });
    }
    row.querySelector('.degerler').replaceChildren(...values);
  }
}

/** Aynı gösterge iki kez eklenmesin: ad, parametreler ve kaynak zaman dilimi (08.12) birlikte. */
// Kaynak grafikten büyük değilse etkisizdir (sunucu grafiğin kendi mumlarını kullanır): karşılaştırmada boş sayılır.
function sameIndicator(ind, name, params, source) {
  const effective = (s) => (isHigherTimeframe(s, state.timeframe) ? s : '');
  return ind.name === name && JSON.stringify(ind.params) === JSON.stringify(params)
    && effective(ind.source) === effective(source);
}

export async function addIndicator(name, params = null) {
  const def = state.indicatorDefs.get(name);
  if (!def) return;
  const currentParams = params || defaultParams(def);

  if (state.indicators.some((i) => sameIndicator(i, name, currentParams, ''))) return;

  const { panelCount } = paneLayout(state.indicators);
  if (def.display === 'panel' && panelCount >= 3) {
    setStatus('En fazla 3 panel bölmesi eklenebilir.', true);
    return;
  }

  const ind = { id: Math.random().toString(36).slice(2), name, params: currentParams, def, data: null, series: [] };
  state.indicators.push(ind);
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

const selectionOf = (i) => ({
  name: i.name, params: i.params, ...(i.style ? { style: i.style } : {}), ...(i.source ? { source: i.source } : {}),
});

function saveIndicators() {
  const data = state.indicators.map(selectionOf);
  localStorage.setItem('vela.gostergeler', JSON.stringify([...data, ...absent]));
}

export async function updateIndicators() {
  const { layout, totalPanes } = paneLayout(state.indicators);
  const grafik = $('grafik');
  if (grafik) grafik.dataset.bolmeSayisi = totalPanes.toString();

  for (const ind of state.indicators) {
    ind.series.forEach((s) => { try { chart.removeSeries(s); } catch (e) {} });
    ind.series = [];
    const paneIndex = layout.get(ind.id) || 0;

    try {
      if (!ind.data || ind.symbol !== state.symbol || ind.timeframe !== state.timeframe
          || ind.currency !== state.currency) {
        const result = await fetchIndicatorData(ind.name, state.symbol, state.timeframe, ind.params, ind.source,
          state.currency);
        // Kendi göstergelerinde (06.12) çıktı adları ancak kod çalışınca bilinir: cevaptan alınır.
        if (Array.isArray(result.outputs)) ind.def.outputs = result.outputs;
        ind.data = alignToBars(result.series, state.bars.map((bar) => bar.time));
        ind.symbol = state.symbol;
        ind.timeframe = state.timeframe;
        ind.currency = state.currency;
      }

      ind.def.outputs.forEach((col, i) => {
        const isHist = col === 'hist' || col === 'histogram';
        const type = isHist ? HistogramSeries : LineSeries;
        const options = {
          ...outputStyle(ind.def, ind.style, col, i), // renk ve kalınlık: ayar penceresinden ya da varsayılan (G-104)
          // Haftalık/aylık değer dönem boyunca sabit: basamaklı çizgi (08.12).
          ...((isHigherTimeframe(ind.source, state.timeframe) || STEP_INDICATORS.has(ind.name)) && !isHist
            ? { lineType: LineType.WithSteps } : {}),
          priceFormat: { type: 'custom', formatter: (p) => formatPrice(p, state.decimals) },
        };
        const s = chart.addSeries(type, options, paneIndex);
        s.setData(ind.data.filter((d) => Number.isFinite(d[col])).map((d) => ({ time: d.time, value: d[col] })));
        ind.series.push(s);
      });

      if (ind.def.levels && ind.def.levels.length > 0) {
        ind.def.levels.forEach((level) => {
          ind.series[0].createPriceLine({
            price: level, color: '#787b86', lineWidth: 1, lineStyle: 2, axisLabelVisible: true,
          });
        });
      }
    } catch (error) {
      console.error(`Gösterge hatası (${ind.name}):`, error);
      setStatus(ind.def.custom ? `${ind.def.title}: ${error.message}` : `${ind.def.title} verisi alınamadı.`, true);
    }
    renderIndicatorLegend(state.bars.length - 1);
  }
  renderIndicatorLegend(state.bars.length - 1); // gösterge kalmadıysa da liste boşalsın
}

function setupIndicatorMenu() {
  const menu = $('gosterge-menusu');
  const btn = $('gostergeler');
  if (!menu || !btn) return;

  const close = () => { menu.style.display = 'none'; };
  const open = () => {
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

// 08.12 (Yağız): menü gruplu; "Kendin yap" en üstte, altında arama kutusu. Yeni gösterge buraya da eklenir.
// 11.12 (G-200): ikinci paket gruplara dağıtıldı; pivot için "Destek ve direnç" grubu. G-230: üçüncü paket.
const GROUPS = [
  ['Hareketli ortalamalar', ['sma', 'ema', 'wma', 'hma', 'dema', 'tema', 'vwma', 'kama', 'alma', 'zlema', 'mcginley',
    't3', 'mavilim']], // G-600: topluluk göstergeleri
  ['Trend', ['supertrend', 'psar', 'adx', 'aroon', 'ichimoku', 'chandelier', 'linreg', 'vortex', 'chop', 'ott', 'hott', 'lott']],
  ['Momentum', ['rsi', 'stoch_rsi', 'macd', 'stochastic', 'williams_r', 'cci', 'roc', 'momentum', 'awesome', 'zscore',
    'ppo', 'trix', 'ultimate', 'coppock', 'fisher', 'elder', 'crsi', 'goreli_guc', 'sektor_rsi_fark', 'sektor_getiri_fark', // G-630
    'rvi', 'macd_dema']],
  ['Hacim', ['obv', 'mfi', 'cmf', 'vwap', 'ad', 'chaikin_osc', 'force']],
  ['Oynaklık ve kanallar', ['bollinger', 'keltner', 'donchian', 'atr', 'stddev', 'bollinger_b', 'bollinger_width',
    'squeeze', 'hv', 'ulcer']],
  ['Destek ve direnç', ['pivot']],
  ['Topluluk göstergeleri', ['most', 'boga_mum', 'ekosistem', 'endeks_fark', 'trend_cizgisi', 'trend_kirilimi', // G-601
    'oto_trend', 'oto_trend_kirilimi', 'pozitif_uyumsuzluk', // 12.12 (G-602)
    'puan_sistemi', 'oscp', 'stoch_yavas', 'smi', 'pmo']], // G-603
  // 11.12: dış seriler (o gün bilinen değer; enflasyon yayın gününden itibaren)
  ['Faiz ve enflasyon', ['faiz_try', 'faiz_usd', 'faiz_eur', 'enflasyon_tr', 'enflasyon_us', 'enflasyon_de',
    'enflasyon_uk', 'reel_try', 'reel_usd', 'reel_eur']],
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

/** Menüyü süzer: eşleşen gösterge düğmeleri kalır, boş kalan grup başlığı gizlenir. Döner: görünen ilk düğme. */
function filterIndicatorMenu(query) {
  const menu = $('gosterge-menusu');
  const needle = foldText(query).trim();
  let first = null;
  for (const button of menu.querySelectorAll('button[data-gosterge]')) {
    const show = needle === '' || button.dataset.arama.includes(needle);
    button.hidden = !show;
    if (show && !first) first = button;
  }
  for (const group of menu.querySelectorAll('.menu-grup')) {
    group.hidden = ![...group.querySelectorAll('button[data-gosterge]')].some((b) => !b.hidden);
  }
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
  const group = (title, buttons) => {
    const box = document.createElement('div');
    box.className = 'menu-grup';
    const heading = document.createElement('div');
    heading.className = 'menu-grup-basligi';
    heading.textContent = title;
    box.append(heading, ...buttons);
    return box;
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
  if (custom.length) sections.push(group('Kendi göstergelerim', custom.map((def) => entry(def, 'kendi', '★ '))));
  const placed = new Set();
  for (const [title, names] of GROUPS) {
    const buttons = names.filter((name) => byName.has(name)).map((name) => { placed.add(name); return entry(byName.get(name), title); });
    if (buttons.length) sections.push(group(title, buttons));
  }
  const rest = defs.filter((def) => !def.custom && !placed.has(def.name)).map((def) => entry(def, 'Diğer'));
  if (rest.length) sections.push(group('Diğer', rest));

  const empty = document.createElement('div');
  empty.className = 'menu-bos';
  empty.textContent = 'Gösterge bulunamadı.';
  empty.hidden = true;

  menu.replaceChildren(write, search, ...sections, empty);
}

/** Gösterge tanımlarını yeniden okur (kendi göstergesi kaydedilince ya da silinince, 06.12).
 * `synced`: değişiklik hesaptan geldi; kodu kalkan gösterge grafikten iner ama seçimde kalır (onay bekliyor olabilir). */
export async function reloadIndicatorDefs({ synced = false } = {}) {
  const list = await fetchIndicators().catch(() => null);
  if (!Array.isArray(list)) return;
  state.indicatorDefs = new Map(list.map((d) => [d.name, d]));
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

function fillIndicatorSettings(def, params, style, source = '') {
  const paramBox = $('gosterge-ayar-parametreler');
  const specs = Object.entries(def.params || {});
  const paramTitle = document.createElement('legend');
  paramTitle.textContent = 'Parametreler';
  paramBox.replaceChildren(paramTitle, ...sourceRow(def, source), ...specs.map(([key, spec]) => {
    const input = document.createElement('input');
    input.type = 'number';
    input.dataset.param = key;
    if (spec.min !== undefined) input.min = String(spec.min);
    if (spec.max !== undefined) input.max = String(spec.max);
    input.step = spec.step !== undefined ? String(spec.step) : 'any';
    input.value = String(params?.[key] ?? spec.default);
    return settingsRow(paramLabel(key, def.name), input);
  }));
  paramBox.hidden = paramBox.children.length === 1;

  const styleTitle = document.createElement('legend');
  styleTitle.textContent = 'Görünüm';
  $('gosterge-ayar-stil').replaceChildren(styleTitle, ...def.outputs.map((col, i) => {
    const current = outputStyle(def, style, col, i);
    const color = document.createElement('input');
    color.type = 'color';
    color.dataset.renk = col;
    color.value = current.color;
    color.setAttribute('aria-label', `${outputLabel(col, def.name)} rengi`);
    if (col === 'hist' || col === 'histogram') return settingsRow(outputLabel(col, def.name), color);
    const width = document.createElement('select');
    width.dataset.kalinlik = col;
    width.setAttribute('aria-label', `${outputLabel(col, def.name)} kalınlığı`);
    width.append(...LINE_WIDTHS.map((w) => new Option(`${String(w).replace('.', ',')} px`, String(w))));
    width.value = String(current.lineWidth);
    return settingsRow(outputLabel(col, def.name), color, width);
  }));
  $('gosterge-ayar-hata').textContent = '';
}

function openIndicatorSettings(ind) {
  settingsTarget = ind;
  $('gosterge-ayar-baslik').textContent = ind.def.title || ind.name;
  fillIndicatorSettings(ind.def, ind.params, ind.style, ind.source);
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
  if (state.indicators.some((other) => other !== ind && sameIndicator(other, ind.name, params, source))) {
    $('gosterge-ayar-hata').textContent = 'Bu ayarlarla aynı gösterge zaten var.';
    return;
  }
  const style = {};
  for (const input of form.querySelectorAll('[data-renk]')) style[input.dataset.renk] = { color: input.value };
  for (const select of form.querySelectorAll('[data-kalinlik]')) style[select.dataset.kalinlik].lineWidth = Number(select.value);
  // Parametre ya da zaman dilimi değişti: veri yeniden alınır.
  if (JSON.stringify(ind.params) !== key || (ind.source || '') !== source) ind.data = null;
  ind.params = params;
  ind.source = source || undefined;
  ind.style = style;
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
    if (settingsTarget) fillIndicatorSettings(settingsTarget.def, defaultParams(settingsTarget.def), null, '');
  });
  $('gosterge-ayarlari').addEventListener('close', () => { settingsTarget = null; });
}

// --- Başlangıç ------------------------------------------------------------------

/** Kayıtlı seçimi grafiğe ekler; en çok üç alt panel. */
function addSaved(items) {
  let panelCount = state.indicators.filter((ind) => ind.def?.display === 'panel').length;
  for (const item of items) {
    const def = state.indicatorDefs.get(item?.name);
    if (!def) {
      if (String(item?.name).startsWith('ozel:')) absent.push(item);
      continue;
    }
    if (def.display === 'panel') {
      if (panelCount >= 3) {
        if (def.custom) absent.push(item);
        continue;
      }
      panelCount++;
    }
    // Kayıtlı parametre geçersizse (ör. eski sürümden) varsayılana dönülür.
    const params = validateParams(def, item.params || {}).params || defaultParams(def);
    state.indicators.push({
      id: Math.random().toString(36).slice(2), name: item.name,
      params, style: item.style && typeof item.style === 'object' ? item.style : undefined,
      source: ['1w', '1mo'].includes(item.source) && !def.custom ? item.source : undefined,
      def, data: null, series: [],
    });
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
  const indicatorList = await fetchIndicators().catch(() => []);
  const indicatorArr = Array.isArray(indicatorList) ? indicatorList : [];
  state.indicatorDefs = new Map(indicatorArr.map((d) => [d.name, d]));
  setupIndicatorMenu();
  setupIndicatorSettings();
  restoreIndicators();
}
