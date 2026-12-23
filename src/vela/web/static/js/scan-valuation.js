// Tarayıcıda ucuzluk analizi (G-521): bulunan hisselerin F/K, PD/DD, FD/FAVÖK'ü kendi geçmişine ve sektörüne göre.
// Hesap sunucuda (`/api/scan/valuation`, vela.scan.valuation); burada tablo ve açıklamalar.

import { fetchValuation } from './api.js';
import { $, element } from './dom.js';
import { decimal, isoDay } from './format.js';
import { locale } from './i18n.js';

const RATIOS = ['fk', 'pddd', 'fd_favok'];
const ORDER = { ucuz: 0, notr: 1, karisik: 2, pahali: 3, veri_az: 4 };
const EXPENSIVE_FIRST = { pahali: 0, notr: 1, karisik: 2, ucuz: 3, veri_az: 4 };
const MAX_SYMBOLS = 30;
const oneDigit = new Intl.NumberFormat(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });

let symbols = [];
let last = null; // son analiz cevabı (sıralama değişince yeniden çizilir)
let request = 0; // eski taramanın geç gelen cevabı yeni tabloyu ezmesin
let openSymbol = () => {};
let rules = { cheap_percentile: 25, expensive_percentile: 75, cheap_relative: 0.8, expensive_relative: 1.25,
  min_peers: 3 };

function status(text) {
  $('tarama-degerleme-durum').textContent = text;
}

/** Tarama sonuçları değişince çağrılır: analiz düğmesi bulunan sembollerle çalışır, eski tablo gizlenir. */
export function setValuationSymbols(results) {
  symbols = results.map((row) => row.symbol);
  request += 1;
  last = null;
  $('tarama-degerleme-baslat').disabled = symbols.length === 0;
  $('tarama-degerleme').hidden = true;
  status(symbols.length > MAX_SYMBOLS ? `İlk ${MAX_SYMBOLS} sembol analiz edilir.` : '');
}

function signal(value, cheap, expensive) {
  if (value === null || value === undefined) return '';
  if (value <= cheap) return 'ucuz';
  if (value >= expensive) return 'pahali';
  return '';
}

function ratioCells(item) {
  const value = element('td', '', item.value === null ? '–' : oneDigit.format(item.value));
  const history = element('td', signal(item.percentile, rules.cheap_percentile, rules.expensive_percentile));
  if (item.percentile === null) {
    history.textContent = '–';
    history.title = item.value === null ? 'Oran yok' : `Geçmiş yetersiz (${oneDigit.format(item.years)} yıl)`;
    if (item.value !== null && item.since) history.title += `. Enflasyon muhasebesi öncesi dönem sayılmaz (${isoDay(item.since)} sonrası).`;
  } else {
    const pct = Math.round(item.percentile);
    history.textContent = `%${pct}`;
    history.title = `Son ${oneDigit.format(item.years)} yılın %${pct}'i bundan düşük ya da eşit`;
    // G-1202: enflasyon muhasebesi yapan BIST şirketinde eski nominal dönem karşılaştırılmaz
    if (item.since) history.title += `. Enflasyon muhasebesi öncesi dönem sayılmaz (${isoDay(item.since)} sonrası).`;
  }
  const sector = element('td', signal(item.relative, rules.cheap_relative, rules.expensive_relative));
  if (item.relative === null) {
    sector.textContent = item.value === null ? '–' : `– (${item.sector_n})`;
    sector.title = `Sektörde en az ${rules.min_peers} şirket gerekir (${item.sector_n} şirketin oranı var)`;
  } else {
    sector.textContent = `${decimal(item.relative)}×`;
    sector.title = `Sektör ortancası ${oneDigit.format(item.sector_median)} (${item.sector_n} şirket)`;
  }
  return [value, history, sector];
}

