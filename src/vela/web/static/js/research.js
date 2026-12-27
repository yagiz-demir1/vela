// Strateji fikirleri sayfası (G-099; G-412'ye kadar adı "Yapay zeka araştırması"): istek, ayarlar, durum, aday tablosu ve seçili adayın ayrıntısı.
// Hesaplar sunucuda (G-097, G-098); bu modül sadece gösterir. Çalışan araştırma birkaç saniyede bir yenilenir.

import { expandPanel } from './panel-collapse.js';
import {
  fetchResearchSessions, fetchResearch, fetchResearchCandidate, startResearch, stopResearch, runFinalTest,
  fetchSavedStrategies, fetchSavedStrategy,
} from './api.js';
import { bindPageButton, onPageChange, showPage } from './pages.js';
import { beats, percent, decimal, isoDay, windowsSummary } from './format.js';
import { $, element, messageRow, splitDataWarning, statBox } from './dom.js';
import { fitCurve } from './theme.js';
import { getAssumptions, assumptionsLabel } from './assumptions.js';
import { equityChart } from './equity-chart.js';
import { EXAMPLE_GROUPS, OWN_CODE_EXAMPLES } from './own-code-examples.js';
import { openCrossTest } from './cross-test.js';
import { sentFields, showSent } from './sent-test.js';
import { giveAiRequest } from './ai-request.js';
import { t } from './i18n.js';
import { HOURLY_BARS, barOf, editorCode, withBar } from './bar-line.js';
import { BAR_NAMES, borrowBar, choose as chooseBar, chosenBar, setupBars } from './research-bars.js';
import { buildsOwnRules, openRules, rulesTest, setupRules } from './research-rules.js';
import { chooseUniverse, loadUniverses, setupSymbolPicker, universeRequest } from './research-symbols.js';
import { maximizeButton, reportSections, setReportBig, setupReportKeys } from './research-report.js';
import { loadSavedList, loadTrackings, loadTrackLists, saveRow, setupSavedList } from './research-saved.js';
import { localCode } from './code-notes.js';

const POLL_MS = 2000;
const IDEAS_MS = 3000;
const MAX_IDEAS = 40; // sunucudaki research_api.MAX_IDEAS
const MAX_ROWS = 500; // G-906
const CONFIRM_MS = 4000;
const CHANCE_LIMIT = 0.05; // G-885: sunucudaki vela.validation.luck.ALPHA
const COMPARE_KEY = 'vela.arastirma.karsilastir'; // "0" ise faizli/faizsiz karşılaştırma satırları gizli
const ROLL_NOTE = 'Vadeli seri: '; // sunucudaki coverage.ROLL_PREFIX
const CASH_NAMES = { rate: 'faizli', none: 'faizsiz' };
const STATUS_NAMES = { calisiyor: 'çalışıyor', bitti: 'bitti', durduruldu: 'durduruldu', hata: 'hata' };
const DECISION_CLASSES = {
  'final testine hazır': 'hazir', 'geleceğe bakıyor': 'ciddi', 'zayıf': 'zayif', hata: 'hata', 'ölçülüyor': 'zayif', 'ölçülemedi': 'zayif',
};

const page = {
  sessionId: null, data: null, selected: null, pollTimer: null, chart: null,
  inputError: null,
  sent: null, // G-1263: Sonuç geçmişinden gönderilen strateji
  full: null, // G-906: kısa cevaplı oturumda seçili adayın tam hali
  tested: null, // G-1646: bu açılışta başlatılan son test ve o andaki kaynak ile semboller
  confirmTimer: null, refreshToken: 0,
  wishTouched: false, // kullanıcı istek kutusunu değiştirdi: silinen yazı geri gelmesin
  ideasAfter: null, ideasTimer: null, // G-1781: istek kopyalandı; bu numaradan sonraki yapay zekâ oturumu beklenir
  sort: null, // 12.12: { column, direction: 1 artan | -1 azalan }; null ise adaylar geliş sırasında
};

// --- Biçim ---------------------------------------------------------------------

const capital = (text) => text.charAt(0).toLocaleUpperCase('tr-TR') + text.slice(1);

// --- Sayfa geçişi (pages.js) -----------------------------------------------------

async function openPage() {
  page.inputError = null;
  const token = page.refreshToken;
  await Promise.all([loadUniverses(), loadSavedList(), loadTrackLists(), loadTrackings(), loadOwnCodeList(), openRules()]);
  if (page.sent) showSent('arastirma', page.sent, { onCancel: dropSent, fill: fillSent });
  if (page.sessionId === null) {
    const sessions = await fetchResearchSessions().catch(() => []);
    // Bu arada yeni araştırma başlatıldıysa (page.sessionId doldu) eski oturuma dönülmez.
    if (page.sessionId === null && token === page.refreshToken && sessions.length > 0) page.sessionId = sessions[0].id;
  }
  if (token !== page.refreshToken) return; // sayfa yüklenirken test başlatıldı: eski oturum üstüne yazılmaz
  if (page.sessionId !== null) await refresh();
  else renderStatus(null);
  waitForIdeas();
}

// --- Aday kaynağı ve evrenler -------------------------------------------------------

// G-810: aday kaynağı ("sablon", G-828 "kendi" ya da G-1781 "yapay": bağlı yapay zekâ programı); seçim saklanır. Sitede
// yapay zekâ bağlantısı yoktur.
const SOURCE_KEY = 'vela.arastirma.kaynak';
const OWN_CODE_KEY = 'vela.arastirma.kod'; // G-828: kendi yazdığın kod
const SOURCE_LABELS = { gemini: 'Gemini', yapay: 'Yapay zeka', sablon: 'Şablon', kendi: 'Kendi', parametre: 'Parametre' };
const SOURCES = document.documentElement.dataset.kip === 'web' ? ['kendi', 'sablon'] : ['kendi', 'sablon', 'yapay'];
let currentSource = 'sablon';
const chosenSource = () => currentSource;
const ownRules = () => currentSource === 'sablon' && buildsOwnRules(); // G-1642: koşulları kullanıcı kurdu
const sourceButtons = () => [...$('arastirma-kaynak').querySelectorAll('button[data-kaynak]')];
let applySource = () => {};

