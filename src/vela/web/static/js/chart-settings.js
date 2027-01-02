// Grafik ayarları (G-340, 11.12): sol araç çubuğundaki düğme bir panel açar.
// - Para birimi: kendi parası, TL, USD ya da EUR. Sunucu her mumu kendi gününün kuruyla çevirir (bütün geçmiş).
// - Grafik türü: mum, içi boş mum, çubuk (OHLC), çizgi, alan, Heikin-Ashi, Renko (renko.js).
// - Renkler: yükselen, düşen, arka plan, ızgara. Arka plan ve ızgara boşsa temanın rengi kullanılır (iki temada çalışır).
// Seçimler bu bilgisayarda saklanır (`vela.grafikAyarlari`).

import {
  CandlestickSeries, BarSeries, LineSeries, AreaSeries,
} from '../vendor/lightweight-charts.standalone.production.mjs';
import { $ } from './dom.js';
import { BRICK_SIZES } from './renko.js';

const KEY = 'vela.grafikAyarlari';
export const CURRENCIES = [['', 'Kendi parası'], ['TRY', 'TL'], ['USD', 'USD'], ['EUR', 'EUR']];
export const CHART_TYPES = [
  ['mum', 'Mum'], ['bos-mum', 'İçi boş mum'], ['cubuk', 'Çubuk (OHLC)'], ['cizgi', 'Çizgi'], ['alan', 'Alan'],
  ['heikin', 'Heikin-Ashi'], ['renko', 'Renko'],
];
export const DEFAULTS = Object.freeze({
  currency: '', type: 'mum', brick: 'orta', up: '#26a69a', down: '#ef5350', background: '', grid: '', gridVisible: true, lastLines: false,
});

const HEX = /^#[0-9a-fA-F]{6}$/;

// Temanın o anki rengi (renk kutusu #rrggbb ister). theme.js'i içe aktarmıyoruz: bu dosya Node testinde de yüklenir.
function themeColor(name) {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return HEX.test(value) ? value : '#000000';
}

/** Saklanan ayarlar; bozuk ya da bilinmeyen değer varsayılana döner. */
export function readChartSettings(storage = globalThis.localStorage) {
  let raw = {};
  try { raw = JSON.parse(storage?.getItem(KEY) || '{}') || {}; } catch { raw = {}; }
  const pick = (value, allowed, fallback) => (allowed.some(([code]) => code === value) ? value : fallback);
  const color = (value, fallback) => (typeof value === 'string' && HEX.test(value) ? value : fallback);
  return {
    currency: pick(raw.currency, CURRENCIES, DEFAULTS.currency),
    type: pick(raw.type, CHART_TYPES, DEFAULTS.type),
    brick: pick(raw.brick, BRICK_SIZES, DEFAULTS.brick),
    up: color(raw.up, DEFAULTS.up),
    down: color(raw.down, DEFAULTS.down),
    background: color(raw.background, ''),
    grid: color(raw.grid, ''),
    gridVisible: raw.gridVisible !== false,
    // G-2189: göstergelerin son değerinden geçen yatay çizgi yalnız elle açılınca çizilir. Eski `lastLines` okunmaz:
    // başka bir ayar değişince de true yazılıyordu, kullanıcının seçimi sayılamaz.
    lastLines: raw.lastLinesChosen === true,
  };
}

function writeChartSettings({ lastLines, ...settings }) {
  try { localStorage.setItem(KEY, JSON.stringify({ ...settings, lastLinesChosen: lastLines })); } catch { /* saklama kapalı: bu oturumda geçerli */ }
}

/** Sunucuya gidecek para birimi: sembolün kendi parasıysa, döviz kuruysa ya da tahvil getirisiyse (yüzde) boş. */
export function requestCurrency(settings, info) {
  const wanted = settings.currency;
  if (!wanted || !info) return '';
  if (info.asset_class === 'doviz' || info.asset_class === 'tahvil' || info.currency === wanted) return '';
  return wanted;
}

/** Heikin-Ashi mumları: her mum sadece kendisinden ve önceki HA mumundan hesaplanır (geleceğe bakmaz). */
export function heikinAshi(bars) {
  const out = [];
  let prev = null;
  for (const bar of bars) {
    const close = (bar.open + bar.high + bar.low + bar.close) / 4;
    const open = prev ? (prev.open + prev.close) / 2 : (bar.open + bar.close) / 2;
    const item = {
      time: bar.time, open, close, high: Math.max(bar.high, open, close), low: Math.min(bar.low, open, close),
    };
    out.push(item);
    prev = item;
  }
  return out;
}

/** Ana serinin türü ve seçenekleri (renkler ayarlardan). */
export function seriesSpec(settings) {
  const { up, down } = settings;
  switch (settings.type) {
    case 'bos-mum':
      return { kind: CandlestickSeries, options: { upColor: 'rgba(0,0,0,0)', downColor: down, borderVisible: true,
        borderUpColor: up, borderDownColor: down, wickUpColor: up, wickDownColor: down } };
    case 'cubuk':
      return { kind: BarSeries, options: { upColor: up, downColor: down, openVisible: true, thinBars: false } };
    case 'cizgi':
      return { kind: LineSeries, options: { color: up, lineWidth: 2 } };
    case 'alan':
      return { kind: AreaSeries, options: { lineColor: up, topColor: `${up}66`, bottomColor: `${up}05`, lineWidth: 2 } };
    default: // 'mum', 'heikin' ve 'renko'
      return { kind: CandlestickSeries, options: { upColor: up, downColor: down, borderVisible: false,
        wickUpColor: up, wickDownColor: down } };
  }
}

