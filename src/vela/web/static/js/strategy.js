// Strateji testi paneli (G-095): Python kodu, "Test et", özet kartları, notlar, metrik tablosu, sermaye eğrileri
// ve işlem listesi. Grafikte al/sat işareti yok (29.11); işlemler "İşlem listesi" sekmesinde.
// Test sabit final sınırına uyar (G-045): varsayılan geliştirme dönemi; final uyarıyla seçilir.
// G-103: Kaydet ve "Kayıtlı stratejilerim" sekmesi (aç, sil).
// G-108: "Toplu test" sekmesi ayrı modülde (strategy-batch.js); buradan sadece bağlanır.

import { expandPanel } from './panel-collapse.js';
import { BEST_TRADES_LABEL, bestTradesNote } from './best-trades.js';
import { createChart, LineSeries } from '../vendor/lightweight-charts.standalone.production.mjs';
import {
  postStrategyTest, fetchStrategyPeriods, fetchSavedStrategies, fetchSavedStrategy, saveStrategy, deleteSavedStrategy,
  fetchFinalLooks, postStrategyToday,
} from './api.js';
import { setupBatchTest, showBatchTab } from './strategy-batch.js';
import { setupStrategyBuilder } from './strategy-builder.js';
import { setupStrategyCompare } from './strategy-compare.js';
import { setupPortfolioTab } from './strategy-portfolio.js';
import { setupFactorTab } from './strategy-factor.js';
import { chanceNote } from './chance-note.js';
import { isMissing, percent, decimal, tone, isoDay } from './format.js';
import { HOURLY_BARS, barLabel, barOf, editorCode, withBar } from './bar-line.js';
import { strategyLabel } from './compare-table.js';
import { $, element, card, statRow, confirmFirst, setBoxStatus, resultNote } from './dom.js';
import { t, locale, languageChoice } from './i18n.js'; // G-160: grafik (tuval) seri adları sayfa çevirisine girmez
import { setupAssumptions, getAssumptions, getBenchmark, getTax, assumptionsLabel } from './assumptions.js';
import { setupRisk, getRisk, riskLabel, riskRow, ordersRow } from './risk.js';
import { formatMoment } from './clock.js';
import { chartTheme, fitCurve, themedChart } from './theme.js';
import { layerReport } from './layer-report.js';
import { downloadText, reportFileName, reportMarkdown, tableParts } from './report-export.js';
import { exitReason, tradesCsv } from './trade-export.js';
import {
  PROFIT_FACTOR_HINT, SORTINO_HINT, WORST_BEST_HINT, WORST_BEST_LABEL, profitFactorText, showMeasureHints, worstBestText,
} from './trade-measures.js';

const CODE_KEY = 'vela.strateji.kod';
const INDENT = '    ';
const STRATEGY_COLOR = '#2962ff';
const BENCHMARK_COLOR = '#8f8f8f';
const PERIOD_NAMES = { gelistirme: 'Geliştirme', final: 'Final' };

// G-1358: ilk açılışta editörde görünen örnek; yorumları sayfanın dilinde, kod her dilde aynı.
const EXAMPLE_NOTES = {
  tr: `# Örnek: hızlı ortalama yavaş ortalamanın üstüne çıkınca al, altına inince sat.
# f: fiyatlar (f.close, f.open, f.high, f.low, f.volume; f.raw_close: düzeltilmemiş kapanış, seviye kuralları için)
# g: göstergeler (g.sma(20), g.ema(50) …)
# Haftalık/aylık: g.haftalik.sma(20), f.aylik.close … (en son biten haftanın/ayın değeri)
#   Değer her güne yazılır: .shift(5) 5 hafta değil 5 gün geri gider; haftalık ortalama için g.haftalik.sma(20) yaz.
# p: parametreler (aşağıdaki sözlükten: p.hizli, p.yavas)
# Fonksiyon (giriş, çıkış) döndürür: ikisi de her gün için True ya da False.

`,
  en: `# Example: buy when the fast average crosses above the slow one, sell when it drops below.
# f: prices (f.close, f.open, f.high, f.low, f.volume; f.raw_close: unadjusted close, for price-level rules)
# g: indicators (g.sma(20), g.ema(50) …)
# Weekly/monthly: g.haftalik.sma(20), f.aylik.close … (value of the last finished week/month)
#   The value is written to every day: .shift(5) goes back 5 days, not 5 weeks; for a weekly average write g.haftalik.sma(20).
# p: parameters (from the dictionary below: p.hizli = fast, p.yavas = slow)
# The function returns (entry, exit): both are True or False for every day.

`,
  de: `# Beispiel: kaufen, wenn der schnelle Durchschnitt den langsamen nach oben kreuzt, verkaufen, wenn er darunter fällt.
# f: Kurse (f.close, f.open, f.high, f.low, f.volume; f.raw_close: unbereinigter Schlusskurs, für Regeln mit Kursmarken)
# g: Indikatoren (g.sma(20), g.ema(50) …)
# Wöchentlich/monatlich: g.haftalik.sma(20), f.aylik.close … (Wert der letzten abgeschlossenen Woche/des Monats)
#   Der Wert steht an jedem Tag: .shift(5) geht 5 Tage zurück, nicht 5 Wochen; für einen Wochenschnitt g.haftalik.sma(20).
# p: Parameter (aus dem Wörterbuch unten: p.hizli = schnell, p.yavas = langsam)
# Die Funktion gibt (Einstieg, Ausstieg) zurück: beide sind für jeden Tag True oder False.

`,
};
export const EXAMPLE_CODE = `${EXAMPLE_NOTES[languageChoice()]}@strateji(ad="Ortalama kesişimi", parametreler={"hizli": 20, "yavas": 50})
def kesisim(f, g, p):
    hizli = g.sma(p.hizli)
    yavas = g.sma(p.yavas)
    return hizli > yavas, hizli < yavas
`;