function markSource() {
  for (const button of sourceButtons()) button.setAttribute('aria-pressed', String(button.dataset.kaynak === currentSource));
}

/** G-828: "Kayıtlı stratejiden yükle" kutusu (strateji kaydedilince ya da sayfa açılınca yenilenir). */
async function loadOwnCodeList() {
  const select = $('arastirma-kod-yukle');
  const first = element('option', '', 'Kayıtlı stratejiden yükle…');
  first.value = '';
  const items = await fetchSavedStrategies().catch(() => []);
  select.replaceChildren(first, ...items.map((item) => {
    const option = element('option', '', item.name);
    option.value = item.file;
    option.translate = false;
    return option;
  }));
}

// İlk kullanımda kod alanına yazılan örnek (kutu boşsa); kod alanının içi çevrilmez.
const OWN_CODE_EXAMPLE = '# Fikrim: fiyat 50 günlük ortalamanın üstündeyken içeride\n'
  + '@strateji(ad="Ortalama üstü", parametreler={"n": 50})\n'
  + 'def ortalama_ustu(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n';

function setOwnCode(code) {
  const box = $('arastirma-kodu');
  box.value = code;
  try { localStorage.setItem(OWN_CODE_KEY, code); } catch { /* kod bu oturumda geçerli */ }
  if (barOf(code)) chooseBar(barOf(code)); // G-1774: kodda yazan mum seçilir
}

/** Mum düğmesine basılınca kodda yazan mum da değişir: ikisi ayrı şey söylemesin. */
function writeBar(bar) {
  const box = $('arastirma-kodu');
  if (currentSource !== 'kendi' || !barOf(box.value)) return;
  if (page.sent) box.value = withBar(box.value, bar);
  else setOwnCode(withBar(box.value, bar));
}

/** G-1263: gönderilen kodu ve sembolleri yerleştirir; dönen işlev kullanıcının kendi kodunu ve seçimlerini geri koyar.
 * Gönderilen kod saklanmaz: uygulama kapanırsa kutuya kullanıcının kendi kodu döner. */
function fillSent(sent) {
  const box = $('arastirma-kodu');
  const before = { code: box.value, source: currentSource };
  const restoreSymbols = chooseUniverse(sent);
  const restoreBar = borrowBar(barOf(sent.code) ?? '1d');
  applySource('kendi');
  box.value = sent.code;
  return () => {
    if (restoreSymbols) restoreSymbols();
    restoreBar();
    box.value = before.code;
    applySource(before.source);
  };
}

function dropSent() {
  page.sent = null;
  showSent('arastirma', null);
}

export function sendToBacktest(sent) {
  page.sent = sent;
  showPage('arastirma');
}

function setupOwnCode() {
  const box = $('arastirma-kodu');
  try { box.value = localStorage.getItem(OWN_CODE_KEY) ?? localCode(OWN_CODE_EXAMPLE); } catch { box.value = localCode(OWN_CODE_EXAMPLE); }
  box.addEventListener('input', () => { if (!page.sent) setOwnCode(box.value); });
  box.addEventListener('keydown', (event) => { // Tab girinti yazar (odak kutudan çıkmaz)
    if (event.key !== 'Tab' || event.shiftKey) return;
    event.preventDefault();
    box.setRangeText('    ', box.selectionStart, box.selectionEnd, 'end');
    if (!page.sent) setOwnCode(box.value);
  });
  const examples = $('arastirma-kod-ornek'); // G-970
  examples.append(...EXAMPLE_GROUPS.map((label, group) => {
    const node = element('optgroup');
    node.label = label;
    OWN_CODE_EXAMPLES.forEach((example, index) => {
      if (example.group !== group) return;
      const option = element('option', '', example.name);
      option.value = String(index);
      node.append(option);
    });
    return node;
  }));
  examples.addEventListener('change', () => {
    if (examples.value) dropSent();
    if (examples.value) {
      const { code } = OWN_CODE_EXAMPLES[Number(examples.value)];
      chooseBar('1d'); // örnekler günlük mum için yazıldı
      setOwnCode(localCode(code));
      $('arastirma-kod-notu').hidden = !code.includes('opsiyon('); // G-1373: oynaklık endeksi her sembolde yok
    }
    examples.value = '';
  });
  const load = $('arastirma-kod-yukle');
  load.addEventListener('change', async () => {
    if (!load.value) return;
    try {
      const { code } = await fetchSavedStrategy(load.value);
      dropSent(); // başka kod seçildi: gönderilen strateji bırakılır
      chooseBar('1d'); // satırı olmayan kayıt günlüktür
      $('arastirma-kod-notu').hidden = true;
      setOwnCode(code);
    } catch (error) {
      renderError(error.message);
    }
    load.value = '';
  });
  $('arastirma-kod-editorden').addEventListener('click', () => { dropSent(); chooseBar('1d'); setOwnCode(editorCode()); });
}

