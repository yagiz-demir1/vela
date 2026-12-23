// Parametre arama sekmesi (G-830, Yağız 19.12 "kurduğumuz stratejinin değerlerini istediğimiz aralıklarla değiştirerek
// ideal sayıları bulalım"; Strateji fikirleri ile Çapraz test arasında). Kayıtlı strateji (ya da editördeki kod)
// seçilir, koddaki sayı parametreleri için başlangıç/bitiş/adım yazılır; her kombinasyon araştırma oturumunda bir aday
// olarak (`source: "parametre"`, G-829) seçilen sembollerde test edilir. Sonuçlar parametre sütunlarıyla, Sharpe'a
// göre sıralı; "Raporu aç" adayı Strateji fikirlerinde açar (rapor, kaydet, final, çapraz test orada).
// G-844: grafik altındaki Tarama sekmesi kaldırıldı; sağlamlık haritası ve sağlam bölge burada (param-map.js).
// G-1011: haritanın üstünde en iyi ayar, bütün ayarların ortalaması ve al-tut yan yana.

import {
  fetchSavedStrategies, fetchSavedStrategy, fetchResearchSessions, fetchResearch, startResearch, stopResearch,
  postCodeParams, fetchParamLimits, postParamSteps,
} from './api.js';
import { percent, decimal, isoDay } from './format.js';
import { locale } from './i18n.js';
import { $, element, messageRow } from './dom.js';
import { bindPageButton, onPageChange, showPage } from './pages.js';
import { getAssumptions } from './assumptions.js';
import { createSymbolPicker } from './research-symbols.js';
import { openResearchCandidate } from './research.js';
import { renderAverage, renderParamMap } from './param-map.js';
import { sentFields, showSent } from './sent-test.js';
import { onProgress, watchSearch, durationText } from './param-progress.js';

// G-906: sınırlar ve süre payları sunucudan okunur (`param_grid`); okunamazsa sınırı sunucu uygular, tahmin gösterilmez.
const BIG_SEARCH = 500; // bundan çok kombinasyonda sarı uyarı ve onay
const UZUN_ARAMA_DK = 5; // tahmini bundan uzun aramada onay
const FIRST_ROWS = 500; // tabloda önce en iyi bu kadar satır; gerisi düğmeyle
const POLL_MS = 2000;
const POLL_REST = 10; // büyük aramada sonuçlar, okunup çizilme süresinin bu katı arayla yenilenir (ilerleme her 2 sn)
const EDITOR = '__editor__';
const SENT = '__gonderilen__'; // G-1263: Sonuç geçmişinden gönderilen kod
const CHOICE_KEY = 'vela.parametre.strateji';
const STATUS_NAMES = { calisiyor: 'çalışıyor', bitti: 'bitti', durduruldu: 'durduruldu', hata: 'hata' };
const DECISION_CLASSES = {
  'final testine hazır': 'hazir', 'geleceğe bakıyor': 'ciddi', 'zayıf': 'zayif', hata: 'hata', 'ölçülüyor': 'zayif', 'ölçülemedi': 'zayif',
};

const capital = (text) => text.charAt(0).toLocaleUpperCase('tr-TR') + text.slice(1);
const symbols = createSymbolPicker('parametre', () => updateEstimate());
const page = {
  code: '', params: {}, sessionId: null, data: null, pollTimer: null, token: 0, getEditorCode: () => '',
  limits: null, combos: 0, allRows: false, // G-906
  progress: null, // G-906: süren aramanın son ilerlemesi (param-progress.js)
  sent: null, takeSent: false, // G-1263
  previous: false, // G-905: gösterilen sonuç bu sayfada başlatılmadı (formdaki seçimle ilgisi olmayabilir)
};

// --- Parametreler ------------------------------------------------------------------

/** Başlangıçtan bitişe (dahil) değer sayısı; geçersizse 0. */
export function valueCount(start, stop, step) {
  if (![start, stop, step].every(Number.isFinite) || step <= 0 || start > stop) return 0;
  return Math.floor((stop - start) / step + 1e-9) + 1;
}

