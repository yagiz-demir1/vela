// Parametre arama sekmesi (G-830, 19.12 "kurduğumuz stratejinin değerlerini istediğimiz aralıklarla değiştirerek
// ideal sayıları bulalım"; Strateji fikirleri ile Çapraz test arasında). Kayıtlı strateji (ya da editördeki kod)
// seçilir, koddaki sayı parametreleri için başlangıç/bitiş/adım yazılır; her kombinasyon araştırma oturumunda bir aday
// olarak (`source: "parametre"`, G-829) seçilen sembollerde test edilir. Sonuçlar parametre sütunlarıyla, Sharpe'a
// göre sıralı; satır özetini açar (G-1852), "Raporu aç" ayarın raporunu büyüyen pencerede (G-1823); kaydet ve final
// "Atölyede aç"la.
// G-844: grafik altındaki Tarama sekmesi kaldırıldı; sağlamlık haritası ve sağlam bölge burada (param-map.js).
// G-1011: ayarların altında en iyi ayar, bütün ayarların ortalaması ve al-tut yan yana.

import { defaultRange, valueCount } from './param-range.js';
import {
  fetchSavedStrategies, fetchSavedStrategy, fetchResearchSessions, fetchResearch, startResearch, stopResearch,
  postCodeParams, fetchParamLimits, postParamSteps,
} from './api.js';
import { percent, decimal, isoDay, tone } from './format.js';
import { locale } from './i18n.js';
import { $, element, messageRow, splitDataWarning, statusItem, tipMark, warningSign } from './dom.js';
import { historySummary, showReport } from './history-detail.js';
import { bindPageButton, currentPage, onPageChange, showPage } from './pages.js';
import { getAssumptions } from './assumptions.js';
import { createSymbolPicker } from './research-symbols.js';
import { paramsText, renderParamMap, renderSearchFigures } from './param-map.js';
import { runItem } from './report-source.js';
import { rowSummaries } from './row-summary.js';
import { changingParams, decisionCell, orderRuns, reportButton } from './search-runs.js'; // G-1595: ortak tablo parçaları
import { sentFields, showSent } from './sent-test.js';
import { onProgress, watchSearch, durationText } from './param-progress.js';

// G-906: sınırlar ve süre payları sunucudan okunur (`param_grid`); okunamazsa sınırı sunucu uygular, tahmin gösterilmez.
const BIG_SEARCH = 500; // bundan çok kombinasyonda sarı uyarı ve onay
const UZUN_ARAMA_DK = 5; // tahmini bundan uzun aramada onay
const FIRST_ROWS = 500; // tabloda önce en iyi bu kadar satır; gerisi düğmeyle
const POLL_MS = 2000;
const POLL_REST = 10; // büyük aramada sonuçlar, okunup çizilme süresinin bu katı arayla yenilenir (ilerleme her 2 sn)
const MAX_DOTS = 40; // değer sayısının yanındaki noktalar
const EDITOR = '__editor__';
const SENT = '__gonderilen__'; // G-1263: Sonuç geçmişinden gönderilen kod
const CHOICE_KEY = 'vela.parametre.strateji';
const STATUS_NAMES = { calisiyor: 'çalışıyor', bitti: 'bitti', durduruldu: 'durduruldu', hata: 'hata' };
const symbols = createSymbolPicker('parametre', () => updateEstimate());
const page = {
  code: '', params: {}, sessionId: null, data: null, pollTimer: null, token: 0, getEditorCode: () => '',
  limits: null, combos: 0, allRows: false, extra: null, // G-906; extra: haritadan açılan ayar
  progress: null, // G-906: süren aramanın son ilerlemesi (param-progress.js)
  sent: null, takeSent: false, // G-1263
  previous: false, // G-905: gösterilen sonuç bu sayfada başlatılmadı (formdaki seçimle ilgisi olmayabilir)
};