function setupSource() {
  let saved = null;
  try { saved = localStorage.getItem(SOURCE_KEY); } catch { /* varsayılan kalıplar */ }
  if (saved === 'gemini') saved = 'yapay'; // G-1781'den önceki ad
  applySource = (source, remember = false) => {
    currentSource = SOURCES.includes(source) ? source : 'sablon';
    if (remember) {
      try { localStorage.setItem(SOURCE_KEY, currentSource); } catch { /* seçim bu oturumda geçerli */ }
    }
    const own = currentSource === 'kendi';
    const single = own || ownRules(); // tek strateji: istek ve deneme sayısı yok, oturumun adı stratejinin adıdır
    $('arastirma-kod-satiri').hidden = !own;
    $('arastirma-kalip-satiri').hidden = !ownRules();
    $('kosul-kip').hidden = currentSource !== 'sablon';
    $('arastirma-istegi').hidden = currentSource !== 'yapay'; // istek yalnız yapay zekaya yazılır
    $('arastirma-baslat').textContent = single ? 'Test et' : currentSource === 'sablon' ? 'Kalıpları test et' : 'İsteği kopyala';
    if (currentSource !== 'yapay') {
      $('arastirma-yz-not').hidden = true;
      page.ideasAfter = null; // başka işe geçildi: gelen arama okunan sonucun yerini almasın
    }
    // G-903: kendi kodunda tek aday vardır, sayısı sorulmaz.
    $('arastirma-butce').closest('label').hidden = single;
    for (const note of document.querySelectorAll('#arastirma-amac-notu [data-kaynak-notu]')) {
      note.hidden = note.dataset.kaynakNotu !== currentSource;
    }
    $('arastirma-amac-notu').hidden = ownRules(); // form kendini anlatır
    // Ekranda bir hata mesajı varsa üstüne yazılmaz.
    const shown = $('arastirma-durum').dataset.durum;
    if (page.data ? shown === page.data.session.status : shown === 'bos') renderStatus(page.data);
    markPrevious();
    markSource();
  };
  for (const button of sourceButtons()) {
    button.addEventListener('click', () => {
      if (button.dataset.kaynak !== 'kendi') dropSent();
      applySource(button.dataset.kaynak, true);
      if (currentSource !== 'kendi') return;
      loadOwnCodeList(); // bu arada kaydedilen stratejiler de görünsün
      const written = barOf($('arastirma-kodu').value);
      if (written) chooseBar(written); // öbür kaynakta başka mum seçilmiş olabilir
    });
  }
  setupRules(() => applySource(currentSource));
  for (const event of ['change', 'click']) $('arastirma-evren-satiri').addEventListener(event, markPrevious);
  applySource(saved);
}

// --- Durum ve yenileme ---------------------------------------------------------

function stopPolling() {
  clearTimeout(page.pollTimer);
  page.pollTimer = null;
}

async function refresh() {
  stopPolling();
  if (page.sessionId === null) return;
  // Sadece en son istenen yenileme ekrana yazılır ve yoklamayı sürdürür (geç gelen eski cevap yok sayılır).
  const token = ++page.refreshToken;
  const sessionId = page.sessionId;
  const began = performance.now();
  let data;
  try {
    data = await fetchResearch(sessionId);
  } catch (error) {
    if (token === page.refreshToken) renderError(error.message);
    return;
  }
  if (token !== page.refreshToken) return;
  page.data = data;
  render();
  if (page.data.session.status === 'calisiyor' && document.body.dataset.sayfa === 'arastirma') {
    // G-906: binlerce adaylı oturum daha seyrek yenilenir (okuma ve çizme süresinin 10 katı arayla)
    page.pollTimer = setTimeout(refresh, Math.max(POLL_MS, 10 * (performance.now() - began)));
  }
}

function renderError(message) {
  const status = $('arastirma-durum');
  status.classList.remove('onceki');
  status.replaceChildren(element('span', '', message));
  status.dataset.durum = 'hata';
}

/** Eksik giriş uyarısı: geç gelen eski oturum cevabı üstüne yazmaz; bir sonraki "başlat"ta silinir. */
function renderInputError(message) {
  page.inputError = message;
  renderError(message);
}

const STATUS_KINDS = { bitti: 'tamam', hata: 'hata', durduruldu: 'uyari' };

function statusItem(label, value) {
  const item = element('span', '', `${label}: `);
  item.append(element('strong', '', value));
  return item;
}

/** Metni üzerine gelince (ve klavyeyle odaklanınca okuyucuda) çıkan küçük uyarı işareti. */
function warningSign(text) {
  const sign = element('span', 'uyari-isareti', '⚠');
  sign.title = text;
  sign.tabIndex = 0;
  sign.setAttribute('role', 'img');
  sign.setAttribute('aria-label', text);
  return sign;
}

/** Formdaki kaynak, semboller ve mum: ekrandaki sonuç bunlarla mı çıktı? */
const formNow = () => JSON.stringify([currentSource, ownRules(), universeRequest(), chosenBar()]);

/** G-1646: ekrandaki sonuç formdaki seçimden değilse (önceki açılıştan kaldı ya da kaynak/sembol değişti) "Önceki test" yazar. */
function markPrevious() {
  const status = $('arastirma-durum');
  const session = page.data?.session;
  status.querySelector(':scope > .onceki-arama')?.remove();
  const previous = Boolean(session) && session.status !== 'calisiyor' && status.dataset.durum === session.status && !page.inputError
    && (page.tested?.id !== session.id || page.tested.form !== formNow());
  if (previous) status.prepend(element('span', 'onceki-arama', 'Önceki test'));
  status.classList.toggle('onceki', previous);
}