/** Varsayılan aralık: değerin yarısından bir buçuk katına (eksi değerde tersi), ~5 değer; tam sayılar tam sayı kalır,
 * pozitif tam sayı 1'in altına inmez. Sıfırda tek değer (0…0). */
export function defaultRange(value) {
  const whole = Number.isInteger(value);
  let low = Math.min(value / 2, value * 1.5);
  let high = Math.max(value / 2, value * 1.5);
  if (whole) {
    low = value > 0 ? Math.max(1, Math.round(low)) : Math.round(low);
    high = Math.max(low, Math.round(high));
  }
  const step = whole ? Math.max(1, Math.round((high - low) / 4)) : Number(((high - low) / 4).toPrecision(2));
  return { start: Number(low.toPrecision(6)), stop: Number(high.toPrecision(6)), step: step > 0 ? step : 1 };
}

function numberInput(field, value) {
  const input = element('input', 'kucuk-kontrol sayi');
  input.type = 'number';
  input.step = 'any';
  input.value = String(value);
  input.dataset.alan = field;
  input.addEventListener('input', updateCount);
  return input;
}

function renderParams() {
  const body = $('parametre-araliklar').querySelector('tbody');
  const names = Object.keys(page.params);
  if (!names.length) {
    body.replaceChildren(messageRow(page.code
      ? 'Bu stratejide sayı parametresi yok: kodda parametreler={"n": 20} gibi bir sözlük olmalı.'
      : 'Bir strateji seç: sayı parametreleri burada listelenir.', 7));
    updateCount();
    return;
  }
  body.replaceChildren(...names.map((name) => {
    const value = page.params[name];
    const range = defaultRange(value);
    const row = element('tr');
    row.dataset.param = name;
    const use = element('input');
    use.type = 'checkbox';
    use.checked = true;
    use.dataset.alan = 'dene';
    use.setAttribute('aria-label', `${name} denensin`);
    use.addEventListener('change', updateCount);
    const useCell = element('td');
    useCell.append(use);
    const nameCell = element('td', '', name);
    nameCell.translate = false;
    const cells = ['start', 'stop', 'step'].map((field) => {
      const cell = element('td');
      cell.append(numberInput(field, range[field]));
      return cell;
    });
    row.append(useCell, nameCell, element('td', '', String(value)), ...cells, element('td', 'deger-sayisi', ''));
    return row;
  }));
  updateCount();
}

/** İşaretli parametrelerin aralıkları: `{ad: {start, stop, step}}`. */
function chosenRanges() {
  const ranges = {};
  for (const row of $('parametre-araliklar').querySelectorAll('tbody tr[data-param]')) {
    if (!row.querySelector('[data-alan="dene"]').checked) continue;
    const read = (field) => Number.parseFloat(row.querySelector(`[data-alan="${field}"]`).value.replace(',', '.'));
    ranges[row.dataset.param] = { start: read('start'), stop: read('stop'), step: read('step') };
  }
  return ranges;
}

// --- Süre tahmini (G-906) -----------------------------------------------------------

/** Formdaki aramanın tahmini süresi (saniye); sınırlar okunamadıysa ya da sembol yoksa null. */
function estimateSeconds() {
  const count = symbols.count();
  if (!page.limits || !page.combos || !count) return null;
  return page.combos * (page.limits.base_seconds + count * page.limits.symbol_seconds);
}

function updateEstimate() {
  const seconds = estimateSeconds();
  $('parametre-sure').textContent = seconds === null ? '' : `Tahmini süre: ${durationText(seconds)}`;
  $('parametre-cok').hidden = page.combos <= BIG_SEARCH;
}

/** Uzun ya da büyük arama başlamadan sorulur; Hayır (ve Esc) formu olduğu gibi bırakır. */
function confirmBigSearch() {
  const seconds = estimateSeconds();
  if ((seconds ?? 0) <= UZUN_ARAMA_DK * 60 && page.combos <= BIG_SEARCH) return Promise.resolve(true);
  const dialog = $('arama-onayi');
  $('arama-onayi-metni').textContent = `Bu arama ${durationText(seconds ?? 0)} sürebilir (${page.combos} kombinasyon × `
    + `${symbols.count()} sembol). Devam etmek istiyor musunuz?`;
  dialog.returnValue = '';
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener('close', () => resolve(dialog.returnValue === 'evet'), { once: true });
  });
}

