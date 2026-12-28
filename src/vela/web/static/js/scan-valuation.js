// Tarayıcıda ucuzluk analizi (G-521; ekran G-1992): bulunan hisselerin F/K, PD/DD, FD/FAVÖK'ü kendi geçmişine ve
// sektörüne göre. Hesap sunucuda (`/api/scan/valuation`, vela.scan.valuation); "Ucuzluk"a ilk basışta istenir.

import { fetchValuation } from './api.js';
import { $, element, messageRow } from './dom.js';
import { ownText } from './event-parts.js';
import { decimal, isoDay, withPercent } from './format.js';
import { locale } from './i18n.js';
import { dot, pressButton } from './panel-parts.js';
import { sortableTable } from './sort-table.js';
import { trackBar } from './track-bar.js';

const RATIOS = ['fk', 'pddd', 'fd_favok'];
const ORDER = { ucuz: 0, notr: 1, karisik: 2, pahali: 3 };
const COLORS = { ucuz: 'var(--yukari)', pahali: 'var(--asagi)', karisik: 'var(--uyari-yazi)' };
const TONES = { ucuz: 'yukari', pahali: 'asagi' };
const FILTERS = [['', 'Hepsi'], ['ucuz', 'Ucuz'], ['pahali', 'Pahalı']];
const MAX_SYMBOLS = 30;
// verisi az hisse sıralamada hep sonda (sortScanResults boş değeri sona koyar)
const verdictOrder = (row) => ORDER[row.verdict.key] ?? null;
const COLUMNS = ['symbol', 'name', ...RATIOS.flatMap((name) => ['value', 'percentile', 'relative'].map((field) => (row) => row.ratios[name][field])), verdictOrder];
const oneDigit = new Intl.NumberFormat(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });

let symbols = [];
let last = null; // son analiz cevabı (süzme ve sıralama değişince yeniden çizilir)
let only = ''; // yalnız ucuzlar ya da pahalılar
let shown = false; // "Ucuzluk" seçili mi
let sorting = null;
let request = 0; // eski taramanın geç gelen cevabı yeni tabloyu ezmesin
let waiting = false; // hesap sürerken "Ucuzluk"a yeniden basmak ikinci hesabı başlatmasın
let openSymbol = () => {};
let rules = { cheap_percentile: 25, expensive_percentile: 75, cheap_relative: 0.8, expensive_relative: 1.25,
  min_peers: 3 };

function status(text) {
  $('tarama-degerleme-durum').textContent = text;
}

/** Tarama sonuçları değişince çağrılır: eski analiz silinir; "Ucuzluk" açıksa yenisi istenir. */
export function setValuationSymbols(results) {
  symbols = results.map((row) => row.symbol);
  request += 1;
  waiting = false;
  last = null;
  only = '';
  sorting.reset();
  $('tarama-degerleme-tablosu').tBodies[0].replaceChildren();
  status('');
  if (!symbols.length) show(false);
  else if (shown) run();
  drawFilter();
}

function show(valuation) {
  shown = valuation;
  $('tarama-teknik').setAttribute('aria-pressed', String(!valuation));
  $('tarama-degerleme-baslat').setAttribute('aria-pressed', String(valuation));
  $('tarama-teknik-sonuc').hidden = valuation;
  $('tarama-degerleme').hidden = !valuation;
  drawFilter();
}

function drawFilter() {
  const box = $('tarama-degerleme-suzgec');
  box.hidden = !shown || !last;
  if (!last) return;
  const count = (key) => last.rows.filter((row) => !key || row.verdict.key === key).length;
  box.replaceChildren(...FILTERS.map(([key, name]) => {
    const button = pressButton(only === key, () => {
      only = key;
      drawFilter();
      render();
      box.querySelector(`[data-sonuc="${key}"]`).focus();
    }, element('span', '', name), element('small', '', String(count(key))));
    button.dataset.sonuc = key;
    return button;
  }));
}

function signal(value, cheap, expensive) {
  if (value === null || value === undefined) return '';
  if (value <= cheap) return 'ucuz';
  if (value >= expensive) return 'pahali';
  return '';
}