function renderStatus(data) {
  const status = $('arastirma-durum');
  const running = data?.session.status === 'calisiyor';
  $('arastirma-baslat').hidden = running;
  $('arastirma-durdur').hidden = !running;
  if (page.inputError && !running) return;
  if (!data) {
    status.replaceChildren(element('span', '', 'Henüz sonuç yok.'));
    status.dataset.durum = 'bos';
    markPrevious();
    return;
  }
  const { session } = data;
  const items = [statBox('Durum', STATUS_NAMES[session.status] ?? session.status, STATUS_KINDS[session.status]),
    statBox('Deneme', `${data.evaluated} / ${session.budget}`)];
  const universe = statusItem('Evren', session.universe_name);
  items.push(universe);
  if (session.timeframe) items.push(statusItem('Mum', BAR_NAMES[session.timeframe])); // G-1712
  if (session.start_date) items.push(statusItem('Başlangıç günü', `${isoDay(session.start_date)} (önceki veri sadece göstergeleri ısıttı)`)); // G-1037
  if (data.period) {
    items.push(statusItem('Dönem', `${isoDay(data.period.start)} – ${isoDay(data.period.end)} geliştirme `
      + `(${isoDay(data.period.cutoff)} ve sonrası final, kilitli)`));
    if (data.period.early_missing) {  // G-1035: DAX/NASDAQ-100 testi sessizce 2000'den başlamış görünmesin
      items.push(statusItem('Eksik veri', '2000 öncesi yıllar bu testte yok: fiyatları indirilmemişti. Bağlantı varken yeniden test et.'));
    }
  }
  for (const text of data.period?.missing ?? []) { // G-1161, G-1520
    if (text.startsWith(ROLL_NOTE)) universe.append(' ', warningSign(text)); // G-1647: uzun not satırda yer kaplamaz
    else items.push(statusItem(...splitDataWarning(text)));
  }
  items.push(statusItem('Yöntem', 'Romano-Wolf şans testi, geleceğe bakma testi, kayan pencere 3/1 yıl'));
  // G-123: oturumun test varsayımları; kayıtlı değilse eski hesap (kapanışta işlem, faizsiz).
  const execution = ['1h', '2h', '4h'].includes(session.timeframe) ? { execution_label: 'sonraki mumun açılışı' } : {}; // G-1711
  items.push(statusItem('Varsayımlar', session.assumptions
    ? `${assumptionsLabel({ ...session.assumptions, ...execution })}${session.assumptions.cash === 'rate' ? '' : ' · nakit faizsiz'}`
    : 'eski hesap (kapanışta işlem, nakit faizsiz)'));
  const aiSession = ['gemini', 'yapay'].includes(session.source ?? 'gemini'); // "gemini": G-1781'den önceki oturumlar
  const sourceName = aiSession ? 'Yapay zekayla' : data.model;
  if (sourceName) items.push(statusItem('Kaynak', sourceName));
  if (data.candidates.length) {
    const faulty = data.candidates.filter((c) => c.error).length;
    items.push(statBox('Hatalı aday', `${faulty} / ${data.candidates.length}`, faulty ? 'uyari' : 'sifir'));
  }
  if (session.message) items.push(element('span', '', session.message));
  status.replaceChildren(...items);
  status.dataset.durum = session.status;
  markPrevious();
  // Yalnız yapay zeka oturumunun adı istektir; öbürlerininki istek kutusuna yazılmaz.
  if (!page.wishTouched && !$('arastirma-istegi').value && aiSession) $('arastirma-istegi').value = session.request;
}

// --- Aday tablosu ----------------------------------------------------------------

function windowsText(result) {
  if (!result) return '–';
  const windows = result.windows;
  if (windows.length === 0) return 'veri kısa';
  return `${windows.filter((w) => w.beat).length}/${windows.length}`;
}

/** Adayın öteki nakit varsayımıyla (faizli ↔ faizsiz) satırı; asıl satırın hemen altında (G-123). */
function comparisonRow(candidate) {
  const alt = candidate.result.alt;
  const row = element('tr', `karsilastirma-satiri${candidate.id === page.selected ? ' secili' : ''}`);
  row.dataset.karsilastirma = String(candidate.id);
  row.append(
    element('td', '', `↳ ${CASH_NAMES[alt.cash]} hesap`),
    element('td', '', decimal(alt.metrics.sharpe)),
    element('td', '', percent(alt.metrics.total_return - alt.benchmark.total_return, true)),
    element('td', '', windowsText(alt)),
    element('td', '', '–'), // şans testi ve karar sadece asıl hesapla (G-885)
    element('td', 'karar', '–'),
  );
  return row;
}

// 12.12: sütun başlığına tıklayınca sıralanır (ilk tıklama büyükten küçüğe, ikincisi tersi). Hatalı adaylar
// her sıralamada en altta kalır; faizli/faizsiz karşılaştırma satırı adayıyla birlikte taşınır.
const DECISION_RANK = { 'final testine hazır': 3, 'zayıf': 2, 'ölçülüyor': 2, 'ölçülemedi': 2, 'geleceğe bakıyor': 1, hata: 0 };
const SORT_VALUES = [
  (c) => c.name ?? '',
  (c) => c.result?.metrics.sharpe,
  (c) => (c.result ? c.result.metrics.total_return - c.result.benchmark.total_return : null),
  (c) => (c.result?.windows.length ? c.result.windows.filter((w) => w.beat).length / c.result.windows.length : null),
  (c) => c.chance_p,
  (c) => DECISION_RANK[c.decision],
];

function sortedCandidates(candidates) {
  const failed = (c) => !c.result || c.decision === 'hata';
  const sort = page.sort;
  const value = sort ? SORT_VALUES[sort.column] : null;
  const compare = (a, b) => {
    if (failed(a) !== failed(b)) return failed(a) ? 1 : -1;
    if (!value) return 0;
    const [x, y] = [value(a), value(b)];
    const [noX, noY] = [x === null || x === undefined || Number.isNaN(x), y === null || y === undefined || Number.isNaN(y)];
    if (noX || noY) return noX === noY ? 0 : noX ? 1 : -1; // değeri olmayan (ör. "veri kısa") yönden bağımsız altta
    const order = typeof x === 'string' ? x.localeCompare(y, 'tr') : x - y;
    return order * sort.direction;
  };
  return [...candidates].sort(compare); // sort kararlı: eşitlerde geliş sırası korunur
}

function updateSortHeaders() {
  $('aday-tablosu').querySelectorAll('thead th').forEach((th, index) => {
    if (page.sort?.column === index) th.setAttribute('aria-sort', page.sort.direction > 0 ? 'ascending' : 'descending');
    else th.removeAttribute('aria-sort');
  });
}

function sortBy(column) {
  const same = page.sort?.column === column;
  // Ad için ilk tıklama A→Z, sayılar için büyükten küçüğe; aynı sütuna tekrar tıklamak yönü çevirir.
  const first = column === 0 ? 1 : -1;
  page.sort = { column, direction: same ? -page.sort.direction : first };
  updateSortHeaders();
  if (page.data) renderTable(page.data.candidates);
}