/** G-904: "Adımı öner": sınırlara sığan en küçük adımları (sunucu hesaplar) alanlara yazar. */
async function suggestSteps() {
  const asked = chosenRanges();
  let steps;
  try {
    ({ steps } = await postParamSteps(asked));
  } catch (error) {
    setStatus(error.message, 'hata');
    return;
  }
  if (JSON.stringify(asked) !== JSON.stringify(chosenRanges())) return; // bu arada aralık değişti: üstüne yazılmaz
  for (const [name, step] of Object.entries(steps)) {
    $('parametre-araliklar').querySelector(`tr[data-param="${CSS.escape(name)}"] [data-alan="step"]`).value = String(step);
  }
  updateCount();
}

const number = (value) => value.toLocaleString(locale());

function updateCount() {
  const maxValues = page.limits?.max_values ?? Infinity;
  const maxCombos = page.limits?.max_combos ?? Infinity;
  const ranges = chosenRanges();
  let total = Object.keys(ranges).length ? 1 : 0;
  let problem = '';
  let crowded = false; // G-904: bir parametrenin değer sayısı sınırı aşıyor
  for (const row of $('parametre-araliklar').querySelectorAll('tbody tr[data-param]')) {
    const range = ranges[row.dataset.param];
    const count = range ? valueCount(range.start, range.stop, range.step) : 1;
    const cell = row.querySelector('.deger-sayisi');
    cell.textContent = range ? String(count) : 'sabit';
    cell.classList.toggle('asim', count > maxValues);
    if (!range) continue;
    if (count === 0) problem = `${row.dataset.param}: başlangıç bitişten küçük, adım sıfırdan büyük olmalı.`;
    else if (count > maxValues) {
      crowded = true;
      const step = Number(((Math.floor((count - 1) / maxValues) + 1) * range.step).toPrecision(10));
      cell.textContent = `${row.dataset.param}: ${number(count)} değer, en çok ${number(maxValues)}. Adım en az ${step} olmalı`;
    }
    total *= count;
  }
  const label = $('parametre-sayi');
  if (problem) label.textContent = problem;
  else if (!total) label.textContent = page.code ? 'En az bir parametre işaretle.' : '';
  else if (total > maxCombos) label.textContent = `Toplam ${number(total)} kombinasyon, en çok ${number(maxCombos)}.`;
  else if (crowded) label.textContent = `Bir parametre en çok ${number(maxValues)} değer alabilir.`;
  else label.textContent = `Kombinasyon: ${total} (her biri bir deneme)`;
  const valid = !problem && !crowded && total > 0 && total <= maxCombos;
  $('parametre-adim-oner').hidden = Boolean(problem) || !(crowded || total > maxCombos);
  $('parametre-baslat').disabled = !valid;
  page.combos = valid ? total : 0;
  updateEstimate();
}

// --- Strateji seçimi -----------------------------------------------------------------

async function loadStrategies() {
  const select = $('parametre-strateji');
  const previous = (select.value !== SENT || page.sent ? select.value : '') || (() => { try { return localStorage.getItem(CHOICE_KEY); } catch { return null; } })();
  const items = await fetchSavedStrategies().catch(() => []);
  const editor = element('option', '', 'Editördeki kod (grafiğin altındaki strateji paneli)');
  editor.value = EDITOR;
  const sent = page.sent ? [element('option', '', page.sent.label)] : [];
  for (const option of sent) Object.assign(option, { value: SENT, translate: false });
  select.replaceChildren(editor, ...sent, ...items.map((item) => {
    const option = element('option', '', item.name);
    option.value = item.file;
    option.translate = false;
    return option;
  }));
  if (page.sent && page.takeSent) select.value = SENT;
  else if (previous && [...select.options].some((o) => o.value === previous)) select.value = previous;
  else if (items.length) select.value = items[0].file;
  page.takeSent = false;
  await chooseStrategy();
}