// Sıralama ve süzme (Yağız 12.12: pahalılık da ucuzluk kadar görünür olsun).
function arranged(all) {
  const mode = $('tarama-degerleme-sirala').value;
  const order = mode.endsWith('pahali') ? EXPENSIVE_FIRST : ORDER;
  const only = mode.startsWith('sadece-') ? mode.slice('sadece-'.length) : null;
  return all.filter((row) => !only || row.verdict.key === only)
    .sort((a, b) => order[a.verdict.key] - order[b.verdict.key] || a.symbol.localeCompare(b.symbol));
}

function render(data) {
  last = data;
  rules = data.rules ?? rules;
  const rows = arranged(data.rows);
  const body = $('tarama-degerleme-tablosu').querySelector('tbody');
  body.replaceChildren(...rows.map((row) => {
    const tr = element('tr');
    tr.dataset.sembol = row.symbol;
    tr.title = row.name ? `${row.name}: grafiğini aç` : `${row.symbol} grafiğini aç`;
    tr.append(element('td', 'sembol-hucresi', row.symbol), element('td', 'ad-hucresi', row.sector ?? '–'));
    for (const name of RATIOS) tr.append(...ratioCells(row.ratios[name]));
    const verdict = element('td', `sonuc-hucresi ${row.verdict.key}`, row.verdict.label);
    verdict.dataset.sonuc = row.verdict.key;
    verdict.title = `${row.verdict.cheap} ucuz, ${row.verdict.expensive} pahalı işaret (${row.verdict.signals} karşılaştırmadan)`;
    tr.append(verdict);
    tr.addEventListener('click', () => openSymbol(row.symbol));
    return tr;
  }));
  if (!rows.length) {
    const tr = element('tr');
    const cell = element('td', 'soluk-not', data.rows.length ? 'Bu seçime uyan hisse yok.' : 'Analiz edilecek hisse yok.');
    cell.colSpan = 12;
    tr.append(cell);
    body.append(tr);
  }
  $('tarama-degerleme').hidden = false;
  // G-1202: kısa karşılaştırma dönemi ekranda da yazar (ipucuna bakmadan görülsün)
  const since = data.rows.flatMap((row) => Object.values(row.ratios)).map((item) => item.since).find(Boolean);
  let period = $('tarama-degerleme').querySelector('.degerleme-donem');
  if (!period) {
    period = element('p', 'soluk-not degerleme-donem');
    $('tarama-degerleme').append(period);
  }
  period.hidden = !since;
  period.textContent = since
    ? `Enflasyon muhasebesi yapan BIST şirketlerinde "Geçmişi" yalnız ${isoDay(since)} sonrasıyla karşılaştırır (yaklaşık 2,5 yıl); öncesi nominal olduğu için sayılmaz.`
    : '';
  const failed = Object.keys(data.errors ?? {});
  const counts = data.rows.reduce((acc, row) => ({ ...acc, [row.verdict.key]: (acc[row.verdict.key] ?? 0) + 1 }), {});
  const note = failed.length ? ` · analiz edilemeyen: ${failed.join(', ')}` : '';
  status(`${data.rows.length} hisse: ${counts.ucuz ?? 0} ucuz, ${counts.pahali ?? 0} pahalı, ${counts.karisik ?? 0} karışık${note}`);
}

async function run() {
  const button = $('tarama-degerleme-baslat');
  button.disabled = true;
  status('Analiz ediliyor… (sektördeki şirketlerin finansalları da indirilir; ilk seferde birkaç dakika sürebilir)');
  const mine = ++request;
  try {
    const data = await fetchValuation(symbols.slice(0, MAX_SYMBOLS));
    if (mine === request) render(data);
  } catch (error) {
    if (mine === request) status(error.message);
  } finally {
    button.disabled = symbols.length === 0;
  }
}

export function setupValuation({ onOpenSymbol } = {}) {
  openSymbol = onOpenSymbol ?? (() => {});
  $('tarama-degerleme-baslat').addEventListener('click', run);
  $('tarama-degerleme-sirala').addEventListener('change', () => { if (last) render(last); });
}