function renderTable(candidates) {
  const body = $('aday-tablosu').querySelector('tbody');
  const compare = $('arastirma-karsilastir').checked;
  // G-906: binlerce kombinasyonlu parametre aramasında ilk satırlar (ve seçili aday) çizilir; tamamı Parametre aramada.
  const sorted = sortedCandidates(candidates);
  const shown = sorted.length > MAX_ROWS ? sorted.filter((c, i) => i < MAX_ROWS || c.id === page.selected) : sorted;
  const rows = shown.flatMap((candidate) => {
    const row = element('tr', candidate.id === page.selected ? 'secili' : '');
    row.dataset.aday = String(candidate.id);
    const result = candidate.result;
    const excess = result ? result.metrics.total_return - result.benchmark.total_return : null;
    const name = element('td');
    const title = element('span', '', candidate.name ?? 'Hatalı aday');
    if (candidate.name) title.translate = false; // adayın adı modelin yazdığı veridir, çevrilmez
    if (candidate.error) name.title = candidate.error;
    const origin = page.data?.session.source ?? 'gemini'; // G-810: oturumun aday kaynağı
    name.append(title, element('span', 'kaynak-etiketi', SOURCE_LABELS[origin] ?? origin));
    row.append(
      name,
      element('td', '', result ? decimal(result.metrics.sharpe) : '–'),
      element('td', '', percent(excess, true)),
      element('td', '', windowsText(result)),
      element('td', '', percent(candidate.chance_p)),
      element('td', `karar ${DECISION_CLASSES[candidate.decision] ?? ''}`, capital(candidate.decision)),
    );
    const pair = compare && result?.alt ? [row, comparisonRow(candidate)] : [row];
    for (const item of pair) {
      item.addEventListener('click', () => {
        page.selected = candidate.id;
        render();
      });
    }
    return pair;
  });
  if (rows.length === 0) {
    const row = element('tr');
    const cell = element('td', 'soluk-not', page.data?.session.status === 'calisiyor' ? 'Adaylar bekleniyor…' : 'Aday yok.');
    cell.colSpan = 6;
    row.append(cell);
    rows.push(row);
  }
  if (shown.length < sorted.length) {
    rows.push(messageRow(`${sorted.length} adayın ${shown.length} tanesi gösteriliyor; tamamı Parametre arama sayfasında.`, 6));
  }
  body.replaceChildren(...rows);
}

function defaultSelection(candidates) {
  if (candidates.some((c) => c.id === page.selected)) return page.selected;
  const ready = candidates.find((c) => c.decision === 'final testine hazır');
  if (ready) return ready.id;
  // Geçerli adaylardan şans olasılığı en düşük olan; geleceğe bakan ya da hatalı aday kendiliğinden seçilmez.
  const valid = candidates.filter((c) => c.result && c.decision !== 'geleceğe bakıyor');
  const scored = valid.sort((a, b) => (a.chance_p ?? 2) - (b.chance_p ?? 2));
  return (scored[0] ?? candidates[0])?.id ?? null;
}

// --- Seçili aday -----------------------------------------------------------------

function check(kind, mark, text) {
  const item = element('li', kind);
  item.append(element('span', 'isaret', mark), element('span', '', text));
  return item;
}

function checks(candidate, trials) {
  const result = candidate.result;
  const list = element('ul', 'denetimler');
  if (!result) {
    list.append(check('olumsuz', '✗', `Hata: ${candidate.error}`));
    return list;
  }
  if (candidate.smoothed?.length > 0) { // G-1030: eski aday
    list.append(check('olumsuz', '✗', `Geleceğe bakıyor: ${candidate.smoothed.join(', ')} serisinin geçmiş değerleri `
      + 'sonradan değişiyor. Bu sonuç gerçekte elde edilemez.'));
  } else if (result.lookahead.length > 0) {
    list.append(check('olumsuz', '✗', `Geleceğe bakıyor: ${result.lookahead.length} günde ileriki veriyi kullanıyor `
      + `(ilk: ${isoDay(result.lookahead[0])}). Bu sonuç gerçekte elde edilemez.`));
  } else {
    list.append(check('tamam', '✓', 'Geleceğe bakma testi geçti'));
  }
  const windows = result.windows;
  const beaten = windows.filter((w) => w.beat).length;
  if (windows.length === 0) {
    list.append(check('dikkat', '!', 'Kayan pencere: geliştirme dönemi kısa (3 yıl eğitim + 1 yıl test gerekir)'));
  } else {
    list.append(check(2 * beaten >= windows.length ? 'tamam' : 'dikkat', 2 * beaten >= windows.length ? '✓' : '!',
      windowsSummary(windows)));
  }
  const { chance_p: chance, edge } = candidate;
  if (candidate.decision === 'ölçülüyor') {
    list.append(check('bilgi', '…', 'Şans testi arama bitince yapılır (bütün adaylar birlikte ölçülür)'));
  } else if (candidate.decision === 'ölçülemedi') {
    list.append(check('dikkat', '!', 'Şans testi yapılamadı: faiz ya da kur verisi alınamadı; sayfa yeniden açılınca denenir'));
  } else if (chance === null || chance === undefined) {
    list.append(check('dikkat', '!', "Şans testi yapılamadı: veri bir yıldan kısa ya da aynı piyasa riskindeki al-tut'tan farkı yok"));
  } else {
    list.append(check(chance <= CHANCE_LIMIT ? 'tamam' : 'dikkat', chance <= CHANCE_LIMIT ? '✓' : '!',
      `Şansla çıkma olasılığı ${percent(chance)} (${trials} deneme hesaba katıldı; en çok ${percent(CHANCE_LIMIT)} olmalı)`));
    list.append(check('bilgi', '≈', `Aynı piyasa riskindeki al-tut'a göre yılda ${percent(edge, true)}`));
  }
  const cost = result.cost;
  list.append(check(beats(cost.excess_at_double, 0) ? 'tamam' : 'dikkat', beats(cost.excess_at_double, 0) ? '✓' : '!',
    `İşlem maliyeti ${cost.double_cost_bps} bps olunca al-tut'a fark ${percent(cost.excess, true)} → `
    + `${percent(cost.excess_at_double, true)}`));
  if (result.real) { // enflasyondan arındırılmış sonuç (veri varsa; yoksa nedeni notlarda)
    list.append(check('bilgi', '≈', `Reel getiri ${percent(result.metrics.real_total_return, true)} `
      + `(al-tut ${percent(result.benchmark.real_total_return, true)}; dönem enflasyonu ${percent(result.real.inflation, true)}, `
      + `${result.real.title})`));
  }
  if (result.alt) { // G-123: aynı adayın öteki nakit varsayımıyla sonucu
    const { alt } = result;
    list.append(check('bilgi', '≈', `${capital(CASH_NAMES[alt.cash])} hesapla: getiri ${percent(alt.metrics.total_return, true)} `
      + `(asıl hesapta ${percent(result.metrics.total_return, true)}), Sharpe ${decimal(alt.metrics.sharpe)} `
      + `(asıl ${decimal(result.metrics.sharpe)}); karar asıl hesapla verilir`));
  }
  for (const text of result.missing ?? []) list.append(check('olumsuz', '!', text)); // G-1161
  for (const text of result.notes ?? []) list.append(check('bilgi', 'i', text));
  if (candidate.final) {
    const final = candidate.final;
    const altText = final.alt
      ? `; ${CASH_NAMES[final.alt.cash]} hesapla getiri ${percent(final.alt.metrics.total_return, true)}, Sharpe ${decimal(final.alt.metrics.sharpe)}`
      : '';
    list.append(check(beats(final.metrics.total_return, final.benchmark.total_return) ? 'tamam' : 'olumsuz', '■',
      `Final dönem (${isoDay(final.first_date)} – ${isoDay(final.last_date)}): getiri ${percent(final.metrics.total_return, true)}, `
      + `al-tut ${percent(final.benchmark.total_return, true)}, Sharpe ${decimal(final.metrics.sharpe)}${altText}`
      + (final.real ? `; reel getiri ${percent(final.metrics.real_total_return, true)}` : '')));
  } else {
    list.append(check('bekliyor', '○', 'Final dönem: henüz açılmadı'));
  }
  return list;
}