let chooseTurn = 0; // 19.12: sayfa açılırken yükleme ile kullanıcının seçimi aynı anda sürebilir; sadece sonuncusu çizer

async function chooseStrategy() {
  const turn = ++chooseTurn;
  const value = $('parametre-strateji').value;
  if (value !== SENT) {
    try { localStorage.setItem(CHOICE_KEY, value); } catch { /* seçim bu oturumda geçerli */ }
  }
  let code = '';
  let params = {};
  try {
    code = value === SENT ? page.sent.code : value === EDITOR ? page.getEditorCode() : (await fetchSavedStrategy(value)).code;
  } catch (error) {
    if (turn === chooseTurn) setStatus(error.message, 'hata');
  }
  if (code) {
    try {
      params = (await postCodeParams(code)).params; // sunucu arama motoruyla aynı okur (G-829)
    } catch (error) {
      if (turn === chooseTurn) setStatus(error.message, 'hata');
    }
  }
  if (turn !== chooseTurn) return; // eski seçimin cevabı: yeni seçimin tablosunu (ve girilen aralıkları) silmez
  // Aynı kod yeniden okunduysa tablo kurulmaz: bu arada yazılan aralıklar kalır.
  if (code && code === page.code && JSON.stringify(params) === JSON.stringify(page.params)) return;
  page.code = code;
  page.params = params;
  renderParams();
}

/** G-1263: gönderilen strateji seçiliyse nereden geldiği görünür; sembolleri, maliyeti ve günü o sonuçtan gelir. */
const chosenSent = () => ($('parametre-strateji').value === SENT ? page.sent : null);
const syncSent = () => showSent('parametre', chosenSent(), { onCancel: dropSent, fill: symbols.choose });

function dropSent() {
  page.sent = null;
  // Liste sunucudan yeniden gelene kadar da seçilemez; boş kalan seçim saklanan stratejiye döner (loadStrategies).
  const select = $('parametre-strateji');
  select.querySelector(`option[value="${SENT}"]`)?.remove();
  select.value = '';
  showSent('parametre', null);
  loadStrategies();
}

export function sendToParamSearch(sent) {
  Object.assign(page, { sent, takeSent: true });
  showPage('parametre');
}

// --- Çalıştırma ve sonuçlar --------------------------------------------------------------

function statusItem(label, value, translate = true) {
  const item = element('span', '', `${label}: `);
  const strong = element('strong', '', value);
  strong.translate = translate; // strateji adı ve evren adı veri: çevrilmez
  item.append(strong);
  return item;
}

function setStatus(text, kind) {
  const status = $('parametre-durum');
  status.textContent = text;
  status.dataset.durum = kind;
  status.classList.remove('onceki');
}

function stopPolling() {
  clearTimeout(page.pollTimer);
  page.pollTimer = null;
}

async function refresh() {
  stopPolling();
  if (page.sessionId === null) return;
  const token = ++page.token;
  const began = performance.now();
  let data;
  try {
    data = await fetchResearch(page.sessionId);
  } catch (error) {
    if (token === page.token) setStatus(error.message, 'hata');
    return;
  }
  if (token !== page.token) return;
  page.data = data;
  render();
  if (data.session.status === 'calisiyor' && document.body.dataset.sayfa === 'parametre') {
    page.pollTimer = setTimeout(refresh, Math.max(POLL_MS, POLL_REST * (performance.now() - began)));
  }
}

function windowsText(result) {
  if (!result?.windows?.length) return '–';
  return `${result.windows.filter((w) => w.beat).length} / ${result.windows.length}`;
}