// --- Parametreler ------------------------------------------------------------------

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
      : 'Bir strateji seç: sayı parametreleri burada listelenir.', 8));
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
    row.append(useCell, nameCell, element('td', 'soluk', String(value)), ...cells, element('td', 'deger-sayisi', ''), element('td', 'deger-noktalari'));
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
  $('parametre-sure').textContent = seconds === null ? '' : durationText(seconds);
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
    for (const input of row.querySelectorAll('input[type="number"]')) input.disabled = !range;
    row.querySelector('.deger-noktalari').replaceChildren(...Array.from({ length: Math.min(count, count > maxValues ? 0 : MAX_DOTS) }, () => element('i')));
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
  else label.textContent = '';
  const valid = !problem && !crowded && total > 0 && total <= maxCombos;
  $('parametre-adim-oner').hidden = Boolean(problem) || !(crowded || total > maxCombos);
  $('parametre-baslat').disabled = !valid;
  $('parametre-baslat').textContent = valid ? `${number(total)} ayarı dene` : 'Aramayı başlat';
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
  if (currentPage() === 'parametre') openPage(); // rapor bu sayfadan açılmıştı
  else showPage('parametre');
}

// --- Çalıştırma ve sonuçlar --------------------------------------------------------------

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
  $('parametre-sure').hidden = running;
  const progress = `${running ? Math.max(live?.done ?? 0, candidates.length) : page.data.evaluated} / ${session.budget}`;
  const { period } = page.data;
  const name = session.request.replace(/^Parametre arama: /, '');
  const shown = [];
  const data = (text) => Object.assign(element('span', '', text), { translate: false });
  if (running) {
    $('parametre-durdur').replaceChildren('Durdur', element('span', 'sayi', progress));
    shown.push(element('span', '', progress));
    if (live && live.seconds_left !== null) shown.push(statusItem('Kalan süre', durationText(live.seconds_left)));
  } else {
    shown.push(data(name), element('span', '', session.universe_name));
    if (period) shown.push(data(`${period.start.slice(0, 4)}–${period.end.slice(0, 4)}`));
  }
  const details = [statusItem('Durum', STATUS_NAMES[session.status] ?? session.status), statusItem('Kombinasyon', progress),
    statusItem('Arama', name, false), statusItem('Evren', session.universe_name)];
  if (session.start_date) details.push(statusItem('Başlangıç günü', `${isoDay(session.start_date)} (önceki veri sadece göstergeleri ısıttı)`));
  if (period) details.push(statusItem('Dönem', `${isoDay(period.start)} – ${isoDay(period.end)}`));
  for (const text of period?.missing ?? []) { // G-1161, G-1520
    shown.push(warningSign(text));
    details.push(statusItem(...splitDataWarning(text)));
  }
  if (session.message) (session.status === 'bitti' ? details : shown).push(element('span', '', session.message));
  const previous = page.previous && !running; // hâlâ süren arama güncel sayılır
  if (previous) shown.unshift(element('span', 'onceki-arama', 'Önceki arama'));
  const status = $('parametre-durum');
  status.replaceChildren(...shown, tipMark(...details));
  status.classList.toggle('onceki', previous);
  status.dataset.durum = session.status;
}

const summaries = rowSummaries({
  table: $('parametre-sonuclar'),
  keyOf: (row) => row.dataset.aday,
  build: (id) => {
    const candidate = page.data?.candidates.find((item) => String(item.id) === id);
    return candidate ? historySummary(runItem(page.data.session, candidate), tools) : null;
  },
});

/** Özetin ve raporun sayfadan istedikleri (history-detail.js). */
const tools = {
  fail: (error) => setStatus(error.message, 'hata'),
  source: ({ candidate_id: id }) => {
    const row = $('parametre-sonuclar').querySelector(`tr[data-aday="${id}"]`); // arama sürerken tablo yeniden çizilir
    if (!row) return null;
    return summaries.key() === String(id) ? [row, summaries.node()] : [row];
  },
};