function renderChart(container, result) {
  page.chart?.remove();
  page.chart = result ? equityChart(container, result.curves) : null;
}

/** Rapor büyüyüp küçülünce sermaye eğrisi yeni genişliğe sığdırılır (G-770). */
function fitChart() {
  requestAnimationFrame(() => { if (page.chart) fitCurve(page.chart); });
}

function resetConfirm(button) {
  clearTimeout(page.confirmTimer);
  delete button.dataset.onay;
  button.textContent = 'Final dönemde bir kez test et';
}

function renderDetail(candidate, trials) {
  const detail = $('aday-detay');
  if (!candidate) {
    renderChart(null, null);
    detail.replaceChildren(element('p', 'soluk-not', 'Bir aday seçince kodu, sermaye eğrisi ve denetimleri burada görünür.'));
    setReportBig(false); // küçültme düğmesi yok: büyük görünüm kalmasın
    return;
  }
  const header = element('div', 'detay-baslik');
  const title = element('strong', '', candidate.name ?? 'Hatalı aday');
  if (candidate.name) title.translate = false;
  const side = element('span', 'detay-baslik-sag');
  side.append(element('span', `karar ${DECISION_CLASSES[candidate.decision] ?? ''}`, capital(candidate.decision)),
    maximizeButton(fitChart)); // G-770: rapor bütün sayfada
  header.append(title, side);
  const { universe, universe_name: universeName, timeframe } = page.data.session;
  const ownBar = { ...candidate, code: withBar(candidate.code, timeframe) }; // G-1774: gittiği her yerde aynı mumda çalışır
  const code = element('pre', 'aday-kodu', localCode(ownBar.code));
  code.id = 'aday-kodu';
  code.translate = false; // kodun kendisi çevrilmez; hazır yorum satırları sayfanın dilinde (G-1359)
  const chartLabel = element('div', 'grafik-etiketi', `Sermaye eğrisi · strateji (beyaz) ve al-tut (gri, ${universeName}${universe.length === 1 ? '' : ' eşit ağırlıklı'})`);
  const chart = element('div', 'aday-grafigi');
  chart.id = 'aday-grafigi';

  const finalButton = element('button', 'dugme birincil', 'Final dönemde bir kez test et');
  finalButton.type = 'button';
  finalButton.id = 'final-test-et';
  finalButton.disabled = Boolean(candidate.final) || !candidate.result || candidate.decision === 'geleceğe bakıyor';
  finalButton.addEventListener('click', () => finalPressed(finalButton, candidate.id));
  const workshop = element('button', 'dugme', 'Atölyede aç');
  workshop.type = 'button';
  workshop.id = 'atolyede-ac';
  workshop.addEventListener('click', () => openInWorkshop(localCode(ownBar.code)));
  // G-540: fikir tek evrene şansla uymuş olabilir; aynı kodu başka listelerde dene (Çapraz test sekmesi).
  const cross = element('button', 'dugme', 'Başka sembollerde test et');
  cross.type = 'button';
  cross.id = 'capraza-gonder';
  const hourly = HOURLY_BARS.includes(timeframe); // saatlikte çapraz test yok, final dönemi hiç açılmaz
  cross.disabled = !candidate.result || hourly;
  if (hourly) cross.title = 'Çapraz test saatlik mumla çalışmaz.';
  cross.addEventListener('click', () => openCrossTest(candidate, page.data.session));
  const buttons = element('div', 'detay-dugmeleri');
  buttons.append(...(hourly ? [] : [finalButton]), cross, workshop);

  const note = hourly ? '' : element('p', 'soluk-not', 'Final dönem her aday için bir kez açılır; sonuca bakıp stratejiyi değiştirmek '
    + 'aşırı uyuma yol açar.');
  // G-770: grafik, ayrıntılı rapor, denetimler, kod; büyütülünce bölümler yan yana dizilir (CSS).
  const parts = [header];
  if (candidate.result) parts.push(chartLabel, chart);
  parts.push(...reportSections(candidate));
  parts.push(element('h4', 'rapor-basligi', 'Denetimler'), checks(candidate, trials));
  parts.push(element('h4', 'rapor-basligi', 'Kod'), code, buttons, note,
    hourly ? element('p', 'soluk-not', 'Saatlik strateji takibe, alarma ve çapraz teste alınamaz: orada yalnız günlük ve haftalık mum var.') : '');
  // G-771: adayı adlandırıp kaydet (sol taraftaki "Kayıtlı stratejiler"e eklenir); başlığın hemen altında
  parts.splice(1, 0, saveRow(ownBar, page.data.session));
  detail.replaceChildren(...parts);
  renderChart(chart, candidate.result);
}