function renderStatus() {
  const { session, candidates } = page.data;
  const running = session.status === 'calisiyor';
  // G-906: sürerken sayı ve kalan süre sık gelen ilerlemeden (sonuçlar daha seyrek okunabilir)
  const live = running && page.progress?.session_id === session.id ? page.progress : null;
  $('parametre-baslat').hidden = running;
  $('parametre-durdur').hidden = !running;
  const items = [
    statusItem('Durum', STATUS_NAMES[session.status] ?? session.status),
    statusItem('Kombinasyon', `${running ? Math.max(live?.done ?? 0, candidates.length) : page.data.evaluated} / ${session.budget}`),
    ...(live && live.seconds_left !== null ? [statusItem('Kalan süre', durationText(live.seconds_left))] : []),
    statusItem('Arama', session.request.replace(/^Parametre arama: /, ''), false),
    statusItem('Evren', session.universe_name, false),
  ];
  if (session.start_date) items.push(statusItem('Başlangıç günü', `${isoDay(session.start_date)} (önceki veri sadece göstergeleri ısıttı)`));
  if (page.data.period) items.push(statusItem('Dönem', `${isoDay(page.data.period.start)} – ${isoDay(page.data.period.end)}`));
  for (const text of page.data.period?.missing ?? []) items.push(statusItem('Eksik veri', text.replace(/^Eksik veri: /, ''))); // G-1161
  if (session.message) items.push(element('span', '', session.message));
  const previous = page.previous && !running; // hâlâ süren arama güncel sayılır
  if (previous) items.unshift(element('span', 'onceki-arama', 'Önceki arama'));
  const status = $('parametre-durum');
  status.replaceChildren(...items);
  status.classList.toggle('onceki', previous);
  status.dataset.durum = session.status;
}

function render() {
  renderStatus();
  const { session, candidates } = page.data;
  const running = session.status === 'calisiyor';
  // Parametre sütunları: bu oturumda değişen sayı parametreleri (adayların kodundan; hatalı adaylarda da görünür)
  const values = candidates.map((c) => c.code_params ?? {});
  const names = Object.keys(values[0] ?? {}).filter((name) => new Set(values.map((v) => v[name])).size > 1);
  const head = $('parametre-sonuclar').querySelector('thead tr');
  const fixed = ['Sharpe', "Al-tut'a fark", 'Kayan pencere', 'Şans olasılığı', 'İşlem', 'Karar', ''];
  head.replaceChildren(...names.map((name) => {
    const th = element('th', '', name);
    th.translate = false;
    return th;
  }), ...fixed.map((text) => element('th', '', text)));
  // G-844: 3'ten az işlemli kombinasyon (nakit faiziyle yüksek Sharpe gösterebilir) en iyi sayılmaz: işlemlilerin altında
  const rank = (c) => (c.result ? (c.few_trades ? 1 : 0) : 2);
  const ordered = [...candidates].sort((a, b) => rank(a) - rank(b)
    || (b.result?.metrics.sharpe ?? -Infinity) - (a.result?.metrics.sharpe ?? -Infinity));
  const shown = page.allRows ? ordered : ordered.slice(0, FIRST_ROWS);
  const more = $('parametre-hepsi');
  more.hidden = shown.length === ordered.length;
  more.textContent = `İlk ${FIRST_ROWS} gösteriliyor; ${ordered.length} satırın hepsini göster`;
  const rows = shown.map((candidate) => {
    const params = candidate.code_params ?? {};
    const row = element('tr');
    row.dataset.aday = String(candidate.id);
    const result = candidate.result;
    const excess = result ? result.metrics.total_return - result.benchmark.total_return : null;
    const open = element('button', 'dugme kucuk-dugme', 'Raporu aç');
    open.type = 'button';
    open.title = 'Geriye dönük testte bu kombinasyonun raporunu aç: kaydet, final ve çapraz test oradan';
    open.addEventListener('click', () => openResearchCandidate(page.sessionId, candidate.id));
    const action = element('td');
    action.append(open);
    const error = element('td', 'karar hata', 'Hata');
    if (candidate.error) error.title = candidate.error;
    const trades = result?.metrics.trades;
    let decision = result ? element('td', `karar ${DECISION_CLASSES[candidate.decision] ?? ''}`, capital(candidate.decision)) : error;
    if (candidate.few_trades) {
      row.dataset.islemYok = '1';
      decision = element('td', 'karar zayif', trades ? `Çok az işlem (${trades})` : 'İşlem yok');
      decision.title = "3'ten az işlem: Sharpe'ı anlamlı değil (para nakitte faiz kazanmış olabilir); en iyi sayılmaz";
    }
    row.append(
      ...names.map((name) => element('td', 'parametre-degeri', String(params[name] ?? '–'))),
      element('td', '', result ? decimal(result.metrics.sharpe) : '–'),
      element('td', '', percent(excess, true)),
      element('td', '', windowsText(result)),
      element('td', '', percent(candidate.chance_p)),
      element('td', '', result ? String(trades) : '–'),
      decision,
      action,
    );
    return row;
  });
  const columns = names.length + fixed.length;
  $('parametre-sonuclar').querySelector('tbody').replaceChildren(...(rows.length ? rows
    : [messageRow(running ? 'Kombinasyonlar test ediliyor…' : 'Sonuç yok.', columns)]));
  renderAverage($('parametre-ortalama'), page.data.param_average);
  renderParamMap($('parametre-harita'), page.data.param_map);
}