function ratioCells(item) {
  const value = element('td', 'sag deger', item.value === null ? '–' : oneDigit.format(item.value));
  const history = element('td', signal(item.percentile, rules.cheap_percentile, rules.expensive_percentile));
  if (item.percentile === null) {
    history.textContent = '–';
    history.title = item.value === null ? 'Oran yok' : `Geçmiş yetersiz (${oneDigit.format(item.years)} yıl)`;
    if (item.value !== null && item.since) history.title += `. Enflasyon muhasebesi öncesi dönem sayılmaz (${isoDay(item.since)} sonrası).`;
  } else {
    const pct = Math.round(item.percentile);
    history.append(trackBar(pct, withPercent(pct), TONES[signal(item.percentile, rules.cheap_percentile, rules.expensive_percentile)]));
    history.title = `Son ${oneDigit.format(item.years)} yılın %${pct}'i bundan düşük ya da eşit`;
    // G-1202: enflasyon muhasebesi yapan BIST şirketinde eski nominal dönem karşılaştırılmaz
    if (item.since) history.title += `. Enflasyon muhasebesi öncesi dönem sayılmaz (${isoDay(item.since)} sonrası).`;
  }
  const sector = element('td', `sag ${signal(item.relative, rules.cheap_relative, rules.expensive_relative)}`);
  if (item.relative === null) {
    sector.textContent = item.value === null ? '–' : `– (${item.sector_n})`;
    sector.title = `Sektörde en az ${rules.min_peers} şirket gerekir (${item.sector_n} şirketin oranı var)`;
  } else {
    sector.textContent = `${decimal(item.relative)}×`;
    sector.title = `Sektör ortancası ${oneDigit.format(item.sector_median)} (${item.sector_n} şirket)`;
  }
  return [value, history, sector];
}

function valuationRow(row) {
  const tr = element('tr');
  tr.dataset.sembol = row.symbol;
  tr.title = `${row.symbol} grafiğini aç`;
  const name = ownText('td', 'ad-hucresi', row.name || '–');
  if (row.sector) name.title = row.sector;
  const verdict = element('td', `sonuc-hucresi ${row.verdict.key}`);
  verdict.append(dot(COLORS[row.verdict.key] ?? 'var(--kenar-koyu)'), element('span', '', row.verdict.label));
  verdict.dataset.sonuc = row.verdict.key;
  verdict.title = `${row.verdict.cheap} ucuz, ${row.verdict.expensive} pahalı işaret (${row.verdict.signals} karşılaştırmadan)`;
  tr.append(ownText('td', 'sembol-hucresi', row.symbol), name, ...RATIOS.flatMap((ratio) => ratioCells(row.ratios[ratio])), verdict);
  tr.addEventListener('click', () => openSymbol(row.symbol));
  return tr;
}

function render() {
  if (!last) return;
  const known = [...last.rows].sort((a, b) => (verdictOrder(a) ?? 9) - (verdictOrder(b) ?? 9) || a.symbol.localeCompare(b.symbol));
  const rows = sorting.sort(known.filter((row) => !only || row.verdict.key === only)).map(valuationRow);
  $('tarama-degerleme-tablosu').tBodies[0].replaceChildren(...(rows.length ? rows
    : [messageRow(last.rows.length ? 'Bu seçime uyan hisse yok.' : 'Analiz edilecek hisse yok.', COLUMNS.length)]));
}

/** G-1202: enflasyon muhasebesi yapan BIST şirketlerinde kısa karşılaştırma dönemi "?" ipucunda da yazar. */
function drawPeriodNote() {
  const since = last.rows.flatMap((row) => Object.values(row.ratios)).map((item) => item.since).find(Boolean);
  const tip = $('tarama-degerleme-ipucu');
  tip.querySelector('.degerleme-donem')?.remove();
  if (since) tip.append(element('span', 'degerleme-donem', `Enflasyon muhasebesi yapan BIST şirketlerinde "10 yıldaki yeri" yalnız ${isoDay(since)} sonrasıyla karşılaştırır (yaklaşık 2,5 yıl); öncesi nominal olduğu için sayılmaz.`));
}

async function run() {
  status('Analiz ediliyor… (sektördeki şirketlerin finansalları da indirilir; ilk seferde birkaç dakika sürebilir)');
  const mine = ++request;
  waiting = true;
  try {
    const data = await fetchValuation(symbols.slice(0, MAX_SYMBOLS));
    if (mine !== request) return;
    last = data;
    rules = data.rules ?? rules;
    render();
    drawFilter();
    drawPeriodNote();
    const failed = Object.keys(data.errors ?? {});
    status([symbols.length > MAX_SYMBOLS && `İlk ${MAX_SYMBOLS} sembol analiz edilir.`,
      failed.length && `Analiz edilemeyen: ${failed.join(', ')}`].filter(Boolean).join(' · '));
  } catch (error) {
    if (mine === request) status(error.message);
  } finally {
    if (mine === request) waiting = false;
  }
}

export function setupValuation({ onOpenSymbol } = {}) {
  openSymbol = onOpenSymbol ?? (() => {});
  sorting = sortableTable($('tarama-degerleme-tablosu'), COLUMNS, { ascending: [0, 1, COLUMNS.length - 1], onChange: render });
  $('tarama-teknik').addEventListener('click', () => show(false));
  $('tarama-degerleme-baslat').addEventListener('click', () => {
    show(true);
    if (!last && !waiting) run();
  });
}