async function finalPressed(button, candidateId) {
  if (button.dataset.onay !== 'bekliyor') {
    button.dataset.onay = 'bekliyor';
    button.textContent = 'Emin misin? Tekrar bas: final dönemi bir kez açılır';
    page.confirmTimer = setTimeout(() => resetConfirm(button), CONFIRM_MS);
    return;
  }
  resetConfirm(button);
  button.disabled = true;
  button.textContent = 'Final testi çalışıyor…';
  try {
    await runFinalTest(candidateId);
  } catch (error) {
    renderError(error.message);
  }
  await refresh();
}

function render() {
  const data = page.data;
  renderStatus(data);
  if (!data) return;
  page.selected = defaultSelection(data.candidates);
  renderTable(data.candidates);
  const chosen = data.candidates.find((c) => c.id === page.selected);
  if (chosen?.result?.partial) loadFullCandidate(chosen);
  else renderDetail(chosen, data.trials);
}

/** G-906: çok adaylı oturumda cevap kısadır; seçilen adayın eğrileri ve ayrıntıları ayrıca okunur (bir kez). */
async function loadFullCandidate(chosen) {
  const known = page.full?.id === chosen.id ? page.full : null;
  const { data } = page;
  let full = known;
  if (!full) {
    try {
      full = await fetchResearchCandidate(chosen.id);
    } catch (error) {
      if (page.data === data && page.selected === chosen.id) renderError(error.message);
      return;
    }
    if (page.data !== data || page.selected !== chosen.id) return; // bu arada başka aday ya da oturum açıldı
    page.full = full;
  }
  renderDetail({ ...chosen, result: full.result, final: chosen.final }, data.trials);
}

// --- Başlat, durdur, atölyeye taşı -----------------------------------------------

/** G-1781: bağlı yapay zekâ programına yapıştırılacak istek: isteğin kendisi ve sayfadaki ayarlar. */
function ideasRequest(wish) {
  const settings = { mode: 'ideas', note: wish.slice(0, 500), ...testSettings() };
  const count = Math.min(MAX_IDEAS, Math.max(1, Number.parseInt($('arastirma-butce').value, 10) || MAX_IDEAS));
  return [
    t("Velmast'ın MCP araçlarıyla farklı stratejiler yaz ve test et."),
    `${t('İstek')}: ${wish}`,
    t('1. Rehberin "code" ve "results" konularını oku.'),
    t(`2. En çok ${count} farklı strateji yaz; her birinin bir gerekçesi olsun.`),
    t('3. Hepsini tek bir start_search ile test et; kodları "codes" alanına, şu ayarlarla:'),
    JSON.stringify(settings),
    t('4. Sonucu kısaca anlat: hangisi şans testini geçti, hangisi geçmedi.'),
  ].join('\n');
}

function testSettings() {
  const cost = Number.parseFloat($('arastirma-maliyet').value);
  return {
    ...universeRequest(), // G-570: liste ya da elle seçilen hisseler
    timeframe: chosenBar(), // G-1712
    cost_bps: Number.isFinite(cost) && cost >= 0 ? cost : 10,
    ...($('arastirma-baslangic').value && { start: $('arastirma-baslangic').value }), // G-1037
    assumptions: getAssumptions(), // G-123: strateji paneliyle aynı varsayımlar ("⚙")
  };
}

async function requestIdeas() {
  page.inputError = null;
  const wish = $('arastirma-istegi').value.trim();
  if (!wish) {
    renderInputError('Önce isteğini yaz.');
    return;
  }
  const { symbols } = universeRequest();
  if (symbols && !symbols.length) {
    renderInputError('Önce test edilecek en az bir hisse ekle.');
    return;
  }
  renderStatus(page.data); // önceki uyarı kalmasın
  let sessions;
  try {
    sessions = await fetchResearchSessions(); // istekten sonra başlayan arama bundan yenidir
  } catch (error) {
    renderInputError(error.message);
    return;
  }
  const given = await giveAiRequest($('arastirma-yz-not'), ideasRequest(wish),
    'İstek kopyalandı. Yapay zeka programına yapıştır; sonuçlar hazır olunca burada açılır.');
  if (!given || currentSource !== 'yapay') return;
  page.ideasAfter = sessions[0]?.id ?? 0;
  waitForIdeas();
}

/** İstek kopyalandıysa yapay zekânın başlattığı arama bu sayfada kendiliğinden açılır. */
function waitForIdeas() {
  clearTimeout(page.ideasTimer);
  if (page.ideasAfter === null || document.body.dataset.sayfa !== 'arastirma') return;
  page.ideasTimer = setTimeout(async () => {
    if (page.ideasAfter === null) return;
    const sessions = await fetchResearchSessions().catch(() => []);
    const found = page.ideasAfter === null ? null : sessions.find((item) => item.source === 'yapay' && item.id > page.ideasAfter);
    if (!found) {
      waitForIdeas();
      return;
    }
    page.ideasAfter = null;
    $('arastirma-yz-not').hidden = true;
    page.tested = { id: found.id, form: formNow() };
    page.sessionId = found.id;
    page.selected = null;
    await refresh();
  }, IDEAS_MS);
}

