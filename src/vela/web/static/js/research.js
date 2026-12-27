// Geriye dönük test sayfası (G-099): ne deneneceği, ayarlar, durum ve aday tablosu. G-1851: adaya basınca özeti altında
// kayarak açılır, "Raporu aç" büyüyen rapor penceresini açar (history-detail.js); sağda ayrı rapor kolonu yoktur.
// Hesaplar sunucuda (G-097, G-098); bu modül sadece gösterir. Çalışan araştırma birkaç saniyede bir yenilenir.

import { expandPanel } from './panel-collapse.js';
import {
  fetchResearchSessions, fetchResearch, startResearch, stopResearch,
  fetchSavedStrategies, fetchSavedStrategy,
} from './api.js';
import { bindPageButton, onPageChange, showPage } from './pages.js';
import { beats, percent, decimal, isoDay, tone } from './format.js';
import { $, element, messageRow, splitDataWarning, tipMark } from './dom.js';
import { getAssumptions, assumptionsLabel } from './assumptions.js';
import { EXAMPLE_GROUPS, OWN_CODE_EXAMPLES } from './own-code-examples.js';
import { historySummary, showReport } from './history-detail.js';
import { sentFields, showSent } from './sent-test.js';
import { giveAiRequest } from './ai-request.js';
import { t } from './i18n.js';
import { barOf, editorCode, withBar } from './bar-line.js';
import { BAR_NAMES, borrowBar, choose as chooseBar, chosenBar, setupBars } from './research-bars.js';
import { buildsOwnRules, chosenMode, modeButtons, openRules, rulesTest, setupRules } from './research-rules.js';
import { chooseUniverse, loadUniverses, setupSymbolPicker, universeRequest } from './research-symbols.js';
import { runItem } from './report-source.js';
import { reportIsOpen } from './report-window.js';
import { candidateActions } from './research-candidate.js';
import { loadSavedList, loadTrackings, loadTrackLists, setupSavedList } from './research-saved.js';
import { setupTabs, showCount, showTab } from './research-tabs.js';
import { rowSummaries } from './row-summary.js';
import { localCode } from './code-notes.js';

const POLL_MS = 2000;
const IDEAS_MS = 3000;
const MAX_IDEAS = 40; // sunucudaki research_api.MAX_IDEAS
const MAX_ROWS = 500; // G-906
const COLUMNS = 7;
const COMPARE_KEY = 'vela.arastirma.karsilastir'; // "0" ise faizli/faizsiz karşılaştırma satırları gizli
const ROLL_NOTE = 'Vadeli seri: '; // sunucudaki coverage.ROLL_PREFIX
const CASH_NAMES = { rate: 'faizli', none: 'faizsiz' };
const STATUS_NAMES = { calisiyor: 'çalışıyor', bitti: 'bitti', durduruldu: 'durduruldu', hata: 'hata' };
const DECISION_CLASSES = {
  'final testine hazır': 'hazir', 'geleceğe bakıyor': 'ciddi', 'zayıf': 'zayif', hata: 'hata', 'ölçülüyor': 'zayif', 'ölçülemedi': 'zayif',
};