/** Haritanın hücresine basınca o ayarın özeti tabloda açılır. */
function openCell({ target }) {
  const at = target.closest('td[data-params]')?.dataset.params;
  if (!at) return;
  const names = changingParams(page.data.candidates);
  const found = page.data.candidates.find((run) => paramsText(Object.fromEntries(names.map((name) => [name, run.code_params?.[name]]))) === at);
  if (!found || summaries.key() === String(found.id)) return;
  summaries.close(false);
  page.extra = String(found.id); // ilk satırların dışındaysa o da çizilir
  render();
  summaries.show(page.extra);
}

/** Ayarın sütunu; ilki satırı klavyeyle de açan düğmedir. */
function paramCell(text, opens) {
  const cell = element('td', 'parametre-degeri');
  cell.translate = false;
  const inner = element(opens ? 'button' : 'span', opens ? 'satir-adi' : '', text);
  if (opens) inner.type = 'button';
  cell.append(inner);
  return cell;
}

function render() {
  renderStatus();
  const { session, candidates } = page.data;
  const running = session.status === 'calisiyor';
  // Parametre sütunları: bu oturumda değişen sayı parametreleri (adayların kodundan; hatalı adaylarda da görünür)
  const names = changingParams(candidates);
  const head = $('parametre-sonuclar').querySelector('thead tr');
  const fixed = ['Sharpe', "Al-tut'a fark", 'Kayan pencere', 'Şans olasılığı', 'İşlem', 'Karar', ''];
  head.replaceChildren(...names.map((name) => {
    const th = element('th', 'parametre-degeri', name);
    th.translate = false;
    return th;
  }), ...fixed.map((text) => element('th', '', text)));
  const ordered = orderRuns(candidates);
  const kept = [page.extra, summaries.key()];
  const shown = page.allRows ? ordered : ordered.filter((run, i) => i < FIRST_ROWS || kept.includes(String(run.id)));
  const more = $('parametre-hepsi');
  more.hidden = shown.length === ordered.length;
  more.textContent = `İlk ${FIRST_ROWS} gösteriliyor; ${ordered.length} satırın hepsini göster`;
  const rows = shown.map((candidate) => {
    const params = candidate.code_params ?? {};
    const row = element('tr');
    row.dataset.aday = String(candidate.id);
    const result = candidate.result;
    const id = String(candidate.id);
    row.className = 'tiklanir';
    row.addEventListener('click', () => summaries.toggle(id));
    const excess = result ? result.metrics.total_return - result.benchmark.total_return : null;
    const action = element('td');
    action.append(reportButton((event) => {
      event.stopPropagation(); // satırın özeti açılıp kapanmasın
      showReport(runItem(session, candidate), tools).catch(tools.fail);
    }));
    if (candidate.few_trades) row.dataset.islemYok = '1';
    row.append(
      ...names.map((name, i) => paramCell(String(params[name] ?? '–'), i === 0)),
      element('td', '', result ? decimal(result.metrics.sharpe) : '–'),
      element('td', tone(excess), percent(excess, true)),
      element('td', '', windowsText(result)),
      element('td', '', percent(candidate.chance_p)),
      element('td', '', result ? String(result.metrics.trades) : '–'),
      decisionCell(candidate),
      action,
    );
    return row;
  });
  const columns = names.length + fixed.length;
  summaries.draw(rows.length ? rows : [messageRow(running ? 'Kombinasyonlar test ediliyor…' : 'Sonuç yok.', columns)]);
  renderSearchFigures($('parametre-ortalama'), page.data.param_average, page.data.param_map);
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
    page.extra = null;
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
  $('parametre-harita').addEventListener('click', openCell);
  $('parametre-hepsi').addEventListener('click', () => { page.allRows = true; render(); });
  $('parametre-strateji').addEventListener('change', () => { syncSent(); chooseStrategy(); });
  $('parametre-baslat').addEventListener('click', start);
  $('parametre-durdur').addEventListener('click', () => {
    if (page.sessionId !== null) stopResearch(page.sessionId).catch((error) => setStatus(error.message, 'hata'));
  });
}