async function start() {
  const target = symbols.request();
  if (target.symbols && !target.symbols.length) {
    setStatus('Önce test edilecek en az bir sembol ekle.', 'hata');
    return;
  }
  if (!await confirmBigSearch()) return;
  const button = $('parametre-baslat');
  const cost = Number.parseFloat($('parametre-maliyet').value);
  button.disabled = true;
  stopPolling();
  ++page.token;
  setStatus('Başlatılıyor…', 'calisiyor');
  try {
    const { session_id: sessionId } = await startResearch({
      source: 'parametre',
      code: page.code,
      ranges: chosenRanges(),
      ...target,
      cost_bps: Number.isFinite(cost) && cost >= 0 ? cost : 10,
      ...($('parametre-baslangic').value && { start: $('parametre-baslangic').value }), // G-1037
      assumptions: getAssumptions(),
      ...sentFields(chosenSent()),
    });
    page.sessionId = sessionId;
    page.previous = false;
    page.allRows = false;
    watchSearch();
    await refresh();
  } catch (error) {
    setStatus(error.message, 'hata');
  } finally {
    updateCount();
  }
}

async function openPage() {
  await Promise.all([symbols.load(), loadStrategies(), fetchParamLimits().then((limits) => { page.limits = limits; }).catch(() => {})]);
  syncSent();
  updateCount();
  if (page.sessionId === null) {
    const sessions = await fetchResearchSessions().catch(() => []);
    const last = sessions.find((s) => s.source === 'parametre');
    if (page.sessionId === null && last) {
      page.sessionId = last.id;
      page.previous = last.status !== 'calisiyor';
    }
  }
  if (page.sessionId !== null) await refresh();
}

/** `getEditorCode`: grafiğin altındaki strateji editörünün kodu ("Editördeki kod" seçeneği). */
export function setupParamSearchPage({ getEditorCode }) {
  page.getEditorCode = getEditorCode;
  symbols.setup();
  bindPageButton('parametre', openPage);
  onPageChange((now, previous) => {
    if (previous === 'parametre') stopPolling();
  });
  onProgress((progress) => {
    const ended = page.progress && !progress;
    page.progress = progress;
    if (document.body.dataset.sayfa !== 'parametre' || page.data === null) return;
    if (progress?.session_id === page.sessionId && page.data.session.status === 'calisiyor') renderStatus();
    else if (ended && page.data.session.status === 'calisiyor') refresh(); // bitti: son sonuçlar beklemeden
  });
  $('parametre-adim-oner').addEventListener('click', suggestSteps);
  $('parametre-hepsi').addEventListener('click', () => { page.allRows = true; render(); });
  $('parametre-geri').addEventListener('click', () => showPage(null));
  $('parametre-strateji').addEventListener('change', () => { syncSent(); chooseStrategy(); });
  $('parametre-baslat').addEventListener('click', start);
  $('parametre-durdur').addEventListener('click', () => {
    if (page.sessionId !== null) stopResearch(page.sessionId).catch((error) => setStatus(error.message, 'hata'));
  });
}