/** Grafiğe verilecek veri: çizgi ve alanda kapanış, Heikin-Ashi'de HA mumları, diğerlerinde mumlar. */
export function seriesData(settings, bars) {
  if (settings.type === 'cizgi' || settings.type === 'alan') return bars.map((bar) => ({ time: bar.time, value: bar.close }));
  if (settings.type === 'heikin') return heikinAshi(bars);
  return bars;
}

/** Tema seçeneklerinin üstüne arka plan ve ızgara ayarı (boşsa temanınki kalır). */
export function withChartColors(theme, settings) {
  const options = { ...theme, layout: { ...theme.layout }, grid: { vertLines: { ...theme.grid.vertLines },
    horzLines: { ...theme.grid.horzLines } } };
  if (settings.background) options.layout.background = { type: 'solid', color: settings.background };
  if (settings.grid) {
    options.grid.vertLines.color = settings.grid;
    options.grid.horzLines.color = settings.grid;
  }
  options.grid.vertLines.visible = settings.gridVisible;
  options.grid.horzLines.visible = settings.gridVisible;
  return options;
}

/**
 * Paneli kurar. `onChange(settings, what)`: what 'currency' (veri yeniden yüklenir), 'type' (seri yeniden kurulur)
 * ya da 'colors'.
 */
export function setupChartSettings({ onChange }) {
  let settings = readChartSettings();
  const button = $('grafik-ayarlari-dugmesi');
  const panel = $('grafik-ayarlari');
  if (!button || !panel) return { get: () => settings };

  const render = () => {
    for (const el of panel.querySelectorAll('[data-para]')) {
      el.setAttribute('aria-pressed', String(el.dataset.para === settings.currency));
    }
    $('grafik-turu').value = settings.type;
    $('grafik-renk-yukselen').value = settings.up;
    $('grafik-renk-dusen').value = settings.down;
    // 12.12: renk seçilmemişse kutu temanın o anki rengini gösterir (açık temada siyah görünüyordu).
    $('grafik-renk-zemin').value = settings.background || themeColor('--zemin');
    $('grafik-renk-izgara').value = settings.grid || themeColor('--izgara');
    $('grafik-zemin-tema').hidden = !settings.background;
    $('grafik-izgara-tema').hidden = !settings.grid;
    $('grafik-izgara-goster').checked = settings.gridVisible;
    $('grafik-son-deger').checked = settings.lastLines;
    $('grafik-heikin-notu').hidden = settings.type !== 'heikin';
    $('grafik-tugla').hidden = settings.type !== 'renko';
    $('grafik-tugla').value = settings.brick;
  };
  window.addEventListener('vela:tema', () => render());  // boş renk kutuları yeni temanın rengini göstersin

  const update = (patch, what) => {
    settings = { ...settings, ...patch };
    writeChartSettings(settings);
    render();
    onChange(settings, what);
  };

  const close = () => {
    panel.hidden = true;
    button.setAttribute('aria-expanded', 'false');
  };
  button.addEventListener('click', (event) => {
    event.stopPropagation();
    const open = panel.hidden;
    panel.hidden = !open;
    button.setAttribute('aria-expanded', String(open));
  });
  document.addEventListener('pointerdown', (event) => {
    if (!panel.hidden && !panel.contains(event.target) && !button.contains(event.target)) close();
  });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && !panel.hidden) close(); });

  for (const el of panel.querySelectorAll('[data-para]')) {
    el.addEventListener('click', () => update({ currency: el.dataset.para }, 'currency'));
  }
  $('grafik-turu').addEventListener('change', (event) => update({ type: event.target.value }, 'type'));
  $('grafik-tugla').addEventListener('change', (event) => update({ brick: event.target.value }, 'type'));
  $('grafik-renk-yukselen').addEventListener('input', (event) => update({ up: event.target.value }, 'type'));
  $('grafik-renk-dusen').addEventListener('input', (event) => update({ down: event.target.value }, 'type'));
  $('grafik-renk-zemin').addEventListener('input', (event) => update({ background: event.target.value }, 'colors'));
  $('grafik-renk-izgara').addEventListener('input', (event) => update({ grid: event.target.value }, 'colors'));
  $('grafik-zemin-tema').addEventListener('click', () => update({ background: '' }, 'colors'));
  $('grafik-izgara-tema').addEventListener('click', () => update({ grid: '' }, 'colors'));
  $('grafik-izgara-goster').addEventListener('change', (event) => update({ gridVisible: event.target.checked }, 'colors'));
  $('grafik-son-deger').addEventListener('change', (event) => update({ lastLines: event.target.checked }, 'colors'));
  $('grafik-ayar-sifirla').addEventListener('click', () => {
    const before = settings.currency;
    settings = { ...DEFAULTS };
    writeChartSettings(settings);
    render();
    onChange(settings, before !== settings.currency ? 'currency' : 'type');
  });
  render();
  return { get: () => settings };
}