const page = {
  sessionId: null, data: null, pollTimer: null,
  wanted: null, // özeti açılacak aday (başka sayfadan gelindi); oturum gelince açılır
  settled: null, // tek adayı kendiliğinden açılmış oturum: kullanıcı kapatınca yeniden açılmasın
  inputError: null,
  sent: null, // G-1263: Sonuç geçmişinden gönderilen strateji
  tested: null, // G-1646: bu açılışta başlatılan son test ve o andaki kaynak ile semboller
  refreshToken: 0,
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
const SOURCES = document.documentElement.dataset.kip === 'web' ? ['kendi', 'sablon'] : ['kendi', 'sablon', 'yapay'];
let currentSource = 'sablon';
const chosenSource = () => currentSource;
const ownRules = () => currentSource === 'sablon' && buildsOwnRules(); // G-1642: koşulları kullanıcı kurdu
const sourceButtons = () => [...$('arastirma-kaynak').querySelectorAll('button[data-kaynak]')];
let applySource = () => {};

function markSource() {
  for (const button of sourceButtons()) button.setAttribute('aria-pressed', String(button.dataset.kaynak === currentSource));
  for (const button of modeButtons()) {
    button.setAttribute('aria-pressed', String(currentSource === 'sablon' && button.dataset.kip === chosenMode()));
  }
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
    $('arastirma-istegi').hidden = currentSource !== 'yapay'; // istek yalnız yapay zekaya yazılır
    $('arastirma-baslat').textContent = single ? 'Test et' : currentSource === 'sablon' ? 'İndikatörleri test et' : 'İsteği kopyala';
    if (currentSource !== 'yapay') {
      $('arastirma-yz-not').hidden = true;
      page.ideasAfter = null; // başka işe geçildi: gelen arama okunan sonucun yerini almasın
    }
    // G-903: kendi kodunda tek aday vardır, sayısı sorulmaz.
    $('arastirma-butce').closest('label').hidden = single;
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
  // Koşul düğmeleri kaynak düğmeleriyle aynı satırdadır: birine basmak kaynağı da seçer (hâlini research-rules.js değiştirir).
  for (const button of modeButtons()) {
    button.addEventListener('click', () => {
      if (currentSource === 'sablon') return;
      dropSent();
      applySource('sablon', true);
    });
  }
  setupRules(() => applySource(currentSource));
  for (const event of ['change', 'click']) $('arastirma-evren-satiri').addEventListener(event, markPrevious);
  $('arastirma-mum').addEventListener('click', markPrevious);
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

/** Hata "Test et"in altında, sonucun durumu sekmelerin sağında yazar: uzun formda uyarı ekranın dışında kalmasın. */
function placeStatus(warning) {
  const status = $('arastirma-durum');
  const place = $(warning ? 'arastirma-uyari' : 'arastirma-sonuc-durumu');
  if (status.parentElement !== place) place.append(status);
  return status;
}

function renderError(message) {
  const status = placeStatus(true);
  status.classList.remove('onceki');
  status.replaceChildren(element('span', '', message));
  status.dataset.durum = 'hata';
}

/** Eksik giriş uyarısı: geç gelen eski oturum cevabı üstüne yazmaz; bir sonraki "başlat"ta silinir. */
function renderInputError(message) {
  page.inputError = message;
  renderError(message);
}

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

/** Sonucun ne olduğu: evren ve yıllar; ayrıntısı "?"te (G-1851). */
function renderStatus(data) {
  const running = data?.session.status === 'calisiyor';
  $('arastirma-baslat').hidden = running;
  $('arastirma-durdur').hidden = !running;
  if (page.inputError && !running) return;
  const status = placeStatus(false);
  if (!data) {
    status.replaceChildren();
    status.dataset.durum = 'bos';
    markPrevious();
    return;
  }
  const { session } = data;
  const progress = `${data.evaluated} / ${session.budget}`;
  const shown = [];
  const details = [statusItem('Durum', STATUS_NAMES[session.status] ?? session.status), statusItem('Deneme', progress)];
  if (running) {
    $('arastirma-durdur').replaceChildren('Durdur', element('span', 'sayi', progress));
    shown.push(element('span', '', progress));
  } else {
    shown.push(element('span', '', session.universe_name));
    if (data.period) shown.push(element('span', '', `${data.period.start.slice(0, 4)}–${data.period.end.slice(0, 4)}`));
  }
  details.push(statusItem('Evren', session.universe_name));
  if (session.timeframe) details.push(statusItem('Mum', BAR_NAMES[session.timeframe])); // G-1712
  if (session.start_date) details.push(statusItem('Başlangıç günü', `${isoDay(session.start_date)} (önceki veri sadece göstergeleri ısıttı)`)); // G-1037
  if (data.period) {
    details.push(statusItem('Dönem', `${isoDay(data.period.start)} – ${isoDay(data.period.end)} geliştirme `
      + `(${isoDay(data.period.cutoff)} ve sonrası final, kilitli)`));
    if (data.period.early_missing) {  // G-1035: DAX/NASDAQ-100 testi sessizce 2000'den başlamış görünmesin
      const text = '2000 öncesi yıllar bu testte yok: fiyatları indirilmemişti. Bağlantı varken yeniden test et.';
      shown.push(warningSign(text));
      details.push(statusItem('Eksik veri', text));
    }
  }
  for (const text of data.period?.missing ?? []) { // G-1161, G-1520; vadeli serisi (G-1647) sonucu bozmaz, yalnız bilgidir
    if (!text.startsWith(ROLL_NOTE)) shown.push(warningSign(text));
    details.push(statusItem(...splitDataWarning(text)));
  }
  details.push(statusItem('Yöntem', 'Romano-Wolf şans testi, geleceğe bakma testi, kayan pencere 3/1 yıl'));
  // G-123: oturumun test varsayımları; kayıtlı değilse eski hesap (kapanışta işlem, faizsiz).
  const execution = ['1h', '2h', '4h'].includes(session.timeframe) ? { execution_label: 'sonraki mumun açılışı' } : {}; // G-1711
  details.push(statusItem('Varsayımlar', session.assumptions
    ? `${assumptionsLabel({ ...session.assumptions, ...execution })}${session.assumptions.cash === 'rate' ? '' : ' · nakit faizsiz'}`
    : 'eski hesap (kapanışta işlem, nakit faizsiz)'));
  const aiSession = ['gemini', 'yapay'].includes(session.source ?? 'gemini'); // "gemini": G-1781'den önceki oturumlar
  const sourceName = aiSession ? 'Yapay zekayla' : data.model;
  if (sourceName) details.push(statusItem('Kaynak', sourceName));
  if (data.candidates.length) details.push(statusItem('Hatalı aday', `${data.candidates.filter((c) => c.error).length} / ${data.candidates.length}`));
  if (session.message) (session.status === 'bitti' ? details : shown).push(element('span', '', session.message));
  status.replaceChildren(...shown, tipMark(...details));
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
  const { alt } = candidate.result;
  const row = element('tr', 'karsilastirma-satiri');
  row.dataset.karsilastirma = String(candidate.id);
  row.append(
    element('td', '', `${CASH_NAMES[alt.cash]} hesap`),
    element('td', '', decimal(alt.metrics.sharpe)),
    element('td', '', percent(alt.metrics.total_return - alt.benchmark.total_return, true)),
    element('td', '', windowsText(alt)),
    element('td', '', '–'), // şans testi ve karar sadece asıl hesapla (G-885)
    element('td', '', String(alt.metrics.trades ?? '–')),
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
  (c) => c.result?.metrics.trades,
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

/** Adayın adı ve sayıları; ad klavyeyle de özeti açar. */
function nameCell(candidate) {
  const cell = element('td');
  const box = element('div', 'strateji-adi');
  const name = element('button', 'satir-adi', candidate.name ?? 'Hatalı aday');
  name.type = 'button';
  name.dataset.uc = 'ad';
  name.title = candidate.error || 'Özeti aç ya da kapat';
  if (candidate.name) name.translate = false; // adayın adı modelin yazdığı veridir, çevrilmez
  box.append(name);
  const params = Object.entries(candidate.code_params ?? {});
  if (params.length) {
    const values = element('small', '', params.map(([, value]) => value).join(' / '));
    values.title = params.map(([key, value]) => `${key} = ${value}`).join(', ');
    values.translate = false;
    box.append(values);
  }
  cell.append(box);
  return cell;
}

function candidateRow(candidate) {
  const { result } = candidate;
  const row = element('tr', 'tiklanir');
  row.dataset.aday = String(candidate.id);
  const excess = result ? result.metrics.total_return - result.benchmark.total_return : null;
  row.append(
    nameCell(candidate),
    element('td', result && beats(result.metrics.sharpe, result.benchmark.sharpe) ? 'iyi' : 'parlak', result ? decimal(result.metrics.sharpe) : '–'),
    element('td', excess === null ? '' : tone(excess), percent(excess, true)),
    element('td', '', windowsText(result)),
    element('td', 'soluk', percent(candidate.chance_p)),
    element('td', '', String(result?.metrics.trades ?? '–')),
    element('td', `karar ${DECISION_CLASSES[candidate.decision] ?? ''}`, capital(candidate.decision)),
  );
  return row;
}

const candidateOf = (row) => row.dataset.aday ?? row.dataset.karsilastirma;

const summaries = rowSummaries({
  table: $('aday-tablosu'),
  keyOf: candidateOf,
  build: (id) => {
    const candidate = page.data?.candidates.find((item) => String(item.id) === id);
    return candidate ? historySummary(runItem(page.data.session, candidate), tools) : null;
  },
});

/** Özetin ve raporun sayfadan istedikleri (history-detail.js). */
const tools = {
  actions: (source) => candidateActions(source, { openInEditor, onFinal: finalOpened }),
  fail: (error) => renderError(error.message),
  source: ({ candidate_id: id }) => {
    const row = $('aday-tablosu').querySelector(`tr[data-aday="${id}"]`); // arama sürerken tablo yeniden çizilir
    if (!row) return null;
    return summaries.key() === String(id) ? [row, summaries.node()] : [row];
  },
};

function renderTable(candidates) {
  const compare = $('arastirma-karsilastir').checked;
  // G-906: binlerce kombinasyonlu parametre aramasında ilk satırlar (ve açık aday) çizilir; tamamı Parametre aramada.
  const sorted = sortedCandidates(candidates);
  const kept = page.wanted ?? summaries.key();
  const shown = sorted.length > MAX_ROWS ? sorted.filter((c, i) => i < MAX_ROWS || String(c.id) === kept) : sorted;
  const rows = shown.flatMap((candidate) => {
    const pair = [candidateRow(candidate), ...(compare && candidate.result?.alt ? [comparisonRow(candidate)] : [])];
    for (const row of pair) row.addEventListener('click', () => summaries.toggle(String(candidate.id)));
    return pair;
  });
  if (rows.length === 0) rows.push(messageRow(page.data?.session.status === 'calisiyor' ? 'Adaylar bekleniyor…' : 'Aday yok.', COLUMNS));
  if (shown.length < sorted.length) {
    rows.push(messageRow(`${sorted.length} adayın ${shown.length} tanesi gösteriliyor; tamamı Parametre arama sayfasında.`, COLUMNS));
  }
  summaries.draw(rows);
  showCount('aday', candidates.length);
}

/** Başka sayfadan istenen aday ya da oturumun tek adayı kendiliğinden açılır; çok adayda tablo kapalı başlar. */
function openWanted({ session, candidates }) {
  const id = page.wanted;
  const done = session.status !== 'calisiyor';
  if (id !== null) {
    page.wanted = null;
    page.settled = session.id;
    if (summaries.key() !== id) {
      summaries.close(false);
      summaries.show(id, { sliding: false });
    }
  } else if (done && page.settled !== session.id) {
    page.settled = session.id;
    if (candidates.length === 1 && summaries.key() === null) summaries.show(String(candidates[0].id), { sliding: false, scroll: false });
  }
}

/** Final sonucu kaydedildi: tablo, açık özet ve açıksa rapor yeni sonuçla çizilir. */
async function finalOpened(id) {
  await refresh();
  const candidate = page.data?.candidates.find((item) => item.id === id);
  if (!candidate) return;
  if (summaries.key() === String(id)) {
    summaries.close(false);
    summaries.show(String(id), { sliding: false, scroll: false });
  }
  if (reportIsOpen()) await showReport(runItem(page.data.session, candidate), tools).catch(tools.fail);
}

function render() {
  const { data } = page;
  renderStatus(data);
  if (!data) return;
  renderTable(data.candidates);
  openWanted(data);
}

// --- Başlat, durdur, editöre taşı -----------------------------------------------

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
    showTab('aday');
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
  const status = placeStatus(false);
  status.replaceChildren(element('span', '', 'Başlatılıyor…'));
  status.dataset.durum = 'calisiyor';
  markPrevious();
  status.scrollIntoView({ block: 'nearest' }); // alçak pencerede durum ve sonuç ekranın altında kalmasın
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
    showTab('aday');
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

function openInEditor(code) {
  const editor = $('strateji-kodu');
  if (editor) {
    editor.value = code;
    editor.dispatchEvent(new Event('input')); // strateji paneli kodu saklar (G-095)
  }
  expandPanel();
  showPage(null);
}

/** G-830: başka sayfadan: oturumu açar, adayın özetini gösterir (kaydet, final). */
export function openResearchCandidate(sessionId, candidateId) {
  stopPolling();
  ++page.refreshToken;
  page.ideasAfter = null;
  $('arastirma-yz-not').hidden = true;
  page.sessionId = sessionId;
  page.wanted = String(candidateId);
  page.data = null;
  showTab('aday');
  showPage('arastirma');
}

export function setupResearchPage() {
  $('arastirma-istegi').addEventListener('input', () => { page.wishTouched = true; });
  bindPageButton('arastirma', openPage);
  onPageChange((now, previous) => {
    if (previous !== 'arastirma') return;
    stopPolling(); // sayfadan çıkınca yoklama durur
    clearTimeout(page.ideasTimer);
  });
  setupTabs();
  setupSavedList(openInEditor);
  setupSymbolPicker();
  setupBars(writeBar);
  setupSource();
  setupOwnCode();
  $('arastirma-baslat').addEventListener('click', start);
  $('arastirma-durdur').addEventListener('click', stop);
  $('arastirma-istegi').addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' || event.shiftKey) return; // Shift+Enter yeni satır
    event.preventDefault();
    start();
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
}