const priceFormat = new Intl.NumberFormat(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const smallPriceFormat = new Intl.NumberFormat(locale(), { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const dateFormat = new Intl.DateTimeFormat(locale(), { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'UTC' });

const panel = {
  result: null, request: null, equityChart: null, equitySeries: null, benchmarkSeries: null, extraSeries: [], getSymbol: () => '',
};
// Karşılaştırmada her stratejinin sermaye eğrisi ayrı renkte (07.12); al-tut gri kalır.
const COMPARE_COLORS = ['#2962ff', '#f7a600', '#26a69a', '#ef5350', '#ab47bc', '#29b6f6', '#d4e157', '#ff7043'];

// --- Biçimlendirme -------------------------------------------------------------

function price(value) {
  if (isMissing(value)) return '–';
  return (Math.abs(value) >= 10 ? priceFormat : smallPriceFormat).format(value);
}

function whole(value) {
  return isMissing(value) ? '–' : String(value);
}

function day(unixSeconds) {
  return dateFormat.format(new Date(unixSeconds * 1000));
}

// --- Kod alanı -----------------------------------------------------------------

function loadCode() {
  try {
    return localStorage.getItem(CODE_KEY) ?? EXAMPLE_CODE;
  } catch {
    return EXAMPLE_CODE;
  }
}

function saveCode(code) {
  try {
    localStorage.setItem(CODE_KEY, code);
  } catch {
    // Tarayıcı saklamaya izin vermiyorsa kod sadece bu oturumda kalır.
  }
}

function chooseBar(bar) {
  $('strateji-mum').value = bar;
  showTestSummary();
}

function setupEditor() {
  const editor = $('strateji-kodu');
  editor.value = loadCode();
  chooseBar(barOf(editor.value) ?? '1d');
  editor.addEventListener('input', (event) => {
    // G-1774: kodda yazan mum seçilir. Kodu sayfa yazdıysa (Geçmiş, atölye) ya da geri alındıysa satırı olmayan kod günlüktür.
    const typed = event.isTrusted && !event.inputType?.startsWith('history');
    const bar = barOf(editor.value) ?? (typed ? null : '1d');
    if (bar) chooseBar(bar);
    saveCode(editorCode());
  });
  $('strateji-mum').addEventListener('change', () => {
    editor.value = editorCode(); // mum kodda da yazar
    saveCode(editor.value);
  });
  editor.addEventListener('keydown', (event) => {
    // Tab dört boşluk ekler (Python girintisi); Shift+Tab odaktan çıkar.
    if (event.key !== 'Tab' || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey) return;
    event.preventDefault();
    editor.setRangeText(INDENT, editor.selectionStart, editor.selectionEnd, 'end');
    saveCode(editorCode());
  });
}

// --- Sekmeler ------------------------------------------------------------------

const TABS = {
  kod: 'alt-kod', sonuc: 'alt-sonuc', kayitli: 'alt-kayitli', toplu: 'alt-toplu',
  alarm: 'alt-alarm', // 10.12: bu panelde; 19.12 (G-852) açan düğme sol araç çubuğunda (açılış işi alarms.js'te)
};

// Üstteki ayarlardan hangisi hangi sekmede işe yarar (06.12): kullanılmayan ayar o sekmede gösterilmez.
// Toplu test ve tarama hep geliştirme dönemindedir; Kayıtlılar test yapmaz.
const TAB_SETTINGS = {
  kod: ['donem', 'mum', 'maliyet', 'varsayim', 'karsilastir'], sonuc: ['donem', 'mum', 'maliyet', 'varsayim', 'karsilastir'],
  toplu: ['maliyet', 'varsayim'],
  kayitli: [], alarm: [],
};

function showTabSettings(name) {
  const used = TAB_SETTINGS[name] ?? [];
  $('strateji-donem').closest('label').hidden = !used.includes('donem');
  $('strateji-mum').closest('label').hidden = !used.includes('mum');
  $('strateji-maliyet').closest('label').hidden = !used.includes('maliyet');
  $('varsayimlar').hidden = !used.includes('varsayim');
  $('strateji-karsilastir').hidden = !used.includes('karsilastir'); // tek sembol karşılaştırması (07.12)
  $('test-ayarlari').closest('.menulu-dugme').hidden = used.length === 0; // Kayıtlılar: test yok
}

// --- Açılır menüler (10.12: çubuk sadeleştirildi) ----------------------------
// "⚙ Test ayarları ▾": dönem, maliyet, varsayımlar, risk. G-897: "Diğer ▾" kalktı, sekmeleri doğrudan görünür.
const MENUS = [['test-ayarlari', 'test-ayar-menusu']];

function closeMenus(except = null) {
  for (const [buttonId, menuId] of MENUS) {
    if (menuId === except) continue;
    $(menuId).classList.remove('acik');
    $(buttonId).setAttribute('aria-expanded', 'false');
  }
}

// G-395: menü ekranın altına taşarsa (strateji çubuğu sayfanın altında) yukarı açılır ve sığdığı kadar uzar.
function fitMenu(menu, button) {
  menu.classList.remove('yukari');
  menu.style.maxHeight = '';
  const below = window.innerHeight - menu.getBoundingClientRect().top - 8;
  const above = button.getBoundingClientRect().top - 12;
  if (menu.scrollHeight > below && above > below) {
    menu.classList.add('yukari');
    menu.style.maxHeight = `${Math.floor(above)}px`;
  } else {
    menu.style.maxHeight = `${Math.floor(Math.max(below, 120))}px`;
  }
}

function setupMenus() {
  for (const [buttonId, menuId] of MENUS) {
    $(buttonId).addEventListener('click', (event) => {
      event.stopPropagation();
      const open = !$(menuId).classList.contains('acik');
      closeMenus(menuId);
      $(menuId).classList.toggle('acik', open);
      $(buttonId).setAttribute('aria-expanded', String(open));
      if (open) fitMenu($(menuId), $(buttonId));
    });
  }
  document.addEventListener('click', (event) => {
    if (!event.target.closest('#test-ayar-menusu')) closeMenus();
  });
  window.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeMenus(); });
  // Menüden pencere açan ya da sekme seçen düğmeler menüyü kapatır (Dönem/Maliyet değiştirirken açık kalır).
  for (const id of ['varsayimlar', 'risk-ayarlari', 'strateji-karsilastir']) $(id).addEventListener('click', () => closeMenus());
  for (const id of ['strateji-donem', 'strateji-mum', 'strateji-maliyet', 'test-baslangic', 'test-bitis', 'test-siniri']) {
    $(id).addEventListener('change', showTestSummary);
  }
  $('test-ayarlari').addEventListener('click', showDefaultPeriods);
  $('test-araligi-temizle').addEventListener('click', () => {
    $('test-baslangic').value = '';
    $('test-bitis').value = '';
    $('test-siniri').value = '';
    showTestSummary();
  });
  for (const id of ['risk-penceresi', 'varsayim-penceresi']) $(id).addEventListener('close', showTestSummary);
  document.addEventListener('vela:risk', showTestSummary); // risk seçimi kaydedilince hemen (close olayını beklemeden)
  showTestSummary();
}

// Düğmenin üstünde seçili test ayarlarının özeti: "Geliştirme · 10 bps · risk".
function showTestSummary() {
  const period = $('strateji-donem').selectedOptions[0]?.textContent ?? '';
  const risk = riskLabel() ? ' · risk' : '';
  const cost = $('strateji-maliyet').disabled ? 'piyasa maliyeti' : `${costBps()} bps`; // Varsayımlar: piyasaya göre
  const range = $('test-baslangic').value || $('test-bitis').value ? ' · tarih aralığı' : '';
  const boundary = $('test-siniri').value ? ' · final sınırı değişti' : '';
  const bar = $('strateji-mum').value;
  const barText = bar === '1d' ? '' : ` · ${barLabel(bar)}`; // G-1472
  $('test-ayar-ozet').textContent = `${period}${barText}${range}${boundary} · ${cost}${risk}`;
}

// G-395: Test ayarları açılınca seçili sembolün varsayılan dönemleri tarih alanlarının altına yazılır.
const periodCache = new Map();
async function showDefaultPeriods() {
  const symbol = panel.getSymbol?.();
  if (!symbol) return;
  try {
    if (!periodCache.has(symbol)) periodCache.set(symbol, await fetchStrategyPeriods(symbol));
  } catch {
    return; // not "boş bırakılırsa…" olarak kalır; test yine çalışır
  }
  if (panel.getSymbol() !== symbol) return; // bu arada sembol değişti
  const { development: dev, final, first_day: firstDay } = periodCache.get(symbol);
  const span = (part) => (part ? [isoDay(part.start), isoDay(part.end)] : ['—', '—']);
  const [devStart, devEnd] = span(dev);
  const [finalStart, finalEnd] = span(final);
  $('test-araligi-varsayilan').textContent = `Varsayılan (${symbol}): geliştirme ${devStart} – ${devEnd}; `
    + `final (ayrılmış) ${finalStart} – ${finalEnd}. Boş bırakılan tarih bu varsayılanı kullanır.`;
  // G-1162: 1985-1987'den başlayan endekslerde varsayılan test 1995'ten başlar
  const older = Boolean(dev && firstDay < dev.start);
  $('test-araligi-eski').hidden = !older;
  $('test-araligi-eski').textContent = older ? `Veri ${isoDay(firstDay)} gününde başlıyor; eski yılları da test etmek için Başlangıç'a o günü yaz.` : '';
  for (const id of ['test-baslangic', 'test-bitis', 'test-siniri']) {
    $(id).min = firstDay ?? '';
    $(id).max = (final ?? dev)?.end ?? '';
  }
}

function showTab(name) {
  expandPanel(); // G-1670
  showTabSettings(name);
  for (const button of document.querySelectorAll('[data-alt-sekme]')) {
    const selected = button.dataset.altSekme === name;
    if (button.classList.contains('arac')) { // G-852: sol araç çubuğundaki Alarm düğmesi (sekme değil)
      button.setAttribute('aria-pressed', String(selected));
      continue;
    }
    button.classList.toggle('secili', selected);
    button.setAttribute('aria-selected', String(selected));
  }
  const tab = $(`sekme-${name}`);
  if (tab) { // G-897: dar pencerede şerit kayar, seçilen sekme görünür kalır (sayfa kaymaz)
    const strip = tab.parentElement;
    const [box, view] = [tab.getBoundingClientRect(), strip.getBoundingClientRect()];
    if (box.left < view.left) strip.scrollLeft += box.left - view.left;
    else if (box.right > view.right) strip.scrollLeft += box.right - view.right;
  }
  closeMenus();
  for (const [key, id] of Object.entries(TABS)) $(id).hidden = key !== name;
  if (name === 'sonuc') renderEquityChart();
  if (name === 'kayitli') loadSaved();
  if (name === 'toplu') showBatchTab();
}

function setupTabs() {
  for (const button of document.querySelectorAll('[data-alt-sekme]')) {
    button.addEventListener('click', () => showTab(button.dataset.altSekme));
  }
}

// --- Sonuçlar ------------------------------------------------------------------

function renderSummary(result, request) {
  const summary = $('strateji-ozet');
  summary.replaceChildren();
  const first = result.equity[0]?.time;
  const last = result.equity.at(-1)?.time;
  const range = first !== undefined ? ` ${day(first)} – ${day(last)}` : '';
  const header = `${result.name} · ${request.symbol} · ${PERIOD_NAMES[result.period]} dönemi${range} · ${result.cost_bps ?? request.cost_bps} bps · `
    + `${assumptionsLabel({ ...result.assumptions, tax: result.after_costs?.settings })} · ${barLabel(result.timeframe)}` // G-111: sonucun hangi varsayımla hesaplandığı
    + (result.risk ? ` · ${riskLabel(result.risk.settings)}` : '');
  summary.append(element('div', 'baslik', header));

  const { metrics, benchmark } = result;
  const diff = result.sharpe_test?.diff;
  // G-341: karşılaştırma al-tut, piyasanın endeksi ya da mevduat faizi olabilir (etiket sunucudan).
  const other = result.benchmark_label && result.benchmark_label !== 'Al-tut';
  const cards = element('div', 'kartlar');
  cards.append(
    card('Toplam getiri', percent(metrics.total_return, true), tone(metrics.total_return)),
    card(other ? result.benchmark_label : 'Al-tut', percent(benchmark.total_return, true), tone(benchmark.total_return)),
    card(result.assumptions?.cash === 'rate' ? 'Sharpe (faize göre)' : 'Sharpe', decimal(metrics.sharpe)),
    card(other ? 'Sharpe farkı (karşılaştırmaya göre)' : 'Sharpe farkı (al-tut\'a göre)', decimal(diff, true), tone(diff)),
    card('En büyük düşüş', percent(metrics.max_drawdown), metrics.max_drawdown < 0 ? 'asagi' : ''),
    card('İşlem', whole(metrics.trades)),
  );
  if (result.real) { // G-118: enflasyondan arındırılmış sonuç (veri varsa); tek dar satır, kartların altında
    const { real } = result;
    cards.append(statRow([
      ['Reel getiri', percent(real.total_return, true), tone(real.total_return)],
      [other ? 'Reel karşılaştırma' : 'Reel al-tut', percent(real.benchmark_total_return, true), tone(real.benchmark_total_return)],
      ['Enflasyon (dönem)', percent(real.inflation, true)],
    ]));
  }
  if (result.risk) cards.append(riskRow(result.risk));
  if (result.orders) cards.append(ordersRow(result.orders)); // G-1410
  summary.append(cards);
}

function note(text, className = 'not') {
  return element('p', className, text);
}

function renderNotes(result) {
  const notes = $('strateji-notlar');
  notes.replaceChildren();
  for (const text of result.notes ?? []) notes.append(resultNote(text)); // G-111: varsayım notları (USD çevrimi, eksik açılış)
  if (result.real) {
    notes.append(note(`Reel getiri: sonuç ${result.real.title} ile enflasyondan arındırıldı (her gün, o gün yayımlanmış `
      + `son değerle; veri ${isoDay(result.real.last_period)} dönemine kadar).`));
  }

  if (result.lookahead.length > 0) {
    const firstDay = isoDay(result.lookahead[0]);
    notes.append(note(`Geleceğe bakma: strateji ${result.lookahead.length} günde ileriki veriyi kullanıyor `
      + `(ilk: ${firstDay}). Bu sonuç gerçekte elde edilemez; kodda shift(-1) gibi ileri kaydırma olup olmadığına bak.`,
    'uyari-kutusu ciddi'));
  }

  const test = result.sharpe_test;
  if (test) {
    const meaning = test.p_value < 0.05
      ? 'fark istatistiksel olarak anlamlı (p < 0,05).'
      : 'fark şanstan ayırt edilemiyor.';
    const against = result.benchmark_label && result.benchmark_label !== 'Al-tut' ? 'Karşılaştırmaya' : 'Al-tut\'a';
    notes.append(note(`${against} göre Sharpe farkı ${decimal(test.diff, true)} (p = ${decimal(test.p_value)}): ${meaning}`));
  } else {
    notes.append(note('Sharpe farkı testi yapılmadı: dönemde 30 günden az veri var.'));
  }

  const chance = chanceNote(result.chance, result.lookahead); // G-960
  if (chance) notes.append(note(chance.text, chance.warning ? 'uyari-kutusu' : 'not'));

  const period = PERIOD_NAMES[result.period].toLocaleLowerCase('tr-TR');
  notes.append(note(`Bu ${period} döneminde ekrandan ${result.trials ?? '?'} deneme yapıldı. Ne kadar çok deneme yapılırsa `
    + 'en iyi görünen sonucun şans olma ihtimali o kadar artar; sonucu başka varlıklarda da dene.', 'uyari-kutusu'));
  // Güvenilirlik denetimi 3 (07.12): deflated Sharpe (deneme sayısına göre düzeltilmiş; Karşılaştır'daki hesap).
  if (result.deflated_sharpe !== null && result.deflated_sharpe !== undefined) {
    const dsr = result.deflated_sharpe;
    const verdict = dsr >= 0.95 ? 'şanstan ayırt edilebiliyor (0,95 ve üstü).'
      : 'şanstan ayırt edilemiyor (0,95\'in altında); bu kadar denemede böyle bir sonuç tesadüfen de çıkabilir.';
    notes.append(note(`Deflated Sharpe ${decimal(dsr)} (${result.dsr_trials} denemeye göre düzeltilmiş): sonuç ${verdict}`,
      dsr >= 0.95 ? 'not' : 'uyari-kutusu'));
  } else if (result.deflated_sharpe === null) {
    notes.append(note('Deflated Sharpe hesaplanmadı: geçmişte bu dönemde en az iki kayıtlı test gerekir.'));
  }

  const best = bestTradesNote(result.without_best, result.metrics.total_return, result.benchmark.total_return); // G-1012
  if (best) notes.append(note(best.text, best.warning ? 'uyari-kutusu' : 'not'));

  // 07.12: piyasa rejimine göre tek satırlık özet (ayrıntı Sonuç sekmesindeki tabloda).
  const regimeParts = (result.regimes?.rows ?? []).filter((row) => row.days > 0)
    .map((row) => `${row.name.toLocaleLowerCase('tr-TR')} ${percent(row.strategy_return, true)} (al-tut ${percent(row.benchmark_return, true)})`);
  if (regimeParts.length) {
    notes.append(note(`Piyasa rejimine göre strateji: ${regimeParts.join(', ')}. Ayrıntı Sonuç sekmesinde.`));
  }

  // G-137: Monte Carlo (işlem sırası karıştırma ve yeniden örnekleme); ayrıntı Sonuç sekmesindeki tabloda.
  const mc = result.monte_carlo;
  if (mc && !mc.shuffle) {
    notes.append(note(`Monte Carlo yapılmadı: ${mc.reason}`));
  } else if (mc) {
    const dd = mc.shuffle.drawdown;
    notes.append(note(`Monte Carlo (${mc.trades} işlem, ${mc.simulations} deneme): işlemlerin sırası karıştırılınca `
      + `en büyük düşüş ortanca ${percent(dd.p50)}, kötü %5'te ${percent(dd.p5)} (gerçek ${percent(mc.actual.max_drawdown)}); `
      + `karıştırılmış sıralarda düşüşün gerçekten derin çıkma oranı ${percent(mc.shuffle.worse_share)}. Yeniden örneklemede `
      + `zarar etme olasılığı ${percent(mc.bootstrap.loss_probability)}.`
      + (mc.lucky ? ' Gerçek sıra şanslı görünüyor: aynı işlemlerle daha derin bir düşüş beklenmeli.' : ''),
    mc.lucky ? 'uyari-kutusu' : 'not'));
  }

  if (result.cutoff && result.period === 'gelistirme') {
    notes.append(note(`Final dönemi (${isoDay(result.cutoff)} ve sonrası) bu teste dahil değil.`));
  }
  if (result.warning) notes.append(note(result.warning));
}

const METRIC_ROWS = [
  ['Toplam getiri', 'total_return', (v) => percent(v, true)],
  ['Yıllık getiri', 'annual_return', (v) => percent(v, true)],
  ['Yıllık oynaklık', 'annual_volatility', (v) => percent(v)],
  ['Sharpe', 'sharpe', (v) => decimal(v)],
  ['Sortino', 'sortino', (v) => decimal(v), SORTINO_HINT],
  ['En büyük düşüş', 'max_drawdown', (v) => percent(v)],
  ['İşlem sayısı', 'trades', whole],
  ['İsabet oranı', 'hit_rate', (v) => percent(v)],
  ['Kâr faktörü', 'profit_factor', (v, metrics) => profitFactorText(v, metrics.hit_rate), PROFIT_FACTOR_HINT],
  [WORST_BEST_LABEL, 'avg_worst', (v, metrics) => worstBestText(metrics), WORST_BEST_HINT],
];

function renderMetricsTable(result) {
  const table = $('strateji-metrikler');
  const head = element('thead');
  const headRow = element('tr');
  headRow.append(element('th', '', 'Metrik'), element('th', '', 'Strateji'), element('th', '', 'Al-tut'));
  head.append(headRow);
  const body = element('tbody');
  const hold = { ...result.benchmark, ...result.benchmark_annual };
  for (const [label, key, format, hint] of METRIC_ROWS) {
    const row = element('tr');
    if (hint) row.title = hint;
    const benchmark = key in hold ? format(hold[key]) : '–';
    row.append(element('td', '', label), element('td', '', format(result.metrics[key], result.metrics)), element('td', '', benchmark));
    body.append(row);
  }
  const row = element('tr'); // G-1012
  row.append(element('td', '', BEST_TRADES_LABEL), element('td', '', percent(result.without_best?.total_return, true)),
    element('td', '', '–'));
  body.append(row);
  table.replaceChildren(head, body);
}

// 07.12: piyasa rejimine göre sonuç (yükseliş / düşüş / yatay günlerde strateji ve al-tut getirisi).
// G-330: yıllık getiri, en büyük düşüş, farkın şansla açıklanıp açıklanamayacağı; az günlü rejimde "yetersiz"
// (toplam getiri soluk yazılır). Aynı tablo biçimi oynaklık ekseni (yüksek / düşük) için de kullanılır.
function renderRegimes(result) {
  const regimes = result.regimes;
  fillRegimeTable($('strateji-rejimler'), regimes?.rows ?? [], `Piyasa rejimi: ${regimes?.method}`, regimes?.min_days, 'Piyasa rejimine göre');
  const vol = regimes?.volatility;
  fillRegimeTable($('strateji-oynakliklar'), vol?.rows ?? [], `Oynaklık rejimi: ${vol?.method}`, regimes?.min_days, 'Oynaklığa göre');
}

function fillRegimeTable(table, rows, method, minDays, title) {
  table.hidden = rows.length === 0;
  if (table.hidden) return;
  table.title = `${method} Bir günün getirisi önceki kapanıştaki rejime yazılır.`
    + ` Yıllık getiri ve şans testi için rejimde en az ${minDays} gün gerekir; azsa toplam getiri soluk yazılır.`
    + ' Şans testi: günlük fark getirisi (strateji − al-tut) blok önyüklemeyle sınanır, tablodaki rejim sayısına göre düzeltilir.';
  const head = element('thead');
  const headRow = element('tr');
  const labels = [['Rejim'], ['Gün'], ['Strateji'], ['Al-tut'], ['Fark'], ['Maks. düşüş', 'En büyük düşüş (sadece bu rejimin günleri art arda)'],
    ['Pozisyonda'], ['Şans testi', 'Fark şansla açıklanabilir mi (p değeri)']];
  for (const [label, hint] of labels) {
    const th = element('th', '', label);
    if (hint) th.title = hint;
    headRow.append(th);
  }
  head.append(headRow);
  const body = element('tbody');
  for (const row of rows) {
    const tr = element('tr');
    const missing = row.days === 0;
    const enough = row.enough;
    const strategyValue = enough ? row.annual_strategy : row.strategy_return;
    const benchmarkValue = enough ? row.annual_benchmark : row.benchmark_return;
    // Az günlü rejimde toplam getiriler (soluk) ve toplam fark; "Şans testi" hücresi "yetersiz (toplam)" der.
    const raw = isMissing(strategyValue) || isMissing(benchmarkValue) ? null : strategyValue - benchmarkValue;
    const diff = raw !== null && Math.abs(raw) < 0.0005 ? 0 : raw; // yuvarlanınca sıfır olan fark "-%0,0" görünmesin
    const returnCell = (value) => element('td', enough ? tone(value) : 'soluk-not', missing ? '–' : percent(value, true));
    let verdict = missing ? 'yetersiz' : 'yetersiz (toplam)';
    if (row.p_value !== null && row.p_value !== undefined) {
      verdict = row.significant ? `p ${decimal(row.p_value)} · anlamlı` : `p ${decimal(row.p_value)}`;
    }
    const dayCell = element('td', '', String(row.days));
    if (!missing) dayCell.title = `Günlerin ${percent(row.share)} kadarı`;
    const chance = element('td', `rejim-sans${row.significant ? ' anlamli' : ''}`, verdict);
    tr.append(
      element('td', `rejim-oge ${row.regime}`, row.name),
      dayCell,
      returnCell(strategyValue),
      returnCell(benchmarkValue),
      element('td', enough ? tone(diff) : 'soluk-not', diff === null ? '–' : percent(diff, true)),
      element('td', '', missing ? '–' : percent(row.max_drawdown)),
      element('td', '', missing ? '–' : percent(row.in_market)),
      chance,
    );
    if (!enough && !missing) tr.title = `${row.days} gün: toplam getiri; yıllık için az.`;
    body.append(tr);
  }
  const caption = element('caption', 'soluk-not', `${title} · yıllık getiri`);
  table.replaceChildren(caption, head, body);
}

// G-137: Monte Carlo tablosu (gerçek sıra, sıra karıştırma, yeniden örnekleme). Her sütunun yüzdeliği ayrı hesaplanır.
function renderMonteCarlo(result) {
  const table = $('strateji-monte-carlo');
  const mc = result.monte_carlo;
  table.hidden = !mc?.shuffle;
  if (table.hidden) return;
  table.title = `${mc.method} "Kötü %5" ve "iyi %5" her sütunda ayrı hesaplanır.`;
  const { actual, shuffle, bootstrap } = mc;
  const rows = [
    ['Gerçek sıra', actual.total_return, actual.max_drawdown],
    ['Sıra karıştırma, ortanca', shuffle.total_return, shuffle.drawdown.p50],
    ['Sıra karıştırma, kötü %5', shuffle.total_return, shuffle.drawdown.p5],
    ['Yeniden örnekleme, ortanca', bootstrap.total_return.p50, bootstrap.drawdown.p50],
    ['Yeniden örnekleme, kötü %5', bootstrap.total_return.p5, bootstrap.drawdown.p5],
    ['Yeniden örnekleme, iyi %5', bootstrap.total_return.p95, bootstrap.drawdown.p95],
  ];
  const head = element('thead');
  const headRow = element('tr');
  for (const label of ['Monte Carlo', 'Toplam getiri', 'En büyük düşüş']) headRow.append(element('th', '', label));
  head.append(headRow);
  const body = element('tbody');
  for (const [label, total, drawdown] of rows) {
    const tr = element('tr');
    tr.append(element('td', '', label), element('td', tone(total), percent(total, true)),
      element('td', drawdown < 0 ? 'asagi' : '', percent(drawdown)));
    body.append(tr);
  }
  const caption = element('caption', 'soluk-not',
    `Monte Carlo (${mc.simulations} deneme) · zarar olasılığı ${percent(bootstrap.loss_probability)}`);
  table.replaceChildren(caption, head, body);
}

// G-1222: katmanlı stratejide işlemin katmanı da yazılır; getiri o zaman işlemin kazandırdığı para / girişteki sermayedir (G-1281).
const LAYER_SIDES = {
  spot: { uzun: 'Spot' },
  vadeli: { uzun: 'Vadeli · uzun', kisa: 'Vadeli · kısa' },
  'alım opsiyonu': { uzun: 'Alım opsiyonu · alınan', kisa: 'Alım opsiyonu · satılan' },
  'satım opsiyonu': { uzun: 'Satım opsiyonu · alınan', kisa: 'Satım opsiyonu · satılan' },
};

const sideText = (trade) => (trade.katman ? LAYER_SIDES[trade.katman][trade.yon] : trade.yon === 'kisa' ? 'Kısa' : 'Uzun');

const TRADE_COLUMNS = [
  ['#', (trade, number) => String(number)],
  ['Yön', sideText],
  ['Giriş', (trade) => `${isoDay(trade.giris_tarihi)}${trade.giris_turu === 'limit' ? ' · limit' : ''}`],
  ['Giriş fiyatı', (trade) => price(trade.giris_fiyati)],
  ['Çıkış', (trade) => (trade.cikis_tarihi ? isoDay(trade.cikis_tarihi) : 'açık')],
  ['Çıkış fiyatı', (trade) => price(trade.cikis_fiyati)],
  ['Getiri', (trade) => percent(trade.getiri, true)],
  // G-1420: işlem sürerken giriş fiyatına göre uçlar (gün içi en düşük ve en yüksekle)
  ['En kötü', (trade) => percent(trade.en_kotu, true), 'İşlem sürerken görülen en büyük kayıp, giriş fiyatına göre (MAE)'],
  ['En iyi', (trade) => percent(trade.en_iyi, true), 'İşlem sürerken görülen en büyük kazanç, giriş fiyatına göre (MFE)'],
  ['Gün', (trade) => whole(trade.gun)],
];
const HOURS_COLUMN = ['Süre (saat)', (trade) => whole(trade.saat)]; // G-1472: saatlik testte 'Gün' yerine
// G-1410: gün içi emir varsa işlemin neden kapandığı (`engine/orders.py`).
const REASON_COLUMN = ['Çıkış nedeni', (trade) => exitReason(trade) || '–'];

function renderTrades(result) {
  const table = $('islem-tablosu');
  const base = HOURLY_BARS.includes(result.timeframe) ? [...TRADE_COLUMNS.slice(0, -1), HOURS_COLUMN] : TRADE_COLUMNS;
  const columns = result.orders ? [...base, REASON_COLUMN] : base;
  const head = element('thead');
  const headRow = element('tr');
  for (const [label, , hint] of columns) {
    const cell = element('th', '', label);
    if (hint) cell.title = hint;
    headRow.append(cell);
  }
  head.append(headRow);
  const body = element('tbody');
  if (result.trades.length === 0) {
    const row = element('tr');
    const cell = element('td', 'soluk-not', 'Bu dönemde işlem yok.');
    cell.colSpan = columns.length;
    row.append(cell);
    body.append(row);
  }
  // En yeni işlem üstte (TradingView'deki gibi); numara açılış sırasıdır.
  result.trades.map((trade, index) => [trade, index + 1]).reverse().forEach(([trade, number]) => {
    const row = element('tr');
    for (const [label, value] of columns) {
      const cell = element('td', label === 'Getiri' ? tone(trade.getiri) : '', value(trade, number));
      row.append(cell);
    }
    body.append(row);
  });
  table.replaceChildren(head, body);
  $('islem-csv').disabled = result.trades.length === 0;
}

// G-1705: test eski bir günde bitse de strateji şu an pozisyondaysa listenin başına "Bugün" satırı (deneme sayılmaz).
async function showToday(result, request) {
  const last = result.equity.at(-1)?.time;
  let today;
  try {
    today = await postStrategyToday(request);
  } catch {
    return; // ek satır; test sonucu yine durur
  }
  // bu arada başka test yapıldıysa ya da test zaten son güne kadar geldiyse (açık işlem listede) satır eklenmez
  if (panel.result !== result || (last !== undefined && new Date(last * 1000).toISOString().slice(0, 10) >= today.as_of)) return;
  const base = HOURLY_BARS.includes(result.timeframe) ? [...TRADE_COLUMNS.slice(0, -1), HOURS_COLUMN] : TRADE_COLUMNS;
  const columns = result.orders ? [...base, REASON_COLUMN] : base;
  const rows = today.trades.map((trade) => {
    const row = element('tr', 'bugun-satiri');
    row.title = 'Aynı kural son güne kadar çalıştırıldı; testin sonucuna katılmaz';
    for (const [label, value] of columns) {
      let text = value(trade, '');
      if (label === '#') text = 'Bugün';
      else if (label === 'Çıkış') text = `açık · ${isoDay(today.as_of)}`;
      row.append(element('td', label === 'Getiri' ? tone(trade.getiri) : '', text));
    }
    return row;
  });
  $('islem-tablosu').querySelector('tbody')?.prepend(...rows);
}

function renderEquityChart() {
  const container = $('sermaye-grafigi');
  if (!panel.result || container.offsetParent === null) return; // gizliyken boyut 0: görünür olunca çizilir
  if (!panel.equityChart) {
    const theme = chartTheme(); // 10.12: renkler temadan
    panel.equityChart = themedChart(createChart(container, {
      ...theme,
      autoSize: true,
      layout: { ...theme.layout, attributionLogo: false },
      localization: { locale: locale(), priceFormatter: (value) => decimal(value) },
    }));
    panel.benchmarkSeries = panel.equityChart.addSeries(LineSeries, { color: BENCHMARK_COLOR, lineWidth: 1, title: t('Al-tut') });
    panel.equitySeries = panel.equityChart.addSeries(LineSeries, { color: STRATEGY_COLOR, lineWidth: 2, title: t('Strateji') });
  }
  for (const series of panel.extraSeries) panel.equityChart.removeSeries(series);
  panel.extraSeries = [];
  if (panel.result.rows) { // karşılaştırma sonucu (07.12): her strateji kendi renginde
    panel.equitySeries.setData([]);
    panel.result.rows.filter((row) => row.equity).forEach((row, index) => {
      const series = panel.equityChart.addSeries(LineSeries, {
        color: COMPARE_COLORS[index % COMPARE_COLORS.length], lineWidth: 2, title: t(chartTitle(row)),
      });
      series.setData(row.equity);
      panel.extraSeries.push(series);
    });
  } else {
    panel.equitySeries.setData(panel.result.equity);
  }
  panel.benchmarkSeries.applyOptions({ title: t(panel.result.benchmark_label || 'Al-tut') }); // G-341
  panel.benchmarkSeries.setData(panel.result.benchmark_equity);
  fitCurve(panel.equityChart);
}

// Grafikte aynı adlı iki strateji parametreleriyle ayrılır; uzun etiket kısaltılır.
function chartTitle(row) {
  const label = strategyLabel(row);
  return label.length > 32 ? `${label.slice(0, 31)}…` : label;
}

// Seçili sembolde karşılaştırma sonucu (07.12): tablo strategy-compare.js'de çizilir; burada grafik ve sekmeler.
function showComparison(result) {
  panel.result = result;
  panel.request = null;
  $('islem-csv').disabled = true;
  $('rapor-indir').disabled = true; // rapor tek testin; karşılaştırma tablosu kendi sekmesinde
  const table = $('islem-tablosu');
  const row = element('tr');
  row.append(element('td', 'soluk-not', 'Karşılaştırmada işlem listesi yok; bir stratejinin işlemleri için onu tek başına test et.'));
  table.replaceChildren(row);
  // Tek testin rejim ve Monte Carlo tabloları önceki stratejiye ait: karşılaştırmada gizlenir.
  $('strateji-rejimler').hidden = true;
  $('strateji-oynakliklar').hidden = true;
  $('strateji-monte-carlo').hidden = true;
  $('strateji-katmanlar').hidden = true;
  showTab('sonuc');
  renderEquityChart();
  showFinalLooks(); // G-912: finalde karşılaştırılan her strateji bir bakış
}

// --- Test et -------------------------------------------------------------------

function setStatus(text, kind) {
  setBoxStatus('strateji-durum', text, kind);
}

function costBps() {
  const value = Number.parseFloat($('strateji-maliyet').value);
  return Number.isFinite(value) && value >= 0 ? value : 10;
}

async function runTest() {
  const button = $('strateji-test-et');
  const request = {
    code: editorCode(),
    symbol: panel.getSymbol(),
    timeframe: $('strateji-mum').value, // G-1472, G-1771: saatlik sadece kriptoda
    period: $('strateji-donem').value,
    cost_bps: costBps(),
    assumptions: getAssumptions(),
    benchmark: getBenchmark(), // G-341
    risk: getRisk(),
  };
  // G-395: kullanıcının seçtiği tarih aralığı (boşsa dönemin tamamı)
  if (getTax()) request.tax = getTax(); // G-1100: vergi ve fon gideri (kapalıysa gönderilmez)
  if ($('test-baslangic').value) request.start = $('test-baslangic').value;
  if ($('test-bitis').value) request.end = $('test-bitis').value;
  if ($('test-siniri').value) request.cutoff = $('test-siniri').value; // 11.12: final sınırı da seçilebilir
  button.disabled = true;
  setStatus(`${request.symbol} test ediliyor… (kod ayrı süreçte çalışıyor)`, 'calisiyor');
  try {
    const result = await postStrategyTest(request);
    panel.result = result;
    panel.request = request;
    renderSummary(result, request);
    renderNotes(result);
    renderMetricsTable(result);
    $('strateji-katmanlar').replaceChildren(...layerReport(result.layers)); // G-1222
    $('strateji-katmanlar').hidden = !result.layers;
    renderRegimes(result);
    renderMonteCarlo(result);
    renderTrades(result);
    showToday(result, request); // beklenmez: test sonucu hemen görünür
    renderEquityChart();
    $('rapor-indir').disabled = false;
    setStatus('', 'tamam');
    if (result.period === 'final') showFinalLooks(); // G-912: sayı arttı
  } catch (error) {
    setStatus(error.message, 'hata');
  } finally {
    button.disabled = false;
  }
}

// 11.12: son tek testin raporu (.md): ekrandaki özet, notlar, Sonuç tabloları ve kod.
function downloadReport() {
  const { result, request } = panel;
  if (!result || !request) return;
  const cards = [...document.querySelectorAll('#strateji-ozet .kartlar .etiket')]
    .map((label) => [label.textContent, label.nextElementSibling?.textContent ?? '']);
  const notes = [...document.querySelectorAll('#strateji-notlar p')].map((p) => p.textContent);
  const tables = [
    ['Metrikler', 'strateji-metrikler'], ['Piyasa rejimine göre', 'strateji-rejimler'],
    ['Oynaklığa göre', 'strateji-oynakliklar'],
    ['Monte Carlo', 'strateji-monte-carlo'], ['İşlemler', 'islem-tablosu'],
  ].map(([title, id]) => ({ title, ...tableParts($(id)) }));
  const now = new Date();
  const text = reportMarkdown({
    title: result.name, header: document.querySelector('#strateji-ozet .baslik')?.textContent ?? '',
    cards, notes, tables, code: request.code, created: formatMoment(now, SAVED_DATE),
  });
  downloadText(text, reportFileName(result.name, request.symbol, fileDay(now)));
}

const fileDay = (now) => `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;

// G-1421: son tek testin işlemleri (.csv; Excel'de açılır)
function downloadTrades() {
  const { result, request } = panel;
  if (!result?.trades?.length || !request) return;
  downloadText(tradesCsv(result.trades, sideText, t, languageChoice()),
    reportFileName(result.name, request.symbol, fileDay(new Date()), 'islemler', 'csv'), 'text/csv');
}

// --- Kayıtlı stratejilerim (G-103) ------------------------------------------------

const SAVED_DATE = { dateStyle: 'short', timeStyle: 'short' }; // 10.12: Ayarlar → Saat

async function saveCurrent() {
  const button = $('strateji-kaydet');
  const overwrite = button.dataset.onay === 'bekliyor';
  if (overwrite) confirmFirst(button);
  try {
    const result = await saveStrategy(editorCode(), overwrite);
    setStatus(`Kaydedildi: ${result.name} (${result.file}.py)`, 'bilgi');
    if (!$('alt-kayitli').hidden) loadSaved();
  } catch (error) {
    if (error.status === 409) {
      confirmFirst(button, 'Üstüne yaz?');
      setStatus(`${error.message}. Üstüne yazmak için tekrar bas.`, 'bilgi');
    } else {
      setStatus(error.message, 'hata');
    }
  }
}

/**
 * Editöre kod yazar (kayıtlı strateji, hazır strateji, kural kurucu) ve Kod sekmesini açar. Tarayıcının metin
 * ekleme komutuyla yazılır: önceki kod Ctrl+Z ile geri gelir. `code` null ise sadece mesaj (hata) gösterilir.
 */
function writeCode(code, message) {
  if (code === null) {
    setStatus(message, 'hata');
    return;
  }
  const editor = $('strateji-kodu');
  showTab('kod');
  editor.focus();
  editor.select();
  let inserted = false;
  try {
    inserted = document.execCommand('insertText', false, code);
  } catch {
    inserted = false;
  }
  if (!inserted || editor.value !== code) editor.value = code;
  editor.setSelectionRange(0, 0);
  editor.scrollTop = 0;
  chooseBar(barOf(code) ?? '1d'); // kod yazıldığı mumda açılır
  saveCode(code);
  if (message) setStatus(message, 'bilgi');
}

async function openSaved(file) {
  try {
    const strategy = await fetchSavedStrategy(file);
    writeCode(strategy.code, `Açıldı: ${strategy.name}`);
  } catch (error) {
    setStatus(error.message, 'hata');
  }
}

export async function loadSaved() {
  const body = $('kayitli-tablosu').querySelector('tbody');
  let strategies;
  try {
    strategies = await fetchSavedStrategies();
  } catch (error) {
    body.replaceChildren(element('tr'));
    delete body.dataset.liste;
    setStatus(error.message, 'hata');
    return;
  }
  // Liste değişmediyse satırlar yeniden çizilmez: sekme açılışındaki yenileme iki "Sil" basışının arasına
  // düşerse "Emin misin?" onayı kaybolmasın.
  const listed = JSON.stringify(strategies);
  if (body.dataset.liste === listed) return;
  body.dataset.liste = listed;
  const rows = strategies.map((strategy) => {
    const row = element('tr');
    row.dataset.dosya = strategy.file;
    const open = element('button', 'dugme', 'Aç');
    open.type = 'button';
    open.dataset.islem = 'ac';
    open.addEventListener('click', () => openSaved(strategy.file));
    const remove = element('button', 'dugme', 'Sil');
    remove.type = 'button';
    remove.dataset.islem = 'sil';
    remove.addEventListener('click', async () => {
      if (!confirmFirst(remove, 'Emin misin?')) return;
      try {
        await deleteSavedStrategy(strategy.file);
        setStatus(`Silindi: ${strategy.name}`, 'bilgi');
      } catch (error) {
        setStatus(error.message, 'hata');
      }
      loadSaved();
    });
    const actions = element('td');
    actions.append(open, remove);
    row.append(element('td', '', strategy.name), element('td', 'soluk-not', `${strategy.file}.py`),
      element('td', '', formatMoment(new Date(strategy.updated_at), SAVED_DATE)), actions);
    return row;
  });
  if (rows.length === 0) {
    const row = element('tr');
    const cell = element('td', 'soluk-not', 'Kayıtlı strateji yok. Python kodu sekmesinde "Kaydet"e bas.');
    cell.colSpan = 4;
    row.append(cell);
    rows.push(row);
  }
  body.replaceChildren(...rows);
}

// G-912: final seçiliyken şimdiye kadar kaç kez bakıldığı (ekran, toplu test, araştırma); sınır aşılınca uyarı güçlenir.
let finalLooksRun = 0; // her çağrıda artar: geç gelen eski cevap yeni sayının üstüne yazmaz
async function showFinalLooks() {
  const run = ++finalLooksRun;
  const box = $('final-bakis');
  if ($('strateji-donem').value !== 'final') {
    box.hidden = true;
    return;
  }
  let looks;
  try {
    looks = await fetchFinalLooks();
  } catch {
    if (run === finalLooksRun) box.hidden = true; // sayı okunamadı: üstteki genel uyarı yine görünür
    return;
  }
  if (run !== finalLooksRun) return; // bu arada dönem değişti ya da sayı yeniden soruldu
  let text = `Final dönemine şimdiye kadar ${looks.count} kez bakıldı (ekran, toplu test ve araştırma birlikte).`;
  if (looks.count >= looks.limit) {
    text += ` Bu, ${looks.limit} bakışlık sınıra ulaştı: aynı veriye her bakış onu biraz daha "görülmüş" yapar, `
      + 'final sonucu da iyimser çıkabilir. Asıl kontrol, yeni gelen veriyle ileri test.';
  }
  box.textContent = text;
  box.hidden = false;
}

function setupControls() {
  $('strateji-test-et').addEventListener('click', runTest);
  $('rapor-indir').addEventListener('click', downloadReport);
  $('islem-csv').addEventListener('click', downloadTrades);
  $('strateji-kaydet').addEventListener('click', saveCurrent);
  const period = $('strateji-donem');
  period.addEventListener('change', () => {
    $('final-uyarisi').hidden = period.value !== 'final';
    showFinalLooks();
  });
}

export function setupStrategyPanel({ getSymbol, onOpenSymbol }) {
  panel.getSymbol = getSymbol;
  setupEditor();
  setupTabs();
  setupControls();
  setupAssumptions();
  setupRisk();
  setupMenus();
  showMeasureHints();
  setupBatchTest({ getCode: editorCode, getCost: costBps, onOpenSymbol });
  setupStrategyBuilder({ writeCode, runTest }); // G-129, G-200
  setupStrategyCompare({ // G-131 (toplu) ve 07.12 (seçili sembolde)
    getCode: editorCode, getCost: costBps, onOpenSymbol, getSymbol,
    getPeriod: () => $('strateji-donem').value, showComparison,
  });
  setupPortfolioTab({ getCode: editorCode, getSymbol }); // 07.12; G-1430: atölye sayfası
  setupFactorTab({ getCost: costBps, onOpenSymbol }); // G-390
}