async function start() {
  if (currentSource === 'yapay') {
    await requestIdeas();
    return;
  }
  page.inputError = null;
  page.ideasAfter = null;
  const button = $('arastirma-baslat');
  const built = ownRules();
  const source = built ? 'kendi' : chosenSource();
  let request = ''; // kalıp taramasına adını sunucu verir
  let code = source === 'kendi' && !built ? $('arastirma-kodu').value.trim() : '';
  if (source === 'kendi' && !built && !code) {
    renderInputError('Önce strateji kodunu yaz ya da kayıtlı bir stratejiyi yükle.');
    return;
  }
  if (barOf(code) && barOf(code) !== chosenBar()) { // saatlik kod, kripto olmayan sembol: günlüğe dönmez
    renderInputError('Bu kod saatlik mumla çalışıyor: kripto sembol seç ya da Mum seçimini değiştir.');
    return;
  }
  const settings = testSettings();
  if (settings.symbols && !settings.symbols.length) {
    renderInputError('Önce test edilecek en az bir hisse ekle.');
    return;
  }
  const budget = Number.parseInt($('arastirma-butce').value, 10);
  const form = formNow();
  button.disabled = true;
  stopPolling();
  ++page.refreshToken; // önceki oturumun gecikmiş cevabı ekrana yazılmasın
  const status = $('arastirma-durum');
  status.replaceChildren(element('span', '', 'Başlatılıyor…'));
  status.dataset.durum = 'calisiyor';
  markPrevious();
  status.scrollIntoView({ block: 'start' }); // alçak pencerede durum ve sonuç ekranın altında kalmasın
  try {
    if (built) {
      const rules = await rulesTest();
      code = rules.code;
      request = `Kendi koşullarım: ${rules.name}`;
    }
    const { session_id: sessionId } = await startResearch({
      request,
      source,
      ...(code ? { code } : {}),
      ...settings,
      budget: Number.isFinite(budget) ? budget : 40,
      ...sentFields(page.sent),
    });
    page.tested = { id: sessionId, form };
    page.sessionId = sessionId;
    page.selected = null;
    await refresh();
  } catch (error) {
    renderError(error.message);
  } finally {
    button.disabled = false;
  }
}

async function stop() {
  if (page.sessionId === null) return;
  try {
    await stopResearch(page.sessionId);
  } catch (error) {
    renderError(error.message);
  }
}

function openInWorkshop(code) {
  const editor = $('strateji-kodu');
  if (editor) {
    editor.value = code;
    editor.dispatchEvent(new Event('input')); // strateji paneli kodu saklar (G-095)
  }
  expandPanel();
  showPage(null);
}

/** G-830: Parametre arama sekmesinden: oturumu ve adayı seçip Strateji fikirlerini açar (rapor, kaydet, final). */
export function openResearchCandidate(sessionId, candidateId) {
  stopPolling();
  ++page.refreshToken;
  page.ideasAfter = null;
  $('arastirma-yz-not').hidden = true;
  page.sessionId = sessionId;
  page.selected = candidateId;
  page.data = null;
  showPage('arastirma');
}

export function setupResearchPage() {
  $('arastirma-istegi').addEventListener('input', () => { page.wishTouched = true; });
  bindPageButton('arastirma', openPage);
  function closeSettings() {
    const settings = $('arastirma-ayarlar');
    const settingsButton = $('arastirma-ayarlar-dugmesi');
    if (settings) settings.hidden = true;
    if (settingsButton) settingsButton.setAttribute('aria-expanded', 'false');
  }
  onPageChange((now, previous) => {
    if (previous === 'arastirma') {
      stopPolling(); // sayfadan çıkınca yoklama durur
      clearTimeout(page.ideasTimer);
      setReportBig(false); // G-770: dönüşte aday tablosu ve üst kısım görünür olsun
      closeSettings();
    }
  });
  setupReportKeys(fitChart);
  setupSavedList(openInWorkshop);
  setupSymbolPicker();
  setupBars(writeBar);
  setupSource();
  setupOwnCode();
  $('arastirma-baslat').addEventListener('click', start);
  $('arastirma-durdur').addEventListener('click', stop);
  $('arastirma-istegi').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') start();
  });
  const compare = $('arastirma-karsilastir');
  try { compare.checked = localStorage.getItem(COMPARE_KEY) !== '0'; } catch { /* saklama kapalı: varsayılan açık */ }
  compare.addEventListener('change', () => {
    try { localStorage.setItem(COMPARE_KEY, compare.checked ? '1' : '0'); } catch { /* seçim bu oturumda geçerli */ }
    if (page.data) renderTable(page.data.candidates);
  });
  $('aday-tablosu').querySelectorAll('thead th').forEach((th, index) => {
    th.classList.add('siralanir');
    th.addEventListener('click', () => sortBy(index));
  });
  const settingsButton = $('arastirma-ayarlar-dugmesi');
  const settings = $('arastirma-ayarlar');
  settingsButton.addEventListener('click', (event) => {
    event.stopPropagation();
    const open = settings.hidden;
    settings.hidden = !open;
    settingsButton.setAttribute('aria-expanded', String(open));
  });
  document.addEventListener('pointerdown', (event) => {
    if (settings.hidden) return;
    const modal = $('varsayim-penceresi');
    if (modal && modal.open) return;
    if (settings.contains(event.target) || settingsButton.contains(event.target)) return;
    closeSettings();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !settings.hidden) {
      const modal = $('varsayim-penceresi');
      if (modal && modal.open) return;
      closeSettings();
    }
  });
}
